package com.camply.mobile;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.ViewParent;
import androidx.activity.EdgeToEdge;
import androidx.core.graphics.Insets;
import androidx.core.splashscreen.SplashScreen;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    static final String ALERT_CHANNEL_ID = "camply_alerts";

    @Override
    public void onCreate(Bundle savedInstanceState) {
        SplashScreen.installSplashScreen(this);
        EdgeToEdge.enable(this);
        super.onCreate(savedInstanceState);
        createAlertNotificationChannel();
        preventDuplicateImeInsets();
    }

    private void createAlertNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
            return;
        }
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager == null) {
            return;
        }
        NotificationChannel channel = new NotificationChannel(
            ALERT_CHANNEL_ID,
            "Campsite alerts",
            NotificationManager.IMPORTANCE_HIGH
        );
        channel.setDescription("Availability notifications for your Camply scans.");
        manager.createNotificationChannel(channel);
    }

    private void preventDuplicateImeInsets() {
        if (bridge == null || bridge.getWebView() == null) {
            return;
        }
        ViewParent parent = bridge.getWebView().getParent();
        if (!(parent instanceof View)) {
            return;
        }
        View container = (View) parent;
        View decorView = getWindow().getDecorView();
        ViewCompat.setOnApplyWindowInsetsListener(container, (v, insets) ->
            subtractAppliedBottomPaddingFromIme(insets, decorView.getPaddingBottom())
        );
    }

    static WindowInsetsCompat subtractAppliedBottomPaddingFromIme(
        WindowInsetsCompat insets,
        int appliedBottomPadding
    ) {
        Insets imeInsets = insets.getInsets(WindowInsetsCompat.Type.ime());
        if (imeInsets.bottom <= 0 || appliedBottomPadding <= 0) {
            return insets;
        }
        int remainingBottom = remainingImeBottomInset(imeInsets.bottom, appliedBottomPadding);
        Insets adjustedIme = Insets.of(imeInsets.left, imeInsets.top, imeInsets.right, remainingBottom);
        return new WindowInsetsCompat.Builder(insets)
            .setInsets(WindowInsetsCompat.Type.ime(), adjustedIme)
            .setVisible(WindowInsetsCompat.Type.ime(), remainingBottom > 0)
            .build();
    }

    static int remainingImeBottomInset(int imeBottomInset, int appliedBottomPadding) {
        if (imeBottomInset <= 0) {
            return 0;
        }
        if (appliedBottomPadding <= 0) {
            return imeBottomInset;
        }
        return Math.max(0, imeBottomInset - appliedBottomPadding);
    }
}
