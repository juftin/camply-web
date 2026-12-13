package com.juftin.camply

import android.content.Context
import android.os.Build
import android.util.AttributeSet
import android.view.ViewStructure
import androidx.annotation.RequiresApi
import com.getcapacitor.CapacitorWebView
import java.net.URI
import java.util.Locale
import org.json.JSONObject

class CamplyWebView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
) : CapacitorWebView(context, attrs) {
    @RequiresApi(Build.VERSION_CODES.O)
    override fun onProvideAutofillVirtualStructure(structure: ViewStructure, flags: Int) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        super.onProvideAutofillVirtualStructure(structure, flags)
        if (isLocalCapacitorUrl(url)) {
            structure.setWebDomain(configuredServerOrigin(context))
        }
    }

    companion object {
        internal const val PREFS_NAME = "CapacitorStorage"
        internal const val SERVER_KEY = "camply-mobile-server"
        internal const val DEFAULT_ORIGIN = "https://camply.rocks"

        internal fun configuredServerOrigin(context: Context): String {
            val raw = context
                .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                .getString(SERVER_KEY, null)
                ?: return DEFAULT_ORIGIN
            val url = try {
                JSONObject(raw).optString("url", "")
            } catch (_: Exception) {
                return DEFAULT_ORIGIN
            }
            return parseServerOrigin(url)
        }

        internal fun isLocalCapacitorUrl(url: String?): Boolean {
            if (url.isNullOrBlank()) return false
            return try {
                val uri = URI(url.trim())
                (uri.scheme.equals("https", ignoreCase = true) || uri.scheme.equals("http", ignoreCase = true)) &&
                    uri.host.equals("localhost", ignoreCase = true)
            } catch (_: Exception) {
                false
            }
        }

        internal fun parseServerOrigin(url: String?): String {
            if (url.isNullOrBlank()) return DEFAULT_ORIGIN
            return try {
                val uri = URI(url.trim())
                val host = uri.host
                if (!uri.scheme.equals("https", ignoreCase = true) || host.isNullOrBlank()) {
                    return DEFAULT_ORIGIN
                }
                val port = if (uri.port != -1 && uri.port != 443) ":${uri.port}" else ""
                "https://${host.lowercase(Locale.ROOT)}$port"
            } catch (_: Exception) {
                DEFAULT_ORIGIN
            }
        }
    }
}
