package com.mrlee.dadoubao.config

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/**
 * 全局配置：服务器地址可在 App 内修改并加密持久化；路径常量与网页端路由对齐。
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
        const val PATH_SESSION = "/api/session"
        const val PATH_MOBILE_LATEST = "/api/mobile/latest"
        const val MAINTENANCE_PREFIX = "/maintenance/"

        @Volatile
        private var instance: AppConfig? = null

        fun get(context: Context): AppConfig {
            return instance ?: synchronized(this) {
                instance ?: build(context.applicationContext).also { instance = it }
            }
        }

        private fun build(context: Context): AppConfig {
            val masterKey = MasterKey.Builder(context)
                .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
                .build()
            val prefs = EncryptedSharedPreferences.create(
                context,
                PREFS_NAME,
                masterKey,
                EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
            )
            return AppConfig(prefs)
        }
    }
}
