"""Verify repaired transport and preserved agent settings. Never submit a call."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

backend = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend))
import httpx
from app.main import CFG, COLLECTION_AGENT, COLLECTIONS
from app.elevenlabs_collection import key

parser = argparse.ArgumentParser()
parser.add_argument("--refresh-agent", action="store_true")
parser.add_argument("--lan-url", default="http://127.0.0.1:8000", help="Backend to verify; optionally use the current Wi-Fi/hotspot/Ethernet URL from show_backend_connections.bat. PC checks do not prove phone reachability.")
a = parser.parse_args()
state = backend / "state"
before = json.loads((state / "collection_agent_before_repair.json").read_text(encoding="utf-8"))
if a.refresh_agent:
    r = httpx.get("https://api.elevenlabs.io/v1/convai/agents/" + COLLECTION_AGENT["id"], headers={"xi-api-key": key(CFG)}, timeout=20)
    r.raise_for_status()
    (state / "collection_agent_after_repair.json").write_text(json.dumps(r.json(), indent=2), encoding="utf-8")
after = json.loads((state / "collection_agent_after_repair.json").read_text(encoding="utf-8"))
h = httpx.get(a.lan_url.rstrip("/") + "/api/health", timeout=5).json()
v = httpx.post("http://127.0.0.1:8000/api/calls/preview", json={"purpose": "COLLECTION", "target_id": "INV01115", "phone": "", "confirm": False}, timeout=12).json()
bc, ac = before["conversation_config"], after["conversation_config"]
bp, ap = bc["agent"]["prompt"], ac["agent"]["prompt"]
owned = {"get_collection_context", "record_collection_outcome"}
def tools(prompt):
    result = {}
    for item in prompt.get("tools") or []:
        config = item.get("tool_config", item)
        name = config.get("name") or item.get("id")
        if name not in owned:
            result[name] = item
    return result

def other_prompt_settings(prompt):
    # tools is the provider-expanded definition list: URLs/timeouts deliberately
    # changed for the two owned tools. It is not an independent LLM setting.
    return {k: value for k, value in prompt.items() if k not in ("prompt", "tool_ids", "tools")}

report = {
    "checked_at": datetime.now(timezone.utc).isoformat(),
    "backend_health_ok": h["ok"],
    "tested_backend_url": a.lan_url,
    "collection_config_blockers": h["integrations"]["collection_config_blockers"],
    "preview_can_call": v["can_call"], "tool_connectivity": v.get("tool_connectivity"),
    "voice_preserved": bc["tts"] == ac["tts"],
    "asr_preserved": bc.get("asr") == ac.get("asr"),
    "turn_settings_preserved": bc.get("turn") == ac.get("turn"),
    "knowledge_base_preserved": bp.get("knowledge_base") == ap.get("knowledge_base"),
    "llm_settings_preserved": other_prompt_settings(bp) == other_prompt_settings(ap),
    "unrelated_tools_preserved": tools(bp) == tools(ap),
    "builtin_tool_names": list((ap.get("built_in_tools") or {}).keys()),
    "workflow_nodes": len(after["workflow"]["nodes"]),
    "workflow_edges": len(after["workflow"]["edges"]),
    "workflow_llm_edges": sum(e["forward_condition"]["type"] == "llm" for e in after["workflow"]["edges"].values()),
    "snapshot_valid": COLLECTIONS.report["valid"],
    "original_failing_invoice_pair_matches": COLLECTIONS.invoices["INV01115"]["CustomerID"] == "CUST0262",
    "repair_phone_calls_placed": 0, "financial_records_changed": False,
    "real_voice_after_repair_tested": False,
}
(backend.parent / "docs" / "collection-repair-verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
checks = ("backend_health_ok", "preview_can_call", "voice_preserved", "asr_preserved", "turn_settings_preserved", "knowledge_base_preserved", "llm_settings_preserved", "unrelated_tools_preserved", "snapshot_valid", "original_failing_invoice_pair_matches")
if not all(report[x] for x in checks) or report["workflow_nodes"] != 2 or report["workflow_llm_edges"] != 0:
    raise SystemExit("Repair verification has a failed check; do not claim complete readiness")
