package com.juftin.camply

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CamplyWebViewTest {
    @Test
    fun fallsBackToCamplyRocksWhenUnsetOrInvalid() {
        assertEquals("https://camply.rocks", CamplyWebView.parseServerOrigin(null))
        assertEquals("https://camply.rocks", CamplyWebView.parseServerOrigin(""))
        assertEquals("https://camply.rocks", CamplyWebView.parseServerOrigin("http://insecure.example.com/"))
        assertEquals("https://camply.rocks", CamplyWebView.parseServerOrigin("not a url"))
    }

    @Test
    fun extractsNormalizedOriginFromConfiguredHttpsServer() {
        assertEquals(
            "https://camply.example.com",
            CamplyWebView.parseServerOrigin("https://Camply.Example.COM/"),
        )
        assertEquals(
            "https://example.com",
            CamplyWebView.parseServerOrigin("https://example.com/camply/"),
        )
        assertEquals(
            "https://camply.example.com",
            CamplyWebView.parseServerOrigin("https://camply.example.com:443/"),
        )
        assertEquals(
            "https://camply.example.com:8443",
            CamplyWebView.parseServerOrigin("https://camply.example.com:8443/app/"),
        )
    }

    @Test
    fun detectsLocalCapacitorWebViewUrlsOnly() {
        assertTrue(CamplyWebView.isLocalCapacitorUrl("https://localhost/auth"))
        assertTrue(CamplyWebView.isLocalCapacitorUrl("http://localhost:8080/auth"))
        assertFalse(CamplyWebView.isLocalCapacitorUrl("https://camply.rocks/auth"))
        assertFalse(CamplyWebView.isLocalCapacitorUrl("https://localhost.evil.example/auth"))
        assertFalse(CamplyWebView.isLocalCapacitorUrl(null))
        assertFalse(CamplyWebView.isLocalCapacitorUrl(""))
    }
}
