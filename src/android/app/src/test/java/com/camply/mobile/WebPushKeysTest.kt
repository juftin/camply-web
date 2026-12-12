package com.camply.mobile

import java.util.Base64
import javax.crypto.AEADBadTagException
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class WebPushKeysTest {
    @Test
    fun decryptsRfc8291AppendixAAndRejectsTampering() {
        val decoder = Base64.getUrlDecoder()
        val keys = WebPushKeys.Keys(
            auth = decoder.decode("BTBZMqHH6r4Tts7J_aSIgg"),
            publicKey = decoder.decode("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"),
            privateKey = decoder.decode("MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgq1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM96hRANCAAQlcbK-zf3jYFUarx7Q9M02bBHOvlVfiby3sYalMzkXMWjs4uvgGFl70wR5uG48j47O1XfKWRh-kkaZDbaCAIsO")
        )
        val record = decoder.decode(
            "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
        )
        assertEquals("When I grow up, I want to be a watermelon", WebPushKeys.decrypt(record, keys).decodeToString())

        record[record.lastIndex] = (record.last().toInt() xor 1).toByte()
        assertThrows(AEADBadTagException::class.java) { WebPushKeys.decrypt(record, keys) }
    }
}
