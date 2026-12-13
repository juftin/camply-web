package com.juftin.camply;

import android.os.Bundle;
import android.view.View;
import android.view.ViewParent;
import androidx.activity.EdgeToEdge;
import androidx.annotation.LayoutRes;
import androidx.core.graphics.Insets;
import androidx.core.splashscreen.SplashScreen;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        SplashScreen.installSplashScreen(this);
        registerPlugin(WebPushCryptoPlugin.class);
        EdgeToEdge.enable(this);
        super.onCreate(savedInstanceState);
        preventDuplicateImeInsets();
    }

    @Override
    public void setContentView(@LayoutRes int layoutResID) {
        if (layoutResID == com.getcapacitor.android.R.layout.capacitor_bridge_layout_main) {
            super.setContentView(R.layout.activity_main);
        } else {
            super.setContentView(layoutResID);
        }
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
