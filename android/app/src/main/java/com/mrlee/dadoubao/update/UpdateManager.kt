package com.mrlee.dadoubao.update

import android.content.Context
import com.mrlee.dadoubao.config.AppConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

/**
 * App 自更新编排：检查新版本 → 下载安装包 → 校验。
 * 优先读取 GitHub Releases（云端构建发布的 APK），不可达时回退到服务端旧版 .dapk 清单；
 * 下载支持 ghproxy 代理前缀（国内加速）：先走选定线路，失败自动换另一条线路重试。
 */
class UpdateManager(context: Context) {

    private val appContext = context.applicationContext
    private val config = AppConfig.get(appContext)
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .followRedirects(true)
        .build()

    sealed class Result {
        object UpToDate : Result()
        data class Available(val info: UpdateInfo) : Result()
        data class Failure(val message: String) : Result()
    }

    /** 自动检查：GitHub 发布页优先（按版本号比较），失败再查服务端清单（按 versionCode 比较） */
    suspend fun checkForUpdate(currentVersionCode: Int, currentVersionName: String): Result =
        withContext(Dispatchers.IO) {
            onGitHub(currentVersionName) ?: onServer(currentVersionCode)
        }

    private fun onGitHub(currentVersionName: String): Result? {
        val body: String
        try {
            val request = Request.Builder()
                .url(AppConfig.GITHUB_RELEASES_API)
                .header("Accept", "application/vnd.github+json")
                .header("User-Agent", "dadoubao-android")
                .get()
                .build()
            body = client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) return null
                response.body?.string() ?: return null
            }
        } catch (e: Exception) {
            return null
        }
        val latest = try {
            GitHubReleases.latest(body)
        } catch (e: Exception) {
            return null
        } ?: return null
        return if (GitHubReleases.compareVersions(latest.version, currentVersionName) > 0) {
            Result.Available(latest)
        } else {
            Result.UpToDate
        }
    }

    private fun onServer(currentVersionCode: Int): Result {
        return try {
            val request = Request.Builder()
                .url(config.baseUrl + AppConfig.PATH_MOBILE_LATEST)
                .get()
                .build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) {
                    return Result.Failure("清单服务暂不可用（${response.code}）")
                }
                val body = response.body?.string()
                    ?: return Result.Failure("清单内容为空")
                val info = UpdateInfo.fromJson(JSONObject(body))
                if (info.versionCode > currentVersionCode) Result.Available(info)
                else Result.UpToDate
            }
        } catch (e: Exception) {
            Result.Failure(e.message ?: "检查更新失败")
        }
    }

    /**
     * 下载安装包并校验，返回可直接安装的 APK 内容；进度在主线程回调。
     * useProxy=true 时先走 ghproxy 代理前缀，失败自动改直连；useProxy=false 时先直连，失败自动改代理。
     * 兼容两种来源：GitHub 发布的普通 APK（校验大小与 SHA-256）和服务端签名的 .dapk（Ed25519 验签）。
     */
    suspend fun downloadVerify(
        info: UpdateInfo,
        useProxy: Boolean,
        onProgress: (Int) -> Unit,
        onNotice: (String) -> Unit = {},
    ): ReleasePackage.Verified = withContext(Dispatchers.IO) {
        val direct = resolveUrl(info.packageUrl)
        val proxied = proxiedUrl(direct)
        val first = if (useProxy) proxied else direct
        val second = if (useProxy) direct else proxied
        try {
            fetchVerified(info, first, onProgress)
        } catch (e: Exception) {
            if (second == first) throw e
            withContext(Dispatchers.Main) {
                onNotice(if (useProxy) "代理下载失败，正在改用直连重试…" else "直连失败，正在改用代理加速下载…")
            }
            onProgress(0)
            fetchVerified(info, second, onProgress)
        }
    }

    private suspend fun fetchVerified(
        info: UpdateInfo,
        url: String,
        onProgress: (Int) -> Unit,
    ): ReleasePackage.Verified {
        val request = Request.Builder().url(url).get().build()
        return client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw IllegalStateException("下载失败（${response.code}）")
            }
            val body = response.body ?: throw IllegalStateException("下载内容为空")
            val total = body.contentLength()
            val source = body.source()
            val output = java.io.ByteArrayOutputStream(
                if (total in 1..Int.MAX_VALUE) total.toInt() else 64 * 1024
            )
            val buffer = ByteArray(64 * 1024)
            var downloaded = 0L
            var lastReport = -1
            while (true) {
                val read = source.read(buffer)
                if (read == -1) break
                output.write(buffer, 0, read)
                downloaded += read
                if (total > 0) {
                    val percent = ((downloaded * 100) / total).toInt()
                    if (percent != lastReport) {
                        lastReport = percent
                        withContext(Dispatchers.Main) { onProgress(percent) }
                    }
                }
            }
            val raw = output.toByteArray()
            if (isSignedPackage(raw)) {
                val publicKey = appContext.resources.openRawResource(
                    com.mrlee.dadoubao.R.raw.release_pub,
                ).use { it.readBytes() }
                ReleasePackage.parseAndVerify(raw, publicKey)
            } else {
                verifyApk(info, raw)
                ReleasePackage.Verified(info, raw)
            }
        }
    }

    private fun resolveUrl(packageUrl: String): String =
        if (packageUrl.startsWith("http")) {
            packageUrl
        } else {
            config.baseUrl + "/" + packageUrl.trimStart('/')
        }

    private fun isSignedPackage(raw: ByteArray): Boolean {
        val magic = ReleasePackage.MAGIC
        if (raw.size <= magic.size) return false
        for (i in magic.indices) if (raw[i] != magic[i]) return false
        return true
    }

    private fun verifyApk(info: UpdateInfo, raw: ByteArray) {
        if (info.size > 0 && raw.size.toLong() != info.size) {
            throw IllegalStateException("安装包大小不一致")
        }
        if (info.sha256.isNotBlank()) {
            val actual = MessageDigest.getInstance("SHA-256").digest(raw)
                .joinToString("") { "%02x".format(it) }
            if (!actual.equals(info.sha256, ignoreCase = true)) {
                throw IllegalStateException("安装包校验失败，请重试")
            }
        }
    }

    companion object {
        /** 国内加速代理前缀（ghproxy）：浏览器/客户端访问 GitHub 慢或失败时使用 */
        const val PROXY_PREFIX = "https://ghproxy.com/"

        /** 给 GitHub 下载地址套上代理前缀；其他地址（服务端 .dapk 等）原样返回 */
        fun proxiedUrl(url: String): String =
            if (url.startsWith("https://github.com/")) PROXY_PREFIX + url else url
    }
}
