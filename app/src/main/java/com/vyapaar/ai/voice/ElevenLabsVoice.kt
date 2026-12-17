package com.vyapaar.ai.voice

import android.annotation.SuppressLint
import android.content.Context
import android.media.*
import android.util.Base64
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import okhttp3.*
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

/** Native Boss Agent voice. Backend provides the public/signed URL; no private API key is stored here. */
class ElevenLabsVoice(private val context: Context) {
    enum class Status { IDLE, CONNECTING, LISTENING, SPEAKING, ERROR }
    data class Line(val fromUser: Boolean, val text: String)
    private val _status = MutableStateFlow(Status.IDLE); val status: StateFlow<Status> = _status
    private val _lines = MutableStateFlow<List<Line>>(emptyList()); val lines: StateFlow<List<Line>> = _lines
    private val _error = MutableStateFlow<String?>(null); val error: StateFlow<String?> = _error
    private val client = OkHttpClient.Builder().pingInterval(20, TimeUnit.SECONDS).readTimeout(0, TimeUnit.MILLISECONDS).build()
    private val generation = AtomicInteger(0)
    private var ws: WebSocket? = null
    private var scope: CoroutineScope? = null
    private var record: AudioRecord? = null
    private var track: AudioTrack? = null
    private var echo: android.media.audiofx.AcousticEchoCanceler? = null
    private var outRate = 16000
    private var inRate = 16000
    private var outputMuLaw = false
    private var inputMuLaw = false
    private val playQueue = Channel<ByteArray>(Channel.UNLIMITED)
    @Volatile private var lastAudioAt = 0L
    @Volatile var muted = false
    @Volatile var onUserStatement: ((LedgerTranscriptEvents.Statement) -> Unit)? = null
    private var ledgerEvents = LedgerTranscriptEvents()

    @Synchronized
    fun start(wsUrl: String, contextText: String?) {
        if (ws != null) return
        val token = generation.incrementAndGet()
        ledgerEvents = LedgerTranscriptEvents()
        _error.value = null; _lines.value = emptyList(); muted = false
        _status.value = Status.CONNECTING
        scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        ws = client.newWebSocket(Request.Builder().url(wsUrl).build(), object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                if (generation.get() != token) { webSocket.close(1000, "cancelled"); return }
                webSocket.send("""{"type":"conversation_initiation_client_data"}""")
                if (!contextText.isNullOrBlank()) {
                    val o = JsonObject(); o.addProperty("type", "contextual_update"); o.addProperty("text", contextText)
                    webSocket.send(o.toString())
                }
            }
            override fun onMessage(webSocket: WebSocket, text: String) {
                synchronized(this@ElevenLabsVoice) {
                    if (generation.get() == token) runCatching { handle(webSocket, text) }
                        .onFailure { fail("Voice audio error: ${it.message ?: "unsupported audio"}") }
                }
            }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                synchronized(this@ElevenLabsVoice) {
                    if (generation.get() == token) fail("Voice connection failed: ${t.message ?: response?.message ?: "unknown"}")
                }
            }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                synchronized(this@ElevenLabsVoice) {
                    if (generation.get() == token) { _status.value = Status.IDLE; cleanup() }
                }
            }
        })
    }

    private fun audioFormat(format: String): Pair<Int, Boolean> {
        require(format.startsWith("pcm_") || format == "ulaw_8000") { "Unsupported voice format: $format" }
        val rate = format.substringAfter('_').toInt()
        require(rate in setOf(8000, 16000, 22050, 24000, 44100, 48000)) { "Unsupported voice sample rate" }
        return rate to format.startsWith("ulaw_")
    }
    private fun handle(w: WebSocket, text: String) {
        val o = runCatching { JsonParser.parseString(text).asJsonObject }.getOrNull() ?: return
        when (o.get("type")?.asString) {
            "conversation_initiation_metadata" -> {
                val event = o.getAsJsonObject("conversation_initiation_metadata_event")
                val output = audioFormat(event?.get("agent_output_audio_format")?.asString ?: "pcm_16000")
                val input = audioFormat(event?.get("user_input_audio_format")?.asString ?: "pcm_16000")
                outRate = output.first; outputMuLaw = output.second; inRate = input.first; inputMuLaw = input.second
                startAudio()
            }
            "audio" -> {
                val b64 = o.getAsJsonObject("audio_event")?.get("audio_base_64")?.asString ?: return
                val bytes = Base64.decode(b64, Base64.DEFAULT)
                lastAudioAt = System.currentTimeMillis(); _status.value = Status.SPEAKING
                playQueue.trySend(if (outputMuLaw) AudioEncoding.decodeMuLaw(bytes) else bytes)
            }
            "agent_response" -> o.getAsJsonObject("agent_response_event")?.get("agent_response")?.asString?.let { add(Line(false, it)) }
            "user_transcript" -> ledgerEvents.fromEvent(o)?.let {
                add(Line(true, it.text))
                onUserStatement?.invoke(it)
            }
            "interruption" -> { while (playQueue.tryReceive().isSuccess) {}; track?.pause(); track?.flush(); track?.play(); _status.value = Status.LISTENING }
            "ping" -> {
                val id = o.getAsJsonObject("ping_event")?.get("event_id")?.asInt ?: return
                w.send("""{"type":"pong","event_id":$id}""")
            }
        }
    }
    private fun add(line: Line) { _lines.value = _lines.value + line }

    @SuppressLint("MissingPermission")
    private fun startAudio() {
        if (record != null) return
        val sc = scope ?: return
        val token = generation.get()
        val socket = ws ?: return
        val muLaw = inputMuLaw
        val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        am.mode = AudioManager.MODE_IN_COMMUNICATION; am.isSpeakerphoneOn = true
        val outMin = AudioTrack.getMinBufferSize(outRate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        require(outMin > 0) { "Speaker format is unavailable" }
        val playback = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(outRate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setBufferSizeInBytes(outMin * 4).setTransferMode(AudioTrack.MODE_STREAM).build().also { it.play() }
        track = playback
        sc.launch { for (chunk in playQueue) { if (generation.get() != token || !isActive) break; runCatching { playback.write(chunk, 0, chunk.size) } } }
        sc.launch { while (isActive && generation.get() == token) { delay(300); if (generation.get() == token && _status.value == Status.SPEAKING && System.currentTimeMillis() - lastAudioAt > 900) _status.value = Status.LISTENING } }
        val inMin = AudioRecord.getMinBufferSize(inRate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        require(inMin > 0) { "Microphone format is unavailable" }
        val frameBytes = inRate / 25 * 2 // 40 ms of PCM16, not an arbitrary hardcoded sample rate.
        val rec = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, inRate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(inMin * 2, frameBytes * 2))
        record = rec
        require(rec.state == AudioRecord.STATE_INITIALIZED) { "Microphone unavailable" }
        echo = runCatching { if (android.media.audiofx.AcousticEchoCanceler.isAvailable()) android.media.audiofx.AcousticEchoCanceler.create(rec.audioSessionId)?.also { it.enabled = true } else null }.getOrNull()
        rec.startRecording(); _status.value = Status.LISTENING
        sc.launch {
            val buf = ByteArray(frameBytes)
            while (isActive && generation.get() == token) {
                val n = runCatching { rec.read(buf, 0, buf.size) }.getOrDefault(-1)
                if (n < 0) break
                if (n > 0 && isActive && generation.get() == token) {
                    val pcm = if (muted) ByteArray(n) else buf.copyOf(n)
                    val data = if (muLaw) AudioEncoding.encodeMuLaw(pcm) else pcm
                    socket.send("""{"user_audio_chunk":"${Base64.encodeToString(data, Base64.NO_WRAP)}"}""")
                }
            }
        }
    }
    fun sendText(text: String) {
        val o = JsonObject(); o.addProperty("type", "user_message"); o.addProperty("text", text)
        if (ws?.send(o.toString()) == true) add(Line(true, text))
    }
    fun updateContext(text: String) {
        val o = JsonObject(); o.addProperty("type", "contextual_update"); o.addProperty("text", text)
        ws?.send(o.toString())
    }
    @Synchronized
    fun stop() { generation.incrementAndGet(); ws?.close(1000, "bye"); _status.value = Status.IDLE; cleanup() }
    private fun fail(message: String) {
        generation.incrementAndGet(); _error.value = message; _status.value = Status.ERROR
        ws?.cancel(); cleanup()
    }
    private fun cleanup() {
        ws = null; scope?.cancel(); scope = null
        runCatching { record?.stop() }; runCatching { record?.release() }; record = null
        runCatching { track?.stop() }; runCatching { track?.release() }; track = null
        runCatching { echo?.release() }; echo = null
        while (playQueue.tryReceive().isSuccess) {}
        muted = false
        runCatching { val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager; am.isSpeakerphoneOn = false; am.mode = AudioManager.MODE_NORMAL }
    }
}
