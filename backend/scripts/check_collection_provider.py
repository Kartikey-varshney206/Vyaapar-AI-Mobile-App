"""Read-only ElevenLabs connectivity check. Does not alter agents or place calls."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from app.main import CFG, COLLECTION_AGENT
from app.elevenlabs_collection import blockers, key

result = {"agent_id": COLLECTION_AGENT["id"], "config_blockers": blockers(CFG), "calls_placed": 0, "agent_modified": False}
if not key(CFG):
    result["live_status"] = "missing API key"
else:
    for name, path in (("agent", f"agents/{COLLECTION_AGENT['id']}"), ("phone_numbers", "phone-numbers")):
        try:
            r = httpx.get(f"https://api.elevenlabs.io/v1/convai/{path}", headers={"xi-api-key": key(CFG)}, timeout=20)
            result[name + "_http_status"] = r.status_code
            if r.status_code == 200:
                body = r.json()
                if name == "agent":
                    agent = body.get("conversation_config", {}).get("agent", {})
                    result["agent_name"] = body.get("name")
                    result["first_message"] = agent.get("first_message")
                    result["prompt_retrieved"] = bool(agent.get("prompt", {}).get("prompt"))
                    result["tool_ids"] = agent.get("prompt", {}).get("tool_ids", [])
                else:
                    rows = body if isinstance(body, list) else body.get("phone_numbers", [])
                    result["imported_phone_numbers"] = [{"phone_number_id": p.get("phone_number_id"), "provider": p.get("provider"), "assigned_agent": (p.get("assigned_agent") or {}).get("agent_id")} for p in rows]
        except (httpx.HTTPError, ValueError):
            result[name + "_error"] = "Read-only request failed; no changes made"
print(json.dumps(result, indent=2, ensure_ascii=False))
