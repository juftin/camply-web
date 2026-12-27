package com.juftin.camply

import java.net.URI
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class HostedAuth0Test {
    private val state = "synthetic-state-123"
    private val authorize = "https://identity.example.test/authorize?client_id=camply-mobile" +
        "&response_type=code&redirect_uri=com.juftin.camply%3A%2F%2Fauth%2Fcallback" +
        "&code_challenge_method=S256&code_challenge=${"a".repeat(43)}&state=$state"

    @Test
    fun buildsSessionSignInAtTheSelectedDeployment() {
        val base = URI("https://camply.example.test/camp/trips/")
        val challenge = "a".repeat(43)
        val request = checkNotNull(HostedSessionSignIn.create(base, state, challenge))
        assertEquals(
            "https://camply.example.test/camp/trips/auth?native_login=1&state=$state&code_challenge=$challenge",
            request.url.toASCIIString(),
        )
        assertNull(HostedSessionSignIn.create(base, "short", challenge))
        assertNull(HostedSessionSignIn.create(base, state, "short"))
    }

    @Test
    fun deliversSessionCallbackOnceToItsCurrentDocumentBeforeDeadline() {
        val pending = PendingHostedSignIn("first", 600, HOSTED_AUTH_CALLBACK, state, "camply-session-callback")
        val callback = "$HOSTED_AUTH_CALLBACK?state=$state&code=fixture"
        assertNull(pending.consume(callback, "replacement", 1))
        assertNull(pending.consume(callback.replace(state, "other-state"), "first", 1))
        assertNull(pending.consume(callback, "first", 600))
        assertEquals("camply-session-callback", pending.consume(callback, "first", 599))
        assertNull(pending.consume(callback, "first", 599))
    }

    @Test
    fun acceptsAValidBrowserRequestAndMatchesOnlyItsCallback() {
        val auth = checkNotNull(HostedAuth0Request.parse(authorize))
        val callback = "$HOSTED_AUTH_CALLBACK?state=$state&code=synthetic-code"

        assertTrue(auth.matchesCallback(callback))
        assertTrue(auth.matchesCallback("$HOSTED_AUTH_CALLBACK?state=$state&error=access_denied"))
        assertFalse(auth.matchesCallback(callback.replace(state, "retired-sign-in-state")))
        assertFalse(auth.matchesCallback(callback.replace("/callback", "/other")))
        assertFalse(auth.matchesCallback("$callback&error=access_denied"))
        assertFalse(auth.matchesCallback("$callback&state=$state"))
        assertFalse(auth.matchesCallback("$callback#fragment"))
    }

    @Test
    fun rejectsInsecureOrUnscopedBrowserRequests() {
        assertNull(HostedAuth0Request.parse(authorize.replace("https://", "http://")))
        assertNull(HostedAuth0Request.parse(authorize.replace("/authorize", "/other")))
        assertNull(HostedAuth0Request.parse(authorize.replace("S256", "plain")))
        assertNull(HostedAuth0Request.parse(authorize.replace("com.juftin.camply", "com.example.other")))
        assertNull(HostedAuth0Request.parse("$authorize&client_id=someone-else"))
        assertNotNull(HostedAuth0Request.parse(
            "https://identity.example.test/v2/logout?client_id=camply-mobile&returnTo=com.juftin.camply%3A%2F%2Fauth%2Fcallback",
        ))
    }

    @Test
    fun matchesOnlyTheRegisteredHttpsCallbackForAHttpsAttempt() {
        val https = "https://camply.rocks/auth/callback"
        val request = checkNotNull(HostedAuth0Request.parse(
            authorize.replace("com.juftin.camply%3A%2F%2Fauth%2Fcallback", "https%3A%2F%2Fcamply.rocks%2Fauth%2Fcallback"),
        ))
        assertTrue(request.matchesCallback("$https?state=$state&code=synthetic-code"))
        assertFalse(request.matchesCallback("$HOSTED_AUTH_CALLBACK?state=$state&code=synthetic-code"))
        assertFalse(request.matchesCallback("$https?state=older-attempt&code=synthetic-code"))
    }
}
