package com.juftin.camply

import android.webkit.WebViewClient
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.URI

class CamplyDeploymentPolicyTest {
    private val base = URI("https://camply.example/camp/trips/")

    @Test
    fun confinesTopLevelNavigationToTheSelectedDeployment() {
        assertTrue(CamplyDeploymentPlugin.validBase(base))
        assertTrue(CamplyDeploymentPlugin.withinDeployment(base, URI("https://camply.example/camp/trips/auth")))
        assertFalse(CamplyDeploymentPlugin.withinDeployment(base, URI("https://camply.example/camp/trips-other/")))
        assertFalse(CamplyDeploymentPlugin.withinDeployment(base, URI("https://camply.example:444/camp/trips/")))
        assertFalse(CamplyDeploymentPlugin.withinDeployment(base, URI("https://other.example/camp/trips/")))
        assertFalse(CamplyDeploymentPlugin.withinDeployment(base, URI("https://camply.example/camp/trips/%2e%2e/private")))
    }

    @Test
    fun deploymentsOnTheSameOriginUseDifferentProfiles() {
        assertNotEquals(
            CamplyDeploymentPlugin.profileId(base),
            CamplyDeploymentPlugin.profileId(URI("https://camply.example/camp/other/")),
        )
    }

    @Test
    fun commandsRequireAMainFrameAtTheSelectedHttpsOriginAndPrefix() {
        val origin = URI("https://camply.example")
        val document = base.resolve("dashboard")
        assertTrue(CamplyDeploymentPlugin.commandAllowed(base, document, origin, true))
        assertFalse(CamplyDeploymentPlugin.commandAllowed(base, document, origin, false))
        assertFalse(CamplyDeploymentPlugin.commandAllowed(base, document, URI("https://other.example"), true))
        assertFalse(CamplyDeploymentPlugin.commandAllowed(base, document, URI("https://camply.example:444"), true))
        assertFalse(CamplyDeploymentPlugin.commandAllowed(base, origin.resolve("/other/"), origin, true))
    }

    @Test
    fun documentationStaysBrowsableWithoutCommandAccess() {
        val origin = URI("https://camply.example")
        for (document in listOf(base.resolve("docs"), base.resolve("docs/guide/"))) {
            assertTrue(CamplyDeploymentPlugin.withinDeployment(base, document))
            assertFalse(CamplyDeploymentPlugin.commandAllowed(base, document, origin, true))
        }
        assertTrue(CamplyDeploymentPlugin.commandAllowed(base, base.resolve("docs-extra/"), origin, true))
    }

    @Test
    fun certificateRecoveryOnlyMatchesThePendingMainPage() {
        val url = base.resolve("dashboard?filter=upcoming").toString()
        assertTrue(CamplyDeploymentPlugin.matchesPendingPage("$url#results", url))
        assertFalse(CamplyDeploymentPlugin.matchesPendingPage(null, url))
        assertFalse(CamplyDeploymentPlugin.matchesPendingPage(url, base.resolve("images/photo.jpg").toString()))
        assertFalse(CamplyDeploymentPlugin.matchesPendingPage(url, base.resolve("dashboard?filter=all").toString()))
        assertFalse(CamplyDeploymentPlugin.matchesPendingPage(url, "https://other.example/camp/trips/dashboard?filter=upcoming"))
    }

    @Test
    fun onlyMainFrameHandshakeErrorsEnterCertificateRecovery() {
        val handshake = WebViewClient.ERROR_FAILED_SSL_HANDSHAKE
        assertEquals("CERTIFICATE", CamplyDeploymentPlugin.pageFailure(true, handshake))
        assertNull(CamplyDeploymentPlugin.pageFailure(false, handshake))
        assertEquals("TIMEOUT", CamplyDeploymentPlugin.pageFailure(true, WebViewClient.ERROR_TIMEOUT))
        assertEquals("CONNECTION", CamplyDeploymentPlugin.pageFailure(true, WebViewClient.ERROR_CONNECT))
    }
}
