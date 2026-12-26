package com.juftin.camply

import java.net.URI
import java.net.URLDecoder
import java.util.concurrent.TimeUnit
import javax.net.ssl.HttpsURLConnection
import org.json.JSONObject

internal const val HOSTED_AUTH_CALLBACK = "com.juftin.camply://auth/callback"
private const val HOSTED_HTTPS_AUTH_CALLBACK = "https://camply.rocks/auth/callback"

internal data class HostedAuth0Request(val url: URI, val clientId: String, val state: String?, val callbackUrl: String) {
    fun matchesCallback(callback: String): Boolean =
        state != null && matchesHostedSignInCallback(callback, callbackUrl, state)

    fun usesConfiguredProvider(deployment: URI): Boolean {
        val connection = deployment.resolve("api/auth-config").toURL().openConnection() as HttpsURLConnection
        val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(6)
        return try {
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 2_500
            connection.readTimeout = 2_500
            if (connection.responseCode != 200) return false
            val config = connection.inputStream.bufferedReader().use { reader ->
                val body = StringBuilder()
                val buffer = CharArray(4096)
                while (true) {
                    if (System.nanoTime() - deadline >= 0) return false
                    val read = reader.read(buffer)
                    if (read == -1) break
                    if (body.length + read > 16_384) return false
                    body.append(buffer, 0, read)
                }
                JSONObject(body.toString())
            }
            config.optString("auth_mode") == "auth0" &&
                config.optString("auth0_mobile_client_id") == clientId &&
                (callbackUrl == HOSTED_AUTH_CALLBACK || config.optString("auth0_mobile_callback_url") == callbackUrl) &&
                url.host.equals(config.optString("auth0_domain"), ignoreCase = true)
        } finally {
            connection.disconnect()
        }
    }

    companion object {
        fun parse(value: String): HostedAuth0Request? {
            if (value.length > 4_096) return null
            val url = runCatching { URI(value) }.getOrNull() ?: return null
            if (url.scheme != "https" || url.host == null || url.userInfo != null ||
                url.rawFragment != null || url.port !in setOf(-1, 443)) return null
            val params = url.queryParameters() ?: return null
            val clientId = params["client_id"]?.takeIf { it.matches(Regex("[A-Za-z0-9_-]{1,128}")) } ?: return null
            val callback = if (url.rawPath == "/v2/logout") params["returnTo"] else params["redirect_uri"]
            if (callback != HOSTED_AUTH_CALLBACK && callback != HOSTED_HTTPS_AUTH_CALLBACK) return null
            if (url.rawPath == "/v2/logout") {
                return HostedAuth0Request(url, clientId, null, callback)
            }
            if (url.rawPath != "/authorize" ||
                params["response_type"] != "code" || params["code_challenge_method"] != "S256" ||
                params["code_challenge"]?.matches(Regex("[A-Za-z0-9_-]{43,128}")) != true) return null
            val state = params["state"]?.takeIf { it.matches(Regex("[A-Za-z0-9+/=_-]{16,256}")) } ?: return null
            return HostedAuth0Request(url, clientId, state, callback)
        }
    }
}

internal fun matchesHostedSignInCallback(callback: String, callbackUrl: String, state: String): Boolean {
    val uri = runCatching { URI(callback) }.getOrNull() ?: return false
    if (uri.rawFragment != null || callback.substringBefore('?') != callbackUrl) return false
    val params = uri.queryParameters() ?: return false
    val responses = listOfNotNull(params["code"], params["error"])
    return params["state"] == state && responses.size == 1 && responses[0].isNotEmpty()
}

internal data class HostedSessionSignIn(val url: URI, val state: String) {
    companion object {
        fun create(base: URI, state: String, challenge: String): HostedSessionSignIn? {
            if (!state.matches(Regex("[A-Za-z0-9_-]{16,128}")) ||
                !challenge.matches(Regex("[A-Za-z0-9_-]{43,128}"))) return null
            return HostedSessionSignIn(
                base.resolve("auth?native_login=1&state=$state&code_challenge=$challenge"),
                state,
            )
        }
    }
}

internal class PendingHostedSignIn(
    private val document: String,
    private val expiresAt: Long,
    private val callbackUrl: String,
    private val state: String,
    private val event: String,
) {
    private var consumed = false
    fun consume(callback: String, currentDocument: String?, now: Long): String? {
        if (consumed || document != currentDocument || now - expiresAt >= 0 ||
            !matchesHostedSignInCallback(callback, callbackUrl, state)) return null
        consumed = true
        return event
    }
}

private fun URI.queryParameters(): Map<String, String>? = runCatching {
    val params = mutableMapOf<String, String>()
    for (part in (rawQuery ?: "").split('&')) {
        val pair = part.split('=', limit = 2)
        if (pair.size != 2) return null
        val name = URLDecoder.decode(pair[0], "UTF-8")
        if (params.put(name, URLDecoder.decode(pair[1], "UTF-8")) != null) return null
    }
    params
}.getOrNull()
