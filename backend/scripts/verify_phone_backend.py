"""Read-only HTTP health test from a USB/ADB phone across its network route; no calls."""
import argparse
import base64
import ipaddress
import json
import shutil
import subprocess
import sys


def parse_response(raw):
    # Some Windows ADB builds expand CRLF to CRCRLF in captured shell output.
    raw = raw.replace(b"\r\r\n", b"\r\n")
    status, _, _ = raw.partition(b"\r\n")
    parts = raw.split(b"\r\n\r\n", 1)
    try:
        health = json.loads(parts[1]) if len(parts) == 2 else {}
        verified = status.startswith(b"HTTP/1.1 200 ") and health.get("ok") is True and bool(health.get("integrations", {}).get("collection_agent"))
    except (ValueError, AttributeError, TypeError):
        verified = False
    return status, verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, type=ipaddress.IPv4Address, help="Laptop IPv4 from the connection helper")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--serial", help="ADB phone serial; otherwise ADB requires exactly one device")
    parser.add_argument("--adb", default=shutil.which("adb") or r"D:\AndroidStudio\Sdk\platform-tools\adb.exe")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    payload = f"GET /api/health HTTP/1.1\r\nHost: {args.host}:{args.port}\r\nConnection: close\r\n\r\n".encode("ascii")
    # Decode on Android: avoids Windows/ADB stdin newline conversion corrupting CRLF.
    encoded = base64.b64encode(payload).decode("ascii")
    # Android netcat can close at input EOF before returning the peer's response.
    command = f"(echo {encoded} | toybox base64 -d; sleep 6) | toybox nc -w 6 {args.host} {args.port}"
    adb = [args.adb] + (["-s", args.serial] if args.serial else [])
    try:
        result = subprocess.run(adb + ["shell", "-T", command], capture_output=True, timeout=12, check=False)
        status, ok = parse_response(result.stdout)
        print("Phone HTTP:", status.decode("ascii", errors="replace") or "no response")
        print("Vyapaar health verified:", ok)
        if result.stderr:
            print("ADB diagnostic:", result.stderr.decode(errors="replace").strip()[:300])
        return 0 if ok else 1
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        print("Phone health check failed:", str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
