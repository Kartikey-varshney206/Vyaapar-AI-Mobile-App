"""Separate authenticated web origin for the Clover Enterprise portal."""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import main
from .clover_mobile import router as mobile_router


OWNER = "Clover Enterprise"
COOKIE = "clover_session"
INDIA = ZoneInfo("Asia/Kolkata")
@asynccontextmanager
async def lifespan(_app):
    monitor_here = main.CFG("VYAPAAR_EXTERNAL_POST_CALL_MONITOR") != "1"
    if monitor_here:
        main.start_post_call_sync()
    try:
        yield
    finally:
        if monitor_here:
            main.stop_post_call_sync()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
DATABASE = main.STATE / "clover.sqlite3"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    derived = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{derived.hex()}"


def password_matches(password, hashed):
    return bool(hashed) and hmac.compare_digest(hash_password(password, hashed.partition(":")[0]), hashed)


@contextmanager
def database(write=False):
    with closing(sqlite3.connect(DATABASE)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS suppliers (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, existing INTEGER NOT NULL,
                details TEXT NOT NULL DEFAULT '{}', password TEXT, onboarding_done INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS invitations (
                supplier_id TEXT PRIMARY KEY, credential TEXT NOT NULL UNIQUE, expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                credential TEXT PRIMARY KEY, account TEXT NOT NULL, expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY, supplier_id TEXT NOT NULL, source_call TEXT UNIQUE,
                payload TEXT NOT NULL, state TEXT NOT NULL, requested_at TEXT NOT NULL, response_at TEXT
            );
            CREATE TABLE IF NOT EXISTS login_attempts (
                account TEXT PRIMARY KEY, window INTEGER NOT NULL, attempts INTEGER NOT NULL
            );
        """)
        if write:
            connection.execute("BEGIN IMMEDIATE")
        yield connection


def now():
    return datetime.now(INDIA).isoformat(timespec="seconds")


def dataset_profiles():
    return {row["supplier_id"]: row for row in main.suppliers()}


def supplier_payload(row):
    return {"id": row["id"], "name": row["name"], "existing": bool(row["existing"]),
            "onboarded": bool(row["onboarding_done"]), "profile": json.loads(row["details"])}


def account_for_token(token: str):
    with database() as db:
        row = db.execute("SELECT account FROM sessions WHERE credential=? AND expires>?",
                         (digest(token), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401, "Sign in first.")
    return row["account"]


def session(request: Request):
    return account_for_token(request.cookies.get(COOKIE, ""))


def owner(account: str = Depends(session)):
    if account != "owner":
        raise HTTPException(403, "Owner access required.")
    return account


@app.middleware("http")
async def browser_security(request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if (request.headers.get("sec-fetch-site") == "cross-site"
                or origin and urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower()):
            return Response(status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob:; connect-src 'self' wss://api.elevenlabs.io; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers["Permissions-Policy"] = "microphone=(self)"
    return response


class Login(BaseModel):
    account: str = Field(max_length=160)
    password: str = Field(min_length=1, max_length=160)
    role: Literal["owner", "supplier"] | None = None


def authenticate(data: Login):
    entered = " ".join(data.account.split())
    wants_owner = data.role == "owner" or (data.role is None and entered.casefold() == OWNER.casefold())
    timestamp = int(time.time())
    with database(True) as db:
        row = None
        if not wants_owner:
            row = db.execute("SELECT id, password FROM suppliers WHERE id=?", (entered.upper(),)).fetchone()
            if not row:
                matches = [candidate for candidate in db.execute("SELECT id, name, password FROM suppliers")
                           if " ".join(candidate["name"].split()).casefold() == entered.casefold()]
                if len(matches) == 1:
                    row = matches[0]
        account = "owner" if wants_owner else row["id"] if row else "unknown:" + entered.casefold()
        db.execute("DELETE FROM login_attempts WHERE window<?", (timestamp - 600,))
        db.execute("""INSERT INTO login_attempts VALUES (?, ?, 1)
                      ON CONFLICT(account) DO UPDATE SET attempts=attempts+1""", (account, timestamp))
        locked = db.execute("SELECT attempts FROM login_attempts WHERE account=?", (account,)).fetchone()[0] > 10
    if locked:
        raise HTTPException(429, "Too many attempts. Wait ten minutes.")
    if wants_owner:
        configured = main.CFG("CLOVER_OWNER_PASSWORD_HASH") if entered.casefold() == OWNER.casefold() else None
    else:
        configured = row["password"] if row else None
    if not password_matches(data.password, configured):
        raise HTTPException(401, "Check your account and password.")
    token = secrets.token_urlsafe(32)
    with database(True) as db:
        db.execute("DELETE FROM sessions WHERE expires<=?", (timestamp,))
        db.execute("DELETE FROM login_attempts WHERE account=?", (account,))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), account, timestamp + 43200))
    return account, token


@app.post("/api/login")
def login(data: Login, response: Response):
    account, token = authenticate(data)
    response.set_cookie(COOKIE, token, max_age=43200, httponly=True, secure=True, samesite="strict")
    return {"role": "owner" if account == "owner" else "supplier"}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    with database(True) as db:
        db.execute("DELETE FROM sessions WHERE credential=?", (digest(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE, secure=True, samesite="strict")
    return {"ok": True}


@app.get("/api/me")
def me(account: str = Depends(session)):
    if account == "owner":
        return {"role": "owner", "name": OWNER}
    with database() as db:
        row = db.execute("SELECT * FROM suppliers WHERE id=?", (account,)).fetchone()
    return {"role": "supplier", **supplier_payload(row)}


@app.get("/api/dashboard", dependencies=[Depends(owner)])
def dashboard(period: Literal["all", "weekly", "daily"] = "all"):
    return main.dashboard(period)


@app.get("/api/suppliers", dependencies=[Depends(owner)])
def suppliers():
    with database() as db:
        onboarded = {row["id"]: supplier_payload(row) for row in db.execute("SELECT * FROM suppliers")}
    return [
        {**row, **onboarded.pop(key, {"id": key, "existing": True, "onboarded": False})}
        for key, row in dataset_profiles().items()
    ] + list(onboarded.values())


class SupplierName(BaseModel):
    name: str = Field(min_length=1, max_length=160)


@app.post("/api/suppliers", dependencies=[Depends(owner)])
def create_supplier(data: SupplierName):
    if not data.name.strip():
        raise HTTPException(422, "Enter a company name.")
    key = "NEW-" + secrets.token_hex(5).upper()
    with database(True) as db:
        db.execute("INSERT INTO suppliers (id, name, existing) VALUES (?, ?, 0)", (key, data.name.strip()))
    return {"id": key}


@app.post("/api/suppliers/{key}/invite", dependencies=[Depends(owner)])
def invite(key: str):
    source = dataset_profiles().get(key)
    code = secrets.token_urlsafe(24)
    with database(True) as db:
        if source:
            db.execute("INSERT OR IGNORE INTO suppliers (id, name, existing) VALUES (?, ?, 1)", (key, source["name"]))
        supplier = db.execute("SELECT password FROM suppliers WHERE id=?", (key,)).fetchone()
        if not supplier:
            raise HTTPException(404, "Supplier not found.")
        if supplier["password"]:
            raise HTTPException(409, "Supplier already activated.")
        db.execute("INSERT OR REPLACE INTO invitations VALUES (?, ?, ?)", (key, digest(code), int(time.time()) + 86400))
    return {"code": code}


class Activation(BaseModel):
    code: str = Field(max_length=100)
    password: str = Field(min_length=12, max_length=160)


@app.post("/api/activate")
def activate(data: Activation):
    hashed = hash_password(data.password)
    with database(True) as db:
        row = db.execute("DELETE FROM invitations WHERE credential=? AND expires>? RETURNING supplier_id",
                         (digest(data.code.strip()), int(time.time()))).fetchone()
        if not row:
            raise HTTPException(400, "Invitation has expired or was already used.")
        db.execute("UPDATE suppliers SET password=? WHERE id=?", (hashed, row["supplier_id"]))
    return {"account": row["supplier_id"]}


class SupplierProfile(BaseModel):
    contact: str = Field(min_length=1, max_length=160)
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    phone: str = Field(pattern=r"^\+[1-9][0-9]{7,14}$")
    address: str = Field(min_length=1, max_length=400)
    categories: str = Field(min_length=1, max_length=300)
    delivery_area: str = Field(min_length=1, max_length=300)
    gstin: str = Field(default="", max_length=15)


@app.put("/api/profile")
def save_profile(profile: SupplierProfile, account: str = Depends(session)):
    if account == "owner":
        raise HTTPException(403, "Supplier access required.")
    with database(True) as db:
        db.execute("UPDATE suppliers SET details=?, onboarding_done=1 WHERE id=?",
                   (profile.model_dump_json(), account))
    return {"ok": True}


def supplier_calls():
    return [main.call_view(row) for row in main.calls_list() if row.get("purpose") == "SUPPLIER"
            and row.get("status") == "COMPLETED" and row.get("excel_transcript_verified")
            and not row.get("excel_transcript_needs_verification") and row.get("target", {}).get("supplier_id")]


def order_suggestion(call):
    """Prefill explicit quantities and delivery times for the owner's review."""
    try:
        created = datetime.fromisoformat(call["created_at"])
        created = created.astimezone(INDIA) if created.tzinfo else created.replace(tzinfo=INDIA)
    except (KeyError, TypeError, ValueError):
        created = None
    items = set()
    dates = set()
    for turn in call.get("transcript_turns") or []:
        if turn.get("role") not in {"user", "assistant", "agent"}:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+|[\n;]", turn["text"]):
            if "?" in sentence or re.search(r"\b(?:cannot|can't|won't|if|maybe|instead|no longer)\b", sentence, re.I):
                continue
            if re.search(r"\b(?:order|need|send|confirm|deliver|supply|take)\b", sentence, re.I):
                items.update(re.findall(
                    r"\b\d+(?:\.\d+)?\s*(?:kg|kgs|kilograms?|litres?|liters?|bags?|boxes|packs?|pieces?|units?|cartons?|bottles?)"
                    r"\s+(?:of\s+)?[a-z][\w -]*?(?=\s+\band\s+\d|\s+\b(?:at|by|on|today|tomorrow)\b|[,.!?]|$)",
                    sentence, re.I,
                ))
            eta = re.search(
                r"\b(?:arriv\w*|deliver\w*|reach)\b[^.!?]*?\b(today|tomorrow|\d{4}-\d{2}-\d{2})\s+"
                r"(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", sentence, re.I,
            )
            if eta:
                day, hour, minute, meridiem = eta.groups()
                if not minute and not meridiem:
                    continue
                try:
                    if day.lower() in {"today", "tomorrow"}:
                        if created is None:
                            continue
                        date_value = created.date() + timedelta(days=int(day.lower() == "tomorrow"))
                    else:
                        date_value = datetime.fromisoformat(day).date()
                    hour = int(hour)
                    if meridiem:
                        if not 1 <= hour <= 12:
                            continue
                        hour = hour % 12 + (12 if meridiem.lower() == "pm" else 0)
                    dates.add(datetime(date_value.year, date_value.month, date_value.day, hour,
                                       int(minute or 0)).isoformat(timespec="minutes"))
                except ValueError:
                    continue
    return {"suggested_items": "\n".join(sorted(items)), "suggested_delivery": next(iter(dates)) if len(dates) == 1 else ""}


def requested_items(call):
    """Extract a direct purchase request spoken by the outbound buyer agent."""
    request = re.compile(
        r"^(?:(?:okay|yes|sure|great|thanks)[, ]+)?(?:please\s+)?"
        r"(?:(?:i|we)\s+(?:want|need|would like)(?:\s+to\s+(?:place an order for|order|buy|get))?\s+"
        r"|(?:i|we)\s+(?:am|are)\s+(?:ordering|requesting)\s+"
        r"|(?:please\s+)?(?:send|deliver|supply)\s+(?:us\s+|me\s+)?"
        r"|(?:can|could|would)\s+you\s+(?:please\s+)?(?:send|deliver|supply)\s+(?:us\s+|me\s+)?)"
        r"(.+)$", re.I
    )
    items = ""
    for turn in call.get("transcript_turns") or []:
        if turn.get("role") not in {"agent", "assistant"}:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+|[\n;]", turn["text"]):
            if re.search(r"\b(?:cancel(?:led)?|never mind|no longer|do not order|don.t order|hold off)\b", sentence, re.I):
                items = ""
                continue
            match = request.match(sentence.strip())
            if not match:
                continue
            candidate = re.split(
                r"\s+(?:for delivery|on \d{4}-\d{2}-\d{2}|by (?:today|tomorrow|\d)|today|tomorrow)\b",
                match[1], maxsplit=1, flags=re.I,
            )[0].strip(" .?!,")
            if re.search(
                r"\b(?:if|unless|maybe|not|quote|quotation|price|pricing|information|details|availability|"
                r"available|whether|discuss|check|invoice|receipt|payment|confirm|samples?|instead|"
                r"help|assistance|permission|your|you to)\b|^to\b",
                candidate, re.I,
            ):
                continue
            if re.fullmatch(r"[\w][\w .,'’/&+()%-]{1,399}", candidate) and re.search(r"[^\W\d_]", candidate):
                items = candidate
    return items


@app.get("/api/supplier-calls", dependencies=[Depends(owner)])
def verified_supplier_calls():
    with database() as db:
        dispatched = {row["source_call"] for row in db.execute("SELECT source_call FROM orders WHERE source_call IS NOT NULL")}
    return [{"id": row["id"], "supplier_id": row["target"]["supplier_id"],
             "transcript": row.get("transcript_text") or "", **order_suggestion(row)}
            for row in supplier_calls() if row["id"] not in dispatched]


class Order(BaseModel):
    supplier_id: str
    source_call: str | None = None
    items: str = Field(min_length=1, max_length=4000)
    delivery_at: datetime | None = None
    instructions: str = Field(default="", max_length=2000)


@app.post("/api/orders", dependencies=[Depends(owner)])
def create_order(data: Order):
    if not data.delivery_at and not data.source_call:
        raise HTTPException(422, "Enter the requested delivery date and time.")
    if data.delivery_at and data.delivery_at.utcoffset() is None:
        raise HTTPException(422, "Delivery time must include its time zone.")
    if data.source_call and not any(row["id"] == data.source_call and row["target"]["supplier_id"] == data.supplier_id
                                    for row in supplier_calls()):
        raise HTTPException(400, "Select a verified call for this supplier.")
    key = secrets.token_hex(12)
    with database(True) as db:
        supplier = db.execute("SELECT password FROM suppliers WHERE id=?", (data.supplier_id,)).fetchone()
        if not supplier or not supplier["password"]:
            raise HTTPException(409, "The supplier must activate their account before receiving orders.")
        db.execute("""INSERT INTO orders VALUES (?, ?, ?, ?, 'Awaiting supplier', ?, NULL)
                      ON CONFLICT(source_call) DO NOTHING""",
                   (key, data.supplier_id, data.source_call, data.model_dump_json(), now()))
        if data.source_call:
            key = db.execute("SELECT id FROM orders WHERE source_call=?", (data.source_call,)).fetchone()["id"]
    return {"id": key}


def reconcile_supplier_call_orders():
    for row in supplier_calls():
        target = row["target"]
        if target.get("order_workflow") != "request_supplier_approval" or not row.get("supplier_order_transcript_final"):
            continue
        items = requested_items(row)
        if not items:
            continue
        with database(True) as db:
            supplier = db.execute(
                "SELECT details FROM suppliers WHERE id=? AND onboarding_done=1 AND password IS NOT NULL",
                (target["supplier_id"],),
            ).fetchone()
            if not supplier or json.loads(supplier["details"]).get("phone") != row.get("phone"):
                continue
            order = Order(supplier_id=target["supplier_id"], source_call=row["id"], items=items)
            db.execute(
                """INSERT INTO orders VALUES (?, ?, ?, ?, 'Awaiting supplier', ?, NULL)
                   ON CONFLICT(source_call) DO NOTHING""",
                (secrets.token_hex(12), order.supplier_id, order.source_call, order.model_dump_json(), now()),
            )


@app.get("/api/orders")
def orders(account: str = Depends(session)):
    with database() as db:
        rows = db.execute("SELECT * FROM orders WHERE (?='owner' OR supplier_id=?) ORDER BY requested_at DESC",
                          (account, account)).fetchall()
    return [{**json.loads(row["payload"]), "id": row["id"], "state": row["state"],
             "requested_at": row["requested_at"], "response_at": row["response_at"]} for row in rows]


class Decision(BaseModel):
    state: Literal["Accepted", "Declined"]
    delivery_at: datetime | None = None


@app.post("/api/orders/{key}/decision")
def decide(key: str, decision: Decision, account: str = Depends(session)):
    if account == "owner":
        raise HTTPException(403, "Only the assigned supplier can respond.")
    with database(True) as db:
        row = db.execute("SELECT state, payload FROM orders WHERE id=? AND supplier_id=?", (key, account)).fetchone()
        if not row:
            raise HTTPException(404, "Order not found.")
        payload = json.loads(row["payload"])
        if row["state"] == decision.state:
            if decision.delivery_at and (
                not payload.get("delivery_at") or decision.delivery_at != datetime.fromisoformat(payload["delivery_at"])
            ):
                raise HTTPException(409, "This order already has a confirmed delivery time.")
            return {"ok": True}
        if row["state"] != "Awaiting supplier":
            raise HTTPException(409, "The supplier has already responded.")
        if decision.state == "Accepted":
            delivery = decision.delivery_at
            if not delivery and payload.get("delivery_at"):
                # Older APKs may accept the owner's requested delivery time.
                delivery = datetime.fromisoformat(payload["delivery_at"])
            if not delivery or delivery.utcoffset() is None:
                raise HTTPException(422, "Choose a delivery date and time in India.")
            if decision.delivery_at and delivery <= datetime.now(INDIA):
                raise HTTPException(422, "Choose a future delivery date and time.")
            payload["requested_delivery_at"] = payload.get("delivery_at")
            payload["delivery_at"] = delivery.astimezone(INDIA).isoformat()
        db.execute("UPDATE orders SET state=?, payload=?, response_at=? WHERE id=?",
                   (decision.state, json.dumps(payload), now(), key))
    return {"ok": True}


class SupplierCallRequest(BaseModel):
    supplier_id: str = Field(min_length=1, max_length=64)
    order_details: str = Field(min_length=1, max_length=4000)
    recipient_phone: str = Field(max_length=30)
    confirm: bool = False


@app.post("/api/supplier-order-call", dependencies=[Depends(owner)])
def supplier_order_call(data: SupplierCallRequest):
    with database() as db:
        row = db.execute("SELECT * FROM suppliers WHERE id=? AND onboarding_done=1", (data.supplier_id,)).fetchone()
    if not row:
        raise HTTPException(409, "The supplier must complete onboarding before receiving an order call.")
    supplier = supplier_payload(row)
    profile = supplier["profile"]
    phone = main.validate_call_phone(profile["phone"])
    if phone != data.recipient_phone:
        raise HTTPException(409, "The supplier’s number changed. Refresh the directory and review it again.")
    user_data = {"supplier_company": supplier["name"], "contact_person": profile["contact"],
                 "contact_name": profile["contact"], "call_purpose": "confirm a proposed order",
                 "order_details": data.order_details.strip(), "expected_delivery_date": "confirm on call"}
    if not user_data["order_details"]:
        raise HTTPException(422, "Enter the proposed items and quantities.")
    target = {"supplier_id": supplier["id"], "name": profile["contact"], "label": supplier["name"],
              "order_workflow": "request_supplier_approval"}
    if data.confirm:
        return main.call_view(main.submit_bolna_call("SUPPLIER", phone, user_data, target))
    available = bool(main.CFG("BOLNA_API_KEY") and main.BOLNA_AGENTS["SUPPLIER"]["id"])
    return {"agent": "Aarav (Supplier)", "provider": "bolna", "user_data": user_data, "target": target,
            "warning": f"Review the proposed order before calling {phone}. The transcript can be reviewed in Orders & deliveries.",
            "can_call": available, "config_blockers": [] if available else ["Bolna Supplier Agent credentials are missing."]}


main.POST_CALL_SYNC.after_refresh = reconcile_supplier_call_orders
app.include_router(mobile_router, dependencies=[Depends(owner)])
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "clover_web", html=True), name="web")
