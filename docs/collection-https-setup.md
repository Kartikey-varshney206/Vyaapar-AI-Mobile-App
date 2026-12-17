# Temporary HTTPS for Collection tools

The verified tool origin on 1 December 2026 is `https://tools.example.invalid`. The Android app uses the laptop's **current reachable Wi-Fi/hotspot/Ethernet URL on port 8000**, displayed by `backend/show_backend_connections.bat`. Update Profile -> Backend URL -> Save & test when the IP changes; automatic Android discovery has not been added. These are different endpoints: the public HTTPS gateway must not expose the dummy-login/admin/calling API. See [the network guide](network-connection-guide.md).

Port 8001 binds only to loopback and forwards exactly two POST routes: `get_collection_context` and `record_collection_outcome`. Both secret-header/session checks, invoice verification and outcome writes run in the main port-8000 process. Other public routes return 404, and requests over 8 KiB are rejected. No authentication was disabled to make the tunnel work.

## Corrected transport

The previous localhost.run SSH process announced a replacement hostname while remaining alive. The old launcher kept the first URL, producing HTTP 502 `no tunnel` for live tools. The repaired launcher uses the latest announcement and observes hostname changes during operation rather than merely waiting for process exit.

Cloudflare provisioning now succeeds. This PC’s normal resolver could not resolve its new hostnames even when Google’s public DNS returned valid public addresses. `app/collection_transport.py` provides an application-only encrypted DNS lookup for issued `*.trycloudflare.com` names. It sends no credentials or business records to the resolver, rejects private addresses, preserves HTTP Host/TLS SNI, and leaves certificate verification enabled. Other destinations retain their ordinary DNS behavior. It does not change Windows DNS or the hosts file.

The portable official `cloudflared` binary is version 2026.11.2, SHA-256 `555b46c85582461d189cac30d14ad05480d612613801be9f110b8ce08c5b2113`. No installation, PATH update, firewall rule, UAC or Windows service is required.[2]

Quick Tunnels are for development, have no uptime SLA, and use a randomly assigned hostname. Keep the PC, backend, gateway and connector running; this is not permanent hosting.[1]

## Start or restart

Do not start a second Collection launcher while port 8001 is already listening. Current services are retained by Manus; for a later independent test, stop the existing Collection supervisor first, leave/reuse the verified main backend, and double-click `backend/start_collection_services.bat`. Both backend launchers now display detected network addresses. To refresh addresses while services are running, use `backend/show_backend_connections.bat`; it does not restart services or reconfigure tools.

For clear separation in your own terminals, run the main backend from `backend/`:

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then, in another PowerShell window in the same directory:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_collection_services.ps1 -Provider Cloudflare -Configure
```

The launcher starts main only when port 8000 is unused; otherwise it verifies and reuses it. It starts the scoped gateway/connector, waits for actual public route/auth readiness, updates the two saved tool IDs through the ElevenLabs API, repairs Kartikey’s single-dialogue workflow, and performs authenticated HTTPS checks. No call is placed. Readiness is enabled only after these checks succeed.[5]

The older main backend must be restarted once to load the repaired code. Subsequent hostname/readiness updates use ignored `state/collection_tool_runtime.json` and do not require restarting main or erasing call sessions. Other credential/code changes still require an appropriate backend restart.

While running, an issued-hostname change invokes a URL-only configuration refresh and public verification. It preserves the dialogue/voice/model settings. On gateway/tunnel failure, readiness is disabled; the main LAN API is not intentionally stopped. The current Manus-retained main is a separate resident process, so a Collection-supervisor failure does not terminate it. Closing all terminals/Manus or stopping the PC can still stop services.

## Safe verification

```powershell
$url = (Get-Content .\state\collection-tunnel-url.txt -Raw).Trim()
python .\scripts\verify_collection_https.py --url $url --enable-ready
python .\scripts\verify_collection_repair.py --refresh-agent
python -m unittest discover -s tests -v
```

The HTTPS verifier obtains and removes a five-minute development session through authenticated, loopback main-backend administration. All session writes use main’s lock; the verifier no longer independently rewrites shared call-session files. Probe sessions cannot save customer outcomes. Thus successful context routing can be tested without fabricating a payment promise or disturbing a real session. No provider phone call is initiated by these commands.

The fresh pre-call check requires the expected JSON 401 from the public context route, proving the scoped gateway can reach main. It does not prove future uptime or the ElevenLabs server’s own network path. Failed checks block new Collection submissions before a session/call is created; unknown accepted submissions must not be blindly retried.

## Optional SSH fallback

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_collection_services.ps1 -Provider SSH -Configure
```

This uses documented `nokey@localhost.run`, no personal private keys, and the project-local known-hosts file. It is temporary and can rotate its hostname while the process is alive; the corrected launcher watches those announcements. A hostname rotation during a conversation can still break a provider’s cached old tool URL. Prefer the currently working Cloudflare setup; neither free tunnel substitutes for stable production hosting.[3] [4]

Secrets, logs, rollback configurations, sessions and copied Collection data remain excluded from Git. Read `collection-connection-status.md` for current verified status and `collection-repair.md` for the diagnosis. No new Git push was performed.

## References

[1]: https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/ "Cloudflare Quick Tunnel development use and limitations"
[2]: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/ "Official Cloudflare connector downloads"
[3]: https://localhost.run/docs/http-tunnels/ "localhost.run HTTPS tunnel forwarding"
[4]: https://localhost.run/docs/faq/ "localhost.run free no-key mode and changing domains"
[5]: https://elevenlabs.io/docs/eleven-agents/api-reference/tools/update "ElevenLabs webhook tool update API"
