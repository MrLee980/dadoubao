package com.mrlee.dadoubao.update

import android.content.Context
import com.mrlee.dadoubao.config.AppConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * App 自更新编排：检查清单 → 下载签名包 → 验签。
 * 网络与磁盘 IO 在 IO 调度器执行，进度回调切回主线程，避免跨线程操作界面。
 */
class UpdateManager(context: Context) {

    private val appContext = context.applicationContext
    private val config = AppConfig.get(appContext)
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build()

    sealed class Result {
        object UpToDate : Result()
        data class Available(val info: UpdateInfo) : Result()
        data class Failure(val message: String) : Result()
    }

    /** 拉取最新清单并与当前版本比较 */
    suspend fun checkForUpdate(currentVersionCode: Int): Result = withContext(Dispatchers.IO) {
        try {
            val request = Request.Builder()
                .url(config.baseUrl + AppConfig.PATH_MOBILE_LATEST)
                .get()
                .build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) {
                    return@withContext Result.Failure("清单服务暂不可用（${response.code}）")
                }
                val body = response.body?.string()
                    ?: return@withContext Result.Failure("清单内容为空")
                val info = UpdateInfo.fromJson(JSONObject(body))
                if (info.versionCode > currentVersionCode) Result.Available(info)
                else Result.UpToDate
            }
        } catch (e: Exception) {
            Result.Failure(e.message ?: "检查更新失败")
        }
    }

    /** 下载签名包并完成验签，返回可直接安装的内容；进度在主线程回调 */
    suspend fun downloadVerify(
        info: UpdateInfo,
        onProgress: (Int) -> Unit,
    ): ReleasePackage.Verified = withContext(Dispatchers.IO) {
        val url = if (info.packageUrl.startsWith("http")) {
            info.packageUrl
        } else {
            config.baseUrl + "/" + info.packageUrl.trimStart('/')
        }
        val request = Request.Builder().url(url).get().build()
        client.newCall(request).execute().use { response ->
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
            val publicKey = appContext.resources.openRawResource(
                com.mrlee.dadoubao.R.raw.release_pub,
            ).use { it.readBytes() }
            ReleasePackage.parseAndVerify(raw, publicKey)
        }
    }
}
