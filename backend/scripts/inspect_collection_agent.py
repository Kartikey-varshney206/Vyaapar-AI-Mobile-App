"""Read-only audit of one Collection agent and its tools. No calls or modifications."""
import concurrent.futures
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from app.main import CFG, COLLECTION_AGENT, STATE
from app.elevenlabs_collection import key

BASE = "https://api.elevenlabs.io/v1/convai"
HEADERS = {"xi-api-key": key(CFG)}
r = httpx.get(f"{BASE}/agents/{COLLECTION_AGENT['id']}", headers=HEADERS, timeout=20)
r.raise_for_status()
agent = r.json()
config = agent.get("conversation_config", {})
prompt = config.get("agent", {}).get("prompt", {})
# Full backup remains private under ignored backend runtime state.
(STATE / "collection_agent_readonly_backup.json").write_text(json.dumps(agent, indent=2), encoding="utf-8")
ids = prompt.get("tool_ids") or []


def inspect_tool(tid):
    try:
        response = httpx.get(f"{BASE}/tools/{tid}", headers=HEADERS, timeout=20)
        if response.status_code != 200:
            return {"id": tid, "http_status": response.status_code}
        body = response.json()
        tool = body.get("tool_config", {})
        api = tool.get("api_schema") or {}
        url = urlsplit(api.get("url", ""))
        schema = api.get("request_body_schema") or tool.get("parameters") or {}
        return {"id": tid, "type": tool.get("type"), "name": tool.get("name"),
                "description": tool.get("description"), "endpoint_host": url.hostname, "endpoint_path": url.path,
                "method": api.get("method"), "required_body_fields": schema.get("required"),
                "body_field_names": list((schema.get("properties") or {}).keys()),
                "header_names_only": list((api.get("request_headers") or {}).keys()),
                "mcp_server_name": tool.get("mcp_server_name"), "mcp_tool_name": tool.get("mcp_tool_name"),
                "mock_response_count": len(body.get("response_mocks") or [])}
    except (httpx.HTTPError, ValueError, TypeError):
        return {"id": tid, "error": "Read-only tool lookup unavailable"}


with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    tools = list(pool.map(inspect_tool, ids))
text = prompt.get("prompt") or ""
result = {"agent_id": COLLECTION_AGENT["id"], "agent_name": agent.get("name"),
          "first_message": config.get("agent", {}).get("first_message"),
          "prompt_dynamic_variables": sorted(set(re.findall(r"{{\s*([\w]+)\s*}}", text))),
          "prompt_mentions_get_collection_context": "get_collection_context" in text,
          "prompt_mentions_record_collection_outcome": "record_collection_outcome" in text,
          "knowledge_base_references": [{"id": k.get("id"), "name": k.get("name"), "type": k.get("type")} for k in prompt.get("knowledge_base", [])],
          "tools": tools, "calls_placed": 0, "audit_read_only": True}
report_path = STATE.parent.parent / "docs" / "collection-live-agent-audit.json"
report_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(result, indent=2, ensure_ascii=False))
