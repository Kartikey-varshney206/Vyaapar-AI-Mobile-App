# Vyapaar AI — debug APK test guide

## Android with owner and supplier accounts

Double-click [StartVyapaar.bat](StartVyapaar.bat) in the repository root to start Android, the Clover web preview, and the separate Collection gateway. Paste the **Backend URL** for the network your phone shares with the laptop into **Profile → Backend URL → Save & test**. Use the printed **Public web preview** link in a browser. The launcher reuses healthy services, reports each service's status, and leaves them running in the background while the laptop stays online. Rerun it when you need the current addresses.

For Android without the public previews, use `StartAndroidBackend.bat`. Its window hosts the Android process. If an older demo backend occupies port 8000, close its launcher before starting Android.

Use **SME Owner** for the Clover Enterprise account. Existing and new suppliers sign in after the owner generates a one-time invitation. Use **Dry run** in the Android Advisor to exercise the Master Agent without placing calls, searching Anakin, or saving a draft ledger entry.

To verify role boundaries and agent call routing without dialing, run `python -B backend/scripts/check_android_workflows.py` from the repository root. It uses fixture recipients, simulated provider replies and temporary local state.

## Latest native UI build — 1 December 2026

`VyapaarAI-live-excel-debug.apk` (version code 5, `1.4-live-excel`) adds **Home → Excel Files**, automatically maintained collection/supplier/pricing XLSX reports and offline phone copies. Use the [v1.4 Excel release guide](docs/live-excel-release-guide.md) for usage, update conditions and final verification results. The original green UI, splash and Ledger feature are retained. Earlier build evidence follows below.

`VyapaarAI-splash-ledger-debug.apk` (version code 4, `1.3-splash-ledger`) was the previous build, USB-installed with saved login and backend settings byte-for-byte preserved. It restored the original deep green UI while retaining the white/mint floating navbar with a slightly darker selection, added a native animated business-logo launch splash, and displayed actual user-stated receivable notes under Ledger **New entries / Needs review**. The home Boss microphone, Anakin Market pulse, formatted transcripts, editable Profile and existing call validation remain.

**104 backend tests and 15 native tests passed; the APK build succeeded.** Ledger tests use temporary development fixtures only, verify source replay protection and unchanged book balances, and exclude agent/unknown-speaker text. Real voice audio was not activated by the assistant. See [v1.3 release guide](docs/splash-ledger-release-guide.md) for usage and limits; the older UI/network evidence below describes preceding updates.

## Start the backend

Double-click `backend/run_backend.bat`. It displays the laptop's current Wi-Fi/hotspot/Ethernet URLs, reuses an already healthy Vyapaar server on port 8000, and otherwise starts the main API on `0.0.0.0:8000`. Existing installations do not run pip on every startup; missing dependencies require a one-time Internet-connected installation.

For Collections with public HTTPS tools, use `backend/start_collection_services.bat`. Do not start a second Collection launcher while port 8001 is already listening. It starts/reuses main, opens the **scoped Cloudflare** gateway/tunnel, configures the two Collection tools and reviewed dialogue, then verifies HTTPS. Runtime URL/readiness updates do not restart main. No call is placed. Keep the terminal and PC online; the temporary hostname can change. See `docs/collection-https-setup.md`.

To refresh addresses after changing networks without restarting anything, double-click **`backend/show_backend_connections.bat`**. Main already listens on all interfaces; a new local IP alone does not require a restart. Keep all launcher/helper files together in `backend/`.

Manual main startup is still supported from `backend/`:

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Do not start another server if port 8000 is occupied. Check `http://127.0.0.1:8000/api/health`. All private credentials remain in ignored `backend/.env`; none ship in the APK.

## Install and connect

Install `VyapaarAI-live-excel-debug.apk`, or use:

```powershell
adb install -r VyapaarAI-live-excel-debug.apk
```

Enter any name and email for the hackathon login. **Use the current address printed by the launcher for the network shared with the phone**, then set **Profile -> Backend URL -> Save & test**, or use the login connection field. The installed APK may retain an old default/saved Ethernet URL; do not assume it follows the laptop onto a new subnet. Automatic discovery was not added. The existing app stores the new URL and recreates its Retrofit client when it changes; no APK rebuild is required for this launcher-only update.

- Laptop joins the phone's hotspot: select the printed **Wi-Fi** URL, not the phone's gateway IP.
- Phone joins Windows Mobile Hotspot on the laptop: select the printed **Laptop hotspot** URL.
- Both devices join the same Wi-Fi: select the laptop's **Wi-Fi** URL.
- Laptop uses Ethernet: use its printed **Ethernet / LAN** URL only if the phone can route to that network.

For an emulator, use `http://10.0.2.2:8000/`. On a physical phone, do not enter `localhost`, `0.0.0.0` or the public Collection tool URL.

If the phone times out, open the chosen URL plus `api/health` in the phone's browser. A PC-only health check does not prove phone reachability. Guest/client-isolated Wi-Fi or an unrelated cellular network may not reach the laptop. Windows firewall rules must apply to the current network profile; do not disable the firewall or publicly expose the dummy-login API. See `docs/network-connection-guide.md` for steps and tested limitations.

## What to verify without making calls

Open Collections. The heading should show **Kartikey · ElevenLabs–Twilio**. All invoices should show 250 pending; the Overdue filter should show 144. The Collection source date must be **2025-06-01**, not today. Total outstanding is ₹4,33,16,203.22. Generated historical calls and supplied promises must be separate from live provider calls. Dashboard and Boss answers use the same Collection balance with the separate snapshot label.

Supplier screens should still show Aarav/Bolna. Ledger still shows Priya/Bolna. AI Advisor voice uses the Boss Agent's separate ElevenLabs ID. Price and Growth workflows are unchanged.

Opening the Collection call sheet is read-only. It previews Kartikey's contact and selected IDs, not an unverified amount. The key/imported Twilio phone ID, two live authenticated tools and temporary HTTPS URL were configured and HTTP-tested. Fresh public-gateway verification is required in preview and before each new outbound submission. This does not verify live speech or phone delivery. Widget previews lack a backend-created call session. Never substitute the tool-only HTTPS URL for the Android server URL.

Only press Confirm & call when intentionally placing a real call to your own consenting test number. Dataset numbers are synthetic and blocked. A completed conversation is not payment verification. Submission-unknown means check provider history before redialling.

## Automated evidence

From `backend/`:

```powershell
python -B scripts/run_backend_tests.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\test_backend_network.ps1
```

All **46 original mocked backend tests plus 5 new phone-response tests (51 total)** and **8 network selection checks** passed on 1 December 2026. Network checks cover both hotspot directions, Ethernet, changed DHCP subnets, localized adapter aliases, invalid/APIPA addresses, VPN/VM exclusion and profile reporting. Live HTTP health from the phone across the laptop's current Windows Mobile Hotspot also passed (HTTP 200, valid Vyapaar response). The opposite direction, laptop joining the phone's hotspot with Ethernet disconnected, was covered by fixtures but not switched/tested live. The main launcher's existing-server reuse branch and syntax checks passed; the active main/gateway listener PIDs were unchanged. Cold startup of the modified launcher on a stopped backend was not exercised while these services were retained.

Direct public HTTPS tests previously passed with a labelled temporary development session removed after testing; those were not actual ElevenLabs conversation-runtime tool invocations. No new real call or fabricated outcome was created for network testing. The APK was built and USB-installed previously; native app code was not changed for this update.

Read `docs/collection-migration.md` for server-tool headers and deployment scope. Never expose the entire dummy-login backend publicly. Rotate credentials previously shared in chat before production use.
