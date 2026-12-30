package com.juftin.camply

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WebPushServiceTest {
    @Test
    fun acceptsEncodedOpeningRoutes() {
        assertTrue(WebPushService.ROUTE.matches("/notifications"))
        assertFalse(WebPushService.ROUTE.matches("/notifications?redirect=elsewhere"))
        val scan = "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834"
        assertTrue(WebPushService.ROUTE.matches("$scan?campground_id=cg%207&campsite_id=site%2F42#results"))
        assertTrue(WebPushService.ROUTE.matches("$scan#results"))
        assertFalse(WebPushService.ROUTE.matches("//example.test"))
        assertFalse(WebPushService.ROUTE.matches("$scan?redirect=elsewhere"))
        assertFalse(WebPushService.ROUTE.matches("$scan?campsite_id=%GG#results"))
    }
}
