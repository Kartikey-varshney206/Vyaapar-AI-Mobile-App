# Collection call repair — 1 December 2026

The dataset was not missing the selected invoice. The verified failures were an obsolete public tool URL and conflicting ElevenLabs workflow instructions. Both have now been repaired at the backend/configuration level. The installed Android app can use the repaired backend without a new APK.

## Confirmed causes

The reported call selected `INV01115` for `CUST0262`. That pair exists in the supplied snapshot. Its original outstanding value is `117952.0` INR; the backend returns the numerically identical `117952.00`. This is formatting, not an edited or invented amount. All ten copied Collection Markdown files remain byte-identical to the supplied originals, and the strict parser validates 8,381 records.

The live tools still pointed at the first SSH hostname, `https://f7c8b01357d642.app.lhr.life`, after the running connector issued a replacement. The old launcher captured the first URL and then waited only for process exit. Both tool requests returned HTTP 502, `no tunnel`, despite healthy local servers and saved readiness=true. The later user call repeatedly failed lookup and outcome logging. Correct runtime IDs and actual identity/convenience flags were present.

The live Verification and Greeting node also instructed the agent to disclose details after identity alone. Its edge moved to Payment Discussion without requiring convenience agreement and successful context verification. That contradicted your root prompt. Same-agent transfers added extra generation: one inspected routing decision took approximately 3.209 seconds before separate reply generation. These findings explain avoidable delay and inconsistent dialogue; they are not a new speech-speed benchmark.

## Implemented repairs

The two live tools now use `https://tools.example.invalid`, exposing only their POST routes through loopback port 8001. The Android/admin/calling API remains on LAN port 8000. Cloudflare provisioning succeeded, but this PC’s normal DNS could not resolve its new hostnames although public DNS could. The application now resolves only issued Cloudflare tunnel names through encrypted DNS, preserves the original HTTP Host/TLS server name, rejects private addresses and keeps certificate verification enabled. No Windows DNS, hosts file, firewall or personal SSH key was changed.

Kartikey now uses one continuous Collection dialogue after an unconditional start. The old nodes contained no distinct business tools/actions; all requested identity, convenience, payment-status, promise, already-paid, dispute, extension/partial request, callback, wrong-person and opt-out branches remain in the reviewed root flow. The exact opening and purpose/convenience question are unchanged. Extra LLM routing edges are absent.

The prompt preserves already-confirmed state across interruptions and prohibits repeated failed lookup/logging loops. A failed lookup must produce a short limitation, no guessed amount/date, one logging attempt if available, and a polite close. A failed tool must never be described as a saved report. Request recording does not approve arrangements or change accounting records. Owned tool response timeouts are 10 seconds; voice/model/turn settings were preserved.

Preview and every new Collection submission now check the actual public gateway. Failure blocks submission before creating a call session or contacting ElevenLabs. There is no automatic redial or Bolna fallback. Transport status updates are dynamic, so hostname refreshes do not restart main or erase sessions. The launcher watches the latest issued URL and retries transient Windows sharing locks on atomic readiness writes.

The LAN backend is running independently of the Collection supervisor. Tunnel failure no longer intentionally stops the other app features. Development verification sessions are created/removed through authenticated LAN-only main administration, keeping session writes serialized. Probe sessions cannot save customer outcomes or remove real-call sessions.

Changed implementation areas are `app/main.py`, `collection_connectivity.py`, `collection_transport.py`, `collection_agent_config.py`, `collection_tools.py`, the Collection launcher/configuration/verification scripts, and regression tests. Android code was not changed.

## Verified results

All **46 mocked regression tests pass**, including the exact failing invoice pair, financial-data preservation, dead-tunnel call blocking, identity/convenience gates, encrypted DNS/TLS routing scope, Windows sharing-lock retries and probe-session isolation. All ten source hashes match the originals.

Live read-back confirms the exact first message, the same two owned tool IDs with new URLs, secret-header references and runtime invoice/customer binding. The workflow has two nodes including start, one unconditional edge and zero LLM-routing edges. Voice, ASR, turn settings, LLM settings, knowledge-base attachments and unrelated utility definitions compare unchanged against the private pre-repair backup. Supplier/Aarav and Ledger/Priya remain on Bolna; Boss retains its separate ElevenLabs identity.

Direct verified-TLS HTTPS tests returned main/docs 404, unauthenticated tools 401, identity/convenience rejection 403, authenticated context 200 with snapshot-matching amount/date, non-writing development outcome rejection 422, and oversized-body rejection 413. The temporary development session was removed. No fabricated customer outcome, opt-out or financial record was saved. Failed older outcomes were not replayed as invented commitments.

The Ethernet backend is online at **`http://192.0.2.10:8000/`**. The real app preview reports `can_call=true`; final fresh gateway checks took approximately 0.7–1.3 seconds. These are preflight timings, not spoken-response latency. Machine-readable evidence is in `collection-repair-verification.json`.

## Your next test

Keep the PC and retained service terminals online. Use the Ethernet URL in the installed app, not the public tool-only URL. Make one intentionally confirmed call to a consenting test recipient. The data remains a historical demo snapshot dated 2025-06-01, not today’s verified debt; dataset phones remain blocked.

No phone call was placed during this repair. Post-repair speech quality, actual ElevenLabs-runtime webhook delivery and carrier performance still need your test. Removing retry loops and extra routing addresses verified causes of delay, but instant/sub-second speech is not established.

Quick Tunnels are temporary development hosting without an uptime guarantee. Their hostname changes on a new tunnel and the URL stops when the connector stops; production needs stable HTTPS hosting.[1] For later independent testing, stop the existing Collection supervisor before using `backend/start_collection_services.bat`. See `collection-https-setup.md` for safe two-terminal startup.

No APK rebuild/reinstall, Git commit or push was performed during this repair. Private keys, rollback configurations, sessions, logs and copied source data remain Git-excluded.

## References

[1]: https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/ "Cloudflare Quick Tunnel development use, hostname changes and uptime limitations"
