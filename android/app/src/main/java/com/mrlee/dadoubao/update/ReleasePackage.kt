package com.mrlee.dadoubao.update

import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.security.MessageDigest
import java.util.zip.ZipInputStream

/**
 * 解析并验证安卓签名升级包（.dapk）：
 * MAGIC(18B) + Ed25519 签名(64B) + ZIP(manifest.json + app.apk)
 * 信任根是打包在 res/raw 中的公钥，无法被升级内容替换。
 */
object ReleasePackage {

    val MAGIC = "DADOUBAO-ANDROID-1\n".toByteArray(Charsets.UTF_8)
    private const val MAX_PACKAGE = 64L * 1024 * 1024
    private const val MAX_UNZIP = 96L * 1024 * 1024

    class InvalidPackageException(message: String) : Exception(message)

    data class Verified(val info: UpdateInfo, val apk: ByteArray)

    fun parseAndVerify(raw: ByteArray, publicKey: ByteArray): Verified {
        if (raw.size > MAX_PACKAGE) throw InvalidPackageException("升级包过大")
        if (raw.size < MAGIC.size + 64) throw InvalidPackageException("升级包不完整")

        var offset = 0
        for (i in MAGIC.indices) {
            if (raw[offset++] != MAGIC[i]) throw InvalidPackageException("升级包格式错误")
        }
        val signature = raw.copyOfRange(offset, offset + 64)
        offset += 64
        val payload = raw.copyOfRange(offset, raw.size)

        if (!Ed25519Verifier.verify(publicKey, payload, signature)) {
            throw InvalidPackageException("签名校验失败，升级包不可信")
        }

        var manifestJson: JSONObject? = null
        var apkBytes: ByteArray? = null
        var total = 0L

        ZipInputStream(ByteArrayInputStream(payload)).use { zip ->
            var entry = zip.nextEntry
            while (entry != null) {
                val name = entry.name
                if (name.contains("..") || name.contains("\\")) {
                    throw InvalidPackageException("非法文件名")
                }
                val content = zip.readBytes()
                total += content.size
                if (total > MAX_UNZIP) throw InvalidPackageException("解压内容过大")
                when (name) {
                    "manifest.json" -> manifestJson = JSONObject(String(content, Charsets.UTF_8))
                    "app.apk" -> apkBytes = content
                }
                entry = zip.nextEntry
            }
        }

        val manifest = manifestJson ?: throw InvalidPackageException("缺少清单")
        val apk = apkBytes ?: throw InvalidPackageException("缺少安装包")

        val info = UpdateInfo.fromJson(manifest)
        if (info.product != UpdateInfo.PRODUCT) {
            throw InvalidPackageException("产品标识不匹配")
        }
        val actualHash = MessageDigest.getInstance("SHA-256").digest(apk)
            .joinToString("") { "%02x".format(it) }
        if (!actualHash.equals(info.sha256, ignoreCase = true)) {
            throw InvalidPackageException("APK 哈希不一致")
        }
        if (apk.size.toLong() != info.size) {
            throw InvalidPackageException("APK 大小不一致")
        }
        return Verified(info, apk)
    }
}
