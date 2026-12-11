package com.camply.mobile;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

public class MainActivityInsetsTest {
    @Test
    public void clearsImeInsetWhenDecorPaddingAlreadyCoversKeyboard() {
        assertEquals(0, MainActivity.remainingImeBottomInset(754, 754));
        assertEquals(0, MainActivity.remainingImeBottomInset(662, 754));
    }

    @Test
    public void subtractsPartialDecorBottomPaddingFromImeInset() {
        assertEquals(662, MainActivity.remainingImeBottomInset(754, 92));
    }

    @Test
    public void preservesImeInsetWhenNoBottomPaddingIsApplied() {
        assertEquals(754, MainActivity.remainingImeBottomInset(754, 0));
    }

    @Test
    public void returnsZeroWhenImeInsetIsAbsent() {
        assertEquals(0, MainActivity.remainingImeBottomInset(0, 92));
        assertEquals(0, MainActivity.remainingImeBottomInset(-10, 92));
    }
}
