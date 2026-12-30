package com.juftin.camply

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

class WebPushService : FirebaseMessagingService() {
    override fun onMessageReceived(message: RemoteMessage) {
        val encoded = message.data["p"] ?: return
        if (encoded.length > 3867) return
        synchronized(WebPushKeys) {
            val alert = try {
                val keys = WebPushKeys.load(this) ?: return
                JSONObject(WebPushKeys.decrypt(WebPushKeys.decode(encoded), keys).decodeToString(throwOnInvalidSequence = true))
            } catch (_: Exception) {
                return
            }
            val subscriptionId = alert.opt("subscription_id") as? String
            val registrationId = alert.opt("registration_id") as? String
            if (isDeliveryRetired(this, subscriptionId, registrationId)) return
            if (Build.VERSION.SDK_INT >= 33 &&
                checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
            val manager = getSystemService(NotificationManager::class.java)
            if (Build.VERSION.SDK_INT >= 26) {
                manager.createNotificationChannel(NotificationChannel(CHANNEL, "Campsite alerts", NotificationManager.IMPORTANCE_HIGH))
            }
            val route = alert.optString("url").takeIf(ROUTE::matches) ?: "/dashboard"
            val intent = Intent(this, NotificationTapActivity::class.java)
                .setData(Uri.parse("camply-notification:${UUID.randomUUID()}"))
                .putExtra(ROUTE_EXTRA, route)
                .putExtra(NotificationTapActivity.SUBSCRIPTION_EXTRA, subscriptionId)
                .putExtra(NotificationTapActivity.REGISTRATION_EXTRA, registrationId)
            val tap = PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_ONE_SHOT)
            val body = alert.optString("body")
            val extras = android.os.Bundle().apply {
                if (subscriptionId != null) putString(NotificationTapActivity.SUBSCRIPTION_EXTRA, subscriptionId)
                if (registrationId != null) putString(NotificationTapActivity.REGISTRATION_EXTRA, registrationId)
            }
            val notification = NotificationCompat.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_camply)
                .setColor(getColor(R.color.notification_accent))
                .setContentTitle(alert.optString("title", "Camply"))
                .setContentText(body)
                .setStyle(NotificationCompat.BigTextStyle().bigText(body))
                .setContentIntent(tap)
                .setExtras(extras)
                .setAutoCancel(true)
                .build()
            manager.notify(alert.optString("tag", route), 1, notification)
        }
    }

    companion object {
        internal const val CHANNEL = "camply_alerts"
        internal const val ROUTE_EXTRA = "com.juftin.camply.NOTIFICATION_ROUTE"
        internal val ROUTE = Regex("""^(?:/notifications|/dashboard(?:/scans/[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}(?:\?(?:campground_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+(?:&campsite_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+)?|campsite_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+))?(?:#results)?)?)$""")

        internal fun retiredIdentifiers(raw: String): Pair<Set<String>, Set<String>> {
            val subscriptions = mutableSetOf<String>()
            val registrations = mutableSetOf<String>()
            val entries = runCatching { JSONArray(raw) }.getOrNull() ?: return subscriptions to registrations
            for (index in 0 until entries.length()) {
                val entry = entries.optJSONObject(index) ?: continue
                if (!entry.optBoolean("revoking")) continue
                entry.optString("subscriptionId").takeIf { it.isNotEmpty() }?.let(subscriptions::add)
                entry.optString("enrollmentId").takeIf { it.isNotEmpty() }?.let(subscriptions::add)
                entry.optString("endpoint").substringAfterLast('/').takeIf { it.isNotEmpty() }?.let(registrations::add)
            }
            return subscriptions to registrations
        }

        internal fun isDeliveryRetired(
            context: Context,
            subscriptionId: String?,
            registrationId: String?,
        ): Boolean {
            val raw = context.getSharedPreferences("camply-hosted-push", Context.MODE_PRIVATE)
                .getString("enrollments", "[]") ?: "[]"
            val (subscriptions, registrations) = retiredIdentifiers(raw)
            return (subscriptionId != null && subscriptionId in subscriptions) ||
                (registrationId != null && registrationId in registrations)
        }

        internal fun clearRetiredNotifications(context: Context, raw: String) {
            val (subscriptions, registrations) = retiredIdentifiers(raw)
            if (subscriptions.isEmpty() && registrations.isEmpty()) return
            val manager = context.getSystemService(NotificationManager::class.java) ?: return
            for (statusBar in manager.activeNotifications) {
                val extras = statusBar.notification.extras ?: continue
                val sub = extras.getString(NotificationTapActivity.SUBSCRIPTION_EXTRA)
                val reg = extras.getString(NotificationTapActivity.REGISTRATION_EXTRA)
                if ((sub != null && sub in subscriptions) || (reg != null && reg in registrations)) {
                    manager.cancel(statusBar.tag, statusBar.id)
                }
            }
        }
    }
}
