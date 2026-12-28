import UIKit
import WebKit
import XCTest
@testable import App

@MainActor
final class HostedDeploymentTests: XCTestCase {
    private let base = URL(string: "https://camply.example.test/camp/trips/")!
    private let entry = """
        <meta name="apple-mobile-web-app-title" content="camply">
        <body>Camply fixture</body>
        """

    private func screen(
        html: String? = nil, startAuthentication: ((URL, @escaping (URL?) -> Void) -> Bool)? = nil,
        finished: @escaping (String?) -> Void = { _ in }
    ) -> (DeploymentViewController, WKWebView, WKNavigation?) {
        let source = html ?? entry
        var navigation: WKNavigation?
        let controller = DeploymentViewController(
            base: base, store: .nonPersistent(), pushReady: { false }, sendPush: { _ in },
            loadEntry: { view, url in
                navigation = view.loadHTMLString(source, baseURL: url)
                return navigation
            },
            startAuthentication: startAuthentication, finished: finished
        )
        controller.loadViewIfNeeded()
        return (controller, controller.view as! WKWebView, navigation)
    }

    private func expectPage(
        _ script: String, in view: WKWebView, file: StaticString = #filePath, line: UInt = #line
    ) async {
        for _ in 0..<80 {
            if (try? await view.evaluateJavaScript(script) as? Bool) == true { return }
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
        XCTFail("The WebView did not satisfy: \(script)", file: file, line: line)
    }

    func testSessionSignInCanRetryAfterCancellationAndDeliversOnlyTheCurrentCallback() async throws {
        let state = "synthetic-state-123"
        let challenge = String(repeating: "a", count: 43)
        var opened: URL?
        var completions: [(URL?) -> Void] = []
        let (controller, view, _) = screen(startAuthentication: { url, completion in
            opened = url
            completions.append(completion)
            return true
        })
        defer { withExtendedLifetime(controller) {} }
        await expectPage("typeof window.camplyNativeDocument === 'string'", in: view)
        _ = try await view.evaluateJavaScript("""
            window.sessionCallbacks = [];
            window.addEventListener('camply-session-callback', event => sessionCallbacks.push(event.detail));
            window.startSignIn = () => {
                window.signInOpened = false;
                void window.webkit.messageHandlers.camplyAuth0.postMessage(JSON.stringify({
                    version: 1, requestId: 'fixture', documentId: window.camplyNativeDocument,
                    operation: 'openSessionSignIn', payload: { state: '\(state)', challenge: '\(challenge)' }
                })).then(reply => { window.signInOpened = JSON.parse(reply).result.opened; });
            };
            window.startSignIn();
            """)
        await expectPage("window.signInOpened === true", in: view)
        XCTAssertEqual(opened?.absoluteString,
                       "https://camply.example.test/camp/trips/auth?native_login=1&state=\(state)&code_challenge=\(challenge)")
        let callback = URL(string: "com.juftin.camply://auth/callback?state=\(state)&code=fixture")!
        let cancelled = try XCTUnwrap(completions.first)
        cancelled(nil)
        _ = try await view.evaluateJavaScript("window.startSignIn()")
        await expectPage("window.signInOpened === true", in: view)
        XCTAssertEqual(completions.count, 2)

        let stale = URL(string: "com.juftin.camply://auth/callback?state=\(state)&code=stale")!
        cancelled(stale)
        let complete = try XCTUnwrap(completions.last)
        complete(callback)
        complete(callback)
        await expectPage("sessionCallbacks[0] === '\(callback.absoluteString)'", in: view)
        let count = try await view.evaluateJavaScript("sessionCallbacks.length") as? Int
        XCTAssertEqual(count, 1)
    }

    func testSessionCallbackRequiresCurrentDocumentBeforeDeadline() {
        let state = "synthetic-state-123"
        let callback = URL(string: "com.juftin.camply://auth/callback?state=\(state)&code=fixture")!
        var pending = PendingHostedSignIn(document: "first", expiresAt: 600, state: state,
                                         event: "camply-session-callback")
        XCTAssertNil(pending.consume(callback, document: "second", now: 1))
        XCTAssertNil(pending.consume(callback, document: "first", now: 600))
        XCTAssertEqual(pending.consume(callback, document: "first", now: 599), "camply-session-callback")
        XCTAssertNil(pending.consume(callback, document: "first", now: 599))
    }

    func testPrefixedEntryValidatesEachDocumentAndReturnsUnusablePageToSettings() async {
        let failure = expectation(description: "Unusable replacement returned to the local shell")
        let (controller, view, _) = screen { code in
            XCTAssertEqual(code, "UNUSABLE_PAGE")
            failure.fulfill()
        }
        await expectPage("""
            location.pathname === '/camp/trips/' &&
                typeof window.camplyNativeDocument === 'string'
            """, in: view)
        let first = try? await view.evaluateJavaScript("window.camplyNativeDocument") as? String
        XCTAssertNotNil(first)

        let docs = base.appendingPathComponent("docs/help/")
        view.loadHTMLString("<title>Documentation fixture</title>", baseURL: docs)
        await expectPage("""
            document.title === 'Documentation fixture' &&
                typeof window.camplyNativeDocument === 'undefined'
            """, in: view)

        view.loadHTMLString(entry, baseURL: base)
        await expectPage("typeof window.camplyNativeDocument === 'string'", in: view)
        let next = try? await view.evaluateJavaScript("window.camplyNativeDocument") as? String
        XCTAssertNotEqual(first, next)

        view.loadHTMLString("<title>Unusable fixture</title>", baseURL: base)
        await fulfillment(of: [failure], timeout: 5)
        XCTAssertNil(view.navigationDelegate)
        withExtendedLifetime(controller) {}
    }

    func testCurrentMainFrameDiscoversCapabilitiesAndOtherFramesAreDenied() async {
        let (controller, view, _) = screen()
        defer { controller.webViewWebContentProcessDidTerminate(view) }
        await expectPage("typeof window.camplyNativeDocument === 'string'", in: view)
        _ = try? await view.evaluateJavaScript("""
            (() => {
                const id = window.camplyNativeDocument;
                const payload = (requestId, documentId, data) => JSON.stringify({
                    version: 1, requestId, documentId, operation: 'capabilities', payload: data
                });
                const port = window.webkit.messageHandlers.camplyNative;
                const results = window.fixtureResults = {};
                const send = async (key, doc, data) => {
                    results[key] = JSON.parse(await port.postMessage(payload(key, doc, data)));
                };
                void send('current', id, {});
                void send('stale', 'retired', {});
                void send('invalid', id, { unexpected: true });

                window.addEventListener('message', ({data}) => {
                    if (data?.frame) results[data.frame] = data.denied;
                });
                for (const [name, opaque] of [['child', false], ['opaque', true]]) {
                    const child = document.createElement('iframe');
                    const run = async function(frame, request) {
                        let denied = false;
                        try {
                            const port = window.webkit?.messageHandlers?.camplyNative;
                            if (!port) throw new Error('No bridge');
                            await port.postMessage(request);
                        } catch {
                            denied = true;
                        }
                        parent.postMessage({frame, denied}, '*');
                    };
                    const html = '<script>(' + run + ')(' + JSON.stringify(name) + ',' +
                        JSON.stringify(payload(name, id, {})) + ');</script>';
                    if (opaque) child.src = 'data:text/html,' + encodeURIComponent(html);
                    else child.srcdoc = html;
                    document.body.append(child);
                }
            })();
            """)
        await expectPage("""
            window.fixtureResults?.current?.result?.version === 1 &&
                window.fixtureResults.current.result.nativePush === false &&
                window.fixtureResults.stale?.error === 'STALE_DOCUMENT' &&
                window.fixtureResults.invalid?.error === 'INVALID_PAYLOAD' &&
                window.fixtureResults.child === true && window.fixtureResults.opaque === true
            """, in: view)
    }

    func testNavigationFailuresAndRendererExitRequireAFreshView() async throws {
        for (error, expected) in [
            (URLError.Code.timedOut, "TIMEOUT"),
            (URLError.Code.serverCertificateUntrusted, "CERTIFICATE"),
        ] {
            let failure = expectation(description: "Local recovery for \(expected)")
            let (controller, view, navigation) = screen { code in
                XCTAssertEqual(code, expected)
                failure.fulfill()
            }
            controller.webView(view, didFailProvisionalNavigation: try XCTUnwrap(navigation), withError: URLError(error))
            await fulfillment(of: [failure], timeout: 2)
            XCTAssertNil(view.navigationDelegate)
        }
        let failure = expectation(description: "Renderer loss returned to the local shell")
        let (controller, oldView, _) = screen { code in
            XCTAssertEqual(code, "RENDERER_EXITED")
            failure.fulfill()
        }
        controller.webViewWebContentProcessDidTerminate(oldView)
        await fulfillment(of: [failure], timeout: 2)
        XCTAssertNil(oldView.navigationDelegate)

        let (retry, newView, _) = screen()
        XCTAssertFalse(oldView === newView)
        await expectPage("typeof window.camplyNativeDocument === 'string'", in: newView)
        retry.webViewWebContentProcessDidTerminate(newView)
    }
}
