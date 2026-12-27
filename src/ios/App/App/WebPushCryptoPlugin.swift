import Capacitor
import CryptoKit
import FirebaseAppCheck
import FirebaseCore
import FirebaseMessaging
import UIKit
import UserNotifications

final class CamplyBridgeViewController: CAPBridgeViewController {
    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(WebPushCryptoPlugin())
        bridge?.registerPluginInstance(CamplyDeploymentPlugin())
    }
}

@objc(WebPushCryptoPlugin)
final class WebPushCryptoPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "WebPushCryptoPlugin"
    let jsName = "WebPushCrypto"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "getKeys", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "registration", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "consumeRoute", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "reset", returnType: CAPPluginReturnPromise)
    ]

    static weak var current: WebPushCryptoPlugin?
    static var pendingAlert: PushAlert?
    private static var registrationCallback: ((Data?) -> Void)?

    override func load() { Self.current = self }

    @objc func getKeys(_ call: CAPPluginCall) {
        do {
            guard let keys = try WebPushKeys.load(create: true) else {
                call.reject("Could not load notification keys")
                return
            }
            call.resolve(["p256dh": WebPushKeys.encode(keys.privateKey.publicKey.x963Representation),
                          "auth": WebPushKeys.encode(keys.auth)])
        } catch {
            call.reject("Could not load notification keys")
        }
    }

    @objc func registration(_ call: CAPPluginCall) {
        guard FirebaseApp.app() != nil else {
            call.reject("This Camply build has no Firebase configuration")
            return
        }
        let onPermission: (Bool) -> Void = { granted in
            guard granted else {
                call.reject("Allow Camply notifications in system settings")
                return
            }
            DispatchQueue.main.async {
                guard Self.registrationCallback == nil else {
                    call.reject("Notification registration is already running")
                    return
                }
                let attempt = UUID()
                Self.registrationCallback = { token in
                    guard let token else {
                        call.reject("Could not register for Apple push notifications")
                        return
                    }
                    Messaging.messaging().apnsToken = token
                    Messaging.messaging().token { fcmToken, _ in
                        guard let fcmToken else {
                            call.reject("Could not register with Firebase")
                            return
                        }
                        let tokenHash = WebPushKeys.encode(Data(SHA256.hash(data: Data(fcmToken.utf8))))
                        if tokenHash == call.getString("knownTokenHash") {
                            call.resolve(["unchanged": true])
                            return
                        }
                        AppCheck.appCheck().limitedUseToken { result, _ in
                            guard let result else {
                                call.reject("Could not verify this installation")
                                return
                            }
                            call.resolve(["fcm_token": fcmToken, "attest_token": result.token, "token_hash": tokenHash])
                        }
                    }
                }
                Self.registrationAttempt = attempt
                UIApplication.shared.registerForRemoteNotifications()
                DispatchQueue.main.asyncAfter(deadline: .now() + 20) {
                    if Self.registrationAttempt == attempt { Self.receiveAPNsToken(nil) }
                }
            }
        }
        let center = UNUserNotificationCenter.current()
        if call.getBool("silent") == true {
            center.getNotificationSettings { settings in
                onPermission(settings.authorizationStatus == .authorized ||
                    settings.authorizationStatus == .provisional)
            }
        } else {
            center.requestAuthorization(options: [.alert, .sound, .badge]) { granted, _ in
                onPermission(granted)
            }
        }
    }

    private static var registrationAttempt: UUID?

    static func receiveAPNsToken(_ token: Data?) {
        let callback = registrationCallback
        registrationCallback = nil
        registrationAttempt = nil
        callback?(token)
    }

    static func tap(_ userInfo: [AnyHashable: Any]) {
        guard let alert = try? WebPushKeys.notification(from: userInfo) else { return }
        pendingAlert = alert
        current?.notifyListeners("notificationTap", data: [:])
    }

    @objc func consumeRoute(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            let alert = Self.pendingAlert
            Self.pendingAlert = nil
            var result: [String: Any] = [:]
            if let alert {
                result["url"] = alert.route
                result["subscriptionId"] = alert.subscriptionId
                result["registrationId"] = alert.registrationId
            }
            call.resolve(result)
        }
    }

    @objc func reset(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            do {
                try WebPushKeys.clear()
                Self.pendingAlert = nil
                UNUserNotificationCenter.current().removeAllDeliveredNotifications()
                call.resolve()
            } catch {
                call.reject("Could not reset notification keys")
            }
        }
    }
}
