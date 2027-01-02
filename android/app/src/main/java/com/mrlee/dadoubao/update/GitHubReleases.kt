package com.mrlee.dadoubao.update

import org.json.JSONArray
import org.json.JSONObject

/**
 * 解析 GitHub Releases 列表，找出带安卓安装包（.apk）的最新正式版本。
 * 只做纯数据解析，网络请求由 [UpdateManager] 负责，便于本地单元测试。
 */
object GitHubReleases {

    private val VERSION = Regex("^[0-9]+\\.[0-9]+\\.[0-9]+$")
    private val HEX64 = Regex("^[0-9a-fA-F]{64}$")

    /** 返回最新版本的更新信息；没有可用的正式发布时返回 null。 */
    fun latest(body: String): UpdateInfo? {
        val releases = JSONArray(body)
        var best: UpdateInfo? = null
        for (i in 0 until releases.length()) {
            val rel = releases.optJSONObject(i) ?: continue
            if (rel.optBoolean("draft") || rel.optBoolean("prerelease")) continue
            val tag = normalize(rel.optString("tag_name"))
            if (!VERSION.matches(tag)) continue
            val assets = rel.optJSONArray("assets") ?: continue
            val apk = findApk(assets) ?: continue
            val current = best
            if (current == null || compareVersions(tag, current.version) > 0) {
                val digest = apk.optString("digest").trim().removePrefix("sha256:")
                best = UpdateInfo(
                    version = tag,
                    versionCode = 0,
                    notes = rel.optString("body", "").trim().take(1200),
                    packageUrl = apk.optString("browser_download_url"),
                    sha256 = if (HEX64.matches(digest)) digest.lowercase() else "",
                    size = apk.optLong("size"),
                    force = false,
                    minWebVersion = "0.0.0",
                    product = UpdateInfo.PRODUCT,
                )
            }
        }
        return best?.takeIf { it.packageUrl.startsWith("https://") }
    }

    /** 比较 x.y.z 版本号：a 较新返回正数，a 较旧返回负数，相同返回 0。 */
    fun compareVersions(a: String, b: String): Int {
        val x = parts(a)
        val y = parts(b)
        for (i in 0 until 3) {
            val diff = x[i] - y[i]
            if (diff != 0) return diff
        }
        return 0
    }

    private fun findApk(assets: JSONArray): JSONObject? {
        for (j in 0 until assets.length()) {
            val asset = assets.optJSONObject(j) ?: continue
            if (asset.optString("name").endsWith(".apk")) return asset
        }
        return null
    }

    private fun normalize(raw: String): String {
        val value = raw.trim()
        return if (value.startsWith("v") || value.startsWith("V")) value.substring(1) else value
    }

    private fun parts(version: String): IntArray {
        val list = normalize(version).split(".").map { it.toIntOrNull() ?: 0 }
        return IntArray(3) { i -> list.getOrElse(i) { 0 } }
    }
}
