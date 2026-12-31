package com.juftin.camply

import android.app.Dialog
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.net.http.SslError
import android.os.Handler
import android.os.Looper
import android.view.ViewGroup
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import androidx.activity.ComponentDialog
import androidx.activity.OnBackPressedCallback
import androidx.activity.addCallback
import androidx.browser.customtabs.CustomTabsIntent
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebMessageCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.getcapacitor.Plugin
import com.getcapacitor.JSObject
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.google.firebase.FirebaseApp
import java.net.URI
import java.io.IOException
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.TimeUnit
import okhttp3.CookieJar
import okhttp3.Call
import okhttp3.Callback
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import org.json.JSONObject

@CapacitorPlugin(name = "CamplyDeployment")
class CamplyDeploymentPlugin : Plugin() {
    private var dialog: Dialog? = null
    private var authCallback: ((String) -> Unit)? = null
    private var signalTap: (() -> Unit)? = null
    private var tapWaiting = false
    private var backToHomeCallback: OnBackPressedCallback? = null
    private var openedServerSettings = false
    private data class PushCall(
        val lane: String,
        val base: URI,
        val accessToken: String?,
        val cookie: (URI) -> String?,
        val reply: (JSONObject?, String?) -> Unit,
    )

    private val pushCalls = mutableMapOf<String, PushCall>()
    private val pushHttp by lazy {
        OkHttpClient.Builder().followRedirects(false).cookieJar(CookieJar.NO_COOKIES)
            .callTimeout(5, TimeUnit.SECONDS).build()
    }
    private val pushState by lazy { context.getSharedPreferences("camply-hosted-push", Context.MODE_PRIVATE) }

    @PluginMethod
    fun loadHostedPushState(call: PluginCall) {
        call.resolve(JSObject().put("value", pushState.getString("enrollments", "[]")))
    }

    @PluginMethod
    fun saveHostedPushState(call: PluginCall) {
        val value = call.getString("value")
        if (value != null && pushState.edit().putString("enrollments", value).commit()) {
            WebPushService.clearRetiredNotifications(context, value)
            call.resolve()
        } else call.reject("Could not save push state")
    }

    @PluginMethod
    fun replyHostedPush(call: PluginCall) {
        activity.runOnUiThread {
            pushCalls.remove(call.getString("id"))?.reply?.invoke(
                call.getObject("result"),
                call.getString("error")?.take(160),
            )
            if (tapWaiting && pushCalls.isEmpty()) signalTap?.invoke()
            call.resolve()
        }
    }

    @PluginMethod
    fun signalHostedPushTap(call: PluginCall) {
        activity.runOnUiThread {
            tapWaiting = true
            if (pushCalls.isEmpty()) signalTap?.invoke()
            call.resolve()
        }
    }

    @PluginMethod
    fun readHostedPush(pluginCall: PluginCall) {
        activity.runOnUiThread {
            val id = pluginCall.getString("id")
            val pending = pushCalls[id]
            val path = pluginCall.getString("path")
            if (pending == null || path == null || !pushReadPath(path) || (pending.lane == "retirement" && path != "api/me")) {
                pluginCall.reject("Invalid push lookup")
                return@runOnUiThread
            }
            val target = pending.base.resolve(path)
            val builder = Request.Builder().url(target.toASCIIString()).header("Accept", "application/json")
            try {
                if (pending.accessToken != null) builder.header("Authorization", "Bearer ${pending.accessToken}")
                else pending.cookie(target)?.let { builder.header("Cookie", it) }
            } catch (_: IllegalArgumentException) {
                pluginCall.reject("Invalid push authentication")
                return@runOnUiThread
            }
            pushHttp.newCall(builder.build()).enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    activity.runOnUiThread { pluginCall.reject("Push lookup failed") }
                }

                override fun onResponse(call: Call, response: Response) {
                    val value = runCatching {
                        response.use {
                            val output = JSObject().put("status", response.code)
                            if (response.code == 200) {
                                val source = requireNotNull(response.body).source()
                                require(!source.request(65_537))
                                output.put("data", JSONObject(source.readUtf8()))
                            }
                            output
                        }
                    }.getOrNull()
                    activity.runOnUiThread {
                        if (pushCalls[id] === pending && value != null) pluginCall.resolve(value)
                        else pluginCall.reject("Push lookup failed")
                    }
                }
            })
        }
    }

    override fun load() {
        super.load()
        activity.runOnUiThread {
            val callback = object : OnBackPressedCallback(false) {
                override fun handleOnBackPressed() {
                    isEnabled = false
                    if (hasListeners("returnToDeployment")) {
                        notifyListeners("returnToDeployment", JSObject())
                    } else {
                        activity.finish()
                    }
                }
            }
            activity.onBackPressedDispatcher.addCallback(activity, callback)
            backToHomeCallback = callback
        }
    }

    override fun handleOnNewIntent(intent: Intent) {
        if (intent.action != Intent.ACTION_VIEW) return
        val url = intent.dataString ?: return
        activity.runOnUiThread { authCallback?.invoke(url) }
    }

    @PluginMethod
    fun open(call: PluginCall) {
        val base = runCatching { URI(call.getString("url") ?: "").normalize() }.getOrNull()
        if (base == null || !validBase(base)) {
            call.reject("Invalid server address", "UNUSABLE_PAGE")
            return
        }
        activity.runOnUiThread {
            if (activity.isFinishing || activity.isDestroyed) {
                call.reject("The deployment view is unavailable", "WEBVIEW_UNAVAILABLE")
                return@runOnUiThread
            }
            if (dialog != null || !WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) {
                call.reject("Private WebView profiles are unavailable", "WEBVIEW_UNAVAILABLE")
                return@runOnUiThread
            }
            showDeployment(base, call)
        }
    }

    private fun showDeployment(base: URI, call: PluginCall) {
        openedServerSettings = false
        backToHomeCallback?.isEnabled = false
        val browser = WebView(activity)
        try {
            WebViewCompat.setProfile(browser, profileId(base))
        } catch (_: RuntimeException) {
            browser.destroy()
            call.reject("Could not isolate deployment storage", "WEBVIEW_UNAVAILABLE")
            return
        }
        browser.settings.javaScriptEnabled = true
        browser.settings.domStorageEnabled = true
        browser.settings.allowFileAccess = false
        browser.settings.allowContentAccess = false
        val modal = ComponentDialog(activity, android.R.style.Theme_DeviceDefault_NoActionBar)
        modal.setCancelable(false)
        modal.onBackPressedDispatcher.addCallback {
            if (browser.canGoBack()) browser.goBack() else activity.finish()
        }
        val handler = Handler(Looper.getMainLooper())
        var failure: String? = null
        var active = true
        var hasLoadedCamply = false
        var navigation = 0
        var pendingMainFrameUrl: String? = base.toASCIIString()
        var released = false
        var documentId: String? = null
        var hasCommands = false
        var authOpening = false
        fun openSignIn(url: URI): Boolean = runCatching {
            CustomTabsIntent.Builder().setShowTitle(true).build()
                .launchUrl(activity, Uri.parse(url.toASCIIString()))
        }.isSuccess

        fun registerSignIn(view: WebView, source: URI, document: String, callbackUrl: String, state: String, event: String) {
            val pending = PendingHostedSignIn(document, System.nanoTime() + TimeUnit.MINUTES.toNanos(10), callbackUrl, state, event)
            authCallback = callback@{ callback ->
                val page = runCatching { URI(view.url ?: "") }.getOrNull()
                if (!active || released || page == null || !commandAllowed(base, page, source, true)) return@callback
                val callbackEvent = pending.consume(callback, documentId, System.nanoTime()) ?: return@callback
                authCallback = null
                view.evaluateJavascript(
                    "if (window.camplyNativeDocument === '$document') window.dispatchEvent(new CustomEvent('$callbackEvent', {detail: ${JSONObject.quote(callback)}}));",
                    null,
                )
            }
        }
        val pushConfigured = call.getBoolean("hostedPush") == true && FirebaseApp.getApps(context).isNotEmpty()
        signalTap = {
            val id = documentId
            if (pushConfigured && active && !released && id != null) {
                tapWaiting = false
                browser.evaluateJavascript(
                    "if (window.camplyNativeDocument === '$id') window.dispatchEvent(new Event('camply-native-notification'));",
                    null,
                )
            }
        }

        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            hasCommands = runCatching {
                WebViewCompat.addWebMessageListener(
                    browser, "camplyNative", setOf("https://${base.rawAuthority}"),
                ) { view, message, origin, isMainFrame, reply ->
                    val currentId = documentId
                    if (!active || released || currentId == null || message.type != WebMessageCompat.TYPE_STRING) {
                        return@addWebMessageListener
                    }
                    val url = runCatching { URI(view.url ?: "") }.getOrNull()
                    val source = runCatching { URI(origin.toString()) }.getOrNull()
                    if (url != null && source != null && commandAllowed(base, url, source, isMainFrame)) {
                        val settingsReply = serverSettingsReply(message.data, currentId)
                        if (settingsReply != null) {
                            reply.postMessage(settingsReply)
                            activity.runOnUiThread {
                                if (active && !released && documentId == currentId) {
                                    openedServerSettings = true
                                    modal.dismiss()
                                }
                            }
                            return@addWebMessageListener
                        }
                        val hostedPush = pushConfigured && hasListeners("hostedPushRequest")
                        val request = if (hostedPush) pushRequest(message.data, currentId) else null
                        if (request != null) {
                            val response = JSONObject().put("requestId", request.getString("requestId"))
                            val operation = request.getString("operation")
                            val lane = when (operation) {
                                "retirePushAccount" -> "retirement"
                                "consumePushTap" -> "tap"
                                else -> "enrollment"
                            }
                            if (pushCalls.values.any { it.lane == lane }) {
                                reply.postMessage(response.put("error", "PUSH_BUSY").toString())
                                return@addWebMessageListener
                            }
                            val payload = request.getJSONObject("payload")
                            val id = UUID.randomUUID().toString()
                            val accessToken = payload.remove("accessToken") as? String
                            val event = JSObject()
                                .put("id", id)
                                .put("deployment", base.toASCIIString())
                                .put("documentId", currentId)
                                .put("operation", operation)
                                .put("payload", payload)
                            pushCalls[id] = PushCall(lane, base, accessToken, { target ->
                                runCatching {
                                    WebViewCompat.getProfile(view).cookieManager.getCookie(target.toASCIIString())
                                }.getOrNull()
                            }) { result, errorMessage ->
                                if (active && !released && documentId == currentId) {
                                    if (result != null) response.put("result", result)
                                    else {
                                        response.put("error", "PUSH_FAILED")
                                        if (!errorMessage.isNullOrBlank()) response.put("errorMessage", errorMessage)
                                    }
                                    reply.postMessage(response.toString())
                                }
                            }
                            notifyListeners("hostedPushRequest", event)
                        } else {
                            commandReply(message.data, currentId, hostedPush)?.let { reply.postMessage(it) }
                        }
                    }
                }
            }.isSuccess
            if (hasCommands) runCatching {
                WebViewCompat.addWebMessageListener(
                    browser, "camplyAuth0", setOf("https://${base.rawAuthority}"),
                ) { view, message, origin, isMainFrame, reply ->
                    val currentId = documentId
                    if (!active || released || currentId == null || message.type != WebMessageCompat.TYPE_STRING) {
                        return@addWebMessageListener
                    }
                    val url = runCatching { URI(view.url ?: "") }.getOrNull()
                    val source = runCatching { URI(origin.toString()) }.getOrNull()
                    if (url == null || source == null || !commandAllowed(base, url, source, isMainFrame)) {
                        return@addWebMessageListener
                    }
                    val raw = message.data?.takeIf { it.length <= 5_000 } ?: return@addWebMessageListener
                    val request = runCatching { JSONObject(raw) }.getOrNull() ?: return@addWebMessageListener
                    val requestId = request.optString("requestId")
                    if (!requestId.matches(Regex("[A-Za-z0-9_-]{1,64}")) ||
                        request.opt("version") != 1 || request.opt("documentId") != currentId) return@addWebMessageListener
                    val payload = request.optJSONObject("payload") ?: return@addWebMessageListener
                    if (request.opt("operation") == "openBrowserSignIn" && payload.length() == 0) {
                        val opened = runCatching {
                            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(base.resolve("auth").toASCIIString())))
                        }.isSuccess
                        val response = JSONObject().put("requestId", requestId)
                        if (opened) response.put("result", JSONObject().put("opened", true))
                        else response.put("error", "AUTH0_UNAVAILABLE")
                        reply.postMessage(response.toString())
                        return@addWebMessageListener
                    }
                    if (request.opt("operation") == "openSessionSignIn") {
                        val signIn = HostedSessionSignIn.create(base, payload.optString("state"), payload.optString("challenge"))
                        val response = JSONObject().put("requestId", requestId)
                        if (!authOpening && signIn != null && openSignIn(signIn.url)) {
                            registerSignIn(view, source, currentId, HOSTED_AUTH_CALLBACK, signIn.state, "camply-session-callback")
                            response.put("result", JSONObject().put("opened", true))
                        } else {
                            response.put("error", "AUTH0_UNAVAILABLE")
                        }
                        reply.postMessage(response.toString())
                        return@addWebMessageListener
                    }
                    if (request.opt("operation") != "openAuth0") return@addWebMessageListener
                    val auth = HostedAuth0Request.parse(payload.optString("url"))
                    if (authOpening || auth == null) {
                        reply.postMessage(JSONObject().put("requestId", requestId).put("error", "AUTH0_UNAVAILABLE").toString())
                        return@addWebMessageListener
                    }
                    authOpening = true
                    authCallback = null
                    Thread {
                        val configured = runCatching { auth.usesConfiguredProvider(base) }.getOrDefault(false)
                        handler.post {
                            authOpening = false
                            if (!active || documentId != currentId) return@post
                            val response = JSONObject().put("requestId", requestId)
                            val page = runCatching { URI(view.url ?: "") }.getOrNull()
                            if (configured && page != null && commandAllowed(base, page, source, true)) {
                                val opened = if (auth.state != null) openSignIn(auth.url) else runCatching {
                                    activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(auth.url.toASCIIString())))
                                }.isSuccess
                                if (opened) {
                                    auth.state?.let { state ->
                                        registerSignIn(view, source, currentId, auth.callbackUrl, state, "camply-auth0-callback")
                                    }
                                    response.put("result", JSONObject().put("opened", true))
                                }
                            }
                            if (!response.has("result")) response.put("error", "AUTH0_UNAVAILABLE")
                            reply.postMessage(response.toString())
                        }
                    }.start()
                }
            }
        }
        fun releaseBrowser(rendererAlive: Boolean) {
            if (released) return
            released = true
            if (rendererAlive) browser.stopLoading()
            (browser.parent as? ViewGroup)?.removeView(browser)
            browser.destroy()
        }
        fun fail(code: String, rendererAlive: Boolean = true) {
            if (active) {
                active = false
                failure = code
            } else if (rendererAlive) {
                return
            }
            if (!rendererAlive) releaseBrowser(rendererAlive = false)
            modal.dismiss()
        }
        val timeout = Runnable { fail("TIMEOUT") }

        browser.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url.toString()
                val target = runCatching { URI(url).normalize() }.getOrNull()
                    ?: return true
                if (!request.isForMainFrame) {
                    return sameOrigin(base, target) && !withinDeployment(base, target)
                }
                if (withinDeployment(base, target)) {
                    if (!matchesPendingPage(view.url, url)) pendingMainFrameUrl = url
                    return false
                }
                if (request.hasGesture() && target.scheme == "https" && target.userInfo == null) {
                    runCatching { activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target.toString()))) }
                }
                return true
            }

            override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
                if (!active) return
                documentId = null
                pushCalls.clear()
                authCallback = null
                navigation += 1
                handler.removeCallbacks(timeout)
                val target = runCatching { URI(url).normalize() }.getOrNull()
                if (target == null || !withinDeployment(base, target)) {
                    fail("UNUSABLE_PAGE")
                } else {
                    pendingMainFrameUrl = url
                    handler.postDelayed(timeout, 15_000)
                }
            }

            override fun onPageCommitVisible(view: WebView, url: String) {
                if (matchesPendingPage(pendingMainFrameUrl, url)) pendingMainFrameUrl = null
            }

            override fun onPageFinished(view: WebView, url: String) {
                if (!active || url != view.url) return
                if (matchesPendingPage(pendingMainFrameUrl, url)) pendingMainFrameUrl = null
                val target = runCatching { URI(url) }.getOrNull()
                if (target == null || !withinDeployment(base, target)) {
                    fail("UNUSABLE_PAGE")
                    return
                }
                if (isDocumentation(base, target)) {
                    if (hasLoadedCamply) handler.removeCallbacks(timeout) else fail("UNUSABLE_PAGE")
                    return
                }
                val finished = navigation
                val id = if (hasCommands) UUID.randomUUID().toString() else null
                val prepareDocument = id?.let { "if (valid) window.camplyNativeDocument = '$it';" }.orEmpty()
                view.evaluateJavascript(
                    """
                    (() => {
                        const valid = Boolean(document.querySelector('meta[name=apple-mobile-web-app-title][content=camply]'));
                        $prepareDocument
                        return valid;
                    })()
                    """.trimIndent(),
                ) { result ->
                    if (!active || finished != navigation) return@evaluateJavascript
                    handler.removeCallbacks(timeout)
                    if (result != "true") {
                        fail("UNUSABLE_PAGE")
                        return@evaluateJavascript
                    }
                    hasLoadedCamply = true
                    if (id == null) return@evaluateJavascript
                    documentId = id
                    // A queued signal must only reach the document that produced the validation result.
                    view.evaluateJavascript(
                        "if (window.camplyNativeDocument === '$id') window.dispatchEvent(new Event('camply-native-ready'));",
                        null,
                    )
                }
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                pageFailure(request.isForMainFrame, error.errorCode)?.let { fail(it) }
            }

            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, error: WebResourceResponse) {
                if (request.isForMainFrame) fail(if (error.statusCode >= 500) "CONNECTION" else "UNUSABLE_PAGE")
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                handler.cancel()
                // This callback also reports subresources and does not identify the requesting frame.
                if (matchesPendingPage(pendingMainFrameUrl, error.url)) fail("CERTIFICATE")
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                handler.removeCallbacks(timeout)
                fail("RENDERER_EXITED", rendererAlive = false)
                return true
            }
        }

        val content = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            addView(browser, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        }
        ViewCompat.setOnApplyWindowInsetsListener(content) { view, windowInsets ->
            val insets = windowInsets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout(),
            )
            view.setPadding(insets.left, insets.top, insets.right, insets.bottom)
            WindowInsetsCompat.CONSUMED
        }
        modal.setContentView(content)
        modal.setOnDismissListener {
            active = false
            pushCalls.clear()
            signalTap = null
            tapWaiting = false
            authCallback = null
            handler.removeCallbacks(timeout)
            releaseBrowser(rendererAlive = true)
            dialog = null
            val code = failure
            val returnToHome = openedServerSettings && code == null
            openedServerSettings = false
            backToHomeCallback?.isEnabled = returnToHome
            if (code == null) call.resolve() else call.reject("Deployment did not load", code)
        }
        dialog = modal
        modal.show()
        ViewCompat.requestApplyInsets(content)
        handler.postDelayed(timeout, 15_000)
        browser.loadUrl(base.toASCIIString())
    }

    override fun handleOnDestroy() {
        backToHomeCallback?.remove()
        backToHomeCallback = null
        dialog?.dismiss()
        super.handleOnDestroy()
    }

    companion object {
        private val pushId = "[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
        private val pushSubscription = Regex(
            """api/me/web-push/subscriptions/$pushId\?expected_account_id=$pushId""",
        )

        internal fun pushReadPath(path: String): Boolean =
            path == "api/me" || path == "api/me/web-push/config" || pushSubscription.matches(path)

        internal fun matchesPendingPage(pendingUrl: String?, failedUrl: String): Boolean =
            pendingUrl?.substringBefore('#') == failedUrl.substringBefore('#')

        internal fun pageFailure(isMainFrame: Boolean, errorCode: Int): String? {
            if (!isMainFrame) return null
            return when (errorCode) {
                WebViewClient.ERROR_FAILED_SSL_HANDSHAKE -> "CERTIFICATE"
                WebViewClient.ERROR_TIMEOUT -> "TIMEOUT"
                else -> "CONNECTION"
            }
        }

        private fun port(url: URI) = if (url.port == -1) 443 else url.port

        internal fun validBase(url: URI): Boolean =
            url.scheme == "https" && url.host != null && url.userInfo == null &&
                url.rawQuery == null && url.rawFragment == null && url.path.endsWith("/") &&
                url.path.split('/').none { it == "." || it == ".." }

        private fun sameOrigin(base: URI, target: URI): Boolean =
            target.scheme == "https" && target.host.equals(base.host, ignoreCase = true) &&
                port(target) == port(base) && target.userInfo == null

        internal fun withinDeployment(base: URI, target: URI): Boolean =
            sameOrigin(base, target) &&
                target.path?.startsWith(base.path) == true &&
                target.path.split('/').none { it == "." || it == ".." }

        internal fun commandAllowed(base: URI, document: URI, origin: URI, isMainFrame: Boolean): Boolean =
            isMainFrame && withinDeployment(base, document) && !isDocumentation(base, document) &&
                sameOrigin(base, origin)

        private fun isDocumentation(base: URI, document: URI): Boolean {
            val docs = "${base.path}docs"
            return document.path == docs || document.path?.startsWith("$docs/") == true
        }

        internal fun pushRequest(raw: String?, documentId: String): JSONObject? {
            if (raw == null || raw.length > 16_384) return null
            val request = runCatching { JSONObject(raw) }.getOrNull() ?: return null
            val requestId = request.opt("requestId") as? String ?: return null
            if (!requestId.matches(Regex("[A-Za-z0-9_-]{1,64}")) ||
                request.opt("documentId") != documentId ||
                (request.opt("version") as? Number)?.toDouble() != 1.0 ||
                request.opt("operation") !in setOf(
                    "preparePush", "commitPush", "abortPush", "reconcilePush", "removePush",
                    "syncPushAccount", "retirePushAccount", "consumePushTap",
                ) ||
                request.optJSONObject("payload") == null
            ) return null
            return request
        }

        internal fun serverSettingsReply(raw: String?, documentId: String): String? {
            if (raw == null || raw.length > 1024) return null
            val request = runCatching { JSONObject(raw) }.getOrNull() ?: return null
            val requestId = request.opt("requestId") as? String ?: return null
            if (!requestId.matches(Regex("[A-Za-z0-9_-]{1,64}")) ||
                request.opt("documentId") != documentId ||
                (request.opt("version") as? Number)?.toDouble() != 1.0 ||
                request.opt("operation") != "openServerSettings" ||
                request.optJSONObject("payload")?.length() != 0
            ) return null
            return JSONObject().put("requestId", requestId)
                .put("result", JSONObject().put("opened", true)).toString()
        }

        internal fun commandReply(raw: String?, documentId: String, nativePush: Boolean = false): String? {
            if (raw == null || raw.length > 1024) return null
            val request = runCatching { JSONObject(raw) }.getOrNull() ?: return null
            val requestId = request.opt("requestId") as? String ?: return null
            if (!requestId.matches(Regex("[A-Za-z0-9_-]{1,64}"))) return null
            val reply = JSONObject().put("requestId", requestId)
            val error = when {
                request.opt("documentId") != documentId -> "STALE_DOCUMENT"
                (request.opt("version") as? Number)?.toDouble() != 1.0 -> "UNSUPPORTED_VERSION"
                request.opt("operation") != "capabilities" -> "UNSUPPORTED_OPERATION"
                request.optJSONObject("payload")?.length() != 0 -> "INVALID_PAYLOAD"
                else -> null
            }
            if (error != null) return reply.put("error", error).toString()
            return reply.put("result", JSONObject().put("version", 1).put("nativePush", nativePush)).toString()
        }

        internal fun profileId(url: URI): String = "camply-" +
            MessageDigest.getInstance("SHA-256").digest(url.toASCIIString().toByteArray())
                .joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }
}
