# API references for the native UI update

The home microphone reuses the existing Boss Agent session endpoint; it does not use the Collection agent or a WebView. ElevenLabs documents the agent conversation socket at `/v1/convai/conversation`, with `conversation_initiation_metadata_event.agent_output_audio_format` and `user_input_audio_format`. Both support PCM at 8000, 16000, 22050, 24000, 44100 and 48000 Hz, plus `ulaw_8000`. The native client now reads both negotiated formats rather than always assuming 16 kHz input. The provider's initiation, contextual update, audio, transcript, interruption and ping/pong protocol is retained.[1]

The Anakin subtask verified the Search API: `POST https://api.anakin.io/v1/search`, `X-API-Key`, and a JSON body containing `prompt` and `limit`. The documented response is an ID with `results[]` containing source title/snippet/URL and optional dates. This is a search/scraping request, not a continuous market tick stream; UI prices require a successful returned source quote and an explicit capture timestamp. No catalog selling price may be substituted for an unavailable market quote.[2] [3]

## References

[1]: https://elevenlabs.io/docs/eleven-agents/api-reference/eleven-agents/websocket "Official ElevenLabs Agent WebSockets and negotiated audio formats"
[2]: https://anakin.io/docs/api-reference "Official Anakin API reference"
[3]: https://anakin.io/docs/api-reference/search/search "Official Anakin Search endpoint"
