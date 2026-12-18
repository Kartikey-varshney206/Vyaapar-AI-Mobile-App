"""
Vyapaar AI backend (FastAPI).

Android app -> this backend -> Databricks / Anakin / Bolna / ElevenLabs.
All secrets live in backend/.env. The app never sees them.

Data source:
  * If DATABRICKS_TOKEN + DATABRICKS_WAREHOUSE_ID + DATABRICKS_SCHEMA are set,
    tables are read from Databricks (catalog DATABRICKS_CATALOG).
  * Otherwise the date-aligned copy of the owner's dataset in
    datasets/aligned/ is used. Every response carries `source` so the app can
    show where numbers come from. Nothing is invented.

Run:  python -m uvicorn app.main:app --host 0.0.0.0 --port 8000   (from backend/)
"""
from __future__ import annotations

import csv
import json
import os
import re
import threading
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Annotated, Any, Literal, Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .collection_data import CollectionStore, money, normalize_phone
from .collection_tools import CollectionTools
from . import elevenlabs_collection as EL_COLLECTION
from . import collection_connectivity as COLLECTION_CONNECTIVITY
from .transcripts import call_view
from .anakin_prices import run_research as run_anakin_research
from .market_refresh import MarketRefresh
from .ledger_entries import LedgerEntries, parse_receivable_statement
from .excel_exports import ExcelExports
from .post_call_sync import PostCallSync
from .product_prices import ProductPrices
from .khata import KhataPage, KhataStore, suggest_entries

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
ALIGNED = ROOT / "datasets" / "aligned"
STATE = Path(os.environ.get("VYAPAAR_STATE_DIR") or BACKEND / "state")
STATE.mkdir(parents=True, exist_ok=True)
LEDGER_ENTRIES = LedgerEntries(STATE / "ledger_entries.json")
EXCEL_EXPORTS = ExcelExports(STATE / "excel_exports")
KHATA = KhataStore(STATE / "khata.sqlite3")
EXCEL_SYNC_DISABLED = False


# --------------------------------------------------------------------------- config
def load_env() -> dict[str, str]:
    env = {}
    p = BACKEND / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip() if not line.strip().startswith("#") else ""
            if "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


ENV = load_env()
CFG = lambda k, d="": os.environ.get(k) or ENV.get(k) or d  # noqa: E731

COLLECTION_AGENT = {"name": "Kartikey", "role": "Collections", "provider": "elevenlabs",
                    "id": CFG("ELEVENLABS_COLLECTION_AGENT_ID", "agent_collection_example")}
BOLNA_AGENTS = {
    "COLLECTION": {"name": "Meera", "role": "Collections", "id": CFG("BOLNA_AGENT_MEERA_COLLECTIONS")},
    "SUPPLIER": {"name": "Aarav", "role": "Supplier", "id": CFG("BOLNA_AGENT_AARAV_SUPPLIER")},
    "LEDGER": {"name": "Priya", "role": "Ledger", "id": CFG("BOLNA_AGENT_PRIYA_LEDGER")},
}


# --------------------------------------------------------------------------- data layer
TABLES = [
    "approval_queue", "categories", "collections_interactions", "customers",
    "customer_risk_profile", "employees", "expenses", "growth_initiatives",
    "inventory", "invoices", "pending_payments", "price_history", "products",
    "purchase_orders", "sales_raw", "suppliers", "supplier_interactions",
]


def databricks_enabled() -> bool:
    return all(CFG(k) for k in ("DATABRICKS_TOKEN", "DATABRICKS_WAREHOUSE_ID", "DATABRICKS_SCHEMA"))


def read_databricks(table: str) -> list[dict]:
    host = CFG("DATABRICKS_HOST").rstrip("/")
    fq = f"{CFG('DATABRICKS_CATALOG', 'vyaapar_ai')}.{CFG('DATABRICKS_SCHEMA')}.{table}"
    r = httpx.post(
        f"{host}/api/2.0/sql/statements",
        headers={"Authorization": f"Bearer {CFG('DATABRICKS_TOKEN')}"},
        json={"warehouse_id": CFG("DATABRICKS_WAREHOUSE_ID"), "statement": f"SELECT * FROM {fq}",
              "wait_timeout": "50s", "format": "JSON_ARRAY", "disposition": "INLINE"},
        timeout=60,
    )
    r.raise_for_status()
    body = r.json()
    if body.get("status", {}).get("state") != "SUCCEEDED":
        raise RuntimeError(f"Databricks {table}: {body.get('status')}")
    cols = [c["name"] for c in body["manifest"]["schema"]["columns"]]
    return [{c: ("" if v is None else str(v)) for c, v in zip(cols, row)}
            for row in body.get("result", {}).get("data_array", [])]


def read_local(table: str) -> list[dict]:
    with open(ALIGNED / f"{table}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Data:
    def __init__(self):
        self.source = "local-aligned-dataset"
        self.source_detail = ""
        self.t: dict[str, list[dict]] = {}
        self.load()

    def load(self):
        if databricks_enabled():
            try:
                self.t = {n: read_databricks(n) for n in TABLES}
                self.source = "databricks"
                self.source_detail = f"{CFG('DATABRICKS_CATALOG')}.{CFG('DATABRICKS_SCHEMA')}"
            except Exception as e:  # fall back but say so
                self.t = {n: read_local(n) for n in TABLES}
                self.source_detail = f"Databricks failed ({e}); using datasets/aligned"
        else:
            self.t = {n: read_local(n) for n in TABLES}
            self.source_detail = "Databricks token/warehouse not configured; using datasets/aligned"
        log = ALIGNED / "alignment_log.json"
        self.alignment = json.loads(log.read_text()) if log.exists() else {}
        self._index()

    def _index(self):
        f = float
        self.products = {p["ProductID"]: p for p in self.t["products"]}
        self.categories = {c["CategoryID"]: c for c in self.t["categories"]}
        self.customers = {c["CustomerID"]: c for c in self.t["customers"]}
        self.suppliers = {s["SupplierID"]: s for s in self.t["suppliers"]}
        self.inventory = {i["ProductID"]: i for i in self.t["inventory"]}
        self.risk = {r["CustomerID"]: r for r in self.t["customer_risk_profile"]}
        # weighted average purchase cost per product (COGS basis)
        qty, spend = defaultdict(float), defaultdict(float)
        for po in self.t["purchase_orders"]:
            qty[po["ProductID"]] += f(po["QuantityOrdered"])
            spend[po["ProductID"]] += f(po["TotalAmountSpent"])
        self.unit_cost, self.cost_basis = {}, {}
        for pid, p in self.products.items():
            if qty[pid] > 0:
                self.unit_cost[pid] = spend[pid] / qty[pid]
                self.cost_basis[pid] = "purchase_orders weighted avg"
            else:
                self.unit_cost[pid] = f(p["DefaultSellingPrice"]) / max(f(p["StandardMarkup"]), 1e-9)
                self.cost_basis[pid] = "DefaultSellingPrice / StandardMarkup"
        self.sales_dates = sorted({s["SalesDate"] for s in self.t["sales_raw"]})

    def meta(self):
        return {
            "source": self.source,
            "source_detail": self.source_detail,
            "as_of": self.alignment.get("as_of", date.today().isoformat()),
            "date_offset_days": self.alignment.get("offset_days"),
            "sales_period": [self.sales_dates[0], self.sales_dates[-1]] if self.sales_dates else None,
            "note": "Demo dataset; dates aligned by a uniform offset. Amounts and records unchanged.",
        }


DATA = Data()
PRODUCT_PRICES = ProductPrices(CFG, partial(run_anakin_research, compare_retailers=True))
COLLECTIONS = CollectionStore(Path(CFG("COLLECTION_DATA_DIR", str(ROOT / "datasets" / "demo-collections"))))
LOCK = threading.Lock()


def jload(name, default):
    p = STATE / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def jsave(name, obj):
    path = STATE / name
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(obj, indent=2), encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    monitor = globals().get("POST_CALL_SYNC")
    if monitor and name in {"collection_outcomes.json", "research.json"}:
        monitor.wake()


def d(s: str) -> date:
    return datetime.strptime(s[:10], "%Y-%m-%d").date()


def inr(x: float) -> str:
    """Indian digit grouping, e.g. 12345678.9 -> ₹1,23,45,679"""
    n = int(round(x))
    s, neg = str(abs(n)), n < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = head + "," + tail
    return ("-₹" if neg else "₹") + s


# --------------------------------------------------------------------------- app
app = FastAPI(title="Vyapaar AI Backend", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

COLLECTION_TOOLS = CollectionTools(COLLECTIONS, CFG, jload, jsave, LOCK)
app.include_router(COLLECTION_TOOLS.router)
# Deploy only this entry point behind authenticated HTTPS for ElevenLabs tools.
# The main hackathon API (dummy login/admin/calling routes) stays on the LAN.
collection_tool_app = FastAPI(title="Vyapaar Collection Tools", docs_url=None, redoc_url=None, openapi_url=None)


@app.post("/api/admin/collection-connectivity-session")
def create_connectivity_session(req: Request):
    return COLLECTION_TOOLS.create_probe_session(req.headers.get("X-Collection-Tool-Key"))


@app.delete("/api/admin/collection-connectivity-session")
def remove_connectivity_session(req: Request):
    return COLLECTION_TOOLS.remove_probe_session(req.headers.get("X-Collection-Tool-Key"),
                                               req.headers.get("X-Collection-Session"))


@collection_tool_app.post("/api/collection-tools/{tool_name}")
async def scoped_collection_tool(tool_name: str, req: Request):
    # Never offer an arbitrary proxy URL or expose the rest of the demo API.
    if tool_name not in ("get_collection_context", "record_collection_outcome"):
        raise HTTPException(404, "Not found")
    chunks, size = [], 0
    async for chunk in req.stream():
        size += len(chunk)
        if size > 8192:
            raise HTTPException(413, "Tool request too large")
        chunks.append(chunk)
    headers = {"Content-Type": "application/json"}
    for name in ("X-Collection-Tool-Key", "X-Collection-Session"):
        if req.headers.get(name):
            headers[name] = req.headers[name]
    try:
        # Loopback only. All auth/session checks and JSON writes run in main's
        # process, avoiding independent file-state writers in the tool gateway.
        transport = getattr(collection_tool_app.state, "backend_transport", None)
        async with httpx.AsyncClient(timeout=20, transport=transport) as client:
            r = await client.post(f"http://127.0.0.1:8000/api/collection-tools/{tool_name}",
                                  headers=headers, content=b"".join(chunks))
        return Response(content=r.content, status_code=r.status_code, media_type="application/json")
    except httpx.HTTPError:
        raise HTTPException(503, "Collection backend unavailable; do not disclose unverified financial details")


def collection_data():
    if COLLECTIONS.error:
        raise HTTPException(503, f"Collection snapshot unavailable: {COLLECTIONS.error}")
    return COLLECTIONS


def collection_config():
    return COLLECTION_CONNECTIVITY.runtime_config(CFG, STATE)


def collection_connectivity():
    cfg = collection_config()
    blockers = EL_COLLECTION.blockers(cfg)
    if blockers:
        return {"available": False, "reason": "; ".join(blockers)}
    return COLLECTION_CONNECTIVITY.probe(cfg)


@app.get("/api/health")
def health():
    return {"ok": True, **DATA.meta(),
            "integrations": {
                "databricks": "connected" if DATA.source == "databricks" else "not configured",
                "anakin": "configured" if CFG("ANAKIN_API_KEY") else "missing key",
                "bolna": "configured" if CFG("BOLNA_API_KEY") else "missing key",
                "bolna_from_number": CFG("BOLNA_FROM_PHONE_NUMBER") or "account default",
                "elevenlabs_agent": CFG("ELEVENLABS_AGENT_ID") or "missing",
                "elevenlabs_signed_url": bool(CFG("ELEVENLABS_API_KEY")),
                "collection_provider": "ElevenLabs · Kartikey · Twilio",
                "collection_agent": COLLECTION_AGENT["id"],
                "collection_config_blockers": EL_COLLECTION.blockers(collection_config()),
                "collection_live_status": "Fresh scoped gateway check required in preview and before each new call; future uptime not guaranteed",
                "collection_data": COLLECTIONS.error or COLLECTIONS.meta()["source"],
                "collection_as_of": None if COLLECTIONS.error else COLLECTIONS.as_of,
            },
            "default_test_phone": CFG("DEFAULT_TEST_PHONE")}


@app.get("/api/meta")
def meta():
    return DATA.meta()


@app.post("/api/admin/reload")
def reload_data():
    with LOCK:
        DATA.load()
        COLLECTIONS.load()
    return {**DATA.meta(), "collection_meta": collection_data().meta()}


# ---- auth (hackathon: dummy login, no password) ---------------------------------
class LoginIn(BaseModel):
    name: str
    email: str
    business_name: Optional[str] = None


@app.post("/api/auth/login")
def login(body: LoginIn):
    if not body.name.strip() or not body.email.strip():
        raise HTTPException(400, "Name and email are required")
    user = {"name": body.name.strip(), "email": body.email.strip(),
            "business_name": (body.business_name or "").strip() or "My Business"}
    users = jload("users.json", {})
    users[user["email"].lower()] = user
    jsave("users.json", users)
    return {"token": uuid.uuid4().hex, "user": user, "note": "Demo login (no password)."}


# ---- dashboard -------------------------------------------------------------------
def sales_metrics(rows):
    rev = sum(float(s["TotalAmount"]) for s in rows)
    cogs = sum(float(s["Quantity"]) * DATA.unit_cost.get(s["ProductID"], 0) for s in rows)
    return rev, rev - cogs


@app.get("/api/dashboard")
def dashboard(period: str = "all"):
    sales = DATA.t["sales_raw"]
    last = d(DATA.sales_dates[-1])
    first = d(DATA.sales_dates[0])
    if period == "all":
        span = (last - first).days + 1
        cur_from, prev_from = first, None
        cur, prev = sales, []
        label, vs = "Full data period", None
    else:
        span = 7 if period == "weekly" else 1
        cur_from, prev_from = last - timedelta(days=span - 1), last - timedelta(days=2 * span - 1)
        cur = [s for s in sales if cur_from <= d(s["SalesDate"]) <= last]
        prev = [s for s in sales if prev_from <= d(s["SalesDate"]) < cur_from]
        label = "Last 7 days of data" if span == 7 else "Last day of data"
        vs = f"vs previous {span} days" if span > 1 else "vs previous day"
    rev, gp = sales_metrics(cur)
    prev_rev, prev_gp = sales_metrics(prev) if prev_from else (0, 0)

    pending = collection_data().pending
    pend_amt = float(sum((money(p["AmountPending"]) for p in pending), money(0)))
    overdue = [p for p in pending if int(p["DaysOverdue"]) > 0]
    low = [i for i in DATA.t["inventory"] if int(i["QuantityInStock"]) < int(i["ReorderPoint"])]

    def pct(a, b):
        return round((a - b) / b * 100, 1) if b and prev_from else None

    by_day = defaultdict(list)
    for s in sales:
        by_day[s["SalesDate"]].append(s)
    series = []
    for day in DATA.sales_dates:
        r, g = sales_metrics(by_day[day])
        series.append({"date": day, "revenue": round(r, 2), "gross_profit": round(g, 2),
                       "orders": len({x["CustomerID"] + x["SalesDate"] for x in by_day[day]})})

    top = defaultdict(float)
    for s in cur:
        top[s["ProductID"]] += float(s["TotalAmount"])
    top_products = [{"product_id": k, "name": DATA.products[k]["ProductName"], "revenue": round(v, 2)}
                    for k, v in sorted(top.items(), key=lambda x: -x[1])[:5]]

    pending_appr = [a for a in approvals_list() if a["Status"] == "Pending Approval"]
    return {
        "meta": DATA.meta(),
        "collection_meta": COLLECTIONS.meta(),
        "period": {"key": period, "label": label,
                   "from": cur_from.isoformat(), "to": last.isoformat(),
                   "compare_from": prev_from.isoformat() if prev_from else None,
                   "compare_to": (cur_from - timedelta(days=1)).isoformat() if prev_from else None},
        "kpis": [
            {"key": "revenue", "label": "Revenue", "value": round(rev, 2), "display": inr(rev),
             "delta_abs": round(rev - prev_rev, 2) if prev_from else None, "delta_pct": pct(rev, prev_rev), "vs": vs,
             "sub": f"{len(cur)} sale lines"},
            {"key": "gross_profit", "label": "Gross Profit", "value": round(gp, 2), "display": inr(gp),
             "delta_abs": round(gp - prev_gp, 2) if prev_from else None, "delta_pct": pct(gp, prev_gp), "vs": vs,
             "sub": f"{(gp / rev * 100) if rev else 0:.1f}% margin",
             "info": "Revenue minus purchase cost (weighted avg PO cost per unit)"},
            {"key": "pending", "label": "Pending Collections", "value": round(pend_amt, 2), "display": inr(pend_amt),
             "count": len(pending), "sub": f"{len(overdue)} overdue · snapshot {COLLECTIONS.as_of}",
             "info": COLLECTIONS.meta()["note"]},
            {"key": "low_stock", "label": "Low Stock Items", "value": len(low), "display": str(len(low)),
             "sub": f"of {len(DATA.t['inventory'])} products below reorder point"},
        ],
        "series": series,
        "top_products": top_products,
        "pending_approvals": len(pending_appr),
        "agents": agents_status(),
    }


def agents_status():
    return [
        {"key": "price", "name": "Price Advisor", "tech": "Anakin", "status": "online" if CFG("ANAKIN_API_KEY") else "offline"},
        {"key": "growth", "name": "Growth Simulator", "tech": DATA.source, "status": "online"},
        {"key": "supplier", "name": "Supplier Intelligence", "tech": "Bolna · Aarav", "status": "online"},
        {"key": "collection", "name": "Collection Agent", "tech": "ElevenLabs · Kartikey", "status": "not configured" if EL_COLLECTION.blockers(CFG) else "configured (unverified)"},
        {"key": "ledger", "name": "Ledger Agent", "tech": "Bolna · Priya", "status": "online"},
        {"key": "advisor", "name": "AI Advisor", "tech": "ElevenLabs", "status": "online" if CFG("ELEVENLABS_AGENT_ID") else "offline"},
    ]


@app.get("/api/agents")
def agents():
    return agents_status()


# ---- products / price advisor (Anakin) --------------------------------------------
def product_view(p):
    inv = DATA.inventory.get(p["ProductID"], {})
    cat = DATA.categories.get(p["CategoryID"], {})
    hist = [h for h in DATA.t["price_history"] if h["ProductID"] == p["ProductID"]]
    return {"product_id": p["ProductID"], "name": p["ProductName"], "category": cat.get("CategoryName", ""),
            "gst_rate": float(cat.get("GST_Rate", 0) or 0), "selling_price": float(p["DefaultSellingPrice"]),
            "unit_cost": round(DATA.unit_cost[p["ProductID"]], 2), "cost_basis": DATA.cost_basis[p["ProductID"]],
            "stock": int(inv.get("QuantityInStock", 0) or 0), "reorder_point": int(inv.get("ReorderPoint", 0) or 0),
            "supplier_id": p["SupplierID"], "unit": p["UnitOfMeasurement"],
            "price_history": [{"date": h["ChangeDate"], "old": float(h["OldPrice"]), "new": float(h["NewPrice"]),
                               "change_pct": float(h["ChangePercent"]), "notes": h["Notes"]} for h in hist]}


@app.get("/api/products")
def products(q: str = "", limit: int = 50):
    ql = q.lower().strip()
    rows = [p for p in DATA.t["products"] if not ql or ql in p["ProductName"].lower()]
    return [product_view(p) for p in rows[:limit]]


@app.get("/api/products/{pid}")
def product(pid: str):
    p = DATA.products.get(pid)
    if not p:
        raise HTTPException(404, "Product not found")
    return product_view(p)


PRICE_RE = re.compile(r"(?:₹|Rs\.?|INR)\s?([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)", re.I)


class ResearchIn(BaseModel):
    product_id: Optional[str] = None
    query: Optional[str] = None


MARKET_WATCH = MarketRefresh(DATA.t["products"], DATA.categories, CFG, run_anakin_research, STATE / "market-watch-cache.json")


def sync_excel_exports():
    # Only reports change; originals, Databricks, receivable balances and costs do not.
    cache = {**jload("market-watch-cache.json", {}), "research_history": jload("research.json", [])}
    return EXCEL_EXPORTS.sync(calls_list(), jload("collection_outcomes.json", []), DATA.t["products"],
                              DATA.t["purchase_orders"], DATA.t["suppliers"], cache)


@app.get("/api/excel/status")
def excel_status():
    try:
        result = sync_excel_exports()
        result["monitor"] = POST_CALL_SYNC.status()
        return result
    except (OSError, ValueError, RuntimeError) as error:
        raise HTTPException(503, f"Excel reports could not update ({type(error).__name__}); last phone copies remain available")


@app.get("/api/excel/files/{key}")
def excel_download(key: str):
    import hashlib
    try:
        path = EXCEL_EXPORTS.path(key)
    except KeyError:
        raise HTTPException(404, "Unknown Excel report")
    try:
        sync_excel_exports()
        content = path.read_bytes()
    except (OSError, ValueError, RuntimeError):
        raise HTTPException(503, "Excel download unavailable; try again after checking the backend")
    return Response(content=content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{path.name}"',
                             "X-Excel-SHA256": hashlib.sha256(content).hexdigest(), "Cache-Control": "no-store"})


POST_CALL_SYNC = PostCallSync(lambda: calls_list(), lambda c, **kwargs: refresh_call(c, **kwargs), sync_excel_exports)


@app.on_event("startup")
def start_post_call_sync():
    if not EXCEL_SYNC_DISABLED:
        POST_CALL_SYNC.start()


@app.on_event("shutdown")
def stop_post_call_sync():
    POST_CALL_SYNC.stop()


@app.post("/api/price-advisor/research")
def research(body: ResearchIn):
    if not CFG("ANAKIN_API_KEY"):
        raise HTTPException(503, "Anakin API key not configured")
    prod = DATA.products.get(body.product_id or "")
    name = prod["ProductName"] if prod else (body.query or "").strip()
    if not name:
        raise HTTPException(400, "product_id or query required")
    out = run_anakin_research(prod or name, CFG)
    if prod:
        MARKET_WATCH.record(out)
    hist = jload("research.json", [])
    hist.insert(0, out)
    jsave("research.json", hist[:50])
    return out


@app.get("/api/price-advisor/history")
def research_history():
    return jload("research.json", [])


@app.get("/api/market-watch")
def market_watch(q: str = "", category_id: Optional[str] = None):
    return MARKET_WATCH.snapshot(q, category_id)


@app.post("/api/market-watch/refresh")
def refresh_market_watch(body: ResearchIn):
    try:
        return MARKET_WATCH.refresh(body.product_id)
    except ValueError as error:
        raise HTTPException(404 if "not found" in str(error) else 503, str(error))


# ---- growth simulator --------------------------------------------------------------
def elasticity(category_id: Optional[str] = None):
    """Volume elasticity from real price_history: VolumeImpact% / Change%."""
    pts = []
    for h in DATA.t["price_history"]:
        p = DATA.products.get(h["ProductID"])
        if category_id and (not p or p["CategoryID"] != category_id):
            continue
        cp = float(h["ChangePercent"])
        if cp:
            pts.append(float(h["VolumeImpactPercent"]) / cp)
    if not pts and category_id:
        e_all, n_all, _ = elasticity(None)
        return e_all, n_all, "all categories (no price history for this category)"
    e = sum(pts) / len(pts) if pts else 0.0
    return e, len(pts), "category" if category_id else "all categories"


class SimIn(BaseModel):
    price_change_pct: float
    category_id: Optional[str] = None


@app.get("/api/growth/baseline")
def growth_baseline(category_id: Optional[str] = None):
    rows = [s for s in DATA.t["sales_raw"]
            if not category_id or DATA.products[s["ProductID"]]["CategoryID"] == category_id]
    rev, gp = sales_metrics(rows)
    return {"meta": DATA.meta(), "category_id": category_id, "revenue": round(rev, 2), "gross_profit": round(gp, 2),
            "gross_margin_pct": round(gp / rev * 100, 2) if rev else 0, "units": sum(int(s["Quantity"]) for s in rows),
            "period": DATA.meta()["sales_period"],
            "categories": [{"id": c["CategoryID"], "name": c["CategoryName"]} for c in DATA.t["categories"]],
            "initiatives": DATA.t["growth_initiatives"]}


@app.post("/api/growth/simulate")
def simulate(body: SimIn):
    p = body.price_change_pct / 100.0
    e, n, scope = elasticity(body.category_id)
    rows = [s for s in DATA.t["sales_raw"]
            if not body.category_id or DATA.products[s["ProductID"]]["CategoryID"] == body.category_id]
    base_rev = base_gp = new_rev = new_gp = 0.0
    base_units = new_units = 0.0
    vol_factor = max(0.0, 1 + e * p)
    for s in rows:
        q, price, cost = float(s["Quantity"]), float(s["UnitPrice"]), DATA.unit_cost[s["ProductID"]]
        nq = q * vol_factor
        base_rev += q * price
        base_gp += q * (price - cost)
        new_rev += nq * price * (1 + p)
        new_gp += nq * (price * (1 + p) - cost)
        base_units += q
        new_units += nq
    return {
        "is_estimate": True,
        "meta": DATA.meta(),
        "inputs": {"price_change_pct": body.price_change_pct, "category_id": body.category_id},
        "baseline": {"revenue": round(base_rev, 2), "gross_profit": round(base_gp, 2), "units": round(base_units),
                     "gross_margin_pct": round(base_gp / base_rev * 100, 2) if base_rev else 0},
        "simulated": {"revenue": round(new_rev, 2), "gross_profit": round(new_gp, 2), "units": round(new_units),
                      "gross_margin_pct": round(new_gp / new_rev * 100, 2) if new_rev else 0},
        "change": {"revenue_pct": round((new_rev - base_rev) / base_rev * 100, 2) if base_rev else 0,
                   "gross_profit_pct": round((new_gp - base_gp) / base_gp * 100, 2) if base_gp else 0},
        "assumptions": [
            f"Baseline = actual sales {DATA.meta()['sales_period'][0]} to {DATA.meta()['sales_period'][1]} ({len(rows)} line items).",
            f"Volume elasticity {e:.3f} = mean(VolumeImpact% / PriceChange%) over {n} real price changes ({scope}).",
            "Unit cost = weighted average purchase-order cost; unchanged by the price change.",
            "price_history notes say volume dips usually recovered within days, so this is a conservative short-term estimate.",
        ],
    }


# ---- suppliers ---------------------------------------------------------------------
@app.get("/api/suppliers")
def suppliers(q: str = ""):
    pos = defaultdict(list)
    for po in DATA.t["purchase_orders"]:
        pos[po["SupplierID"]].append(po)
    ints = defaultdict(list)
    for i in DATA.t["supplier_interactions"]:
        ints[i["SupplierID"]].append(i)
    out = []
    for s in DATA.t["suppliers"]:
        if q and q.lower() not in (s["SupplierName"] + s["PrimaryCategory"] + s["ContactPerson"]).lower():
            continue
        sp = pos[s["SupplierID"]]
        si = sorted(ints[s["SupplierID"]], key=lambda x: x["Date"])
        out.append({"supplier_id": s["SupplierID"], "name": s["SupplierName"], "contact_person": s["ContactPerson"],
                    "email": s["ContactEmail"], "phone": s["Phone"], "category": s["PrimaryCategory"],
                    "reliability": int(s["ReliabilityScore"]), "po_count": len(sp),
                    "total_spend": round(sum(float(p["TotalAmountSpent"]) for p in sp), 2),
                    "last_po": max((p["PODate"] for p in sp), default=None),
                    "last_event": si[-1] if si else None})
    return sorted(out, key=lambda x: -x["total_spend"])


@app.get("/api/suppliers/{sid}")
def supplier(sid: str):
    s = DATA.suppliers.get(sid)
    if not s:
        raise HTTPException(404, "Supplier not found")
    base = next(x for x in suppliers() if x["supplier_id"] == sid)
    pos = sorted([p for p in DATA.t["purchase_orders"] if p["SupplierID"] == sid], key=lambda x: x["PODate"], reverse=True)
    prods = [product_view(p) for p in DATA.t["products"] if p["SupplierID"] == sid]
    return {**base,
            "purchase_orders": [{**p, "ProductName": DATA.products.get(p["ProductID"], {}).get("ProductName", "")} for p in pos],
            "interactions": sorted([i for i in DATA.t["supplier_interactions"] if i["SupplierID"] == sid],
                                   key=lambda x: x["Date"], reverse=True),
            "products": prods, "low_stock": [p for p in prods if p["stock"] < p["reorder_point"]],
            "calls": [c for c in calls_list() if c.get("target", {}).get("supplier_id") == sid]}


# ---- collections -------------------------------------------------------------------
def receivable_view(p):
    store = collection_data()
    c = store.contact(p)
    return {"invoice_id": p["InvoiceID"], "invoice_date": p["InvoiceDate"], "due_date": p["DueDate"],
            "customer_id": p["CustomerID"], "customer_name": c.get("ContactName", ""), "shop_name": c.get("DisplayName", ""),
            "phone": normalize_phone(c.get("PhoneE164", "")), "amount": float(money(p["AmountOutstanding"])), "days_overdue": int(p["DaysOverdueAsOf"]),
            "risk_tier": c.get("RiskTier"), "reliability": c.get("PaymentReliabilityScore"),
            "preferred_channel": c.get("PreferredChannel"), "language": c.get("Language"), "do_not_dial": True,
            "aging_bucket": p["AgingBucket"], "approval_required": c.get("ApprovalRequired", "False").lower() == "true",
            "suggested_next_action": c.get("SuggestedNextAction"), "opted_out": COLLECTION_TOOLS.opted_out(p["CustomerID"]),
            "as_of": store.as_of}


@app.get("/api/collections")
def collections(filter: str = "overdue", q: str = ""):
    rows = [receivable_view(p) for p in collection_data().pending]
    if filter == "overdue":
        rows = [r for r in rows if r["days_overdue"] > 0]
    elif filter == "high":
        rows = [r for r in rows if r["risk_tier"] == "High"]
    if q:
        rows = [r for r in rows if q.lower() in (r["customer_name"] + r["shop_name"] + r["invoice_id"]).lower()]
    rows.sort(key=lambda r: (-r["days_overdue"], -r["amount"]))
    total = float(sum((money(r["amount"]) for r in rows), money(0)))
    return {"meta": COLLECTIONS.meta(), "total": total, "total_display": inr(total), "count": len(rows), "items": rows}


@app.get("/api/collections/summary")
def collection_summary():
    store = collection_data()
    return {"meta": store.meta(), "aging": store.t["aging_summary"],
            "policy": store.t["collection_policy"], "reminder_templates": store.t["reminder_templates"],
            "validation": store.report, "policy_note": "Reference only. No automatic fees/legal action/payment links. Customer requests require owner review."}


@app.get("/api/collections/{invoice_id}")
def collection(invoice_id: str):
    store = collection_data()
    p = store.invoices.get(invoice_id)
    if not p:
        raise HTTPException(404, "Invoice not found")
    return {**receivable_view(p),
            "meta": store.meta(), "status": p["Status"], "receivable": p,
            "risk_profile": store.risk.get(p["CustomerID"]),
            "interactions": sorted(store.related("collections_interactions", invoice_id), key=lambda x: x["Date"], reverse=True),
            "payments": store.related("payments_received", invoice_id), "promises": store.related("payment_promises", invoice_id),
            "historical_call_logs": store.related("ai_call_logs", invoice_id), "policy": store.policy(p),
            "outcomes": [r for r in jload("collection_outcomes.json", []) if r["invoice_id"] == invoice_id],
            "calls": [c for c in calls_list() if c.get("target", {}).get("invoice_id") == invoice_id]}


# ---- ledger ------------------------------------------------------------------------
@app.get("/api/ledger")
def ledger(limit: int = 100):
    return ledger_snapshot(limit, refresh_calls=True)


def ledger_snapshot(limit: int, *, refresh_calls: bool):
    entries = []
    for i in DATA.t["invoices"]:
        entries.append({"date": i["InvoiceDate"], "type": "Sale invoice", "ref": i["InvoiceID"],
                        "party": DATA.customers.get(i["CustomerID"], {}).get("DisplayName", i["CustomerID"]),
                        "debit": 0.0, "credit": float(i["TotalInvoiceValue"]), "status": i["Status"]})
    for po in DATA.t["purchase_orders"]:
        entries.append({"date": po["PODate"], "type": "Purchase order", "ref": po["PO_ID"],
                        "party": DATA.suppliers.get(po["SupplierID"], {}).get("SupplierName", po["SupplierID"]),
                        "debit": float(po["TotalAmountSpent"]), "credit": 0.0, "status": "Recorded"})
    for e in DATA.t["expenses"]:
        entries.append({"date": e["ExpenseDate"], "type": f"Expense · {e['ExpenseCode']}", "ref": e["ExpenseID"],
                        "party": e["Description"], "debit": float(e["AmountSpent"]), "credit": 0.0, "status": "Recorded"})
    entries.sort(key=lambda x: (x["date"], x["ref"]), reverse=True)
    pending = [x for x in entries if x["status"] == "Pending"]
    tot_in = sum(x["credit"] for x in entries)
    tot_out = sum(x["debit"] for x in entries)
    ledger_calls = [call_view(refresh_call(c) if refresh_calls else c)
                    for c in calls_list() if c.get("purpose") == "LEDGER"]
    drafts = [e for e in LEDGER_ENTRIES.list_entries() if e.get("status") == "PENDING_REVIEW"]
    return {"meta": DATA.meta(),
            "summary": {"sales_invoiced": round(tot_in, 2), "purchases": round(sum(float(p["TotalAmountSpent"]) for p in DATA.t["purchase_orders"]), 2),
                        "expenses": round(sum(float(e["AmountSpent"]) for e in DATA.t["expenses"]), 2),
                        "net": round(tot_in - tot_out, 2), "pending_entries": len(pending),
                        "last_update_date": entries[0]["date"] if entries else None},
            "pending": pending[:limit], "entries": entries[:limit],
            "calls": ledger_calls, "new_entries": drafts[:limit], "new_entry_count": len(drafts)}


class LedgerStatementIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    source: Literal["BOSS_VOICE", "MANUAL_STATEMENT"] = "BOSS_VOICE"
    source_id: Optional[str] = Field(default=None, max_length=160)


@app.post("/api/ledger/voice-entry")
def ledger_voice_entry(body: LedgerStatementIn):
    return LEDGER_ENTRIES.capture_statement(body.text, body.source, body.source_id)


@app.post("/api/ledger/entries/{entry_id}/dismiss")
def ledger_dismiss(entry_id: str):
    try:
        return LEDGER_ENTRIES.dismiss(entry_id)
    except ValueError:
        raise HTTPException(404, "Ledger entry not found")


# ---- approvals ---------------------------------------------------------------------
def approvals_list():
    state = jload("approvals.json", {})
    out = []
    for a in DATA.t["approval_queue"]:
        s = state.get(a["ActionID"])
        out.append({**a, "Status": s["status"] if s else a["Status"], "decided_at": s["at"] if s else None,
                    "decided_by": s["by"] if s else None})
    return sorted(out, key=lambda x: x["ProposedDate"], reverse=True)


class DecisionIn(BaseModel):
    decision: str  # approve | reject
    by: Optional[str] = None


@app.get("/api/approvals")
def approvals():
    return approvals_list()


@app.post("/api/approvals/{action_id}")
def decide(action_id: str, body: DecisionIn):
    if action_id not in {a["ActionID"] for a in DATA.t["approval_queue"]}:
        raise HTTPException(404, "Action not found")
    if body.decision not in ("approve", "reject"):
        raise HTTPException(400, "decision must be approve or reject")
    state = jload("approvals.json", {})
    state[action_id] = {"status": "Approved" if body.decision == "approve" else "Rejected",
                        "at": datetime.now().isoformat(timespec="seconds"), "by": body.by or "owner"}
    jsave("approvals.json", state)
    return next(a for a in approvals_list() if a["ActionID"] == action_id)


# ---- calls (Collections: ElevenLabs; Supplier/Ledger: Bolna) ----------------------
E164 = re.compile(r"^\+[1-9]\d{9,14}$")


class CallIn(BaseModel):
    purpose: str            # COLLECTION | SUPPLIER | LEDGER
    target_id: str          # InvoiceID | PO_ID | "ledger"
    phone: str              # number to dial (owner-supplied test number)
    confirm: bool = False
    owner_name: Optional[str] = None
    business_name: Optional[str] = None
    language: Optional[str] = None


def build_call(body: CallIn):
    if body.purpose == "COLLECTION":
        p = collection_data().invoices.get(body.target_id)
        if not p:
            raise HTTPException(404, "Invoice not found")
        if money(p["AmountOutstanding"]) <= 0:
            raise HTTPException(409, "Invoice has no pending balance in the supplied snapshot")
        rv = receivable_view(p)
        if not rv["customer_name"]:
            raise HTTPException(409, "Intended contact name is missing; cannot use the configured opening")
        return ({"contact_name": rv["customer_name"], "customer_id": rv["customer_id"], "invoice_id": rv["invoice_id"],
                 "language": body.language or rv.get("language") or "Hindi", "snapshot_as_of": COLLECTIONS.as_of,
                 "data_mode": "supplied_demo_snapshot"},
                {"invoice_id": rv["invoice_id"], "customer_id": rv["customer_id"], "name": rv["customer_name"],
                 "label": f"{rv['shop_name']} · {inr(rv['amount'])}"})
    if body.purpose == "SUPPLIER":
        po = next((x for x in DATA.t["purchase_orders"] if x["PO_ID"] == body.target_id), None)
        if not po:
            raise HTTPException(404, "Purchase order not found")
        s = DATA.suppliers[po["SupplierID"]]
        prod = DATA.products.get(po["ProductID"], {})
        return ({"supplier_company": s["SupplierName"], "contact_person": s["ContactPerson"], "contact_name": s["ContactPerson"],
                 "call_purpose": "purchase order follow-up", "item_category": s["PrimaryCategory"],
                 "po_number": po["PO_ID"], "quantity_required": po["QuantityOrdered"],
                 "expected_delivery_date": "to be confirmed on call", "payment_terms": "to be confirmed on call",
                 "last_quoted_price": po["CostPerUnit"]},
                {"supplier_id": s["SupplierID"], "po_id": po["PO_ID"], "name": s["ContactPerson"],
                 "label": f"{s['SupplierName']} · {po['PO_ID']} · {prod.get('ProductName', '')}"})
    if body.purpose == "LEDGER":
        lg = ledger(limit=5)
        first = lg["pending"][0] if lg["pending"] else None
        return ({"owner_name": body.owner_name or "Owner", "business_name": body.business_name or "My Business",
                 "last_update_date": lg["summary"]["last_update_date"] or "",
                 "pending_entries_count": str(lg["summary"]["pending_entries"]),
                 "entry_detail": f"{first['ref']} {first['party']} {inr(first['credit'])}" if first else "none",
                 "update_area": "pending sale invoices"},
                {"name": body.owner_name or "Owner", "label": f"{lg['summary']['pending_entries']} pending ledger entries"})
    raise HTTPException(400, "purpose must be COLLECTION, SUPPLIER or LEDGER")


def calls_list():
    return jload("calls.json", [])


def save_call(call):
    with LOCK:
        calls = calls_list()
        for i, c in enumerate(calls):
            if c["id"] == call["id"]:
                calls[i] = call
                break
        else:
            calls.insert(0, call)
        jsave("calls.json", calls)


@app.post("/api/calls/preview")
def call_preview(body: CallIn):
    user_data, target = build_call(body)
    a = COLLECTION_AGENT if body.purpose == "COLLECTION" else BOLNA_AGENTS[body.purpose]
    provider = "elevenlabs" if body.purpose == "COLLECTION" else "bolna"
    blocked = EL_COLLECTION.blockers(collection_config()) if provider == "elevenlabs" else []
    opted = provider == "elevenlabs" and COLLECTION_TOOLS.opted_out(target["customer_id"])
    connectivity = None
    if provider == "elevenlabs" and not blocked and not opted:
        connectivity = collection_connectivity()
        if not connectivity["available"]:
            blocked.append(connectivity["reason"])
    return {"agent": f"{a['name']} ({a['role']})", "provider": provider, "user_data": user_data, "target": target,
            "config_blockers": blocked, "can_call": not blocked and not opted,
            "blocked_reason": "This customer opted out of calls." if opted else None,
            "tool_connectivity": connectivity,
            "warning": "Dataset phones are synthetic and blocked. Use your own consenting test number. Collections uses a historical demo snapshot, not current verified debt."
                       + (" Configuration required: " + "; ".join(blocked) if blocked else "") + (" Customer opted out." if opted else "")}


@app.post("/api/calls")
def make_call(body: CallIn):
    if not body.confirm:
        raise HTTPException(400, "Call requires explicit confirmation (confirm=true)")
    phone = validate_call_phone(body.phone)
    user_data, target = build_call(body)
    if body.purpose == "COLLECTION":
        if COLLECTION_TOOLS.opted_out(target["customer_id"], phone):
            raise HTTPException(409, "Customer/recipient opted out; no further Collection calls")
        cfg = collection_config()
        missing = EL_COLLECTION.blockers(cfg)
        if missing:
            raise HTTPException(503, "ElevenLabs Collections not ready: " + "; ".join(missing))
        connectivity = collection_connectivity()
        if not connectivity["available"]:
            raise HTTPException(503, "Collection call not submitted: " + connectivity["reason"] + ". Restore the HTTPS gateway before retrying.")
        call = {"id": uuid.uuid4().hex[:12], "purpose": body.purpose, "provider": "elevenlabs",
                "agent": COLLECTION_AGENT["name"], "agent_role": COLLECTION_AGENT["role"], "agent_id": COLLECTION_AGENT["id"],
                "phone": phone, "target": target, "user_data": user_data, "status": "SUBMITTING",
                "created_at": datetime.now().isoformat(timespec="seconds"), "execution_id": None,
                "conversation_id": None, "twilio_call_sid": None, "transcript": None, "extracted_data": None,
                "recording_url": None, "error": None, "raw_status": None, "collection_meta": COLLECTIONS.meta()}
        token = COLLECTION_TOOLS.session(call)
        save_call(call)
        EL_COLLECTION.submit(call, cfg, {**user_data, "secret__collection_tool_token": token})
        save_call(call)
        return call
    return submit_bolna_call(body.purpose, phone, user_data, target, body.language)


def validate_call_phone(value):
    phone = re.sub(r"[^\d+]", "", value)
    if not E164.match(phone):
        raise HTTPException(400, "Phone must be E.164, e.g. +919876543210")
    dataset_phones = {normalize_phone(c["Phone"]) for c in DATA.t["customers"]} | {normalize_phone(s["Phone"]) for s in DATA.t["suppliers"]} | COLLECTIONS.dataset_phones
    if phone in dataset_phones:
        raise HTTPException(400, "This number is from the demo dataset and is blocked (do-not-dial).")
    return phone


def submit_bolna_call(purpose, phone, user_data, target, language=None):
    key, agent = CFG("BOLNA_API_KEY"), BOLNA_AGENTS.get(purpose)
    if not key or not agent or not agent["id"]:
        raise HTTPException(503, "Bolna not configured for this agent")
    payload = {"agent_id": agent["id"], "recipient_phone_number": phone, "user_data": user_data}
    if CFG("BOLNA_FROM_PHONE_NUMBER"):
        payload["from_phone_number"] = CFG("BOLNA_FROM_PHONE_NUMBER")
    if language:
        payload["agent_data"] = {"language": language}
    call = {"id": uuid.uuid4().hex[:12], "purpose": purpose, "agent": agent["name"], "agent_role": agent["role"],
            "provider": "bolna", "agent_id": agent["id"],
            "phone": phone, "target": target, "user_data": user_data, "status": "SUBMITTING",
            "created_at": datetime.now().isoformat(timespec="seconds"), "execution_id": None,
            "transcript": None, "extracted_data": None, "recording_url": None, "error": None, "raw_status": None}
    try:
        r = httpx.post("https://api.bolna.ai/call", headers={"Authorization": f"Bearer {key}"}, json=payload, timeout=30)
        body_json = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"message": r.text}
        if r.status_code >= 400:
            call.update(status="FAILED", error=body_json.get("message") or str(body_json))
        else:
            call.update(status="QUEUED", execution_id=body_json.get("execution_id"), raw_status=body_json.get("status"))
    except httpx.HTTPError as e:
        call.update(status="FAILED", error=str(e))
    save_call(call)
    return call


STATUS_MAP = {"queued": "QUEUED", "scheduled": "QUEUED", "initiated": "RINGING", "ringing": "RINGING",
              "in-progress": "IN_PROGRESS", "call-disconnected": "IN_PROGRESS", "completed": "COMPLETED",
              "no-answer": "NO_ANSWER", "busy": "BUSY", "failed": "FAILED", "error": "FAILED",
              "canceled": "FAILED", "balance-low": "FAILED", "stopped": "FAILED"}


def refresh_call(call, force_excel=False):
    if call.get("provider") == "elevenlabs":
        EL_COLLECTION.refresh(call, CFG, force=force_excel or (call.get("status") == "COMPLETED" and call.get("excel_ready") is False))
        mark_excel_ready(call)
        save_call(call)
        return call
    # Records without provider were created before migration and remain Bolna.
    must_verify_ledger = bool(call.get("ledger_transcript_needs_verification"))
    must_verify_excel = force_excel or bool(call.get("excel_transcript_needs_verification"))
    if not call.get("execution_id") or (not must_verify_ledger and not must_verify_excel and call["status"] in ("COMPLETED", "NO_ANSWER", "BUSY", "FAILED")):
        if not must_verify_ledger:
            capture_ledger_call(call)
        return call
    try:
        r = httpx.get(f"https://api.bolna.ai/executions/{call['execution_id']}",
                      headers={"Authorization": f"Bearer {CFG('BOLNA_API_KEY')}"}, timeout=20)
        if r.status_code == 200:
            ex = r.json()
            if (ex.get("id") and ex["id"] != call["execution_id"]) or (ex.get("agent_id") and call.get("agent_id") and ex["agent_id"] != call["agent_id"]):
                call["poll_error"] = "Provider returned a mismatched execution/agent; data ignored"
                return call
            raw = (ex.get("status") or "").lower()
            call.update(raw_status=raw, status=STATUS_MAP.get(raw, call["status"]),
                        transcript=ex.get("transcript") or call.get("transcript"),
                        extracted_data=ex.get("extracted_data") or call.get("extracted_data"),
                        recording_url=(ex.get("telephony_data") or {}).get("recording_url") or call.get("recording_url"),
                        duration=ex.get("conversation_duration"), updated_at=datetime.now().isoformat(timespec="seconds"))
            if ex.get("transcript"):
                call.pop("ledger_transcript_needs_verification", None)
                call.pop("excel_transcript_needs_verification", None)
                call["excel_transcript_verified"] = True
                call["excel_transcript_source"] = "authenticated-bolna-execution"
                if raw == "completed" and call.get("target", {}).get("order_workflow") == "request_supplier_approval":
                    call["supplier_order_transcript_final"] = True
            if raw == "completed" and call.get("target", {}).get("order_workflow") == "request_supplier_approval":
                call.setdefault("excel_finalization_started_at", datetime.now().astimezone().isoformat())
            mark_excel_ready(call)
            save_call(call)
    except httpx.HTTPError:
        pass
    if not call.get("ledger_transcript_needs_verification"):
        capture_ledger_call(call)
    return call


def mark_excel_ready(call):
    from datetime import timezone
    call["excel_ready"] = bool(call.get("excel_transcript_verified") and (call.get("transcript_turns") or call.get("transcript"))
                               and not call.get("excel_transcript_needs_verification"))
    if call.get("status") == "COMPLETED" and not call["excel_ready"]:
        call.setdefault("excel_finalization_started_at", datetime.now(timezone.utc).isoformat())


def capture_ledger_call(call):
    try:
        LEDGER_ENTRIES.ingest_call(call)
        call.pop("ledger_entry_error", None)
    except (RuntimeError, OSError):
        # A draft-storage failure must not break the existing call workflow.
        call["ledger_entry_error"] = "Ledger notes could not be saved; open Ledger to retry."


@app.get("/api/calls")
def get_calls(agent: Optional[str] = None):
    calls = [call_view(refresh_call(c)) for c in calls_list()]
    return [c for c in calls if not agent or c["purpose"] == agent]


@app.get("/api/calls/{cid}")
def get_call(cid: str):
    c = next((x for x in calls_list() if x["id"] == cid), None)
    if not c:
        raise HTTPException(404, "Call not found")
    return call_view(refresh_call(c))


@app.post("/api/webhooks/bolna")
async def bolna_webhook(req: Request):
    ev = await req.json()
    exid = ev.get("id") or ev.get("execution_id")
    for c in calls_list():
        if exid and c.get("provider", "bolna") == "bolna" and c.get("execution_id") == exid:
            raw = (ev.get("status") or "").lower()
            c.update(raw_status=raw, status=STATUS_MAP.get(raw, c["status"]),
                     transcript=ev.get("transcript") or c.get("transcript"),
                     extracted_data=ev.get("extracted_data") or c.get("extracted_data"))
            if c.get("purpose") == "LEDGER":
                # This legacy webhook has no provider authentication. Only a
                # subsequent credentialed Bolna GET may supply Ledger drafts.
                c["ledger_transcript_needs_verification"] = True
            c["excel_transcript_verified"] = False
            c["excel_transcript_needs_verification"] = True
            save_call(c)
    return {"ok": True}


# ---- AI Advisor (Boss Agent) -------------------------------------------------------
@app.get("/api/advisor/session")
def advisor_session():
    agent = CFG("ELEVENLABS_AGENT_ID")
    if not agent:
        raise HTTPException(503, "ElevenLabs agent not configured")
    if CFG("ELEVENLABS_API_KEY"):
        try:
            r = httpx.get("https://api.elevenlabs.io/v1/convai/conversation/get-signed-url",
                          params={"agent_id": agent}, headers={"xi-api-key": CFG("ELEVENLABS_API_KEY")}, timeout=20)
            r.raise_for_status()
            return {"agent_id": agent, "ws_url": r.json()["signed_url"], "mode": "signed"}
        except httpx.HTTPError as e:
            return {"agent_id": agent, "ws_url": f"wss://api.elevenlabs.io/v1/convai/conversation?agent_id={agent}",
                    "mode": "public", "warning": f"signed URL failed: {e}"}
    return {"agent_id": agent, "ws_url": f"wss://api.elevenlabs.io/v1/convai/conversation?agent_id={agent}", "mode": "public"}


@app.get("/api/advisor/context")
def advisor_context():
    """Compact real-data briefing passed to the ElevenLabs agent as contextual_update."""
    db = dashboard()
    k = {x["key"]: x for x in db["kpis"]}
    col = collections()
    top = col["items"][:3]
    return {"text": (
        f"Business data ({db['meta']['source']}, sales period {db['period']['from']} to {db['period']['to']}): "
        f"revenue {k['revenue']['display']}, gross profit {k['gross_profit']['display']}, "
        f"pending collections {k['pending']['display']} across {k['pending']['count']} invoices from a separate supplied demo snapshot as of {COLLECTIONS.as_of}, not today's debt, "
        f"{k['low_stock']['display']} low-stock products, {db['pending_approvals']} actions awaiting approval. "
        "Top overdue: " + "; ".join(f"{r['shop_name']} {inr(r['amount'])} {r['days_overdue']} days" for r in top) + ".")}


class ProductPriceRequest(BaseModel):
    query: str = Field(default="", max_length=160)


@app.post("/api/product-prices/check")
def check_product_prices(body: ProductPriceRequest):
    query = " ".join(body.query.split())
    if query:
        names = [query]
    else:
        quantity = defaultdict(float)
        for sale in DATA.t["sales_raw"]:
            quantity[sale["ProductID"]] += float(sale["Quantity"])
        ranked = sorted(DATA.products.values(), key=lambda product: -quantity[product["ProductID"]])
        # Single-unit catalog variants are more directly comparable across retailers.
        names = []
        for product in ranked:
            name = product["ProductName"]
            pack = re.search(r"\s*\(pack of (\d+)\)\s*$", name, re.I)
            if pack and pack.group(1) != "1":
                continue
            name = name[:pack.start()].strip() if pack else name
            if name not in names:
                names.append(name)
            if len(names) == 3:
                break
    try:
        return PRODUCT_PRICES.check(names)
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error


class KhataShopRequest(BaseModel):
    name: str = Field(max_length=160)


class KhataSuggestionRequest(BaseModel):
    text: str = Field(max_length=16000)


@app.post("/api/khata/shops")
def create_khata_shop(body: KhataShopRequest):
    if not body.name.strip():
        raise HTTPException(400, "Enter the shop name.")
    return KHATA.create_shop(body.name.strip())


@app.post("/api/khata/suggest")
def suggest_khata_rows(body: KhataSuggestionRequest):
    return suggest_entries(body.text)


@app.post("/api/khata/pages")
def save_khata_page(body: KhataPage, token: str = Header(default="", alias="X-Khata-Token")):
    try:
        return KHATA.save(token, body)
    except PermissionError as error:
        raise HTTPException(401, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/khata/search")
def search_khata(q: str = Query(default="", max_length=160),
                 token: str = Header(default="", alias="X-Khata-Token")):
    try:
        return KHATA.search(token, q)
    except PermissionError as error:
        raise HTTPException(401, str(error)) from error


class ChatIn(BaseModel):
    message: str
    owner_name: Optional[str] = None
    message_id: Optional[str] = Field(default=None, max_length=160)


def _pct(msg):
    m = re.search(r"([+-]?\d+(?:\.\d+)?)\s*(?:%|percent)", msg)
    if not m:
        return None
    v = float(m.group(1))
    if re.search(r"decreas|reduc|lower|cut|drop|kam|ghata", msg) and v > 0:
        v = -v
    return v


def _find_product(msg):
    ml = msg.lower()
    best, score = None, 0
    for p in DATA.t["products"]:
        words = [w for w in re.findall(r"[a-z0-9]+", p["ProductName"].lower()) if len(w) > 2]
        s = sum(1 for w in words if w in ml)
        if s > score:
            best, score = p, s
    return best if score >= 2 or (best and score == 1 and len(msg.split()) <= 4) else None


@app.post("/api/advisor/chat")
def advisor_chat(body: ChatIn, khata_token: Annotated[str, Header(alias="X-Khata-Token")] = ""):
    return route_advisor(body, khata_token)


def route_advisor(body: ChatIn, khata_token: str = "", *, dry_run: bool = False):
    """Boss Agent router: picks the specialist agent and answers from its real output."""
    msg = body.message.strip()
    ml = msg.lower()
    trace = []
    if khata_token and re.search(r"\b(?:khata|hisaab|hisab)\b|खाता|हिसाब", ml):
        query = re.sub(
            r"\b(?:please|show|find|search|look|up|what|is|was|are|does|how|much|who|the|my|me|of|on|for|"
            r"from|in|khata|hisaab|hisab|transactions?|entries|entry|records?|owes?|balance|total|dues?)\b|खाता|हिसाब",
            " ", ml
        )
        query = " ".join(re.findall(r"[^\W_]+(?:[.,/-][^\W_]+)*", query))[:160]
        matches = search_khata(query, khata_token)
        lines = [" · ".join(value for value in (
            row["party"], row["entry_date"], row["details"][:160],
            f"₹{row['amount']}" if row["amount"] else "", row["direction"]) if value)
            for row in matches["entries"][:8]]
        if not lines:
            lines = [page["text"][:250] for page in matches["pages"][:3]]
        return {"agent": "ledger", "text": "Saved khata entries:\n" + "\n".join(lines) if lines
                else "I couldn't find a matching entry in your saved khata.",
                "data": None, "trace": [{"agent": "Khata", "detail": "Onboarded shop records"}]}
    if dry_run and parse_receivable_statement(msg):
        return {"agent": "ledger", "text": "Ledger routing matched a receivable statement. Dry run skipped saving it.",
                "trace": [{"agent": "Ledger Agent", "detail": "Draft entry preview"}]}
    note = {} if dry_run else LEDGER_ENTRIES.capture_statement(msg, "BOSS_CHAT", body.message_id)
    if note.get("entry"):
        entry = note["entry"]
        amount_display = inr(int(entry["amount"]))
        paise = f"{entry['amount']:.2f}".rsplit(".", 1)[-1]
        if paise != "00":
            amount_display += "." + paise
        text = (f"{'Saved a new' if note['created'] else 'Already saved this'} Ledger entry: "
                f"{entry['party']} owes you {amount_display}. It is marked Needs review on the Ledger Agent page; "
                "your recorded book balances and original dataset have not been changed.")
        return {"agent": "ledger", "text": text, "data": note,
                "trace": [{"agent": "Ledger Agent", "detail": "User-stated entry · Needs review"}]}
    pct = _pct(ml)
    if pct is not None and re.search(r"price|daam|rate|increase|decrease|what if|simulate|badha|kam", ml):
        cat = next((c["CategoryID"] for c in DATA.t["categories"] if c["CategoryName"].lower() in ml), None)
        r = simulate(SimIn(price_change_pct=pct, category_id=cat))
        trace.append({"agent": "Growth Simulator", "detail": f"{pct:+g}% price scenario"})
        b, s = r["baseline"], r["simulated"]
        text = (f"Estimate for a {pct:+g}% price change{' in ' + DATA.categories[cat]['CategoryName'] if cat else ''}: "
                f"revenue {inr(b['revenue'])} → {inr(s['revenue'])} ({r['change']['revenue_pct']:+.1f}%), "
                f"gross profit {inr(b['gross_profit'])} → {inr(s['gross_profit'])} ({r['change']['gross_profit_pct']:+.1f}%). "
                "This is a simulated estimate based on your past price changes.")
        return {"agent": "growth", "text": text, "data": r, "trace": trace}
    if re.search(r"competitor|market price|compare.*price|price.*compare|online price|price advisor|kitne ka", ml):
        p = _find_product(msg)
        if not p:
            return {"agent": "price", "text": "Which product should I research? Tell me the product name.",
                    "data": None, "trace": [{"agent": "Price Advisor", "detail": "product not identified"}]}
        if dry_run:
            return {"agent": "price", "text": f"Price Advisor would research {p['ProductName']} in Anakin.",
                    "trace": [{"agent": "Price Advisor", "detail": "Dry run skipped the external search"}]}
        r = research(ResearchIn(product_id=p["ProductID"]))
        trace.append({"agent": "Price Advisor", "detail": f"Anakin search · {len(r.get('sources', []))} sources"})
        text = (r["summary"]["insight"] if r.get("summary") else
                f"Anakin returned {len(r.get('sources', []))} sources for {p['ProductName']} but no clear prices were found in them.")
        return {"agent": "price", "text": text, "data": r, "trace": trace}
    if re.search(r"supplier|vendor|purchase order|\bpo\b|stock|reorder", ml):
        sup = suppliers()
        low = [i for i in DATA.t["inventory"] if int(i["QuantityInStock"]) < int(i["ReorderPoint"])]
        weak = sorted(sup, key=lambda x: x["reliability"])[:3]
        trace.append({"agent": "Supplier Intelligence", "detail": f"{len(sup)} suppliers"})
        text = (f"You have {len(sup)} suppliers. Top by spend: {sup[0]['name']} ({inr(sup[0]['total_spend'])}). "
                f"Lowest reliability: " + ", ".join(f"{w['name']} ({w['reliability']}/10)" for w in weak) +
                f". {len(low)} products are below reorder point. Aarav can call a supplier about a purchase order.")
        return {"agent": "supplier", "text": text, "data": {"suppliers": sup[:5]}, "trace": trace}
    if not re.search(r"approv|ledger|khata|entries|hisab", ml) and \
            re.search(r"payment|overdue|collect|pending|\bdues?\b|\bowe|owing|receivable|outstanding|udhaar|baki|paisa", ml):
        col = collections()
        top = col["items"][:3]
        trace.append({"agent": "Collection Agent", "detail": f"{col['count']} overdue invoices"})
        text = (f"{col['count']} invoices are overdue, totalling {col['total_display']}. Most urgent: " +
                "; ".join(f"{r['shop_name']} {inr(r['amount'])} ({r['days_overdue']} days)" for r in top) +
                f". Source: supplied demo collection snapshot as of {COLLECTIONS.as_of}; not current debt. Kartikey uses ElevenLabs–Twilio for consenting test calls after configuration and confirmation.")
        return {"agent": "collection", "text": text, "data": {"items": top}, "trace": trace}
    if re.search(r"ledger|khata|entries|expense|hisab", ml):
        lg = ledger_snapshot(limit=5, refresh_calls=not dry_run)
        sm = lg["summary"]
        trace.append({"agent": "Ledger Agent", "detail": f"{sm['pending_entries']} pending entries"})
        text = (f"Ledger: sales invoiced {inr(sm['sales_invoiced'])}, purchases {inr(sm['purchases'])}, "
                f"expenses {inr(sm['expenses'])}. {sm['pending_entries']} entries are pending; last update {sm['last_update_date']}. "
                "Priya can call you to go through them.")
        return {"agent": "ledger", "text": text, "data": sm, "trace": trace}
    if re.search(r"approv", ml):
        pend = [a for a in approvals_list() if a["Status"] == "Pending Approval"]
        trace.append({"agent": "Approvals", "detail": f"{len(pend)} pending"})
        text = f"{len(pend)} agent actions are awaiting your approval. " + "; ".join(
            f"{a['AgentType']}: {a['ActionType']} for {a['EntityName']} ({a['RiskTier']} risk)" for a in pend[:3])
        return {"agent": "approvals", "text": text, "data": pend[:5], "trace": trace}
    db = dashboard()
    k = {x["key"]: x for x in db["kpis"]}
    trace.append({"agent": "AI Advisor", "detail": "business summary"})
    text = (f"{db['period']['label']} ({db['period']['from']} to {db['period']['to']}): revenue {k['revenue']['display']}, "
            f"gross profit {k['gross_profit']['display']}. Pending collections {k['pending']['display']} "
            f"({k['pending']['sub']}). {k['low_stock']['display']} items are low on stock and "
            f"{db['pending_approvals']} actions need approval. Ask me about prices, what-if scenarios, suppliers, payments or the ledger.")
    return {"agent": "advisor", "text": text, "data": None, "trace": trace}
