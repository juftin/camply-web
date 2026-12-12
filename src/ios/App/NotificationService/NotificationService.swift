import UserNotifications

final class NotificationService: UNNotificationServiceExtension {
    override func didReceive(
        _ request: UNNotificationRequest, withContentHandler contentHandler: @escaping (UNNotificationContent) -> Void
    ) {
        guard let content = request.content.mutableCopy() as? UNMutableNotificationContent else {
            contentHandler(request.content)
            return
        }
        do {
            if let alert = try WebPushKeys.notification(from: content.userInfo) {
                content.title = alert.title
                content.body = alert.body
            }
        } catch {
            // Deliver the generic APNs alert if the record cannot be decrypted.
        }
        contentHandler(content)
    }
}
