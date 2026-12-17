# Vyapaar AI v1.3 — restored greens, animated launch and Ledger voice entries

Released/build-tested on 1 December 2026. Native Kotlin, Jetpack Compose and Material 3; existing Python/FastAPI backend. No website, WebView wrapper or replacement agent technology was introduced.

## Backup first

All previous working source was pushed before feature changes to `Kartikey-varshney206/Manus-AI`, main commit `ad345e757d596446dbef264560f8b6d6879056de`. The previous APK is backed up at [v1.2-home-voice-market](https://github.com/Kartikey-varshney206/Manus-AI/releases/tag/v1.2-home-voice-market). Secrets, private call/runtime records and original private Collection snapshot files were excluded.

## Installed APK

- File: `VyapaarAI-splash-ledger-debug.apk`
- Package: `com.vyapaar.ai`
- Version: `1.3-splash-ledger`, version code **4**
- Size: **17,919,221 bytes**
- SHA-256: `53b746e652a55123fd2e91122f248fe187721cfb9408ce4a685e9369129f055e`
- USB installation: succeeded on the connected Motorola. Saved login and backend preferences were compared before/after and remained byte-for-byte identical.
- Phone network check: HTTP 200 and valid Vyapaar health at `http://192.0.2.10:8000/`. This is the current reachable address, not automatic network discovery.

## What changed

The original forest/lime green family is restored: header forest `#1E4D1F`, dark forest `#173D18`, primary `#2E7D32`, lime `#A8E063`. The current white floating navbar layout is retained with its own slightly darker mint selection `#C1E4CE` and green accent `#286B50`, independent of global lime.

Launching the app shows the business logo with native spring-scale/tilt, fade and halo motion for roughly 1.2 seconds. Android 12+ platform launch colors match the native splash. Launcher re-entry can replay it; normal permission/resume events do not trigger it. It does not start the microphone or any paid API operation.

Ledger adds **New entries / Needs review** for explicit user-stated receivables from the Home Boss mic, AI Advisor voice/chat and completed Priya/Bolna caller transcripts. Notes retain person, amount, original words, source and timestamp. They are separate from the original Books summary and can be dismissed. An Add statement dialog is a fallback. Replay IDs avoid duplicate callbacks, and the page refreshes while visible.

## How to test the voice feature

1. Keep the laptop/backend online and the phone on a network that reaches its saved backend URL.
2. Open Home and tap the mic next to Namaste, or AI Advisor → Voice.
3. Give one complete statement with an actual name and rupee amount. A syntax example is `Rahul owes me 5000 rupees`—this example was not inserted into your live data.
4. A successful backend save shows a native New Ledger entry notice. Stop voice and open Agents → Ledger; the note appears under New entries as Needs review.
5. If parsing is unclear, use Ledger → Add statement. Questions, hypothetical debts, unclear pronouns and unsupported amounts must not create entries.

Priya remains on Bolna. Completed actual caller-role transcripts are parsed when call status/Ledger is refreshed; assistant-origin and unknown-speaker text are excluded. The Boss and Collection agents remain separate ElevenLabs identities. Collection remains ElevenLabs–Twilio; Supplier remains Aarav/Bolna.

A note means you stated a receivable. It is **not** verified debt, a new posted invoice or an automatic balance update. Original datasets, Collection snapshot and Databricks records remain unchanged. See [implementation details](ledger-voice-integration.md).

## Verification completed

- **104 backend tests passed**, using a runner that directs new Ledger state only to temporary development fixtures.
- **15 native unit tests passed**, including transcript role/event guards, stable source IDs, model compatibility, existing voice encoding and URL tests.
- **8 network-selection regressions passed**, without changing network settings or services.
- `:app:testDebugUnitTest :app:assembleDebug` completed successfully with the existing D-drive SDK/Gradle cache and Android Studio JBR.
- Installed package/version and preserved preferences verified through ADB.
- Phone → backend HTTP health verified.
- Live Ledger API includes new-entry fields; a non-financial “Hello” input was rejected. Before/after original book totals and new-entry count were unchanged. No fabricated production debt was inserted.
- The stopped Collection supervisor/gateway was restored using its existing launcher. Saved readiness reports tool URLs were read back and public authorization/context checks passed. Fresh checks still gate each new Collection call; future tunnel uptime is not guaranteed.

### Remaining manual check

The phone was initially locked during launch screenshots. After the owner unlocked it, the Motorola USB debugging connection was no longer detected. The installed animation and Ledger layout therefore await visual confirmation after USB reconnection. Actual microphone audio and a new paid Priya/Collection call were not initiated by the assistant. Final live spoken-entry/audio testing remains an owner test, not a claimed completed call.

The earlier owner-triggered full-catalog Anakin job reported BLOCKED at 295/400 with two errors when checked. Existing cached quotes were retained; this update did not restart a paid 400-item search or manufacture missing prices.

## Running locally

Use the existing `backend/run_backend.bat` for main API, or `backend/start_collection_services.bat` for the scoped Collection gateway. Keep those terminals and the laptop online. Main listens on all interfaces; after Wi-Fi/hotspot/Ethernet changes, run `backend/show_backend_connections.bat` and update Profile → Backend URL if needed.

Private credentials stay in ignored backend configuration. User-stated Ledger JSON and call data remain local/ignored. This APK uses the previously requested dummy hackathon login; do not expose the main API publicly as a production service.
