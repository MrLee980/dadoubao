package com.mrlee.dadoubao

import com.mrlee.dadoubao.update.ReleasePackage
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * 端到端：验证由 ops/release_android.py（Python/Ed25519）签发的 .dapk 能被 App 正确验签解析，
 * 确保两端信任链互通。
 */
class ReleasePackageTest {

    private fun resource(name: String): ByteArray =
        javaClass.classLoader!!.getResourceAsStream(name)!!.use { it.readBytes() }

    @Test
    fun pythonSignedPackageVerified() {
        val raw = resource("test.dapk")
        val publicKey = resource("test.pub")
        val verified = ReleasePackage.parseAndVerify(raw, publicKey)

        assertEquals("0.9.9", verified.info.version)
        assertEquals(99, verified.info.versionCode)
        assertEquals("端到端测试", verified.info.notes)
        assertEquals("dadoubao-android", verified.info.product)
        assertTrue(verified.apk.isNotEmpty())
    }

    @Test(expected = ReleasePackage.InvalidPackageException::class)
    fun tamperedPayloadRejected() {
        val raw = resource("test.dapk").also {
            // 篡改签名之后的 payload 区域（MAGIC 18 + 签名 64 = 偏移 82 之后）
            it[100] = (it[100].toInt() xor 0x01).toByte()
        }
        ReleasePackage.parseAndVerify(raw, resource("test.pub"))
    }

    @Test(expected = ReleasePackage.InvalidPackageException::class)
    fun wrongPublicKeyRejected() {
        val raw = resource("test.dapk")
        val wrongKey = ByteArray(32) { 0x11 }
        ReleasePackage.parseAndVerify(raw, wrongKey)
    }
}
