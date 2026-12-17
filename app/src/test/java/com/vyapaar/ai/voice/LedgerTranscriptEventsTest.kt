package com.vyapaar.ai.voice

import com.google.gson.Gson
import com.google.gson.JsonParser
import com.vyapaar.ai.data.model.Ledger
import org.junit.Assert.*
import org.junit.Test

class LedgerTranscriptEventsTest {
    private fun event(type: String, text: String) = JsonParser.parseString("""{"type":"$type","user_transcription_event":{"user_transcript":"$text"}}""").asJsonObject
    @Test fun onlyExplicitUserEventsAreEligible() {
        val bridge = LedgerTranscriptEvents("test-session")
        assertNull(bridge.fromEvent(event("agent_response", "Rahul owes me 5000 rupees")))
        assertNull(bridge.fromEvent(event("partial_user_transcript", "Rahul owes me")))
        assertNull(bridge.fromEvent(event("user_transcript", "  ")))
        assertEquals("Rahul owes me 5000 rupees", bridge.fromEvent(event("user_transcript", "Rahul owes me 5000 rupees"))?.text)
    }
    @Test fun repeatedFinalTranscriptUsesSameIdButNewSessionDoesNot() {
        val a = LedgerTranscriptEvents("session-a")
        val b = LedgerTranscriptEvents("session-b")
        val x = a.fromEvent(event("user_transcript", "Rahul owes me 5000 rupees"))!!
        val y = a.fromEvent(event("user_transcript", "Rahul   owes me 5000 rupees"))!!
        assertEquals(x.sourceId, y.sourceId)
        assertNotEquals(x.sourceId, b.fromEvent(event("user_transcript", x.text))!!.sourceId)
        assertNotEquals(x.sourceId, a.fromEvent(event("user_transcript", "Neha owes me 2000 rupees"))!!.sourceId)
        assertFalse(x.sourceId.contains("Rahul"))
    }
    @Test fun missingTranscriptDoesNotFabricateUserText() {
        assertNull(LedgerTranscriptEvents().fromEvent(JsonParser.parseString("""{"type":"user_transcript"}""").asJsonObject))
    }
    @Test fun newLedgerModelKeepsDraftAmountSeparateFromBookSummary() {
        val json = """{"meta":{},"summary":{"sales_invoiced":100,"purchases":20,"expenses":5,"net":75,"pending_entries":1},"pending":[],"entries":[],"calls":[],"new_entry_count":1,"new_entries":[{"id":"fixture","party":"Test Person","amount":1250.50,"currency":"INR","statement":"Test Person owes me 1250.50 rupees","status":"PENDING_REVIEW","source":"BOSS_VOICE","source_id":"fixture-turn","created_at":"2026-01-01T00:00:00+00:00"}]}"""
        val ledger = Gson().fromJson(json, Ledger::class.java)
        assertEquals(75.0, ledger.summary.net, 0.0)
        assertEquals(1250.5, ledger.newEntries!!.first().amount, 0.0)
        assertEquals(1, ledger.newEntryCount)
        val old = Gson().fromJson("""{"meta":{},"summary":{},"pending":[],"entries":[],"calls":[]}""", Ledger::class.java)
        assertNull(old.newEntries)
    }
}
