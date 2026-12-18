/** One click starts the browser microphone and an ElevenLabs signed WebSocket. */
export function advisorVoice(api, update, transcript) {
  let context, stream, socket, capture, muted, source;
  let deadline;
  let busy = false;
  let ready = false;
  let generation = 0;
  let nextAudioTime = 0;
  let outputRate = 16000;
  const playback = new Set();

  function interrupt() {
    for (const player of playback) {
      try { player.stop(); } catch {}
    }
    playback.clear();
    nextAudioTime = 0;
  }

  function stop(message = "Voice session ended.") {
    generation++;
    ready = busy = false;
    clearTimeout(deadline);
    interrupt();
    source?.disconnect();
    capture?.disconnect();
    muted?.disconnect();
    stream?.getTracks().forEach((track) => track.stop());
    if (socket && socket.readyState < WebSocket.CLOSING) socket.close();
    context?.close().catch(() => {});
    context = stream = socket = capture = muted = source = undefined;
    update(message, false);
  }

  function play(encoded) {
    const raw = Uint8Array.from(atob(encoded), (char) => char.charCodeAt(0));
    const length = Math.floor(raw.byteLength / 2);
    if (!length) return;
    const pcm = new DataView(raw.buffer);
    const buffer = context.createBuffer(1, length, outputRate);
    const channel = buffer.getChannelData(0);
    for (let i = 0; i < length; i++) channel[i] = pcm.getInt16(i * 2, true) / 32768;
    const player = context.createBufferSource();
    player.buffer = buffer;
    player.connect(context.destination);
    if (nextAudioTime > context.currentTime + 10) interrupt();
    nextAudioTime = Math.max(context.currentTime, nextAudioTime);
    playback.add(player);
    player.onended = () => { playback.delete(player); player.disconnect(); };
    player.start(nextAudioTime);
    nextAudioTime += buffer.duration;
  }

  async function start() {
    if (busy) return;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
      update("Voice requires HTTPS, microphone permission, and a browser with AudioWorklet support.", false);
      return;
    }
    busy = true;
    const run = ++generation;
    update("Connecting to ElevenLabs…", true);
    try {
      context = new AudioContext();
      const resume = context.resume();
      const microphone = await navigator.mediaDevices.getUserMedia({
        audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true},
      });
      if (run !== generation) {
        microphone.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = microphone;
      await resume;
      const [{ws_url}, briefing] = await Promise.all([
        api("advisor/session"), api("advisor/context").catch(() => null),
      ]);
      if (run !== generation) return;
      await context.audioWorklet.addModule("/voice-capture.js");
      if (run !== generation) return;
      socket = new WebSocket(ws_url);
      capture = new AudioWorkletNode(context, "clover-voice-capture");
      source = context.createMediaStreamSource(stream);
      muted = context.createGain();
      muted.gain.value = 0;
      source.connect(capture).connect(muted).connect(context.destination);
      capture.port.onmessage = ({data}) => {
        if (!ready || socket?.readyState !== WebSocket.OPEN || socket.bufferedAmount > 256 * 1024) return;
        socket.send(JSON.stringify({user_audio_chunk: btoa(String.fromCharCode(...new Uint8Array(data)))}));
      };
      deadline = setTimeout(() => { if (run === generation && !ready) stop("ElevenLabs did not start a voice session."); }, 15000);
      socket.onopen = () => socket.send(JSON.stringify({type: "conversation_initiation_client_data"}));
      socket.onclose = () => { if (run === generation) stop(); };
      socket.onerror = () => { if (run === generation) stop("The ElevenLabs voice connection failed."); };
      socket.onmessage = ({data}) => {
        if (run !== generation) return;
        try {
          const event = JSON.parse(data);
          switch (event.type) {
            case "conversation_initiation_metadata": {
              const metadata = event.conversation_initiation_metadata_event;
              const rate = /^pcm_(\d+)$/.exec(metadata.agent_output_audio_format ?? "");
              if (metadata.user_input_audio_format !== "pcm_16000" || !rate
                  || ![8000, 16000, 22050, 24000, 32000, 44100, 48000].includes(Number(rate[1]))) {
                stop("Configure the ElevenLabs agent for PCM input at 16 kHz and PCM output.");
                return;
              }
              outputRate = Number(rate[1]);
              ready = true;
              clearTimeout(deadline);
              update("Voice connected", true);
              if (briefing?.text) socket.send(JSON.stringify({type: "contextual_update", text: briefing.text}));
              break;
            }
            case "ping": socket.send(JSON.stringify({type: "pong", event_id: event.ping_event.event_id})); break;
            case "audio": if (ready && event.audio_event?.audio_base_64) play(event.audio_event.audio_base_64); break;
            case "interruption": interrupt(); break;
            case "user_transcript": transcript("You", event.user_transcription_event?.user_transcript); break;
            case "agent_response": transcript("Advisor", event.agent_response_event?.agent_response); break;
            case "error": stop("ElevenLabs ended the voice session with an error."); break;
          }
        } catch {
          if (run === generation) stop("The voice stream could not be read.");
        }
      };
    } catch (error) {
      if (run === generation) stop(error.message || "Could not start the microphone.");
    }
  }
  return {start, stop};
}
