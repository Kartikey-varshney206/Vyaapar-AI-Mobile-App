"""Application-owned transport readiness. No phone calls or business writes."""
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from .collection_transport import PublicGatewayTransport

RUNTIME_FILE = "collection_tool_runtime.json"


def valid_origin(url):
    try:
        p = urlsplit(url)
        return bool(p.scheme == "https" and p.hostname and not
                    (p.username or p.password or p.path or p.query or p.fragment))
    except ValueError:
        return False


def runtime_config(cfg, state_dir):
    """Only transport values may change without restarting or losing sessions."""
    path = Path(state_dir) / RUNTIME_FILE
    values = {}
    if path.exists():
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            values = {"COLLECTION_TOOLS_PUBLIC_URL": state.get("url", ""),
                      "ELEVENLABS_COLLECTION_TOOLS_READY": "true" if state.get("ready") is True else "false"}
        except (ValueError, OSError):
            values = {"ELEVENLABS_COLLECTION_TOOLS_READY": "false"}
    return lambda name, default="": values[name] if name in values else cfg(name, default)


def write_runtime(state_dir, url, ready, reason):
    """Atomic, credential-free status; managed by this application's launcher."""
    state_dir = Path(state_dir)
    state_dir.mkdir(exist_ok=True)
    value = {"url": url, "ready": bool(ready), "reason": reason,
             "updated_at": datetime.now(timezone.utc).isoformat()}
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=state_dir, delete=False) as f:
        json.dump(value, f, indent=2)
        temporary = f.name
    try:
        for attempt in range(50):
            try:
                os.replace(temporary, state_dir / RUNTIME_FILE)
                break
            except PermissionError:
                if attempt == 49:
                    raise
                time.sleep(0.1)
    finally:
        try:
            if os.path.exists(temporary):
                os.unlink(temporary)
        except OSError:
            pass  # An ignored, credential-free temp file is safer than masking the error.
    return value


def wait_for_scoped_gateway(url, client, attempts=30, pause_seconds=2, sleeper=time.sleep):
    """Finite bootstrap wait for DNS/edge registration; never used per call."""
    if not valid_origin(url):
        raise ValueError("Expected a credential-free HTTPS origin")
    last = "not checked"
    for attempt in range(attempts):
        try:
            main = client.get(url + "/api/health")
            if main.status_code != 404:
                raise RuntimeError("Main API must not be exposed; HTTP " + str(main.status_code))
            for name, body in (("get_collection_context", {"customer_id": "probe", "invoice_id": "probe"}),
                               ("record_collection_outcome", {"customer_id": "probe", "invoice_id": "probe", "outcome": "CALLBACK_REQUESTED"})):
                r = client.post(url + "/api/collection-tools/" + name, json=body)
                if r.status_code != 401 or r.json().get("detail") != "Invalid Collection tool credentials":
                    raise RuntimeError("Scoped tool auth is not ready; HTTP " + str(r.status_code))
            return True
        except (httpx.HTTPError, RuntimeError, ValueError, AttributeError) as error:
            last = type(error).__name__
        if attempt + 1 < attempts:
            sleeper(pause_seconds)
    raise RuntimeError("Scoped public gateway did not become ready within the bounded startup checks (" + last + ")")


def probe(cfg, transport=None):
    """A 401 JSON from main proves public routing AND loopback backend reachability.

    No secret headers or genuine IDs are sent. There is no successful-result cache:
    every new Collection call checks again. This does not prove future uptime or
    an ElevenLabs server's network path; functional auth is checked at setup.
    """
    started = time.monotonic()
    url = cfg("COLLECTION_TOOLS_PUBLIC_URL").rstrip("/")
    result = {"available": False, "checked_at": datetime.now(timezone.utc).isoformat(),
              "reason": "Invalid Collection HTTPS origin"}
    if valid_origin(url):
        try:
            with httpx.Client(timeout=4, follow_redirects=False, transport=transport or PublicGatewayTransport()) as client:
                r = client.post(url + "/api/collection-tools/get_collection_context",
                                json={"customer_id": "CONNECTIVITY-PROBE", "invoice_id": "CONNECTIVITY-PROBE"})
                result["http_status"] = r.status_code
                try:
                    detail = r.json().get("detail")
                except (ValueError, AttributeError):
                    detail = None
                result["available"] = r.status_code == 401 and detail == "Invalid Collection tool credentials"
                result["reason"] = "Scoped public gateway and backend reachable" if result["available"] else "Collection tool gateway is unavailable or returned an unexpected response"
        except httpx.HTTPError as error:
            result["reason"] = "Collection tool gateway unreachable (" + type(error).__name__ + ")"
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    return result
