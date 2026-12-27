package com.juftin.camply

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import java.util.concurrent.atomic.AtomicReference

internal data class NotificationTap(val route: String, val subscriptionId: String?, val registrationId: String?)

class NotificationTapActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val route = intent.getStringExtra(WebPushService.ROUTE_EXTRA)
        if (savedInstanceState == null && route != null && WebPushService.ROUTE.matches(route)) {
            pending.set(NotificationTap(
                route, intent.getStringExtra(SUBSCRIPTION_EXTRA), intent.getStringExtra(REGISTRATION_EXTRA),
            ))
        }
        startActivity(Intent(this, MainActivity::class.java))
        finish()
    }

    companion object {
        internal const val SUBSCRIPTION_EXTRA = "com.juftin.camply.NOTIFICATION_SUBSCRIPTION"
        internal const val REGISTRATION_EXTRA = "com.juftin.camply.NOTIFICATION_REGISTRATION"
        internal val pending = AtomicReference<NotificationTap?>()
    }
}
