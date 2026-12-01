package com.camply.mobile;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;

import android.view.Window;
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
            });
        }
    }
}
