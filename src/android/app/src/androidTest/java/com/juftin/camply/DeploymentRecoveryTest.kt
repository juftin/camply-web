package com.juftin.camply

import android.content.Context
import android.graphics.Bitmap
import android.net.http.SslError
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso.onView
import androidx.test.espresso.Espresso.pressBack
import androidx.test.espresso.Espresso.pressBackUnconditionally
import androidx.test.espresso.matcher.RootMatchers.isDialog
import androidx.test.espresso.matcher.ViewMatchers.isAssignableFrom
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.filters.SdkSuppress
import androidx.test.platform.app.InstrumentationRegistry
import androidx.webkit.WebViewFeature
import org.json.JSONObject
import org.junit.Assert.assertNotSame
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLException
import javax.net.ssl.SSLSocket

@RunWith(AndroidJUnit4::class)
@SdkSuppress(minSdkVersion = 26)
class DeploymentRecoveryTest {
    @Test
    fun systemBackReturnsToDeploymentHomeThenClosesApp() = withDeployment { scenario, url ->
        lateinit var browser: WebView
        lateinit var localPages: LocalPageLoader
        val pages = mapOf(url to "Camply home", "${url}search" to "Search", "${url}providers" to "Providers")
        onView(isAssignableFrom(WebView::class.java)).inRoot(isDialog()).check { view, error ->
            if (error != null) throw error
            browser = view as WebView
            browser.stopLoading()
            localPages = installLocalPages(browser, pages.mapValues { (_, title) ->
                """<meta name="apple-mobile-web-app-title" content="camply"><title>$title</title>"""
            })
        }
        for ((page, title) in pages) {
            scenario.onActivity { browser.loadUrl(page) }
            assertPage(scenario, { browser }, "location.href === '$page' && document.title === '$title'", title, localPages)
        }

        pressBack()
        assertPage(scenario, { browser }, "location.href === '${url}search'", "back at search", localPages)
        pressBack()
        assertPage(scenario, { browser }, "location.href === '$url'", "back at home", localPages)
        pressBackUnconditionally()
        var destroyed = false
        repeat(50) {
            if (scenario.state == Lifecycle.State.DESTROYED) {
                destroyed = true
                return@repeat
            }
            Thread.sleep(100)
        }
        assertTrue("Expected system Back on the home page to close the app", destroyed)
    }

    @Test
    fun systemBackFromServerSettingsReturnsToDeploymentHome() = withDeployment { scenario, url ->
        assumeTrue(WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))
        lateinit var browser: WebView
        lateinit var localPages: LocalPageLoader
        onView(isAssignableFrom(WebView::class.java)).inRoot(isDialog()).check { view, error ->
            if (error != null) throw error
            browser = view as WebView
            browser.stopLoading()
            localPages = installLocalPages(browser)
            localPages.load(url, """<meta name="apple-mobile-web-app-title" content="camply">""")
        }
        assertPage(scenario, { browser }, "typeof window.camplyNativeDocument === 'string'", "native document id", localPages)

        scenario.onActivity {
            browser.evaluateJavascript(
                """
                window.camplyNative.postMessage(JSON.stringify({
                  requestId: 'open-settings',
                  version: 1,
                  operation: 'openServerSettings',
                  documentId: window.camplyNativeDocument,
                  payload: {}
                }));
                """.trimIndent(),
                null,
            )
        }
        assertPage(scenario, { it.getBridge().webView }, """
            document.querySelector('h1')?.textContent.includes('Server settings') === true &&
                document.querySelector('button[type=submit]')?.disabled === false
        """.trimIndent(), "server settings visible")

        pressBack()
        lateinit var reopened: WebView
        onView(isAssignableFrom(WebView::class.java)).inRoot(isDialog()).check { view, error ->
            if (error != null) throw error
            reopened = view as WebView
            assertNotSame(browser, reopened)
        }
        var loadedHome = false
        repeat(50) {
            scenario.onActivity {
                if (reopened.originalUrl == url || reopened.url == url) {
                    loadedHome = true
                }
            }
            if (loadedHome) return@repeat
            Thread.sleep(100)
        }
        assertTrue("Expected reopened deployment to load the home page URL $url", loadedHome)
    }

    @Test
    fun rendererExitDismissesOnlyTheFailedDeploymentAndRetryCreatesAnotherView() =
        withDeployment { scenario, _ ->
            lateinit var failed: WebView
            onView(isAssignableFrom(WebView::class.java)).inRoot(isDialog()).check { view, error ->
                if (error != null) throw error
                failed = view as WebView
                val detail = object : RenderProcessGoneDetail() {
                    override fun didCrash() = true
                    override fun rendererPriorityAtExit() = WebView.RENDERER_PRIORITY_BOUND
                }
                assertTrue(failed.webViewClient.onRenderProcessGone(failed, detail))
                assertNull(failed.parent)
            }
            assertTrue("Local recovery should let the user retry", clickRetryWhenReady(scenario))
            onView(isAssignableFrom(WebView::class.java)).inRoot(isDialog()).check { view, error ->
                if (error != null) throw error
                assertNotSame(failed, view)
            }
        }

    @Test
    fun replacingAnAppDocumentChecksTheNewPageAndPreservesLocalRecovery() =
        withDeployment { scenario, url ->
            assumeTrue(WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))
            lateinit var browser: WebView
            lateinit var localPages: LocalPageLoader
            val camply = """
                <meta name="apple-mobile-web-app-title" content="camply">
                <script>
                  window.readyCount = 0;
                  window.addEventListener('camply-native-ready', () => window.readyCount++);
                </script>
            """.trimIndent()
            onView(isAssignableFrom(WebView::class.java)).inRoot(isDialog()).check { view, error ->
                if (error != null) throw error
                browser = view as WebView
                browser.stopLoading()
                localPages = installLocalPages(browser)
                localPages.load(url, camply)
            }
            assertPage(scenario, { browser }, "window.readyCount === 1", "initial app ready", localPages)

            // Start another navigation before the pending JavaScript validation callback can run.
            scenario.onActivity {
                browser.evaluateJavascript("window.previousDocumentId = window.camplyNativeDocument;") {
                    localPages.delegate.onPageFinished(browser, url)
                    localPages.delegate.onPageStarted(browser, url, null)
                    browser.evaluateJavascript(
                        """
                        setTimeout(() => {
                          window.staleValidationIgnored = window.readyCount === 1 &&
                            window.camplyNativeDocument !== window.previousDocumentId;
                        }, 200);
                        """.trimIndent(),
                        null,
                    )
                }
            }
            assertPage(scenario, { browser }, "window.staleValidationIgnored === true", "stale validation ignored")

            scenario.onActivity {
                localPages.load("${url}docs/help/", "<title>Camply guide</title>")
            }
            assertPage(scenario, { browser }, """
                document.readyState === 'complete' && document.title === 'Camply guide' &&
                    typeof window.camplyNativeDocument === 'undefined'
            """.trimIndent(), "docs page without commands")

            scenario.onActivity { localPages.load(url, camply) }
            assertPage(scenario, { browser }, "window.readyCount === 1", "return to app")

            scenario.onActivity {
                localPages.load(url, "<title>Unavailable</title>")
            }
            assertPage(scenario, { it.getBridge().webView }, """
                document.querySelector('[role=alert]')?.textContent.includes("didn't load a Camply page") === true &&
                    document.querySelector('button[type=submit]')?.disabled === false
            """.trimIndent(), "unusable page recovery")
        }

    @Test
    fun deploymentCommandsReachTheCurrentMainFrameOnly() =
        withDeployment { scenario, url ->
            assumeTrue(WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))
            lateinit var browser: WebView
            lateinit var localPages: LocalPageLoader
            onView(isAssignableFrom(WebView::class.java)).inRoot(isDialog()).check { view, error ->
                if (error != null) throw error
                browser = view as WebView
                browser.stopLoading()
                localPages = installLocalPages(browser)
                localPages.load(
                    url, """<meta name="apple-mobile-web-app-title" content="camply">""",
                )
            }
            assertPage(scenario, { browser }, "typeof window.camplyNativeDocument === 'string'", "native document id", localPages)
            scenario.onActivity {
                browser.evaluateJavascript(
                    """
                    (() => {
                      const port = window.camplyNative;
                      const documentId = window.camplyNativeDocument;
                      const request = (requestId, id, payload) => JSON.stringify({
                        requestId, version: 1, operation: 'capabilities', documentId: id, payload
                      });
                      window.replies = {};
                      port.addEventListener('message', ({data}) => {
                        const reply = JSON.parse(data);
                        window.replies[reply.requestId] = reply;
                      });
                      port.postMessage(request('current', documentId, {}));
                      port.postMessage(request('stale', 'retired', {}));
                      port.postMessage(request('malformed', documentId, null));
                      window.frameResults = {};
                      window.addEventListener('message', ({data}) => {
                        if (data?.frame) window.frameResults[data.frame] = data.reply;
                      });
                      for (const [frame, external] of [['child', false], ['opaque', true]]) {
                        const html = '<script>(' + function(frame, message) {
                          const port = window.camplyNative;
                          let reply = false;
                          port?.addEventListener('message', () => { reply = true; });
                          port?.postMessage(message);
                          setTimeout(() => parent.postMessage({frame, reply}, '*'), 250);
                        } + ')(' + JSON.stringify(frame) + ',' +
                          JSON.stringify(request(frame, documentId, {})) + ');</script>';
                        const iframe = document.createElement('iframe');
                        if (external) iframe.src = 'data:text/html,' + encodeURIComponent(html);
                        else iframe.srcdoc = html;
                        document.body.append(iframe);
                      }
                    })();
                    """.trimIndent(),
                    null,
                )
            }
            assertPage(scenario, { browser }, """
                window.replies?.current?.result?.version === 1 &&
                    window.replies.current.result.nativePush === false &&
                    window.replies?.stale?.error === 'STALE_DOCUMENT' &&
                    window.replies?.malformed?.error === 'INVALID_PAYLOAD' &&
                    window.frameResults?.child === false && window.frameResults?.opaque === false
            """.trimIndent(), "command isolation replies")
        }

    @Test
    fun mainFrameHandshakeFailureShowsCertificateRecovery() = withDeployment(
        createServer = {
            val tls = SSLContext.getInstance("TLS").apply { init(emptyArray(), null, null) }
            tls.serverSocketFactory.createServerSocket(0, 8, it).apply { soTimeout = 5_000 }
        },
    ) { scenario, _, server ->
        val sawHandshakeFailure = CountDownLatch(1)
        var firstFailure: Throwable? = null
        val acceptor = Thread {
            repeat(5) {
                val socket = runCatching { server.accept() }.getOrNull() ?: return@Thread
                socket.use {
                    it.soTimeout = 5_000
                    // This fixture has no server certificate, so every TLS handshake must fail.
                    val failure = runCatching { (it as SSLSocket).startHandshake() }.exceptionOrNull()
                    if (firstFailure == null) firstFailure = failure
                    if (failure is SSLException) sawHandshakeFailure.countDown()
                }
            }
        }
        acceptor.isDaemon = true
        acceptor.start()
        assertTrue(
            "Expected the server to fail the TLS handshake, got $firstFailure",
            sawHandshakeFailure.await(10, TimeUnit.SECONDS),
        )
        assertPage(scenario, { it.getBridge().webView }, """
            document.querySelector('[role=alert]')?.textContent.includes("couldn't verify the server's certificate") === true &&
                document.querySelector('button[type=submit]')?.disabled === false
        """.trimIndent(), "certificate recovery alert")
    }

    private class LocalPageLoader(private val browser: WebView, val delegate: WebViewClient) {
        @Volatile var currentUrl: String? = null
        @Volatile var started = false
        val events = mutableListOf<String>()
        fun load(url: String, html: String) {
            currentUrl = url
            started = false
            events.add("load($url)")
            browser.loadDataWithBaseURL(url, html, "text/html", "utf-8", url)
        }
    }

    private fun installLocalPages(browser: WebView, pages: Map<String, String> = emptyMap()): LocalPageLoader {
        val delegate = browser.webViewClient
        val loader = LocalPageLoader(browser, delegate)
        fun normalized(url: String): String =
            if (url.startsWith("data:")) loader.currentUrl ?: url else url
        browser.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                val html = pages[request.url.toString()]
                if (request.isForMainFrame && html != null) {
                    return WebResourceResponse("text/html", "utf-8", html.byteInputStream())
                }
                return delegate.shouldInterceptRequest(view, request)
            }

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean =
                delegate.shouldOverrideUrlLoading(view, request)
            override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
                val mapped = normalized(url)
                loader.started = true
                loader.events.add("start(raw=${url.take(40)},mapped=$mapped,view=${view.url})")
                delegate.onPageStarted(view, mapped, favicon)
            }
            override fun onPageCommitVisible(view: WebView, url: String) {
                delegate.onPageCommitVisible(view, normalized(url))
            }
            override fun onPageFinished(view: WebView, url: String) {
                val mapped = normalized(url)
                if (!loader.started) {
                    loader.events.add("skip-aborted-finish($mapped)")
                    return
                }
                loader.events.add("finish(raw=${url.take(40)},mapped=$mapped,view=${view.url})")
                delegate.onPageFinished(view, mapped)
            }
            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                loader.events.add("err(main=${request.isForMainFrame},code=${error.errorCode},url=${request.url})")
                delegate.onReceivedError(view, request, error)
            }
            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, error: WebResourceResponse) {
                loader.events.add("http(main=${request.isForMainFrame},code=${error.statusCode},url=${request.url})")
                delegate.onReceivedHttpError(view, request, error)
            }
            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                loader.events.add("ssl(url=${error.url})")
                delegate.onReceivedSslError(view, handler, error)
            }
            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean =
                delegate.onRenderProcessGone(view, detail)
        }
        return loader
    }

    private fun withDeployment(test: (ActivityScenario<MainActivity>, String) -> Unit) =
        withDeployment(createServer = { ServerSocket(0, 8, it) }) { scenario, url, _ ->
            test(scenario, url)
        }

    private fun withDeployment(
        createServer: (InetAddress) -> ServerSocket,
        test: (ActivityScenario<MainActivity>, String, ServerSocket) -> Unit,
    ) {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val entryPoint = context.assets.open("public/index.html").bufferedReader().use { it.readText() }
        assertTrue("Expected the hosted shell entry point", entryPoint.contains("Camply server settings"))
        assumeTrue(WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE))
        val preferences = context.getSharedPreferences("CapacitorStorage", Context.MODE_PRIVATE)
        val preferenceKey = "camply-mobile-server"
        val previous = preferences.getString(preferenceKey, null)

        createServer(InetAddress.getByName("127.0.0.1")).use { server ->
            val url = "https://127.0.0.1:${server.localPort}/camp/trips/"
            // Use the bundled app’s preference shape to exercise in-place upgrades.
            val selection = JSONObject().put("url", url).put("auth0ClientId", "synthetic-client")
            preferences.edit().putString(preferenceKey, selection.toString()).commit()
            try {
                ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                    test(scenario, url, server)
                }
            } finally {
                preferences.edit().putString(preferenceKey, previous).commit()
            }
        }
    }

    private fun clickRetryWhenReady(scenario: ActivityScenario<MainActivity>): Boolean =
        waitForPage(scenario, { it.getBridge().webView }, """
            (() => {
              const alert = document.querySelector('[role=alert]');
              const retry = document.querySelector('button[type=submit]');
              if (!alert?.textContent.includes('closed unexpectedly') || !retry || retry.disabled) {
                return false;
              }
              retry.click();
              return true;
            })()
        """.trimIndent())

    private fun assertPage(
        scenario: ActivityScenario<MainActivity>,
        browser: (MainActivity) -> WebView,
        condition: String,
        label: String,
        localPages: LocalPageLoader? = null,
    ) {
        if (waitForPage(scenario, browser, condition)) return
        var snapshot = "unavailable"
        var hostAlert = "unavailable"
        val finished = CountDownLatch(2)
        scenario.onActivity { activity ->
            val target = browser(activity)
            if (target.parent == null) {
                snapshot = "detached"
                finished.countDown()
            } else {
                target.evaluateJavascript(
                    """
                    JSON.stringify({
                      url: location.href,
                      title: document.title,
                      readyState: document.readyState,
                      readyCount: window.readyCount,
                      staleValidationIgnored: window.staleValidationIgnored,
                      hasDocumentId: typeof window.camplyNativeDocument === 'string',
                      replies: window.replies,
                      frameResults: window.frameResults,
                      alert: document.querySelector('[role=alert]')?.textContent ?? null,
                      submitDisabled: document.querySelector('button[type=submit]')?.disabled ?? null
                    })
                    """.trimIndent(),
                ) {
                    snapshot = it
                    finished.countDown()
                }
            }
            activity.getBridge().webView.evaluateJavascript(
                "document.querySelector('[role=alert]')?.textContent ?? 'none'",
            ) {
                hostAlert = it
                finished.countDown()
            }
        }
        finished.await(2, TimeUnit.SECONDS)
        val trace = localPages?.events?.joinToString("; ") ?: "none"
        throw AssertionError("Timed out waiting for $label. Snapshot: $snapshot, hostAlert: $hostAlert, events: [$trace]")
    }

    private fun waitForPage(
        scenario: ActivityScenario<MainActivity>, browser: (MainActivity) -> WebView, condition: String,
    ): Boolean {
        repeat(200) {
            var matched = false
            var detached = false
            val finished = CountDownLatch(1)
            scenario.onActivity { activity ->
                val target = browser(activity)
                if (target.parent == null) {
                    detached = true
                    finished.countDown()
                    return@onActivity
                }
                target.evaluateJavascript(condition) {
                    matched = it == "true"
                    finished.countDown()
                }
            }
            if (finished.await(1, TimeUnit.SECONDS) && matched) return true
            if (detached) return false
            Thread.sleep(100)
        }
        return false
    }
}
