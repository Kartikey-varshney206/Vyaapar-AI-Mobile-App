package com.vyapaar.ai.voice

import com.google.gson.JsonObject
import java.security.MessageDigest
import java.util.UUID

/** Only explicit ElevenLabs user transcript events may become user-stated Ledger notes. */
class LedgerTranscriptEvents(private val sessionId: String = UUID.randomUUID().toString()) {
    data class Statement(val text: String, val sourceId: String)
    fun fromEvent(event: JsonObject): Statement? {
        if (event.get("type")?.asString != "user_transcript") return null
        val text = event.getAsJsonObject("user_transcription_event")?.get("user_transcript")?.asString
            ?.trim()?.takeIf { it.isNotBlank() } ?: return null
        val normalized = text.replace(Regex("\\s+"), " ")
        val digest = MessageDigest.getInstance("SHA-256").digest(normalized.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it.toInt() and 255) }
        return Statement(text, "boss-$sessionId-${digest.take(32)}")
    }
}
