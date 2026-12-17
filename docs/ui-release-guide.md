# Vyapaar AI 1.2 — native UI update

## Installed build

The new native Kotlin / Jetpack Compose debug APK was USB-installed on the connected Motorola Edge50Pro on **1 December 2026 at 22:00 IST**, preserving the existing login and connection preferences.

- APK: `VyapaarAI-home-voice-market-debug.apk`
- Package: `com.vyapaar.ai`
- Version code: **3**
- Version name: **1.2-home-voice-market**
- Size: **17,885,313 bytes**
- SHA-256: `0e94f83a76b339208935a2839a9f49fa627410da9e43a58d64b5cf84abd5f937`

No website or WebView wrapper was created. No Git commit or push was performed for this UI release.

## What changed

### Lighter visual design and business branding

The app uses a softer sage/mint palette, pale selected navigation states, white cards and a white floating bottom navigation bar. A generated briefcase/upward-chart business mark replaces the plant in the header, login and launcher icon.

### Home microphone

The microphone is beside the Dashboard / Namaste greeting. Tap it and allow microphone permission to connect directly to the **Boss Agent's existing ElevenLabs voice session**. Tap it again to end the session; a later tap starts a fresh conversation. An inline home panel shows connection state, recent conversation turns and errors.

The Boss Agent remains separate from Kartikey / ElevenLabs–Twilio Collections. Native input/output rates are negotiated with ElevenLabs, including supported PCM formats and G.711 mu-law. Cancelling startup, leaving the screen or backgrounding the app stops the voice session. Audio workers are isolated by session generation so an old session cannot send into a new socket.

**Test scope:** compilation and PCM/mu-law unit tests passed; the Boss session API returned the correct separate agent and secure WebSocket URL. The assistant did not activate the microphone or send ambient audio for testing. Live speech recognition, speaker playback, interruption and rapid stop/restart quality still require the owner's hands-on conversation test. The microphone was already active during final checks, so further navigation/reinstallation was avoided.

### Market pulse on Home

Scroll below Sales Analytics to find **Market pulse**. It covers the actual **400 catalog product records**, not only the first page of products. Search names or IDs, filter by category, and use Show more to view the remaining matches. Repeated names remain separate catalog IDs; the source data has not been deduplicated or rewritten.

Each row separates the catalog selling price from an Anakin source quote. Missing quotes say Not available instead of zero or a made-up market price. The source link, source date and fetch time are displayed. Source dates can be old publication/update metadata; fetch time alone does not prove the provider's page is continuously current.

Use a product's refresh icon for one search. **Refresh catalog quotes** asks before searching all catalog records, because this may consume Anakin credits and take time. The backend runs one bounded job at a time, stops on authentication/rate-limit failures or repeated request failures, and shows real progress. Merely viewing, searching or polling the watchlist does not initiate paid Anakin searches.

This is **on-demand scraped/search-based pricing, not a continuous market tick feed**. Quotes are accepted from matching product/quantity context, not unrelated table rows, recommended products, shipping charges or differently sized defaults. Confirm brand, pack, availability and location on the linked source before making a pricing decision. Percentage changes require a prior distinct capture for the same catalog ID and exact source URL. A first capture has no invented percentage change.

**Live validation:** one assistant-requested Anakin search for `PROD025`, Tomato 1kg (Pack of 1), returned 10 source URLs. Conservative attribution retained **8 product-specific quoted prices**; unrelated, ambiguous or unpriced results were excluded. The existing captured response was reparsed during parser fixes without another paid search. A full-catalog refresh was subsequently running through the app, and the native progress/source-quote display was observed. A valid quote is not guaranteed for every product.

### Readable Calls transcripts

Call details now use a larger scrollable native dialog, labelled speaker turns, actual provider timestamps when present, selectable text and a Copy transcript button. Recording links can be opened if the provider returned one. Extracted call details are displayed as readable fields instead of one compressed JSON string.

The backend normalizes actual ElevenLabs/Bolna structured or labelled transcripts without rewriting spoken words or assigning an invented speaker to unlabelled text. Original provider transcripts remain stored unchanged. Missing transcripts have explicit empty states. A completed conversation is not payment verification.

### Editable Profile and connection

Profile includes editable name, email and business name, plus backend URL and default test-call number. **Save details** stores local hackathon profile preferences only; it does not update Databricks or a real authenticated account. **Save & test connection** validates the URL/phone and checks backend health, with loading, success and error states.

The phone's existing saved URL, `http://192.0.2.10:8000/`, was preserved and returned HTTP 200 / valid Vyapaar health from the phone after the main restart. This is the current working saved address, not an automatic discovery mechanism. After a network change, run `backend/show_backend_connections.bat` and select the matching current laptop URL in Profile. Wi-Fi, phone hotspot, Windows Mobile Hotspot, Ethernet and USB tethering still use the same all-interface backend.

### Call-sheet cleanup

The long synthetic-phone/historical-demo paragraph was removed from the native call sheet. Existing recipient validation, do-not-dial protection, opt-out checks and explicit Confirm & call action remain unchanged. If calling is unavailable, a concise configuration/connectivity message is shown.

## Verified checks

| Check | Result |
| --- | --- |
| Backend unit/regression suite | **86 tests passed** |
| Native audio conversion tests | **5 tests passed** |
| Native backend URL validation tests | **6 tests passed** |
| PowerShell network-selection checks | **8 checks passed** |
| Gradle `testDebugUnitTest` and `assembleDebug` | **BUILD SUCCESSFUL** using existing Android Studio JBR and D-drive SDK/Gradle cache |
| USB APK installation | **Success**, version 3 verified on the phone |
| Native Home / Market visual checks | Passed; microphone placement, lighter palette, branding and real market progress displayed |
| Catalog / market filtering API | All 400 actual IDs preserved; search expectations derived from actual catalog records |
| Calls API | All 8 existing calls returned formatted transcript fields; a completed call exposed 4 readable speaker turns |
| Collection data | 250 pending records; historical source date **2025-06-01** preserved |
| Collection readiness | Fresh scoped HTTPS reachability and read-only call preview passed after main-only restart |
| Tool authentication | Unauthenticated request rejected with HTTP 401 |
| Invalid market product | HTTP 404, without an Anakin request |
| Phone-to-backend connection | HTTP 200, valid Vyapaar health via saved URL |

Profile and call-detail UI code compiled successfully and their backend contracts/validation were checked. Dedicated hands-on phone interaction with those two screens was not completed after microphone use became active. No new real phone call or fabricated Collection outcome was created by the assistant's UI tests.

The main API was restarted to load the new routes. The existing Collection supervisor, loopback gateway, Cloudflare tunnel, dynamic runtime credentials/readiness and source datasets were retained. The current business source remains the existing labelled **local-aligned-dataset** fallback, not a newly verified Databricks connection. Databricks warehouse/schema configuration was not changed.

## Re-run checks

From the repository root, with the existing Android Studio JBR and `GRADLE_USER_HOME=D:\AndroidStudio\.gradle`:

```powershell
.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug
```

From `backend/`:

```powershell
python -B -m unittest discover -s tests -v
python -B scripts/verify_ui_api.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests/test_backend_network.ps1
python -B scripts/verify_phone_backend.py --host <current-laptop-IP> --port 8000 --serial ZD222MS68W
```

`verify_ui_api.py` performs read-only calls/Collection preview checks and an invalid-product rejection test; it does not submit a real phone call, successful Anakin refresh or Collection outcome. If Anakin has no cached product quote yet, its quoted-product assertions require first fetching the selected product intentionally.

Evidence is saved under ignored `backend/state/ui-android-build.log`, `ui-backend-tests.log`, `ui-network-tests.log` and `ui-api-smoke.json`. Native screenshots are in `docs/ui-smoke/dashboard.png` and `market.png`.

Official Anakin and ElevenLabs protocol references are recorded in `docs/ui-update-api-notes.md` and `docs/anakin-market-watch-integration.md`. Keep private API keys in ignored backend configuration; none are embedded in the APK. This remains a LAN hackathon app with dummy login, not production authentication.
