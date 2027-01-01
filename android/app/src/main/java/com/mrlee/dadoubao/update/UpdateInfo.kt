package com.mrlee.dadoubao.update

import org.json.JSONObject

/** 移动端升级清单（服务端 /api/mobile/latest 与 .dapk 内 manifest 共用结构） */
data class UpdateInfo(
    val version: String,
    val versionCode: Int,
    val notes: String,
    /** 签名包（.dapk）相对下载路径或绝对 URL */
    val packageUrl: String,
    val sha256: String,
    val size: Long,
    val force: Boolean,
    /** 兼容的最低网页端版本，低于该版本的壳不允许连接新网页 */
    val minWebVersion: String,
    val product: String,
) {
    companion object {
        const val PRODUCT = "dadoubao-android"

        fun fromJson(json: JSONObject): UpdateInfo = UpdateInfo(
            version = json.getString("version"),
            versionCode = json.getInt("versionCode"),
            notes = json.optString("notes", ""),
            packageUrl = json.getString("packageUrl"),
            sha256 = json.getString("sha256"),
            size = json.getLong("size"),
            force = json.optBoolean("force", false),
            minWebVersion = json.optString("minWebVersion", "0.0.0"),
            product = json.optString("product", PRODUCT),
        )
    }
}
