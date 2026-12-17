"""ElevenLabs native Twilio adapter. No Bolna fallback and no payment mutations."""
from datetime import datetime

import httpx

from .transcripts import normalize_transcript

BASE = "https://api.elevenlabs.io/v1/convai"
STATUS = {"initiated": "QUEUED", "in-progress": "IN_PROGRESS", "processing": "PROCESSING", "done": "COMPLETED", "failed": "FAILED"}


def key(cfg):
    return cfg("ELEVENLABS_COLLECTION_API_KEY") or cfg("ELEVENLABS_API_KEY")


def blockers(cfg):
    missing = []
    if not key(cfg):
        missing.append("valid ELEVENLABS_COLLECTION_API_KEY (or ELEVENLABS_API_KEY)")
    if not cfg("ELEVENLABS_COLLECTION_PHONE_NUMBER_ID"):
        missing.append("ELEVENLABS_COLLECTION_PHONE_NUMBER_ID (imported Twilio number ID)")
    if len(cfg("COLLECTION_TOOL_API_KEY")) < 32:
        missing.append("COLLECTION_TOOL_API_KEY (at least 32 characters)")
    if not cfg("COLLECTION_TOOLS_PUBLIC_URL").startswith("https://"):
        missing.append("COLLECTION_TOOLS_PUBLIC_URL (authenticated public HTTPS tool service)")
    if cfg("ELEVENLABS_COLLECTION_TOOLS_READY").lower() != "true":
        missing.append("configure both server tools and set ELEVENLABS_COLLECTION_TOOLS_READY=true")
    return missing


def submit(call, cfg, dynamic_variables):
    payload = {"agent_id": call["agent_id"], "agent_phone_number_id": cfg("ELEVENLABS_COLLECTION_PHONE_NUMBER_ID"),
               "to_number": call["phone"], "conversation_initiation_client_data": {"dynamic_variables": dynamic_variables}}
    try:
        response = httpx.post(f"{BASE}/twilio/outbound-call", headers={"xi-api-key": key(cfg)}, json=payload, timeout=30)
        if response.status_code >= 400:
            call.update(status="FAILED", error=f"ElevenLabs returned HTTP {response.status_code}; check key, agent access and imported Twilio number.")
            return
        body = response.json()
        if body.get("success") is not True:
            call.update(status="FAILED", error=body.get("message") or "ElevenLabs did not accept the outbound call")
            return
        cid, sid = body.get("conversation_id"), body.get("callSid")
        call.update(status="QUEUED", conversation_id=cid, twilio_call_sid=sid, execution_id=cid,
                    raw_status="accepted", provider_message=body.get("message"))
        if not cid:
            call["status"] = "SUBMITTED_UNTRACKED"
            call["error"] = "Provider accepted the request but returned no conversation ID. Do not redial blindly; check ElevenLabs/Twilio."
    except httpx.HTTPError:
        # A timeout may occur after the provider has accepted a call.
        call.update(status="SUBMISSION_UNKNOWN", error="ElevenLabs response unavailable; acceptance is unknown. Check provider history before retrying.")
    except (ValueError, TypeError):
        call.update(status="SUBMISSION_UNKNOWN", error="ElevenLabs returned an unreadable response. Check provider history before retrying.")


def refresh(call, cfg, force=False):
    cid = call.get("conversation_id") or call.get("execution_id")
    if not cid or (not force and call["status"] in ("COMPLETED", "FAILED", "NO_ANSWER", "BUSY")):
        return call
    try:
        r = httpx.get(f"{BASE}/conversations/{cid}", headers={"xi-api-key": key(cfg)}, timeout=20)
        if r.status_code != 200:
            call["poll_error"] = f"ElevenLabs conversation lookup returned HTTP {r.status_code}"
            return call
        body = r.json()
        if body.get("conversation_id") != cid or body.get("agent_id") != call.get("agent_id"):
            call["poll_error"] = "Provider returned a mismatched conversation/agent; status ignored"
            return call
        raw = body.get("status", "")
        metadata, analysis = body.get("metadata") or {}, body.get("analysis") or {}
        phone = metadata.get("phone_call") or {}
        provider_transcript = body.get("transcript", [])
        transcript = "\n".join(f"{t.get('role', 'unknown')}: {t['message']}" for t in provider_transcript if t.get("message"))
        status = STATUS.get(raw, call["status"])
        result = phone.get("call_result")
        if raw in ("done", "failed") and result in ("no-answer", "no_answer", "busy"):
            status = "BUSY" if result == "busy" else "NO_ANSWER"
        updates = dict(raw_status=raw, status=status, transcript=transcript or call.get("transcript"),
                       extracted_data=analysis or call.get("extracted_data"), duration=metadata.get("call_duration_secs"),
                       call_result=result, call_successful=analysis.get("call_successful"),
                       twilio_call_sid=phone.get("call_sid") or call.get("twilio_call_sid"), has_audio=body.get("has_audio"),
                       outcome_note="Provider analysis is reported conversation data, not verified payment or settlement.",
                       updated_at=datetime.now().isoformat(timespec="seconds"), poll_error=None)
        # Keep the structured provider array alongside the legacy flattened
        # string so timestamps and explicit speaker labels survive refresh.
        if isinstance(provider_transcript, list):
            updates["transcript_turns"] = normalize_transcript(provider_transcript)
            updates["excel_transcript_verified"] = True
            updates["excel_transcript_source"] = "authenticated-elevenlabs-conversation"
            updates["excel_transcript_needs_verification"] = False
        call.update(**updates)
        if metadata.get("error"):
            call["error"] = "ElevenLabs conversation error: " + str(metadata["error"].get("reason", "unknown"))
    except (httpx.HTTPError, ValueError, TypeError):
        call["poll_error"] = "ElevenLabs conversation lookup unavailable; last known status preserved"
    return call
