package com.juftin.camply;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public class MainActivityTest {
    @Test
    public void launchesWithoutAnActionBar() {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            scenario.onActivity(activity -> {
                assertFalse(activity.getWindow().hasFeature(Window.FEATURE_ACTION_BAR));
                assertNull(activity.getSupportActionBar());
                assertTrue(activity.getBridge().getWebView() instanceof CamplyWebView);
            });
        }
    }

    @Test
    public void usesAdjustResizeAndPreventsDuplicateImeInsets() {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            scenario.onActivity(activity -> {
                int adjustMode =
                    activity.getWindow().getAttributes().softInputMode & WindowManager.LayoutParams.SOFT_INPUT_MASK_ADJUST;
                assertEquals(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE, adjustMode);

                View decorView = activity.getWindow().getDecorView();
                decorView.setPadding(0, 0, 0, 754);
                WindowInsetsCompat imeInsets = new WindowInsetsCompat.Builder()
                    .setInsets(WindowInsetsCompat.Type.ime(), Insets.of(0, 0, 0, 754))
                    .setVisible(WindowInsetsCompat.Type.ime(), true)
                    .build();

                View container = (View) activity.getBridge().getWebView().getParent();
                WindowInsetsCompat forwarded = ViewCompat.dispatchApplyWindowInsets(container, imeInsets);
                assertEquals(0, forwarded.getInsets(WindowInsetsCompat.Type.ime()).bottom);
                assertFalse(forwarded.isVisible(WindowInsetsCompat.Type.ime()));
            });
        }
    }
}
