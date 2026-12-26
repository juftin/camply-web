package com.juftin.camply

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DeploymentCommandTest {
    @Test
    fun discoversOnlyTheSupportedCapabilityForTheActiveDocument() {
        val request = request()
        val result = reply(request)
        assertEquals("request-1", result.getString("requestId"))
        assertEquals(1, result.getJSONObject("result").getInt("version"))
        assertFalse(result.getJSONObject("result").getBoolean("nativePush"))
    }

    @Test
    fun rejectsAStaleDocumentOrAnUnsupportedCommand() {
        assertEquals("STALE_DOCUMENT", reply(request().put("documentId", "retired")).getString("error"))
        assertEquals("UNSUPPORTED_VERSION", reply(request().put("version", 2)).getString("error"))
        assertEquals("UNSUPPORTED_OPERATION", reply(request().put("operation", "preparePush")).getString("error"))
        assertEquals("INVALID_PAYLOAD", reply(request().put("payload", JSONObject().put("unexpected", true))).getString("error"))
        assertNull(CamplyDeploymentPlugin.commandReply("{}", "current"))
    }

    @Test
    fun pushDispatchRequiresTheCurrentDocumentAndKnownOperation() {
        val request = request().put("operation", "commitPush")
        assertNotNull(CamplyDeploymentPlugin.pushRequest(request.toString(), "current"))
        assertNull(CamplyDeploymentPlugin.pushRequest(request.toString(), "other"))
        assertNull(CamplyDeploymentPlugin.pushRequest(request.put("operation", "fetch").toString(), "current"))
    }

    @Test
    fun pushLookupsStayWithinTheDeploymentApi() {
        val id = "00000000-0000-0000-0000-000000000001"
        assertTrue(CamplyDeploymentPlugin.pushReadPath("api/me/web-push/subscriptions/$id?expected_account_id=$id"))
        assertFalse(CamplyDeploymentPlugin.pushReadPath("/api/me"))
        assertFalse(CamplyDeploymentPlugin.pushReadPath("api/me/../scan"))
        assertFalse(CamplyDeploymentPlugin.pushReadPath("https://elsewhere.test/api/me"))
    }

    private fun request(): JSONObject = JSONObject()
        .put("requestId", "request-1")
        .put("documentId", "current")
        .put("version", 1)
        .put("operation", "capabilities")
        .put("payload", JSONObject())

    private fun reply(request: JSONObject): JSONObject =
        JSONObject(CamplyDeploymentPlugin.commandReply(request.toString(), "current")!!)
}
