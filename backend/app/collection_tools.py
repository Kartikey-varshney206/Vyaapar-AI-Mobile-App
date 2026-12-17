"""Authenticated server tools, bound to one outbound call and invoice.
The separate tool_app can be published without exposing the hackathon API.
"""
import hashlib
import hmac
import secrets
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from .collection_data import money


class ContextIn(BaseModel):
    customer_id: str
    invoice_id: str
    identity_confirmed: bool = False
    convenient_to_speak: bool = False

    class Config:
        extra = "forbid"


class OutcomeIn(BaseModel):
    customer_id: str
    invoice_id: str
    outcome: Literal["WRONG_PERSON", "THIRD_PARTY", "CALLBACK_REQUESTED", "OPT_OUT", "CONTEXT_UNAVAILABLE", "NO_PENDING_BALANCE", "PROMISE_TO_PAY", "REPORTED_PAID", "DISPUTED", "EXTENSION_REQUESTED", "PARTIAL_PAYMENT_REQUESTED", "DECLINED"]
    notes: Optional[str] = Field(default=None, max_length=2000)
    promised_date: Optional[date] = None
    promised_amount: Optional[Decimal] = None
    reported_payment_date: Optional[date] = None
    payment_reference: Optional[str] = Field(default=None, max_length=250)
    callback_time: Optional[str] = Field(default=None, max_length=250)
    dispute_reason: Optional[str] = Field(default=None, max_length=2000)
    request_id: Optional[str] = Field(default=None, max_length=150)

    class Config:
        extra = "forbid"


class CollectionTools:
    def __init__(self, store, cfg, jload, jsave, lock):
        self.store, self.cfg, self.jload, self.jsave, self.lock = store, cfg, jload, jsave, lock
        self.router = APIRouter(prefix="/api/collection-tools")
        self.router.add_api_route("/get_collection_context", self.context, methods=["POST"])
        self.router.add_api_route("/record_collection_outcome", self.outcome, methods=["POST"])

    def opted_out(self, customer_id, phone=None):
        entries = self.jload("collection_opt_outs.json", [])
        return any(r["customer_id"] == customer_id or (phone and r.get("phone") == phone) for r in entries)

    def session(self, call, development_probe=False):
        token = secrets.token_urlsafe(32)
        with self.lock:
            sessions = self.jload("collection_sessions.json", {})
            sessions[hashlib.sha256(token.encode()).hexdigest()] = {
                "call_id": call["id"], "customer_id": call["target"]["customer_id"],
                "invoice_id": call["target"]["invoice_id"], "phone": call["phone"],
                "expires_at": time.time() + (300 if development_probe else 7200), "context_verified": False,
                "development_probe": bool(development_probe),
                "as_of": self.store.as_of, "invoice_source_sha256": self.store.provenance["invoices_receivables"]["sha256"]}
            self.jsave("collection_sessions.json", sessions)
        return token

    def authorize_key(self, tool_key):
        expected = self.cfg("COLLECTION_TOOL_API_KEY")
        if len(expected) < 32:
            raise HTTPException(503, "Collection tool authentication is not configured")
        if not tool_key or not hmac.compare_digest(tool_key, expected):
            raise HTTPException(401, "Invalid Collection tool credentials")

    def create_probe_session(self, tool_key):
        self.authorize_key(tool_key)
        with self.lock:
            self.store.require()
            invoice = next((i for i in self.store.pending if not self.opted_out(i["CustomerID"])), None)
            if not invoice:
                raise HTTPException(409, "No eligible snapshot invoice for connectivity verification")
            target = {"customer_id": invoice["CustomerID"], "invoice_id": invoice["InvoiceID"]}
        token = self.session({"id": "DEV-CONNECTIVITY-" + secrets.token_hex(8), "target": target, "phone": ""}, True)
        return {**target, "token": token, "development_probe": True}

    def remove_probe_session(self, tool_key, token):
        self.authorize_key(tool_key)
        digest = hashlib.sha256((token or "").encode()).hexdigest()
        with self.lock:
            sessions = self.jload("collection_sessions.json", {})
            if sessions.get(digest, {}).get("development_probe") is not True:
                raise HTTPException(403, "Only a development connectivity session can be removed")
            sessions.pop(digest)
            self.jsave("collection_sessions.json", sessions)
        return {"removed": True, "financial_records_changed": False}

    def authorize(self, body, tool_key, session_token):
        self.authorize_key(tool_key)
        digest = hashlib.sha256((session_token or "").encode()).hexdigest()
        session = self.jload("collection_sessions.json", {}).get(digest)
        if not session or session["expires_at"] < time.time():
            raise HTTPException(401, "Invalid or expired call session")
        if (body.customer_id, body.invoice_id) != (session["customer_id"], session["invoice_id"]):
            raise HTTPException(403, "Invoice/customer do not match this call session")
        try:
            self.store.require()
        except ValueError:
            raise HTTPException(503, "Collection snapshot unavailable")
        if session["invoice_source_sha256"] != self.store.provenance["invoices_receivables"]["sha256"]:
            raise HTTPException(409, "Snapshot changed during this call; human review required")
        invoice = self.store.invoices.get(body.invoice_id)
        if not invoice or invoice["CustomerID"] != body.customer_id:
            raise HTTPException(404, "Invoice/customer pair not found")
        return digest, session, invoice

    def context(self, body: ContextIn, x_collection_tool_key: Optional[str] = Header(default=None),
                x_collection_session: Optional[str] = Header(default=None)):
        with self.lock:
            digest, session, invoice = self.authorize(body, x_collection_tool_key, x_collection_session)
            if self.opted_out(body.customer_id, session["phone"]):
                raise HTTPException(403, "Customer opted out; end the call without discussing payment")
            if not body.identity_confirmed or not body.convenient_to_speak:
                raise HTTPException(403, "Confirm intended person and permission to speak before retrieving financial context")
            sessions = self.jload("collection_sessions.json", {})
            sessions[digest]["context_verified"] = True
            self.jsave("collection_sessions.json", sessions)
        return {"verified": True, "verification_scope": "Invoice/customer match in supplied demo snapshot; not current bank/payment verification",
                "customer_id": body.customer_id, "invoice_id": body.invoice_id, "outstanding_amount": str(money(invoice["AmountOutstanding"])),
                "due_date": invoice["DueDate"], "status": invoice["Status"], "currency": "INR",
                "days_overdue": int(invoice["DaysOverdueAsOf"]), "meta": self.store.meta(),
                "can_approve_settlement": False, "instruction": "Use snapshot date, never claim current real debt or approve extensions/settlements. For a future due date, say it is due on that date, not already overdue."}

    def outcome(self, body: OutcomeIn, x_collection_tool_key: Optional[str] = Header(default=None),
                x_collection_session: Optional[str] = Header(default=None)):
        with self.lock:
            _, session, invoice = self.authorize(body, x_collection_tool_key, x_collection_session)
            if session.get("development_probe"):
                raise HTTPException(422, "Development connectivity sessions cannot save customer outcomes")
            if body.outcome not in ("WRONG_PERSON", "THIRD_PARTY", "CALLBACK_REQUESTED", "OPT_OUT", "CONTEXT_UNAVAILABLE", "DECLINED") and not session["context_verified"]:
                raise HTTPException(409, "Financial outcomes require a successful context lookup first")
            if body.outcome == "PROMISE_TO_PAY" and (body.promised_date is None or body.promised_amount is None):
                raise HTTPException(422, "Promise requires the customer's date and amount; do not guess")
            if body.promised_amount is not None:
                if not body.promised_amount.is_finite() or body.promised_amount <= 0 or body.promised_amount > money(invoice["AmountOutstanding"]):
                    raise HTTPException(422, "Promised/requested amount must be positive and no greater than snapshot outstanding")
                if body.promised_amount != money(body.promised_amount):
                    raise HTTPException(422, "Amount must have at most two decimal places")
            rows = self.jload("collection_outcomes.json", [])
            if body.request_id:
                old = next((r for r in rows if r.get("call_id") == session["call_id"] and r.get("request_id") == body.request_id), None)
                if old:
                    return {"success": True, "event_id": old["event_id"], "duplicate": True, "financial_records_changed": False}
            event = {k: (str(v) if isinstance(v, (date, Decimal)) else v) for k, v in body.model_dump(exclude_none=True).items()}
            event.update(event_id=secrets.token_hex(8), call_id=session["call_id"],
                         recorded_at=datetime.now(timezone.utc).isoformat(), source="elevenlabs-server-tool",
                         verification_status="customer_report_only", financial_records_changed=False,
                         approval_status="requires_owner_review" if body.outcome in ("DISPUTED", "EXTENSION_REQUESTED", "PARTIAL_PAYMENT_REQUESTED", "REPORTED_PAID") else "not_applicable")
            rows.insert(0, event)
            self.jsave("collection_outcomes.json", rows)
            if body.outcome == "OPT_OUT":
                opts = self.jload("collection_opt_outs.json", [])
                if not self.opted_out(body.customer_id, session["phone"]):
                    opts.append({"customer_id": body.customer_id, "phone": session["phone"], "recorded_at": event["recorded_at"], "call_id": session["call_id"]})
                    self.jsave("collection_opt_outs.json", opts)
        return {"success": True, "event_id": event["event_id"], "financial_records_changed": False, "approval_status": event["approval_status"]}
