"""Verify scoped HTTPS/auth/context. No provider call or business outcome is created."""
import argparse
import hashlib
import json
import re
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from app.main import BACKEND, CFG, COLLECTIONS, COLLECTION_TOOLS, STATE, jload, jsave
from app.collection_connectivity import write_runtime
from app.collection_transport import PublicGatewayTransport

p = argparse.ArgumentParser()
p.add_argument("--url", required=True)
p.add_argument("--enable-ready", action="store_true")
a = p.parse_args()
url = a.url.rstrip("/")
parts = urlsplit(url)
if parts.scheme != "https" or not parts.hostname or parts.path or parts.query or parts.fragment or parts.username or parts.password:
    raise SystemExit("Expected a public HTTPS origin")
report = {"checked_at": datetime.now(timezone.utc).isoformat(), "url": url,
          "phone_calls_placed": 0, "customer_outcomes_written": 0, "financial_records_changed": False,
          "test_session": "temporary development connectivity session, not customer identity confirmation"}
admin_url = "http://127.0.0.1:8000/api/admin/collection-connectivity-session"
admin_headers = {"X-Collection-Tool-Key": CFG("COLLECTION_TOOL_API_KEY")}
r = httpx.post(admin_url, headers=admin_headers, timeout=10)
r.raise_for_status()
session = r.json()
assert session["development_probe"] is True
body = {"customer_id": session["customer_id"], "invoice_id": session["invoice_id"]}
invoice = COLLECTIONS.invoices[body["invoice_id"]]
headers = {**admin_headers, "X-Collection-Session": session["token"]}
try:
    # Quick Tunnel DNS/edge registration can take a few seconds after URL creation.
    with httpx.Client(timeout=25, follow_redirects=False, transport=PublicGatewayTransport()) as client:
        r = None
        for attempt in range(18):
            try:
                r = client.get(url + "/api/health")
                if r.status_code == 404:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(3)
        assert r is not None and r.status_code == 404, "Gateway unavailable or main API exposed"
        report["public_main_api_status"] = r.status_code
        for path in ("/docs", "/openapi.json"):
            assert client.get(url + path).status_code == 404
        r = client.post(url + "/api/collection-tools/get_collection_context", json=body)
        assert r.status_code == 401, f"Unauthenticated context status {r.status_code}"
        report["unauthenticated_context_status"] = r.status_code
        r = client.post(url + "/api/collection-tools/record_collection_outcome", json={**body, "outcome": "CALLBACK_REQUESTED"})
        assert r.status_code == 401, f"Unauthenticated outcome status {r.status_code}"
        report["unauthenticated_outcome_status"] = r.status_code
        assert client.post(url + "/api/collection-tools/get_collection_context", content="x" * 8193).status_code == 413
        r = client.post(url + "/api/collection-tools/get_collection_context", json=body, headers=headers)
        assert r.status_code == 403, "Identity/convenience gating failed"
        report["identity_gate_status"] = r.status_code
        r = client.post(url + "/api/collection-tools/get_collection_context", json={**body, "identity_confirmed": True, "convenient_to_speak": True}, headers=headers)
        assert r.status_code == 200, f"Authenticated context status {r.status_code}"
        context = r.json()
        assert context["verified"] is True and context["invoice_id"] == body["invoice_id"] and context["customer_id"] == body["customer_id"]
        assert context["due_date"] == invoice["DueDate"]
        assert context["outstanding_amount"] == invoice["AmountOutstanding"]
        report.update(authenticated_context_status=200, snapshot_values_match=True, snapshot_as_of=COLLECTIONS.as_of)
        # Authenticated outcome route is checked by an intentionally invalid promise.
        # Probe sessions cannot save reports at all, even if valid fields are supplied.
        r = client.post(url + "/api/collection-tools/record_collection_outcome", json={**body, "outcome": "PROMISE_TO_PAY"}, headers=headers)
        assert r.status_code == 422, f"Expected missing-promise validation, got {r.status_code}"
        report["authenticated_outcome_validation_status"] = r.status_code
finally:
    cleanup = httpx.delete(admin_url, headers=headers, timeout=10)
    cleanup.raise_for_status()
    assert cleanup.json()["removed"] is True
    report["test_session_removed"] = True
if a.enable_ready:
    setup = json.loads((STATE / "collection_tool_setup.json").read_text(encoding="utf-8"))
    assert setup["url"] == url and setup["first_message_verified"] and setup["voice_preserved"] and setup["knowledge_base_preserved"] and setup["workflow_coherent"]
    env = BACKEND / ".env"
    text = env.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^ELEVENLABS_COLLECTION_TOOLS_READY=.*$", "ELEVENLABS_COLLECTION_TOOLS_READY=true", text)
    env.write_text(text, encoding="utf-8")
    write_runtime(STATE, url, True, "Collection URLs read back and public auth/context checks passed")
    report["ready_saved_restart_required"] = False
report["actual_elevenlabs_conversation_tested"] = False
(STATE / "collection_https_check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
