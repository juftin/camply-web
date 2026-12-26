package com.juftin.camply

import android.Manifest
import android.app.NotificationManager
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationManagerCompat
import com.getcapacitor.JSObject
import com.getcapacitor.PermissionState
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback
import com.google.android.gms.tasks.Tasks
import com.google.firebase.FirebaseApp
import com.google.firebase.appcheck.FirebaseAppCheck
import com.google.firebase.appcheck.playintegrity.PlayIntegrityAppCheckProviderFactory
import com.google.firebase.messaging.FirebaseMessaging
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

@CapacitorPlugin(
    name = "WebPushCrypto",
    permissions = [Permission(alias = "notifications", strings = [Manifest.permission.POST_NOTIFICATIONS])]
)
class WebPushCryptoPlugin : Plugin() {
    private var pendingRoute: String? = null

    override fun load() {
        pendingRoute = takeRoute(activity.intent)
    }

    @PluginMethod
    fun getKeys(call: PluginCall) {
        try {
            val keys = checkNotNull(WebPushKeys.load(context, create = true))
            call.resolve(JSObject().put("p256dh", WebPushKeys.encode(keys.publicKey)).put("auth", WebPushKeys.encode(keys.auth)))
        } catch (_: Exception) {
            call.reject("Could not load notification keys")
        }
    }

    @PluginMethod
    fun registration(call: PluginCall) {
        if (FirebaseApp.getApps(context).isEmpty()) {
            call.reject("This Camply build has no Firebase configuration")
        } else if (Build.VERSION.SDK_INT >= 33 && getPermissionState("notifications") != PermissionState.GRANTED) {
            if (call.getBoolean("silent") == true) {
                call.reject("Allow Camply notifications in system settings")
                return
            }
            requestPermissionForAlias("notifications", call, "notificationPermission")
        } else {
            notificationPermission(call)
        }
    }

    @PermissionCallback
    private fun notificationPermission(call: PluginCall) {
        if (!NotificationManagerCompat.from(context).areNotificationsEnabled()) {
            call.reject("Allow Camply notifications in system settings")
            return
        }
        Thread {
            try {
                val appCheck = FirebaseAppCheck.getInstance()
                appCheck.installAppCheckProviderFactory(PlayIntegrityAppCheckProviderFactory.getInstance())
                val token = try {
                    Tasks.await(FirebaseMessaging.getInstance().token, 20, TimeUnit.SECONDS)
                } catch (_: Exception) {
                    call.reject("Could not obtain Firebase messaging token")
                    return@Thread
                }
                val tokenHash = WebPushKeys.encode(MessageDigest.getInstance("SHA-256").digest(token.toByteArray()))
                if (tokenHash == call.getString("knownTokenHash")) {
                    call.resolve(JSObject().put("unchanged", true))
                    return@Thread
                }
                val assertion = try {
                    Tasks.await(appCheck.limitedUseAppCheckToken, 20, TimeUnit.SECONDS).token
                } catch (_: Exception) {
                    call.reject("Could not verify this installation with Play Integrity")
                    return@Thread
                }
                call.resolve(JSObject().put("fcm_token", token).put("attest_token", assertion).put("token_hash", tokenHash))
            } catch (_: Exception) {
                call.reject("Could not register or verify this installation")
            }
        }.start()
    }

    override fun handleOnNewIntent(intent: Intent) {
        val route = takeRoute(intent)
        if (route != null) pendingRoute = route
        if (route == null && NotificationTapActivity.pending.get() == null) return
        notifyListeners("notificationTap", JSObject())
    }

    private fun takeRoute(intent: Intent?): String? {
        val route = intent?.getStringExtra(WebPushService.ROUTE_EXTRA)
        intent?.removeExtra(WebPushService.ROUTE_EXTRA)
        return route?.takeIf(WebPushService.ROUTE::matches)
    }

    @PluginMethod
    fun consumeRoute(call: PluginCall) {
        val tap = NotificationTapActivity.pending.getAndSet(null)
        val route = tap?.route ?: pendingRoute
        pendingRoute = null
        call.resolve(JSObject().put("url", route).put("subscriptionId", tap?.subscriptionId)
            .put("registrationId", tap?.registrationId))
    }

    @PluginMethod
    fun reset(call: PluginCall) {
        try {
            synchronized(WebPushKeys) {
                WebPushKeys.clear(context)
                pendingRoute = null
                NotificationTapActivity.pending.set(null)
                context.getSystemService(NotificationManager::class.java).cancelAll()
            }
            call.resolve()
        } catch (_: Exception) {
            call.reject("Could not reset notification keys")
        }
    }
}
