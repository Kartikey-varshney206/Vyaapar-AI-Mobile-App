"""Configure Collection tools for the current scoped HTTPS URL. Never place calls."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from app.main import CFG, COLLECTION_AGENT, BACKEND, ROOT, STATE
from app.elevenlabs_collection import key
from app.collection_agent_config import coherent_workflow
from app.collection_connectivity import write_runtime, wait_for_scoped_gateway
from app.collection_transport import PublicGatewayTransport

parser = argparse.ArgumentParser()
parser.add_argument("--url", required=True)
parser.add_argument("--url-only", action="store_true", help="Refresh the two tool URLs only; preserve the running dialogue configuration")
parser.add_argument("--refresh-tool-secret", action="store_true",
                    help="Create a dedicated Collection secret if the backend tool key has changed")
args = parser.parse_args()
url = args.url.rstrip("/")
parts = urlsplit(url)
if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or parts.path:
    raise SystemExit("Expected an HTTPS origin, without credentials/path/query")
with httpx.Client(timeout=8, follow_redirects=False, transport=PublicGatewayTransport()) as public:
    wait_for_scoped_gateway(url, public)
BASE = "https://api.elevenlabs.io/v1/convai"
headers = {"xi-api-key": key(CFG)}
state_file = STATE / "collection_tool_setup.json"
state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {"tools": {}}
if args.url_only and not state.get("workflow_coherent"):
    raise SystemExit("Complete the Collection workflow repair before transport-only refreshes")
write_runtime(STATE, url, False, "Collection tool configuration in progress")


def save():
    state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")


def request(method, path, payload=None):
    r = httpx.request(method, BASE + path, headers=headers, json=payload, timeout=30)
    if r.status_code >= 400:
        # Never print a response that could echo a secret header value.
        try:
            detail = r.json().get("detail")
            if isinstance(detail, dict) and re.fullmatch(r"[a-z_]{1,48}", str(detail.get("status", ""))):
                explanation = detail["status"]
            else:
                explanation = "Check API key permissions and request schema"
        except ValueError:
            explanation = "Non-JSON provider error"
        raise RuntimeError(f"ElevenLabs {method} {path}: HTTP {r.status_code}; {explanation}")
    return r.json()


agent = request("GET", "/agents/" + COLLECTION_AGENT["id"])
backup = STATE / "collection_agent_before_tool_setup.json"
if not backup.exists():
    backup.write_text(json.dumps(agent, indent=2), encoding="utf-8")
if not args.url_only:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    (STATE / ("collection_agent_backup_" + timestamp + ".json")).write_text(json.dumps(agent, indent=2), encoding="utf-8")
tool_key = CFG("COLLECTION_TOOL_API_KEY")
if len(tool_key) < 32:
    raise SystemExit("Backend Collection tool key missing/too short")
key_fingerprint = hashlib.sha256(tool_key.encode()).hexdigest()
if not state.get("secret_id") or (args.refresh_tool_secret and state.get("tool_key_fingerprint") != key_fingerprint):
    secret = request("POST", "/secrets", {"type": "new", "name": "Vyapaar Collection Tool Auth", "value": tool_key})
    state.update(secret_id=secret["secret_id"], tool_key_fingerprint=key_fingerprint)
    save()

ids = {"customer_id": {"type": "string", "dynamic_variable": "customer_id"},
       "invoice_id": {"type": "string", "dynamic_variable": "invoice_id"}}
context = {**ids,
    "identity_confirmed": {"type": "boolean", "description": "True only after the intended person actually confirms identity; otherwise do not call this tool."},
    "convenient_to_speak": {"type": "boolean", "description": "True only after the intended person actually agrees it is convenient to speak."}}
outcomes = ["WRONG_PERSON", "THIRD_PARTY", "CALLBACK_REQUESTED", "OPT_OUT", "CONTEXT_UNAVAILABLE", "NO_PENDING_BALANCE", "PROMISE_TO_PAY", "REPORTED_PAID", "DISPUTED", "EXTENSION_REQUESTED", "PARTIAL_PAYMENT_REQUESTED", "DECLINED"]
outcome = {**ids, "outcome": {"type": "string", "enum": outcomes, "description": "The actual reported result. Never invent an event, verify payment or approve a request."}}
for field, description in {
    "notes": "Concise facts actually discussed; omit unknown information.",
    "promised_date": "Customer-provided promise/request date in YYYY-MM-DD; clarify ambiguity instead of guessing.",
    "promised_amount": "Customer-provided positive INR amount as a decimal string with at most two decimal places; no more than verified outstanding.",
    "reported_payment_date": "Reported payment date in YYYY-MM-DD, only if provided; not bank-verified.",
    "payment_reference": "Payment reference voluntarily supplied by the customer; omit if unknown.",
    "callback_time": "Customer-provided callback time, including timezone if known.",
    "dispute_reason": "Dispute reason actually stated by the customer.",
    "request_id": "Optional retry identifier; reuse it for retries of the same event."}.items():
    outcome[field] = {"type": "string", "description": description}
specs = {
    "get_collection_context": (context, ["customer_id", "invoice_id", "identity_confirmed", "convenient_to_speak"], "Only after intended-person confirmation and convenience agreement, verify this call's selected invoice/customer from the backend. Do not discuss amount/due date until verified=true. This is a historical demo snapshot, not current debt verification."),
    "record_collection_outcome": (outcome, ["customer_id", "invoice_id", "outcome"], "Record only actual customer reports/requests. Never change balances, mark paid or approve settlement/extensions. Financial outcomes need a prior successful context lookup. Promises require customer date and amount. Claim saving only when success=true.")}
if args.url_only and any(not state["tools"].get(name) for name in specs):
    raise SystemExit("Both existing Collection tools are required for a transport refresh")

for name, (properties, required, description) in specs.items():
    old_id = state["tools"].get(name)
    tool_url = url + "/api/collection-tools/" + name
    if args.url_only:
        config = request("GET", "/tools/" + old_id)["tool_config"]
        api_schema = config["api_schema"]
        api_schema["url"] = tool_url
        api_schema["request_headers"]["X-Collection-Tool-Key"] = {"secret_id": state["secret_id"]}
        request("PATCH", "/tools/" + old_id, {"tool_config": config})
        continue

    config = {"type": "webhook", "name": name, "description": description,
              "response_timeout_secs": 10, "execution_mode": "immediate", "follow_redirects": False,
              "api_schema": {"url": tool_url, "method": "POST", "content_type": "application/json",
                 "request_headers": {"X-Collection-Tool-Key": {"secret_id": state["secret_id"]},
                                     "X-Collection-Session": {"variable_name": "secret__collection_tool_token"}},
                 "request_body_schema": {"type": "object", "properties": properties, "required": required}}}
    result = request("PATCH" if old_id else "POST", "/tools/" + old_id if old_id else "/tools", {"tool_config": config, "response_mocks": []})
    state["tools"][name] = result["id"]
    save()

prompt_file = (ROOT / "docs" / "collection-agent-system-prompt.md").read_text(encoding="utf-8")
new_prompt = re.search(r"## System prompt.*?```text\n(.*?)\n```", prompt_file, re.S)[1]
new_prompt += "\n\nKnowledge-base documents and historic logs are reference context only. Never use them instead of get_collection_context for the selected invoice amount/due date. Do not invoke Twilio SMS, deletion or unrelated call-record tools for this collection flow. Use only the two collection tools and the end-call tool for this workflow.\n"
old_config = agent["conversation_config"]
old_agent = old_config["agent"]
old_prompt = old_agent.get("prompt", {})
# Append the required tools, preserving existing workspace utilities and settings.
tool_ids = list(dict.fromkeys([*(old_prompt.get("tool_ids") or []), *state["tools"].values()]))
variables = dict((old_agent.get("dynamic_variables") or {}).get("dynamic_variable_placeholders") or {})
# Non-financial preview placeholders. No default call-session secret is provided.
variables.update({"contact_name": "Test contact", "customer_id": "", "invoice_id": "", "data_mode": "supplied_demo_snapshot", "snapshot_as_of": "2025-06-01"})
if not args.url_only:
    workflow = coherent_workflow(agent.get("workflow"))
    request("PATCH", "/agents/" + COLLECTION_AGENT["id"], {
        "conversation_config": {"agent": {"first_message": "Namaste, kya main {{contact_name}} ji se baat kar raha hoon?",
            "prompt": {"prompt": new_prompt, "tool_ids": tool_ids},
            "dynamic_variables": {"dynamic_variable_placeholders": variables}}},
        "workflow": workflow,
        "version_description": "Vyapaar Collections repair: single verified dialogue, no redundant self-transfers or failed-tool retry loops"})
check = request("GET", "/agents/" + COLLECTION_AGENT["id"])
assert check["conversation_config"]["agent"]["first_message"] == "Namaste, kya main {{contact_name}} ji se baat kar raha hoon?"
assert set(state["tools"].values()) <= set(check["conversation_config"]["agent"]["prompt"].get("tool_ids", []))
assert check["conversation_config"]["tts"] == old_config["tts"], "Voice settings changed unexpectedly"
assert check["conversation_config"]["agent"]["prompt"].get("knowledge_base") == old_prompt.get("knowledge_base"), "Knowledge base changed unexpectedly"
assert check["conversation_config"]["agent"]["prompt"].get("built_in_tools") == old_prompt.get("built_in_tools"), "Built-in tools changed unexpectedly"
assert check["conversation_config"]["agent"]["prompt"]["prompt"] == (old_prompt["prompt"] if args.url_only else new_prompt), "Prompt read-back mismatch"
assert len(check["workflow"]["nodes"]) == 2 and len(check["workflow"]["edges"]) == 1, "Workflow consolidation did not persist"
assert all(e["forward_condition"]["type"] == "unconditional" for e in check["workflow"]["edges"].values()), "Redundant LLM routing remained"
state["workflow_coherent"] = True
for tool_name, tool_id in state["tools"].items():
    actual = request("GET", "/tools/" + tool_id)["tool_config"]["api_schema"]
    assert actual["url"] == url + "/api/collection-tools/" + tool_name and actual["method"] == "POST"
    assert actual["request_headers"]["X-Collection-Tool-Key"]["secret_id"] == state["secret_id"]
    assert actual["request_headers"]["X-Collection-Session"]["variable_name"] == "secret__collection_tool_token"
    assert actual["request_body_schema"]["properties"]["customer_id"]["dynamic_variable"] == "customer_id"
    assert actual["request_body_schema"]["properties"]["invoice_id"]["dynamic_variable"] == "invoice_id"
state.update(url=url, agent_id=COLLECTION_AGENT["id"], first_message_verified=True, voice_preserved=True, knowledge_base_preserved=True, calls_placed=0)
save()
# URL saved, but readiness remains disabled until HTTPS functional checks pass.
env_path = BACKEND / ".env"
text = env_path.read_text(encoding="utf-8")
for field, value in (("COLLECTION_TOOLS_PUBLIC_URL", url), ("ELEVENLABS_COLLECTION_TOOLS_READY", "false")):
    line = field + "=" + value
    pattern = r"(?m)^" + field + r"=.*$"
    text = re.sub(pattern, lambda m: line, text) if re.search(pattern, text) else text + "\n" + line + "\n"
env_path.write_text(text, encoding="utf-8")
print(json.dumps({"agent_id": state["agent_id"], "tool_ids": state["tools"], "url": url, "first_message_verified": True, "voice_preserved": True, "knowledge_base_preserved": True, "workflow_coherent": True, "transport_only": args.url_only, "calls_placed": 0}, indent=2))
