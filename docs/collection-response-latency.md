# Reducing Kartikey’s response delay

Baseline read-only checks on 1 December 2026 found that Kartikey uses normal turn eagerness, a 7-second silence timeout, speculative turn processing, low LLM reasoning effort, enabled prompt caching, and `eleven_v3_conversational` speech generation. Soft-timeout fillers are disabled. The LLM configuration reports `gemini-4-hydrogen`. These voice/model/turn settings remained unchanged during the later repair.

In an earlier completed user conversation inspected, one spoken reply recorded 4.959 seconds from silence to first audio. Another recorded 7.597 seconds, including a reported failed LLM-attempt latency of 4.005 seconds. Speech-service first-byte latency for those replies was approximately 0.18 seconds, with turn-silence-before-initiation approximately 0.32–0.35 seconds. These metrics are from one conversation and are not a measured long-run percentile or a promise of achievable latency. A workflow condition tool ran before one spoken reply, and failed Collection tool results were also present.

The first optimization should address model/workflow generation and tool failures, rather than assuming speech synthesis or Android rendering causes the full delay. Turn eagerness can be changed to Eager for faster short exchanges, but it risks interrupting dates, amounts and payment references. The 7-second `turn_timeout` is a silence-follow-up setting, not a fixed delay added after every answer.[1]

A static soft-timeout acknowledgement can reduce perceived silence while the real answer is being generated; it does not reduce the underlying computation. ElevenLabs recommends starting around 3 seconds and avoiding promises such as “one second.”[1]

The general TTS guide recommends real-time models and streaming, but the current voice agent’s measured TTS contribution is small compared with the multi-second generation/retry delay. Do not replace the configured voice or model blindly. Faster models can change voice quality and should be compared using Hindi/Hinglish amounts, dates and references.[2] [3]

## What to change first

**Implemented repair:** Kartikey now uses one continuous Collection dialogue with no extra LLM-conditioned routing edges. The contradictory node instructions were removed while preserving all requested branches. The prompt avoids repeated purpose questions after clear permission and prohibits repeated failed lookup/logging attempts. Both live tool URLs now use the verified Cloudflare gateway, with application-only encrypted DNS for this PC’s resolver limitation. Preview and every new call check the actual public gateway; tool response timeout is 10 seconds. All 46 mocked regression tests pass. See `collection-repair.md` for the full evidence.

Further performance changes below are optional benchmarks, not settings already applied:

1. In Kartikey’s ElevenLabs model settings, compare the current response LLM against a supported low-latency candidate such as GPT-4.1 Mini or Gemini 3.5 Flash-Lite, if available in this workspace. Keep reasoning low/minimal where supported. Do not select deprecated Gemini 2.5 Flash/Flash-Lite: the current documentation schedules their removal for 30 November 2026. Test tool accuracy and Hindi/Hinglish replies before adopting a different model.[4]

2. Compare the repaired single-dialogue flow against the old baseline. The former Verification and Greeting, Payment Discussion, and Call Resolution stages required redundant same-agent transfers. Generating `notify_condition_1_met` took 3.209 seconds before a separate spoken-response generation taking about 1.143 seconds in the old call. Those extra LLM edges are now absent. Identity/convenience checks, wrong-person privacy, opt-out and successful backend verification remain mandatory. Post-repair spoken timing still requires an intentional user test.

3. In Agent settings, try **Turn eagerness: Eager** for short yes/no exchanges. This may help responsiveness, but observed turn-silence-before-initiation was only about 0.32–0.35 seconds, so it will not remove the multi-second generation delays by itself. Leave enough patience for promised dates, amounts and long payment references. Do not treat the 7-second silence timeout as the measured response delay or reduce it to an unsupported fraction of a second.[1]

4. Optionally set **Soft timeout: 3 seconds**, using a short static Hindi acknowledgement such as “Ji…” and leaving LLM-generated filler off. This masks prolonged silence without claiming that an invoice or payment has been verified. It does not make the final answer compute faster. Keep short turns and one question at a time.[1]

5. Preserve the current voice initially. Prompt caching and speculative turns are already enabled, and reasoning effort is already low. Increasing speech speed only makes the spoken sentence shorter; it does not fix the wait before speech starts. RAG is configured with a large retrieval budget, but this conversation’s metadata records zero RAG usage, so RAG is not established as its bottleneck. Retain the ten dataset documents. For later tuning, prefer relevant/Auto retrieval over putting large reference files into every prompt; use the authenticated backend—not knowledge-base text—as the source of invoice amounts.[5]

## Fix the separate tunnel error

The older completed conversation contains a successful `get_collection_context` result, but `record_collection_outcome` failed with **HTTP 502**, raw error **“no tunnel.”** Its execution took approximately 0.145 seconds: this was availability failure, not a slow 20-second backend request. The next model response also recorded approximately 4.005 seconds of failed-attempt latency. The later reported call failed lookup repeatedly against the obsolete SSH hostname. Failed outcomes were not replayed or claimed saved.

The repaired [Collection service launcher](D:/AndroidStudio/AndroidStudioProjects/manaus/backend/start_collection_services.bat) defaults to Cloudflare and tracks the latest issued URL. Current verified HTTPS auth/context checks pass; keep the retained services and PC running. For later independent startup, stop the existing Collection supervisor before using the launcher. Free tunnels still have no uptime guarantee; stable HTTPS is the longer-term fix. No Android code changed, so the installed APK does not need rebuilding.

## How to compare

Change one performance setting at a time and compare several consenting test conversations using the same short identity/convenience answers, a complete payment date/amount, and a long reference. Measure the time from the end of user speech to the first reply audio, plus interruptions and tool failures. A reasonable test goal is approximately 1–2 seconds for simple non-tool replies, not guaranteed instant or sub-second performance. Tool-dependent turns may take longer. Keep model fallback enabled rather than eliminating recovery solely to hide retry latency.[2] [4]

The later repair changed the Collection prompt/workflow and transport, but not the voice, model, ASR, turn eagerness or silence settings. No phone call was placed during the repair, and no fabricated customer outcome or financial record was saved. No post-repair spoken-latency benchmark is available. Keep identity/convenience gating and successful backend verification before payment disclosure; never mask a failed lookup with fabricated amounts.

## References

[1]: https://elevenlabs.io/docs/eleven-agents/customization/conversation-flow "ElevenLabs turn eagerness, silence timeout and soft-timeout behavior"
[2]: https://elevenlabs.io/blog/voice-agent-latency-optimization "ElevenLabs voice-agent pipeline and latency measurement"
[3]: https://elevenlabs.io/docs/eleven-api/guides/how-to/best-practices/latency-optimization "ElevenLabs real-time TTS latency guidance"
[4]: https://elevenlabs.io/docs/eleven-agents/customization/llm "ElevenLabs supported LLMs, reasoning and fallback guidance"
[5]: https://elevenlabs.io/docs/eleven-agents/customization/knowledge-base/rag "ElevenLabs relevant retrieval and document usage modes"
