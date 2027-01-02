package com.mrlee.dadoubao.config

import android.content.Context
import android.content.SharedPreferences

/**
 * 全局配置：服务器地址等非敏感设置持久化到本地。
 *
 * 这里只保存服务器地址、网页版本号、上次检查时间等非敏感信息，
 * 因此使用普通 SharedPreferences，避免 App 启动阶段初始化 Android Keystore
 * 与加密库带来的额外耗时（冷启动可省去上百毫秒）。
 */
class AppConfig private constructor(private val prefs: SharedPreferences) {

    /** 档案服务端根地址，不带尾部斜杠 */
    var baseUrl: String
        get() = prefs.getString(KEY_BASE_URL, DEFAULT_BASE_URL)!!.trimEnd('/')
        set(value) {
            val normalized = value.trim().trimEnd('/')
            require(normalized.startsWith("https://") || normalized.startsWith("http://127.0.0.1")) {
                "服务器地址必须以 https:// 开头"
            }
            prefs.edit().putString(KEY_BASE_URL, normalized).apply()
        }

    /** 已观察到的网页端版本，用于判断网页是否发生升级 */
    var lastWebVersion: String
        get() = prefs.getString(KEY_WEB_VERSION, "") ?: ""
        set(value) = prefs.edit().putString(KEY_WEB_VERSION, value).apply()

    /** 上次检查 App 更新的时间戳 */
    var lastUpdateCheck: Long
        get() = prefs.getLong(KEY_LAST_CHECK, 0L)
        set(value) = prefs.edit().putLong(KEY_LAST_CHECK, value).apply()

    companion object {
        private const val PREFS_NAME = "dadoubao_config"
        private const val KEY_BASE_URL = "base_url"
        private const val KEY_WEB_VERSION = "web_version"
        private const val KEY_LAST_CHECK = "last_update_check"

        // 内置正式档案库域名
        const val DEFAULT_BASE_URL = "https://dadoubao.442580.xyz"

        // 与服务端路由保持一致
        const val PATH_MOBILE_LATEST = "/api/mobile/latest"

        // 公开仓库的 GitHub Releases 列表（云端构建发布 APK/IPA/.zdup）
        const val GITHUB_RELEASES_API =
            "https://api.github.com/repos/MrLee980/dadoubao/releases?per_page=30"

        @Volatile
        private var instance: AppConfig? = null

        fun get(context: Context): AppConfig {
            return instance ?: synchronized(this) {
                instance ?: AppConfig(
                    context.applicationContext
                        .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                ).also { instance = it }
            }
        }
    }
}
