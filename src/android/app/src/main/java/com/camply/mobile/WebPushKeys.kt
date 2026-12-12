package com.camply.mobile

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.math.BigInteger
import java.security.AlgorithmParameters
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.SecureRandom
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.security.spec.ECParameterSpec
import java.security.spec.ECPoint
import java.security.spec.ECPublicKeySpec
import java.security.spec.PKCS8EncodedKeySpec
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.KeyGenerator
import javax.crypto.Mac
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

internal object WebPushKeys {
    private const val alias = "camply-web-push-storage"
    private const val flags = Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING
    private val random = SecureRandom()
    private val parameters = AlgorithmParameters.getInstance("EC").apply {
        init(ECGenParameterSpec("secp256r1"))
    }.getParameterSpec(ECParameterSpec::class.java)

    data class Keys(val auth: ByteArray, val publicKey: ByteArray, val privateKey: ByteArray)

    fun decode(value: String): ByteArray = Base64.decode(value, flags)
    fun encode(value: ByteArray): String = Base64.encodeToString(value, flags)
    private fun preferences(context: Context) =
        context.getSharedPreferences("camply-web-push", Context.MODE_PRIVATE)
    private fun keyStore() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    @Synchronized
    fun load(context: Context, create: Boolean = false): Keys? {
        val prefs = preferences(context)
        val store = keyStore()
        val saved = prefs.getString("keys", null)
        var wrappingKey = store.getKey(alias, null) as? SecretKey
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        if (saved != null && wrappingKey != null) {
            val encrypted = decode(saved)
            cipher.init(Cipher.DECRYPT_MODE, wrappingKey, GCMParameterSpec(128, encrypted, 0, 12))
            val plain = cipher.doFinal(encrypted, 12, encrypted.size - 12)
            return Keys(plain.copyOfRange(0, 16), plain.copyOfRange(16, 81), plain.copyOfRange(81, plain.size))
        }
        if (!create) return null
        if (wrappingKey == null) {
            wrappingKey = KeyGenerator.getInstance("AES", "AndroidKeyStore").run {
                init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    .build())
                generateKey()
            }
        }
        val pair = KeyPairGenerator.getInstance("EC").run {
            initialize(parameters)
            generateKeyPair()
        }
        val point = (pair.public as ECPublicKey).w
        fun coordinate(n: BigInteger) = n.toByteArray().let { raw ->
            ByteArray(32).also {
                val size = minOf(raw.size, 32)
                raw.copyInto(it, 32 - size, raw.size - size)
            }
        }
        val keys = Keys(
            ByteArray(16).also(random::nextBytes),
            byteArrayOf(4) + coordinate(point.affineX) + coordinate(point.affineY),
            pair.private.encoded
        )
        cipher.init(Cipher.ENCRYPT_MODE, wrappingKey)
        val wrapped = cipher.iv + cipher.doFinal(keys.auth + keys.publicKey + keys.privateKey)
        check(prefs.edit().putString("keys", encode(wrapped)).commit())
        return keys
    }

    @Synchronized
    fun clear(context: Context) {
        keyStore().deleteEntry(alias)
        check(preferences(context).edit().clear().commit())
    }

    fun decrypt(record: ByteArray, keys: Keys): ByteArray {
        require(record.size in 103..2900 && record[20] == 65.toByte() && record[21] == 4.toByte())
        val recordSize = java.nio.ByteBuffer.wrap(record, 16, 4).int.toLong() and 0xffffffffL
        require(record.size - 86 < recordSize)
        val salt = record.copyOfRange(0, 16)
        val sender = record.copyOfRange(21, 86)
        val point = ECPoint(BigInteger(1, sender.copyOfRange(1, 33)), BigInteger(1, sender.copyOfRange(33, 65)))
        val factory = KeyFactory.getInstance("EC")
        val shared = KeyAgreement.getInstance("ECDH").run {
            init(factory.generatePrivate(PKCS8EncodedKeySpec(keys.privateKey)))
            doPhase(factory.generatePublic(ECPublicKeySpec(point, parameters)), true)
            generateSecret()
        }
        val ikm = hkdf(keys.auth, shared, "WebPush: info\u0000".toByteArray() + keys.publicKey + sender, 32)
        val key = hkdf(salt, ikm, "Content-Encoding: aes128gcm\u0000".toByteArray(), 16)
        val nonce = hkdf(salt, ikm, "Content-Encoding: nonce\u0000".toByteArray(), 12)
        val plain = Cipher.getInstance("AES/GCM/NoPadding").run {
            init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
            doFinal(record, 86, record.size - 86)
        }
        val delimiter = plain.indexOfLast { it != 0.toByte() }
        require(delimiter >= 0 && plain[delimiter] == 2.toByte())
        return plain.copyOf(delimiter)
    }

    private fun hkdf(salt: ByteArray, secret: ByteArray, info: ByteArray, size: Int): ByteArray {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(salt, "HmacSHA256"))
        val extracted = mac.doFinal(secret)
        mac.init(SecretKeySpec(extracted, "HmacSHA256"))
        return mac.doFinal(info + byteArrayOf(1)).copyOf(size)
    }
}
