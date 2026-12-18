# Vyapaar AI web deployment

The browser app serves its assets and its role-protected API from the same HTTPS origin. Its desktop viewport uses the Motorola test phone’s 1220 × 2712 proportions. On phones, the browser app uses the available screen width.

## Run the web service

Build from the workspace root on an always-on Linux container host. The image includes the Python runtime, web assets, bundled business datasets, and OCR for English and Hindi. Keep the image or source repository private because it includes the bundled datasets.

```sh
docker build -t vyapaar-web .
docker run --name vyapaar-web --restart unless-stopped \
  --env-file /path/to/vyapaar-host.env \
  --mount type=volume,source=vyapaar-state,target=/app/backend/state \
  --publish 127.0.0.1:8080:8080 \
  --detach vyapaar-web
```

Point the host’s HTTPS proxy at port 8080. Use one application instance with the persistent volume. SQLite accounts and Khata entries share that volume with order, call, and export state. Set provider credentials, a fresh owner password hash, and the Khata access token using host secrets. Back up the volume and verify restore before importing existing business records.

## Cloudflare

The temporary web preview forwards to the authenticated Clover web listener on port 8010. The Android listener and the scoped Collection gateway have separate routes. A Quick Tunnel address can change and depends on the origin remaining online. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

For an always-on release using the application’s existing SQLite and file storage, put the web backend on a persistent Linux host and connect Cloudflare Tunnel to it. Use a stable domain for the web hostname and a separate hostname for the scoped Collection gateway. Running the application entirely on Cloudflare Containers would first require moving writable data off the container’s ephemeral filesystem and verifying that order, Khata, and call state survive restarts. [Cloudflare Tunnel setup](https://developers.cloudflare.com/tunnel/get-started/) · [Cloudflare Containers storage](https://developers.cloudflare.com/containers/faq/)

## Connect the Collection tools

The web service needs a Collection gateway backed by the same call-session and outcome state. On a self-managed host, run `app.main:collection_tool_app` as a separate listener accessible only through its own public HTTPS hostname. Both processes must use the same state directory and tool key. Update the two ElevenLabs webhook URLs and verify both from the hosted environment before enabling Collection calling there. Route only the two webhook paths through that hostname. Keep the Android API on its existing listener until a separate Android migration is tested and approved.

## Release checks

- Compare the browser dashboard, navigation, supplier directory, sign-in and call confirmation screens with the installed Android APK at the same usable viewport width.
- Complete supplier invitation, sign-in, profile save and order acceptance using test accounts. Verify owner-only routes reject supplier sessions.
- Check catalog price refresh, Khata camera upload and search, voice permissions, ledger, and exports on the hosted origin.
- Verify Collection gateway authentication and place one consenting test call once the hosted environment is ready.
