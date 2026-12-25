package com.juftin.camply

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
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
                .putExtra(NotificationTapActivity.SUBSCRIPTION_EXTRA, alert.opt("subscription_id") as? String)
                .putExtra(NotificationTapActivity.REGISTRATION_EXTRA, alert.opt("registration_id") as? String)
            val tap = PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_ONE_SHOT)
            val body = alert.optString("body")
            val notification = NotificationCompat.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_camply)
                .setColor(getColor(R.color.notification_accent))
                .setContentTitle(alert.optString("title", "Camply"))
                .setContentText(body)
                .setStyle(NotificationCompat.BigTextStyle().bigText(body))
                .setContentIntent(tap)
                .setAutoCancel(true)
                .build()
            manager.notify(alert.optString("tag", route), 1, notification)
        }
    }

    companion object {
        internal const val CHANNEL = "camply_alerts"
        internal const val ROUTE_EXTRA = "com.juftin.camply.NOTIFICATION_ROUTE"
        internal val ROUTE = Regex("""^/dashboard(?:/scans/[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}(?:\?(?:campground_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+(?:&campsite_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+)?|campsite_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+))?(?:#results)?)?$""")
    }
}
