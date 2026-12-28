import AuthenticationServices
import Capacitor
import CryptoKit
import FirebaseCore
import CoreFoundation
import UIKit
import UserNotifications
import WebKit

struct HostedAuth0Request {
    private static let callback = "com.juftin.camply://auth/callback"
    let url: URL
    let clientId: String
    let state: String?

    init?(_ raw: String) {
        guard raw.utf8.count <= 4096, let parts = URLComponents(string: raw),
              parts.scheme == "https", parts.host != nil, parts.user == nil, parts.password == nil,
              parts.fragment == nil, (parts.port ?? 443) == 443, let url = parts.url,
              let params = Self.parameters(parts),
              let clientId = params["client_id"],
              clientId.range(of: #"\A[A-Za-z0-9_-]{1,128}\z"#, options: .regularExpression) != nil else {
            return nil
        }
        self.url = url
        self.clientId = clientId
        if parts.percentEncodedPath == "/v2/logout", params["returnTo"] == Self.callback {
            state = nil
            return
        }
        guard parts.percentEncodedPath == "/authorize", params["redirect_uri"] == Self.callback,
              params["response_type"] == "code", params["code_challenge_method"] == "S256",
              params["code_challenge"]?.range(of: #"\A[A-Za-z0-9_-]{43,128}\z"#, options: .regularExpression) != nil,
              let state = params["state"],
              state.range(of: #"\A[A-Za-z0-9+/=_-]{16,256}\z"#, options: .regularExpression) != nil else {
            return nil
        }
        self.state = state
    }

    static func matches(_ callback: URL, state: String) -> Bool {
        guard callback.absoluteString.hasPrefix(Self.callback + "?"),
              let parts = URLComponents(url: callback, resolvingAgainstBaseURL: false),
              parts.fragment == nil, let params = Self.parameters(parts),
              params["state"] == state else { return false }
        let responses = [params["code"], params["error"]].compactMap { $0 }
        return responses.count == 1 && !responses[0].isEmpty
    }

    private static func parameters(_ parts: URLComponents) -> [String: String]? {
        var params: [String: String] = [:]
        for item in parts.queryItems ?? [] {
            guard let value = item.value, params.updateValue(value, forKey: item.name) == nil else { return nil }
        }
        return params
    }

    func usesConfiguredProvider(_ base: URL) async -> Bool {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 5
        config.timeoutIntervalForResource = 6
        config.httpShouldSetCookies = false
        let session = URLSession(configuration: config, delegate: RejectAuthConfigRedirects(), delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        let endpoint = base.appendingPathComponent("api").appendingPathComponent("auth-config")
        do {
            let (bytes, response) = try await session.bytes(from: endpoint)
            guard (response as? HTTPURLResponse)?.statusCode == 200 else { return false }
            var body = Data()
            for try await byte in bytes {
                guard body.count < 16_384 else { return false }
                body.append(byte)
            }
            guard let settings = try JSONSerialization.jsonObject(with: body) as? [String: Any],
                  let domain = settings["auth0_domain"] as? String else { return false }
            return settings["auth_mode"] as? String == "auth0" &&
                settings["auth0_mobile_client_id"] as? String == clientId &&
                url.host?.lowercased() == domain.lowercased()
        } catch {
            return false
        }
    }
}

struct HostedSessionSignIn {
    let url: URL
    let state: String

    init?(base: URL, state: String, challenge: String) {
        guard state.range(of: #"\A[A-Za-z0-9_-]{16,128}\z"#, options: .regularExpression) != nil,
              challenge.range(of: #"\A[A-Za-z0-9_-]{43,128}\z"#, options: .regularExpression) != nil,
              var parts = URLComponents(url: base.appendingPathComponent("auth"), resolvingAgainstBaseURL: false)
        else { return nil }
        parts.queryItems = [
            URLQueryItem(name: "native_login", value: "1"),
            URLQueryItem(name: "state", value: state),
            URLQueryItem(name: "code_challenge", value: challenge),
        ]
        guard let url = parts.url else { return nil }
        self.url = url
        self.state = state
    }
}

private enum HostedBrowserSignIn {
    case auth0(HostedAuth0Request)
    case session(HostedSessionSignIn)

    var url: URL {
        switch self {
        case .auth0(let request): return request.url
        case .session(let request): return request.url
        }
    }

    func callback(document: String, expiresAt: TimeInterval) -> PendingHostedSignIn? {
        switch self {
        case .auth0(let request):
            guard let state = request.state else { return nil }
            return PendingHostedSignIn(document: document, expiresAt: expiresAt, state: state,
                                       event: "camply-auth0-callback")
        case .session(let request):
            return PendingHostedSignIn(document: document, expiresAt: expiresAt, state: request.state,
                                       event: "camply-session-callback")
        }
    }
}

struct PendingHostedSignIn {
    let id = UUID()
    let document: String
    let expiresAt: TimeInterval
    let state: String
    let event: String
    private(set) var consumed = false

    mutating func consume(_ callback: URL, document: String?, now: TimeInterval) -> String? {
        guard !consumed, self.document == document, now < expiresAt,
              HostedAuth0Request.matches(callback, state: state) else { return nil }
        consumed = true
        return event
    }
}

private final class RejectAuthConfigRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping @Sendable (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

@objc(CamplyDeploymentPlugin)
final class CamplyDeploymentPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "CamplyDeploymentPlugin"
    let jsName = "CamplyDeployment"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "open", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "replyHostedPush", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "signalHostedPushTap", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "readHostedPush", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "loadHostedPushState", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "saveHostedPushState", returnType: CAPPluginReturnPromise)
    ]

    private var selection: URL?
    private var dataStore: WKWebsiteDataStore?
    private var deployment: DeploymentViewController?

    private func pushStateURL() throws -> URL {
        let directory = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask,
                                                    appropriateFor: nil, create: true)
        return directory.appendingPathComponent("camply-hosted-push.json")
    }

    @objc func loadHostedPushState(_ call: CAPPluginCall) {
        do {
            let value = try String(contentsOf: pushStateURL(), encoding: .utf8)
            call.resolve(["value": value])
        } catch let error as NSError where error.domain == NSCocoaErrorDomain && error.code == NSFileReadNoSuchFileError {
            call.resolve(["value": "[]"])
        } catch {
            call.reject("Could not load push state")
        }
    }

    @objc func saveHostedPushState(_ call: CAPPluginCall) {
        guard let value = call.getString("value") else {
            call.reject("Invalid push state")
            return
        }
        do {
            let data = Data(value.utf8)
            try data.write(to: pushStateURL(), options: [.atomic, .completeFileProtection])
            if let entries = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] {
                let retired = entries.filter { ($0["revoking"] as? Bool) == true }
                let registrationIds = Set(retired.compactMap { entry -> String? in
                    guard let endpoint = entry["endpoint"] as? String else { return nil }
                    return endpoint.split(separator: "/").last.map(String.init)
                })
                WebPushKeys.saveRetiredRegistrations(registrationIds)
                if !registrationIds.isEmpty {
                    UNUserNotificationCenter.current().getDeliveredNotifications { notifications in
                        let matching = notifications.compactMap { notification -> String? in
                            guard let alert = try? WebPushKeys.notification(from: notification.request.content.userInfo),
                                  let reg = alert.registrationId,
                                  registrationIds.contains(reg) else { return nil }
                            return notification.request.identifier
                        }
                        if !matching.isEmpty {
                            UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: matching)
                        }
                    }
                }
            }
            call.resolve()
        } catch {
            call.reject("Could not save push state")
        }
    }

    @objc func replyHostedPush(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            if let id = call.getString("id") {
                let error = call.getString("error").map { String($0.prefix(160)) }
                self.deployment?.finishPush(id: id, result: call.getObject("result"), errorMessage: error)
            }
            call.resolve()
        }
    }

    @objc func signalHostedPushTap(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            self.deployment?.signalTap()
            call.resolve()
        }
    }

    @objc func readHostedPush(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            guard let deployment = self.deployment else {
                call.reject("Push lookup unavailable")
                return
            }
            deployment.readPush(call)
        }
    }

    @objc func open(_ call: CAPPluginCall) {
        guard let value = call.getString("url"), let base = URL(string: value),
              DeploymentURL.validBase(base) else {
            call.reject("Invalid server address", "UNUSABLE_PAGE")
            return
        }
        DispatchQueue.main.async {
            guard self.deployment == nil, let host = self.bridge?.viewController,
                  host.presentedViewController == nil else {
                call.reject("The deployment view is unavailable", "WEBVIEW_UNAVAILABLE")
                return
            }
            if self.selection != base {
                self.selection = base
                self.dataStore = Self.websiteDataStore(for: base)
            }
            guard let store = self.dataStore else {
                call.reject("The deployment storage is unavailable", "WEBVIEW_UNAVAILABLE")
                return
            }
            let screen = DeploymentViewController(
                base: base, store: store,
                pushReady: { [weak self, configured = call.getBool("hostedPush") == true] in
                    configured && FirebaseApp.app() != nil && self?.hasListeners("hostedPushRequest") == true
                },
                sendPush: { [weak self] event in self?.notifyListeners("hostedPushRequest", data: event) }
            ) { [weak self] code in
                self?.deployment = nil
                if let code {
                    call.reject("Deployment did not load", code)
                } else {
                    call.resolve()
                }
            }
            self.deployment = screen
            let navigation = UINavigationController(rootViewController: screen)
            navigation.modalPresentationStyle = .fullScreen
            host.present(navigation, animated: true)
        }
    }

    private static func websiteDataStore(for base: URL) -> WKWebsiteDataStore {
        if #available(iOS 17.0, *) {
            var bytes = Array(SHA256.hash(data: Data(base.absoluteString.utf8)).prefix(16))
            bytes[6] = (bytes[6] & 0x0f) | 0x50
            bytes[8] = (bytes[8] & 0x3f) | 0x80
            let id = UUID(uuid: (
                bytes[0], bytes[1], bytes[2], bytes[3],
                bytes[4], bytes[5], bytes[6], bytes[7],
                bytes[8], bytes[9], bytes[10], bytes[11],
                bytes[12], bytes[13], bytes[14], bytes[15]
            ))
            return WKWebsiteDataStore(forIdentifier: id)
        }
        return .default()
    }
}

enum DeploymentURL {
    static func validBase(_ url: URL) -> Bool {
        url.scheme == "https" && url.host != nil && url.user == nil &&
            url.password == nil && url.query == nil && url.fragment == nil &&
            deploymentPath(url)?.hasSuffix("/") == true
    }

    static func sameOrigin(_ base: URL, _ target: URL) -> Bool {
        target.scheme == "https" && target.host?.lowercased() == base.host?.lowercased() &&
            (target.port ?? 443) == (base.port ?? 443) && target.user == nil && target.password == nil
    }

    static func contains(_ base: URL, _ target: URL) -> Bool {
        guard sameOrigin(base, target),
              let prefix = deploymentPath(base),
              let path = deploymentPath(target) else { return false }
        return path.hasPrefix(prefix)
    }

    static func isDocumentation(_ base: URL, _ target: URL) -> Bool {
        guard let prefix = deploymentPath(base), let path = deploymentPath(target) else { return false }
        let docs = "\(prefix)docs"
        return path == docs || path.hasPrefix("\(docs)/")
    }

    private static func deploymentPath(_ url: URL) -> String? {
        guard let components = URLComponents(url: url, resolvingAgainstBaseURL: false),
              let path = components.percentEncodedPath.removingPercentEncoding,
              !path.split(separator: "/").contains(where: { $0 == "." || $0 == ".." })
        else { return nil }
        return path.isEmpty ? "/" : path
    }
}

private final class PushLookupRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

final class DeploymentViewController: UIViewController, WKNavigationDelegate, WKScriptMessageHandlerWithReply,
                                      ASWebAuthenticationPresentationContextProviding {
    private let base: URL
    private let browser: WKWebView
    private let finished: (String?) -> Void
    private let pushReady: () -> Bool
    private let sendPush: ([String: Any]) -> Void
    private let authenticationStarter: ((URL, @escaping (URL?) -> Void) -> Bool)?
    private let loadEntry: (WKWebView, URL) -> WKNavigation?
    private var timeout: Timer?
    private var currentNavigation: WKNavigation?
    private var closed = false
    private var hasLoadedCamply = false
    private var documentId: String?
    private var authOpening = false
    private var pendingAuth: PendingHostedSignIn?
    private var authenticationSession: ASWebAuthenticationSession?
    private var pushReplies: [String: (lane: String, accessToken: String?, reply: (Any?, String?, String?) -> Void)] = [:]
    private var tapWaiting = false

    init(base: URL, store: WKWebsiteDataStore, pushReady: @escaping () -> Bool,
         sendPush: @escaping ([String: Any]) -> Void,
         loadEntry: @escaping (WKWebView, URL) -> WKNavigation? = { view, url in
             view.load(URLRequest(url: url))
         },
         startAuthentication: ((URL, @escaping (URL?) -> Void) -> Bool)? = nil,
         finished: @escaping (String?) -> Void) {
        self.base = base
        self.finished = finished
        self.pushReady = pushReady
        self.sendPush = sendPush
        self.loadEntry = loadEntry
        self.authenticationStarter = startAuthentication
        let config = WKWebViewConfiguration()
        config.websiteDataStore = store
        browser = WKWebView(frame: .zero, configuration: config)
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { return nil }

    override func loadView() {
        view = browser
        browser.navigationDelegate = self
        browser.allowsBackForwardNavigationGestures = true
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        browser.configuration.userContentController.addScriptMessageHandler(
            self, contentWorld: .page, name: "camplyNative"
        )
        browser.configuration.userContentController.addScriptMessageHandler(
            self, contentWorld: .page, name: "camplyAuth0"
        )
        navigationController?.setNavigationBarHidden(true, animated: false)
        startTimeout()
        currentNavigation = loadEntry(browser, base)
    }

    private func startTimeout() {
        timeout?.invalidate()
        timeout = Timer.scheduledTimer(withTimeInterval: 15, repeats: false) { [weak self] _ in
            DispatchQueue.main.async { [weak self] in self?.close("TIMEOUT") }
        }
    }

    private func close(_ code: String? = nil) {
        guard !closed else { return }
        closed = true
        documentId = nil
        cancelPush()
        cancelAuthentication()
        timeout?.invalidate()
        browser.configuration.userContentController.removeScriptMessageHandler(
            forName: "camplyNative", contentWorld: .page
        )
        browser.configuration.userContentController.removeScriptMessageHandler(
            forName: "camplyAuth0", contentWorld: .page
        )
        browser.stopLoading()
        browser.navigationDelegate = nil
        let completion = finished
        if let navigationController {
            navigationController.dismiss(animated: true) { completion(code) }
        } else {
            completion(code)
        }
    }

    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard action.targetFrame?.isMainFrame != false else {
            if let target = action.request.url, DeploymentURL.sameOrigin(base, target),
               !DeploymentURL.contains(base, target) {
                decisionHandler(.cancel)
            } else {
                decisionHandler(.allow)
            }
            return
        }
        guard let target = action.request.url else {
            decisionHandler(.cancel)
            return
        }
        if DeploymentURL.contains(base, target), action.targetFrame != nil {
            decisionHandler(.allow)
            return
        }
        decisionHandler(.cancel)
        if action.navigationType == .linkActivated, target.scheme == "https", target.user == nil {
            UIApplication.shared.open(target)
        }
    }

    func webView(_ view: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        if response.isForMainFrame, let status = (response.response as? HTTPURLResponse)?.statusCode,
           status >= 400 {
            decisionHandler(.cancel)
            close(status >= 500 ? "CONNECTION" : "UNUSABLE_PAGE")
        } else {
            decisionHandler(.allow)
        }
    }

    func webView(_ view: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        documentId = nil
        cancelPush()
        cancelAuthentication()
        currentNavigation = navigation
        startTimeout()
    }

    func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
        guard !closed, navigation === currentNavigation else { return }
        guard let url = view.url, DeploymentURL.contains(base, url) else {
            close("UNUSABLE_PAGE")
            return
        }
        if DeploymentURL.isDocumentation(base, url) {
            if hasLoadedCamply {
                timeout?.invalidate()
            } else {
                close("UNUSABLE_PAGE")
            }
            return
        }
        let id = UUID().uuidString
        view.evaluateJavaScript("""
        (() => {
            const valid = Boolean(document.querySelector('meta[name=apple-mobile-web-app-title][content=camply]'));
            if (valid) window.camplyNativeDocument = '\(id)';
            return valid;
        })()
        """) {
            [weak self] result, _ in
            guard let self, !self.closed, navigation === self.currentNavigation else { return }
            self.timeout?.invalidate()
            guard result as? Bool == true else {
                self.close("UNUSABLE_PAGE")
                return
            }
            self.hasLoadedCamply = true
            self.documentId = id
            // A queued signal must only reach the document that produced the validation result.
            self.browser.evaluateJavaScript(
                "if (window.camplyNativeDocument === '\(id)') window.dispatchEvent(new Event('camply-native-ready'));"
            )
        }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        let frame = message.frameInfo
        let origin = frame.securityOrigin
        guard !closed, message.webView === browser, frame.isMainFrame,
              origin.protocol == "https", origin.host.lowercased() == base.host?.lowercased(),
              (origin.port == 0 ? 443 : origin.port) == (base.port ?? 443),
              let frameURL = frame.request.url, DeploymentURL.contains(base, frameURL),
              !DeploymentURL.isDocumentation(base, frameURL),
              let url = browser.url, DeploymentURL.contains(base, url), !DeploymentURL.isDocumentation(base, url),
              let documentId else {
            replyHandler(nil, "INACTIVE_FRAME")
            return
        }
        let authMessage = message.name == "camplyAuth0"
        let hostedPush = !authMessage && pushReady()
        let maxLength = authMessage ? 5000 : (hostedPush ? 16_384 : 1024)
        guard let raw = message.body as? String, raw.utf8.count <= maxLength,
              let request = (try? JSONSerialization.jsonObject(with: Data(raw.utf8))) as? [String: Any],
              let requestId = request["requestId"] as? String,
              requestId.range(of: #"\A[A-Za-z0-9_-]{1,64}\z"#, options: .regularExpression) != nil else {
            replyHandler(nil, "INVALID_REQUEST")
            return
        }
        var reply: [String: Any] = ["requestId": requestId]
        if request["documentId"] as? String != documentId {
            reply["error"] = "STALE_DOCUMENT"
        } else if let version = request["version"] as? NSNumber,
                  CFGetTypeID(version) != CFBooleanGetTypeID(), version.doubleValue == 1 {
            if authMessage {
                let operation = request["operation"] as? String
                guard let payload = request["payload"] as? [String: Any] else {
                    replyHandler(nil, "INVALID_REQUEST")
                    return
                }
                if operation == "openBrowserSignIn", payload.isEmpty {
                    UIApplication.shared.open(base.appendingPathComponent("auth")) { opened in
                        if opened {
                            replyHandler(#"{"requestId":"\#(requestId)","result":{"opened":true}}"#, nil)
                        } else {
                            replyHandler(nil, "AUTH0_UNAVAILABLE")
                        }
                    }
                    return
                }
                if operation == "openSessionSignIn",
                   let state = payload["state"] as? String, let challenge = payload["challenge"] as? String,
                   let request = HostedSessionSignIn(base: base, state: state, challenge: challenge) {
                    openSignIn(.session(request), documentId: documentId,
                               requestId: requestId, replyHandler: replyHandler)
                    return
                }
                guard operation == "openAuth0",
                      let url = payload["url"] as? String, let auth = HostedAuth0Request(url) else {
                    replyHandler(nil, "INVALID_REQUEST")
                    return
                }
                openSignIn(.auth0(auth), documentId: documentId, requestId: requestId, replyHandler: replyHandler)
                return
            } else if hostedPush,
                      let operation = request["operation"] as? String,
                      ["preparePush", "commitPush", "abortPush", "reconcilePush", "removePush",
                       "syncPushAccount", "retirePushAccount", "consumePushTap"].contains(operation),
                      let payload = request["payload"] as? [String: Any] {
                dispatchPush(sendPush, operation: operation, payload: payload, documentId: documentId,
                             requestId: requestId, replyHandler: replyHandler)
                return
            } else if request["operation"] as? String == "openServerSettings" {
                if (request["payload"] as? [String: Any])?.isEmpty == true {
                    replyHandler(#"{"requestId":"\#(requestId)","result":{"opened":true}}"#, nil)
                    close()
                    return
                } else {
                    reply["error"] = "INVALID_PAYLOAD"
                }
            } else if request["operation"] as? String != "capabilities" {
                reply["error"] = "UNSUPPORTED_OPERATION"
            } else if (request["payload"] as? [String: Any])?.isEmpty == true {
                reply["result"] = ["version": 1, "nativePush": hostedPush] as [String: Any]
            } else {
                reply["error"] = "INVALID_PAYLOAD"
            }
        } else {
            reply["error"] = "UNSUPPORTED_VERSION"
        }
        do {
            let encoded = try JSONSerialization.data(withJSONObject: reply)
            replyHandler(String(decoding: encoded, as: UTF8.self), nil)
        } catch {
            replyHandler(nil, "INVALID_REPLY")
        }
    }

    private func dispatchPush(_ send: @escaping ([String: Any]) -> Void, operation: String,
                              payload: [String: Any], documentId: String, requestId: String,
                              replyHandler: @escaping (Any?, String?) -> Void) {
        let lane: String
        switch operation {
        case "retirePushAccount": lane = "retirement"
        case "consumePushTap": lane = "tap"
        default: lane = "enrollment"
        }
        guard !pushReplies.values.contains(where: { $0.lane == lane }) else {
            replyHandler(nil, "PUSH_BUSY")
            return
        }
        let id = UUID().uuidString
        var data = payload
        let accessToken = data.removeValue(forKey: "accessToken") as? String
        pushReplies[id] = (lane, accessToken, { result, error, errorMessage in
            var response: [String: Any] = ["requestId": requestId]
            if let result {
                response["result"] = result
            } else {
                response["error"] = error ?? "PUSH_FAILED"
                if let errorMessage, !errorMessage.isEmpty {
                    response["errorMessage"] = errorMessage
                }
            }
            guard let data = try? JSONSerialization.data(withJSONObject: response) else {
                replyHandler(nil, error ?? "PUSH_FAILED")
                return
            }
            replyHandler(String(decoding: data, as: UTF8.self), nil)
        })
        send([
            "id": id, "deployment": base.absoluteString, "documentId": documentId,
            "operation": operation, "payload": data
        ])
    }

    func readPush(_ call: CAPPluginCall) {
        let uuid = #"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"#
        let subscription = "\\Aapi/me/web-push/subscriptions/\(uuid)\\?expected_account_id=\(uuid)\\z"
        guard let id = call.getString("id"), let pending = pushReplies[id],
              let path = call.getString("path"),
              pending.lane != "retirement" || path == "api/me",
              path == "api/me" || path == "api/me/web-push/config" ||
                path.range(of: subscription, options: .regularExpression) != nil,
              let api = URL(string: path, relativeTo: base)?.absoluteURL else {
            call.reject("Invalid push lookup")
            return
        }
        if let accessToken = pending.accessToken {
            guard accessToken.utf8.allSatisfy({ $0 >= 33 && $0 <= 126 }) else {
                call.reject("Invalid push authentication")
                return
            }
            performPushLookup(call, api: api, id: id, headers: ["Authorization": "Bearer \(accessToken)"])
            return
        }
        browser.configuration.websiteDataStore.httpCookieStore.getAllCookies { [weak self] cookies in
            guard let self, self.pushReplies[id] != nil else {
                call.reject("Stale push lookup")
                return
            }
            let session = cookies.filter { cookie in
                let host = api.host?.lowercased() ?? ""
                let domain = cookie.domain.lowercased()
                let path = cookie.path
                return cookie.name == "camply_session" &&
                    (host == domain || (domain.hasPrefix(".") && host.hasSuffix(domain))) &&
                    (api.path == path || api.path.hasPrefix(path.hasSuffix("/") ? path : path + "/")) &&
                    (cookie.expiresDate.map { $0 > Date() } ?? true)
            }.sorted { $0.path.count > $1.path.count }
            let headers = HTTPCookie.requestHeaderFields(with: Array(session.prefix(1)))
            self.performPushLookup(call, api: api, id: id, headers: headers)
        }
    }

    private func performPushLookup(_ call: CAPPluginCall, api: URL, id: String, headers: [String: String]) {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpCookieStorage = nil
        configuration.httpShouldSetCookies = false
        configuration.timeoutIntervalForResource = 5
        let session = URLSession(configuration: configuration, delegate: PushLookupRedirects(), delegateQueue: nil)
        var request = URLRequest(url: api)
        request.allHTTPHeaderFields = headers
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        session.dataTask(with: request) { [weak self] data, response, error in
            session.finishTasksAndInvalidate()
            DispatchQueue.main.async {
                guard let self, self.pushReplies[id] != nil, error == nil, let response = response as? HTTPURLResponse else {
                    call.reject("Push lookup failed")
                    return
                }
                if response.statusCode == 200 {
                    guard let data, data.count <= 65_536,
                          let result = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
                        call.reject("Invalid push lookup response")
                        return
                    }
                    call.resolve(["status": response.statusCode, "data": result])
                } else {
                    call.resolve(["status": response.statusCode])
                }
            }
        }.resume()
    }

    func finishPush(id: String, result: JSObject?, errorMessage: String?) {
        guard let pending = pushReplies.removeValue(forKey: id) else { return }
        pending.reply(result, nil, errorMessage)
        if tapWaiting { signalTap() }
    }

    func signalTap() {
        tapWaiting = true
        guard !closed, pushReady(), pushReplies.isEmpty, let id = documentId else { return }
        tapWaiting = false
        browser.evaluateJavaScript(
            "if (window.camplyNativeDocument === '\(id)') window.dispatchEvent(new Event('camply-native-notification'));"
        )
    }

    private func cancelPush() {
        let pending = pushReplies.values
        pushReplies.removeAll()
        for reply in pending { reply.reply(nil, "STALE_DOCUMENT", nil) }
    }

    private func openSignIn(_ request: HostedBrowserSignIn, documentId: String, requestId: String,
                           replyHandler: @escaping (Any?, String?) -> Void) {
        guard !authOpening, pendingAuth == nil else {
            replyHandler(nil, "AUTH0_UNAVAILABLE")
            return
        }
        authOpening = true
        Task { @MainActor in
            defer { authOpening = false }
            if case .auth0(let auth) = request, !(await auth.usesConfiguredProvider(base)) {
                replyHandler(nil, "AUTH0_UNAVAILABLE")
                return
            }
            guard !closed, self.documentId == documentId,
                  let page = browser.url, DeploymentURL.contains(base, page),
                  !DeploymentURL.isDocumentation(base, page) else {
                replyHandler(nil, "AUTH0_UNAVAILABLE")
                return
            }
            let opened: Bool
            if let pending = request.callback(document: documentId,
                                              expiresAt: ProcessInfo.processInfo.systemUptime + 600) {
                pendingAuth = pending
                opened = startAuthentication(request.url) { [weak self] callback in
                    self?.finishAuthentication(callback, attempt: pending.id)
                }
                if !opened { cancelAuthentication() }
            } else {
                // Auth0 logout uses the browser session that owns the provider cookies.
                opened = await UIApplication.shared.open(request.url)
            }
            if opened {
                replyHandler(#"{"requestId":"\#(requestId)","result":{"opened":true}}"#, nil)
            } else {
                replyHandler(nil, "AUTH0_UNAVAILABLE")
            }
        }
    }

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        view.window ?? ASPresentationAnchor()
    }

    private func startAuthentication(_ url: URL, completion: @escaping (URL?) -> Void) -> Bool {
        if let authenticationStarter { return authenticationStarter(url, completion) }
        guard view.window != nil else { return false }
        let session = ASWebAuthenticationSession(url: url, callbackURLScheme: "com.juftin.camply") { callback, _ in
            Task { @MainActor in completion(callback) }
        }
        session.presentationContextProvider = self
        authenticationSession = session
        return session.start()
    }

    private func cancelAuthentication() {
        pendingAuth = nil
        authenticationSession?.cancel()
        authenticationSession = nil
    }

    private func finishAuthentication(_ callback: URL?, attempt: UUID) {
        guard var auth = pendingAuth, auth.id == attempt else { return }
        pendingAuth = nil
        authenticationSession = nil
        guard !closed, let callback,
              let url = browser.url, DeploymentURL.contains(base, url), !DeploymentURL.isDocumentation(base, url),
              let event = auth.consume(callback, document: documentId, now: ProcessInfo.processInfo.systemUptime),
              let encoded = try? JSONSerialization.data(withJSONObject: callback.absoluteString, options: .fragmentsAllowed)
        else { return }
        let argument = String(decoding: encoded, as: UTF8.self)
        browser.evaluateJavaScript(
            "if (window.camplyNativeDocument === '\(auth.document)') window.dispatchEvent(new CustomEvent('\(event)', {detail: \(argument)}));"
        )
    }

    func webView(_ view: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        navigationFailed(navigation, error: error)
    }

    func webView(_ view: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        navigationFailed(navigation, error: error)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        close("RENDERER_EXITED")
    }

    private func navigationFailed(_ navigation: WKNavigation?, error: Error) {
        guard navigation === currentNavigation else { return }
        switch (error as? URLError)?.code {
        case .cancelled: break
        case .timedOut: close("TIMEOUT")
        case .secureConnectionFailed, .serverCertificateUntrusted, .serverCertificateHasBadDate,
                .serverCertificateHasUnknownRoot, .serverCertificateNotYetValid:
            close("CERTIFICATE")
        default: close("CONNECTION")
        }
    }
}
