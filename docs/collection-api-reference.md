# Collection provider contract

Checked against the official ElevenLabs API reference on 1 December 2026. Collections uses `POST /v1/convai/twilio/outbound-call` with `xi-api-key`, `agent_id`, `agent_phone_number_id`, `to_number`, and `conversation_initiation_client_data.dynamic_variables`. HTTP success alone is insufficient: the JSON `success` must be true. Store `conversation_id` and `callSid` separately.[1]

Poll `GET /v1/convai/conversations/{conversation_id}`. Conversation status maps `initiated` to queued, `in-progress` to in progress, `processing` to processing, `done` to completed, and `failed` to failed. A completed conversation is not proof of payment or a successful collection. Transcript text comes from `transcript[].message`, with each turn's `role`. Metadata provides duration and optional telephony information. Analysis has `call_successful`, `transcript_summary`, and data-collection results; these remain provider-reported conversation analysis.[2]

The adapter does not invent a recording URL. `has_audio` indicates retained provider audio; a public recording link is not supplied by this endpoint. Transport failures during submission are marked acceptance-unknown, not safe-to-retry failures.

## References

[1]: https://elevenlabs.io/docs/eleven-agents/api-reference/integrations/twilio/outbound-call "ElevenLabs Twilio outbound call"
[2]: https://elevenlabs.io/docs/eleven-agents/api-reference/conversations/get "ElevenLabs conversation details"
