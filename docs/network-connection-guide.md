# Vyapaar AI — Wi-Fi, phone hotspot and Ethernet

Updated and checked on 1 December 2026.

## What changed

The main backend listens on **all local interfaces, TCP 8000**. It does not depend on a fixed Ethernet address. The two backend batch launchers now display usable addresses detected from the currently connected adapters. A refresh shortcut shows new addresses without restarting anything.

| Shortcut in `backend/` | Purpose |
| --- | --- |
| `run_backend.bat` | Display current URLs; reuse a healthy main server or start it on `0.0.0.0:8000`. Install requirements only if dependencies are missing. |
| `start_collection_services.bat` | Display current URLs; start/reuse main and start the scoped Collection gateway plus Cloudflare tunnel. Refuse a duplicate gateway. |
| `show_backend_connections.bat` | Refresh current URLs only. Does not start/stop services, reconfigure agents, place calls or change network settings. |

Keep these batch files and their PowerShell helpers together in the existing `backend/` folder. `gradlew.bat` is the standard Android build wrapper, not a backend launcher; it has no fixed laptop server IP and was left unchanged.

**The Android app does not automatically discover the laptop.** Its existing editable connection setting is reused. When the IP changes, enter the newly detected address in **Profile -> Backend URL -> Save & test**, or in the login connection field. The saved URL is persistent, and Retrofit recreates its client when that URL changes. The installed APK may retain the old Ethernet URL until you change it. Native app code was not changed; no new APK is needed for this update.

## Laptop connected to the phone's hotspot

1. Enable the phone's hotspot. Enable mobile data if you need Internet-dependent AI services.
2. Join that hotspot from the laptop's Wi-Fi settings. Wait for a valid IPv4 address; a `169.254.*` address means it has not received a usable address and is omitted by the helper.
3. Double-click `run_backend.bat`, or `start_collection_services.bat` if Collection services are stopped and needed. If services are already running, use `show_backend_connections.bat` instead.
4. Use the URL labelled **[Wi-Fi]** in the phone app. This must be the **laptop's** address, not the phone/hotspot gateway address.
5. Select **Save & test**. If it fails, check the chosen URL plus `api/health` in the phone browser.

No fixed phone-hotspot subnet is assumed. The helper reads the actual adapter address each time.

## Phone connected to the laptop's Windows Mobile Hotspot

Enable Windows Mobile Hotspot and join it from the phone. Run the same connection helper and use the **[Laptop hotspot]** URL. The helper includes Windows' Wi-Fi Direct adapter rather than accidentally discarding it as a virtual machine interface.

At the time of verification, the correct address for this connection was:

```text
http://192.168.137.1:8000/
```

This is an observed current address, not a permanent default. The phone's actual route to that subnet used `wlan0`; a read-only HTTP health request from the USB/ADB-connected phone over that Wi-Fi route returned **HTTP 200**, with Vyapaar health verified. USB provided command control only; the HTTP destination was on the Wi-Fi subnet, not the separate USB-tether subnet.

## Shared Wi-Fi or Ethernet

For shared Wi-Fi, put both devices on the same non-isolated Wi-Fi and use the laptop's printed **[Wi-Fi]** URL. For Ethernet, use **[Ethernet / LAN]** only if the phone's network can route to that Ethernet subnet. Being connected to unrelated Wi-Fi or cellular data does not make a private laptop address reachable.

The observed Ethernet address at verification was `http://192.0.2.10:8000/`. It was healthy from the laptop. Do not treat that address as a fixed setting for future networks.

If several adapters are up, the helper lists them all. Choose the one shared with the phone, not automatically the laptop's default Internet route. VPN, VM, Bluetooth, loopback, APIPA, disconnected and tentative addresses are excluded. Adapter classification does not depend solely on English names such as “Wi-Fi” or “Ethernet”.

## Switching networks while services are running

You normally do **not** need to restart main for a changed local IP: the existing `0.0.0.0` listener accepts connections on new interfaces. Run the refresh shortcut, update the phone URL and select Save & test. Do not launch a second backend or a second Collection gateway.

Collections and other cloud agents need working laptop Internet access. A network change or Internet interruption can temporarily break the public Collection tunnel. Keep its terminal open; if the connector cannot recover, restart the Collection launcher after stopping its old supervisor. Main can remain running. The existing fresh public-gateway checks block new Collection submissions when transport is unavailable; they do not guarantee uninterrupted calls or future uptime. Do not redial an unknown submission without checking provider history.

## Security and connection failures

- The phone uses TCP **8000**. The public Collection gateway remains **loopback-only TCP 8001**, exposing only its two authenticated tool routes. Never put the tool-only HTTPS URL in the app's Backend URL field.
- Never enter `0.0.0.0` or `localhost` on a physical phone. The emulator uses `http://10.0.2.2:8000/`.
- A PC health check does not prove phone reachability. First test from the phone and verify both devices share a reachable subnet.
- Guest/client-isolated Wi-Fi and some hotspot policies can block peer access; use a trusted network that permits it.
- Windows firewall exceptions must cover the current profile (Private/Public). If blocked, use a narrowly scoped inbound rule for the actual backend Python executable, TCP 8000, remote **LocalSubnet**, on the trusted profile. Do not disable the firewall, expose port 8001 to the LAN, or port-forward the dummy-login backend to the Internet. No firewall, DNS, hosts-file or adapter configuration was changed by this update.
- Dependencies need Internet once if missing. Already-installed local dataset features can run without Internet; external agents cannot.

## Verification scope

**Passed:** all 46 existing mocked backend tests plus 5 new phone-response tests (**51 total**); 8 deterministic adapter-selection checks; PowerShell and Python syntax checks; healthy-main reuse without a duplicate listener; live HTTP 200 and valid Vyapaar health from the phone across the laptop's current hotspot Wi-Fi. Main remained `0.0.0.0:8000` (PID 12028); gateway remained `127.0.0.1:8001` (PID 28612) during verification.

**Not live-tested:** disconnecting Ethernet and making the laptop join the phone's hotspot, a separate shared Wi-Fi router, or cold startup of the modified launcher on a stopped backend. Both hotspot directions and DHCP subnet changes were covered with adapter fixtures, not by silently switching your networks. Actual speech/call latency after network changes still needs an intentional consenting test call; none was placed for this task.

From `backend/`, rerun:

```powershell
python -B -m unittest discover -s tests -v
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\test_backend_network.ps1
```

For an optional read-only health test from an ADB-connected phone, replace `CURRENT_LAPTOP_IP` with the helper's address:

```powershell
python -B .\scripts\verify_phone_backend.py --host CURRENT_LAPTOP_IP
```

The repair verifier now defaults to loopback, not a fixed Ethernet IP. To verify a chosen interface from the PC, pass its current URL with `--lan-url`; this still does not establish phone reachability. Financial source files, call outcomes, credentials and unrelated agents were not changed. No new Git commit or push was made.
