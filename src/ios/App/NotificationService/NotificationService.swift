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
                if WebPushKeys.isRegistrationRetired(alert.registrationId) {
                    content.title = "Camply"
                    content.body = "Open Camply to view notifications for your active account."
                    content.userInfo = [:]
                } else {
                    content.title = alert.title
                    content.body = alert.body
                }
            }
        } catch {
            // Deliver the generic APNs alert if the record cannot be decrypted.
        }
        contentHandler(content)
    }
}
