package com.mrlee.dadoubao.update

import java.math.BigInteger
import java.security.MessageDigest

/**
 * 纯 Kotlin 的 Ed25519（RFC 8032）签名验证，仅验证不签名，因此不依赖随机源。
 * 用 BigInteger 实现 Edwards25519 点运算，单次验证性能足够，兼容 Android 8.0 起所有版本。
 */
object Ed25519Verifier {

    private val P = BigInteger.valueOf(2).pow(255).subtract(BigInteger.valueOf(19))
    private val L = BigInteger("27742317777372353535851937790883648493")
        .add(BigInteger.valueOf(2).pow(252))
    private val D = BigInteger.valueOf(-121665).mod(P)
        .multiply(BigInteger.valueOf(121666).mod(P).modInverse(P)).mod(P)
    private val I = BigInteger.valueOf(2).modPow(P.subtract(BigInteger.ONE).shiftRight(2), P)

    private val BASE_Y = BigInteger.valueOf(4).multiply(BigInteger.valueOf(5).modInverse(P)).mod(P)
    private val BASE = decompress(BASE_Y, 0)

    /** 曲线上的点，扩展坐标这里直接用仿射 (x, y) */
    private class Point(val x: BigInteger, val y: BigInteger) {
        fun isIdentity(): Boolean = x == BigInteger.ZERO && y == BigInteger.ONE

        override fun equals(other: Any?): Boolean =
            other is Point && other.x == x && other.y == y

        override fun hashCode(): Int = x.hashCode() * 31 + y.hashCode()
    }

    private val IDENTITY = Point(BigInteger.ZERO, BigInteger.ONE)

    private fun add(p1: Point, p2: Point): Point {
        val x1 = p1.x; val y1 = p1.y; val x2 = p2.x; val y2 = p2.y
        val dxy = D.multiply(x1).multiply(x2).multiply(y1).multiply(y2).mod(P)
        val x3 = x1.multiply(y2).add(y1.multiply(x2)).mod(P)
            .multiply(BigInteger.ONE.add(dxy).modInverse(P)).mod(P)
        val y3 = y1.multiply(y2).add(x1.multiply(x2)).mod(P)
            .multiply(BigInteger.ONE.subtract(dxy).modInverse(P)).mod(P)
        return Point(x3, y3)
    }

    private fun negate(p: Point): Point = Point(p.x.negate().mod(P), p.y)

    private fun scalarMul(scalarIn: BigInteger, point: Point): Point {
        // 标量属于群阶 L 的标量域，不是曲线域 P
        var scalar = scalarIn.mod(L)
        var q = IDENTITY
        var e = point
        while (scalar > BigInteger.ZERO) {
            if (scalar.testBit(0)) q = add(q, e)
            e = add(e, e)
            scalar = scalar.shiftRight(1)
        }
        return q
    }

    /** 从压缩编码（32 字节小端 y + 符号位）解压 */
    private fun decompress(yIn: BigInteger, signBit: Int): Point {
        require(yIn < P) { "点编码越界" }
        val y2 = yIn.multiply(yIn).mod(P)
        val u = y2.subtract(BigInteger.ONE).mod(P)
        val v = D.multiply(y2).add(BigInteger.ONE).mod(P)
        var x = u.multiply(v.modInverse(P)).mod(P)
        // p ≡ 5 (mod 8) 的平方根恢复
        val candidate = x.modPow(P.add(BigInteger.valueOf(3)).shiftRight(3), P)
        x = when {
            candidate.multiply(candidate).mod(P) == x -> candidate
            else -> candidate.multiply(I).mod(P)
        }
        require(x.multiply(x).mod(P) == u.multiply(v.modInverse(P)).mod(P)) { "无效点：平方根不存在" }
        if (x.testBit(0) != (signBit == 1)) x = x.negate().mod(P)
        return Point(x, yIn)
    }

    private fun leToInt(bytes: ByteArray): BigInteger =
        BigInteger(1, bytes.reversedArray())

    private fun toInt32(bytes: ByteArray, offset: Int): BigInteger =
        leToInt(bytes.copyOfRange(offset, offset + 32))

    /**
     * 验证签名。
     * @param publicKey 32 字节公钥
     * @param message 被签名的原始消息
     * @param signature 64 字节签名（R 32 || S 32）
     */
    fun verify(publicKey: ByteArray, message: ByteArray, signature: ByteArray): Boolean {
        if (publicKey.size != 32 || signature.size != 64) return false
        return try {
            val rBytes = signature.copyOfRange(0, 32)
            val s = toInt32(signature, 32)
            if (s >= L) return false

            val rEncoded = rBytes.copyOf()
            val rSign = (rEncoded[31].toInt() ushr 7) and 1
            rEncoded[31] = (rEncoded[31].toInt() and 0x7f).toByte()
            val r = decompress(leToInt(rEncoded), rSign)
            val aSign = (publicKey[31].toInt() ushr 7) and 1
            val aEnc = publicKey.copyOf()
            aEnc[31] = (aEnc[31].toInt() and 0x7f).toByte()
            val a = decompress(leToInt(aEnc), aSign)

            val digest = MessageDigest.getInstance("SHA-512")
            digest.update(rBytes)
            digest.update(publicKey)
            digest.update(message)
            val k = leToInt(digest.digest())

            // cofactor 校验：[8S]B == [8]R + [8k]A
            val left = scalarMul(BigInteger.valueOf(8).multiply(s), BASE)
            val right = scalarMul(BigInteger.valueOf(8), add(r, scalarMul(k, a)))
            left == right
        } catch (e: Exception) {
            false
        }
    }
}
