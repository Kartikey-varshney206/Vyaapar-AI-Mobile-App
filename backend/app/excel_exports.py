"""Application-integrated, read-only XLSX snapshots for Vyapaar AI.

The exporter consumes already-decoded application records.  It never calls a
provider, changes business records, updates books, or treats a cached research
result as a live quote.  The workbooks are regenerated snapshots, not editable
source-of-truth files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .transcripts import normalize_transcript
from .excel_statements import money_hints, plans_for_call, supplier_quote, reference_time


IST = ZoneInfo("Asia/Kolkata")
MAX_CELL_TEXT = 30_000
_ALLOWED = {
    "collections": "VyapaarAI-Collections.xlsx",
    "suppliers": "VyapaarAI-Supplier-Quotes.xlsx",
    "pricing": "VyapaarAI-Market-Prices.xlsx",
}
_HEADER_FILL = PatternFill("solid", fgColor="2E7D32")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_THIN_GREEN = Side(style="thin", color="A5D6A7")
_CURRENCY_FORMAT = '₹#,##0.00;[Red]-₹#,##0.00'
_INTEGER_FORMAT = '#,##0'


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _clean(value: Any) -> str:
    return _text(value).strip()


def _canonical(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _canonical(value[k]) for k in sorted(value, key=lambda item: str(item))}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def _sha(value: Any) -> str:
    payload = json.dumps(_canonical(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _dedup(rows: Sequence[Any], identity_keys: Sequence[str]) -> list[dict[str, Any]]:
    """Stable de-duplication: first record wins, and no input list is mutated."""
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in rows or []:
        if not isinstance(item, Mapping):
            continue
        row = dict(item)
        identity = next((_clean(row.get(key)) for key in identity_keys if _clean(row.get(key))), "")
        if not identity:
            identity = _sha(row)
        if identity in seen:
            continue
        seen.add(identity)
        result.append(row)
    return result


def _completed(record: Mapping[str, Any]) -> bool:
    return any(_clean(record.get(key)).casefold() == "completed" for key in ("status", "raw_status"))


def _verified(record: Mapping[str, Any]) -> bool:
    return record.get("excel_transcript_verified") is True


def _call_id(call: Mapping[str, Any]) -> str:
    return _clean(call.get("id") or call.get("call_id") or call.get("execution_id"))


def _target(call: Mapping[str, Any], key: str, *fallbacks: str) -> str:
    target = call.get("target")
    if isinstance(target, Mapping):
        for candidate in (key, *fallbacks):
            if _clean(target.get(candidate)):
                return _clean(target[candidate])
    for candidate in (key, *fallbacks):
        if _clean(call.get(candidate)):
            return _clean(call[candidate])
    return ""


def _turns(call: Mapping[str, Any]) -> list[dict[str, Any]]:
    source = call.get("transcript_turns") or call.get("transcript")
    return normalize_transcript(source)


def _iso_ist_date(value: Any, created_at: Any) -> str:
    """Resolve only explicit ISO dates or today/tomorrow relative to call time."""
    raw = _clean(value).casefold()
    if not raw:
        return ""
    if raw in {"today", "todays", "आज"} or raw in {"tomorrow", "tomorrow's", "कल"}:
        moment = _call_moment(created_at)
        if moment is None:
            return ""
        return (moment.date() + (timedelta(days=1) if raw in {"tomorrow", "tomorrow's", "कल"} else timedelta())).isoformat()
    candidate = raw.replace("/", "-")
    try:
        return date.fromisoformat(candidate[:10]).isoformat()
    except ValueError:
        return ""


def _call_moment(created_at: Any) -> datetime | None:
    raw = _clean(created_at)
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=IST)
    return parsed.astimezone(IST)


_NUM_WORDS = {
    "zero": 0, "one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5,
    "das": 10, "bees": 20, "tees": 30,
}
_SCALE = {"lakh": 100_000, "lac": 100_000, "lacs": 100_000, "crore": 10_000_000, "crores": 10_000_000}


def _number_phrase(value: str) -> float | None:
    tokens = re.findall(r"[A-Za-z]+", value.casefold())
    if not tokens:
        return None
    total = 0
    current = 0
    for token in tokens:
        if token in _NUM_WORDS:
            current += _NUM_WORDS[token]
        elif token in _SCALE:
            total += max(current, 1) * _SCALE[token]
            current = 0
        else:
            return None
    result = total + current
    return float(result) if result > 0 else None


def _money_hints(text: str) -> list[float]:
    return money_hints(text)


def _date_hints(text: str, created_at: Any) -> list[str]:
    found: list[str] = []
    for match in re.finditer(r"\b(today|tomorrow|आज|कल)\b|\b(20\d{2}[-/]\d{1,2}[-/]\d{1,2})\b", text, re.I):
        raw = match.group(1) or match.group(2)
        resolved = _iso_ist_date(raw, created_at)
        if resolved:
            found.append(resolved)
    return found


def _explicit_user_hints(call: Mapping[str, Any]) -> tuple[list[float], list[str], list[str]]:
    amounts: list[float] = []
    dates: list[str] = []
    texts: list[str] = []
    for turn in _turns(call):
        if turn.get("role") != "user":
            continue
        text = _text(turn.get("text"))
        texts.append(text)
        amounts.extend(_money_hints(text))
        dates.extend(_date_hints(text, call.get("created_at")))
    return amounts, dates, texts


def _decimal(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = Decimal(str(value))
        if number.is_finite():
            return float(number)
    except (InvalidOperation, ValueError, TypeError):
        pass
    return None


def _outcome_rows(calls: list[dict[str, Any]], outcomes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    calls_by_id = {_call_id(call): call for call in calls if _call_id(call)}
    rows: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    for outcome in _dedup(outcomes, ("event_id", "request_id")):
        call = calls_by_id.get(_clean(outcome.get("call_id")), {})
        user_amounts, user_dates, user_texts = _explicit_user_hints(call) if call and _completed(call) and _verified(call) else ([], [], [])
        raw_amount = _decimal(outcome.get("promised_amount"))
        amount = raw_amount if raw_amount is not None else (user_amounts[0] if len(set(user_amounts)) == 1 else None)
        raw_date = _clean(outcome.get("promised_date"))
        promised_date = _iso_ist_date(raw_date, call.get("created_at")) if raw_date else (user_dates[0] if len(set(user_dates)) == 1 else "")
        event_text = "\n".join(user_texts)
        installment_plan = outcome.get("installment_plan")
        plan_text = json.dumps(installment_plan, ensure_ascii=False, sort_keys=True) if isinstance(installment_plan, list) else ""
        statement_lower = event_text.casefold()
        needs_review = False
        if _clean(outcome.get("outcome")).upper() == "PROMISE_TO_PAY":
            needs_review = not amount or not promised_date
            if len(set(user_amounts)) > 1 or len(set(user_dates)) > 1:
                needs_review = True
            if any(token in statement_lower for token in ("installment", "remaining", "year", "years", "monthly", "month")) and not plan_text:
                needs_review = True
        row = {
            "Event ID": _clean(outcome.get("event_id")),
            "Call ID": _clean(outcome.get("call_id")),
            "Customer ID": _clean(outcome.get("customer_id")),
            "Invoice ID": _clean(outcome.get("invoice_id")),
            "Outcome": _clean(outcome.get("outcome")),
            "Promised Amount (INR)": amount,
            "Promised Date": promised_date,
            "Reported Installment Plan": plan_text,
            "Notes": _clean(outcome.get("notes")),
            "Recorded At": _clean(outcome.get("recorded_at")),
            "Source": _clean(outcome.get("source")),
            "Verification Status": _clean(outcome.get("verification_status")) or "customer_report_only",
            "Approval Status": _clean(outcome.get("approval_status")),
            "Reported Payment Date": _clean(outcome.get("reported_payment_date")),
            "Payment Reference": _clean(outcome.get("payment_reference")),
            "Callback Time": _clean(outcome.get("callback_time")),
            "Dispute Reason": _clean(outcome.get("dispute_reason")),
            "Raw Outcome Record": json.dumps(outcome, ensure_ascii=False, sort_keys=True),
            "Needs Review": "YES" if needs_review else "NO",
            "Raw Customer Statement": event_text,
        }
        rows.append(row)
        if call and _completed(call) and _verified(call):
            notes.extend(_notes_for_call(call))
    return rows, list({(row["Call ID"], row["Turn Index"]): row for row in notes}.values())


def _notes_for_call(call: Mapping[str, Any], *, include_only_user: bool = False) -> list[dict[str, Any]]:
    cid = _call_id(call)
    turns = _turns(call)
    rows: list[dict[str, Any]] = []
    for index, turn in enumerate(turns):
        if include_only_user and turn.get("role") != "user":
            continue
        rows.append({
            "Call ID": cid,
            "Turn Index": index,
            "Role": _clean(turn.get("role")),
            "Speaker": _clean(turn.get("speaker")),
            "Timestamp Seconds": turn.get("timestamp_seconds"),
            "Status": _clean(call.get("status")),
            "Source": _clean(call.get("provider")),
            "Created At": _clean(call.get("created_at")),
            "Text": _text(turn.get("text")),
        })
    return rows


def _collections(calls: Sequence[Any], outcomes: Sequence[Any]) -> dict[str, list[dict[str, Any]]]:
    collection_calls = [row for row in _dedup(calls, ("id", "execution_id")) if _clean(row.get("purpose")).upper() == "COLLECTION"]
    outcome_rows, notes = _outcome_rows(collection_calls, _dedup(outcomes, ("event_id", "request_id")))
    notes_by_key = {(row["Call ID"], row["Turn Index"]): row for row in notes}
    for call in collection_calls:
        if _completed(call) and _verified(call):
            for row in _notes_for_call(call):
                notes_by_key.setdefault((row["Call ID"], row["Turn Index"]), row)
    calls_by_id = {_call_id(call): call for call in collection_calls}
    base_rows: list[dict[str, Any]] = []
    for row in outcome_rows:
        call = calls_by_id.get(row["Call ID"], {})
        target = call.get("target") if isinstance(call.get("target"), Mapping) else {}
        base_rows.append({
            "Event ID": row["Event ID"], "Call ID": row["Call ID"], "Customer ID": row["Customer ID"],
            "Invoice ID": row["Invoice ID"], "Customer Name": _clean(target.get("name")),
            "Outcome": row["Outcome"], "Promised Amount (INR)": row["Promised Amount (INR)"],
            "Promised Date": row["Promised Date"], "Installment Plan": row["Reported Installment Plan"],
            "Recorded At": row["Recorded At"], "Source": row["Source"],
            "Verification Status": row["Verification Status"], "Approval Status": row["Approval Status"],
            "Needs Review": row["Needs Review"], "Raw Customer Statement": row["Raw Customer Statement"],
            "Outcome Notes": row["Notes"],
        })
    installments = []
    reported_calls = {row["Call ID"] for row in outcome_rows}
    for call in collection_calls:
        if not _completed(call) or not _verified(call):
            continue
        summaries, stages = plans_for_call(call, _turns(call))
        if _call_id(call) not in reported_calls:
            base_rows.extend(summaries)
        installments.extend(stages)
    for outcome in outcomes:
        for index, stage in enumerate(outcome.get("installment_plan") or [], 1):
            if isinstance(stage, Mapping):
                installments.append({"Plan Row ID": f"{outcome.get('event_id')}:{index}", "Call ID": outcome.get("call_id"),
                    "Customer ID": outcome.get("customer_id"), "Invoice ID": outcome.get("invoice_id"), "Stage": index,
                    "Reported Amount (INR)": _decimal(stage.get("amount")), "Reported Due Date": _clean(stage.get("due_date")),
                    "Date / Duration Text": _clean(stage.get("date_text")), "Raw Customer Statement": _clean(stage.get("notes")),
                    "Source": outcome.get("source"), "Verification Status": "customer_report_only", "Status": "REPORTED — NOT PAYMENT RECEIVED"})
    return {"Collections": base_rows, "Installments": installments, "Notes": list(notes_by_key.values()), "Outcome Details": outcome_rows}


_RATE_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*([0-9][0-9,]*(?:\.\d{1,2})?)\s*(?:/|per\s+|each\s+|for\s+)?"
    r"(kg|kgs|kilogram(?:s)?|g|gm|gram(?:s)?|l|ltr|litre(?:s)?|liter(?:s)?|unit|piece(?:s)?|pcs|pack(?:s)?)\b",
    re.I,
)


def _supplier_quote(text: str) -> tuple[float | None, str]:
    return supplier_quote(text)


def _suppliers(calls: Sequence[Any], products: Sequence[Any], purchase_orders: Sequence[Any], suppliers: Sequence[Any]) -> dict[str, list[dict[str, Any]]]:
    products_by_id = {_clean(row.get("ProductID")): dict(row) for row in products if isinstance(row, Mapping)}
    pos = {_clean(row.get("PO_ID")): dict(row) for row in purchase_orders if isinstance(row, Mapping)}
    supplier_by_id = {_clean(row.get("SupplierID")): dict(row) for row in suppliers if isinstance(row, Mapping)}
    rows: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    supplier_base: list[dict[str, Any]] = []
    for supplier_id, supplier in sorted(supplier_by_id.items()):
        supplier_base.append({"Supplier ID": supplier_id, "Supplier Name": _clean(supplier.get("SupplierName")), "Contact Person": _clean(supplier.get("ContactPerson")), "Email": _clean(supplier.get("ContactEmail")), "Phone": _clean(supplier.get("Phone")), "Category": _clean(supplier.get("PrimaryCategory")), "Reliability Score": _decimal(supplier.get("ReliabilityScore"))})
    for call in _dedup(calls, ("id", "execution_id")):
        if _clean(call.get("purpose")).upper() != "SUPPLIER" or not _completed(call) or not _verified(call):
            continue
        po_id = _target(call, "po_id", "PO_ID", "po_number")
        po = pos.get(po_id)
        if not po:
            continue
        supplier = supplier_by_id.get(_clean(po.get("SupplierID")), {})
        product = products_by_id.get(_clean(po.get("ProductID")), {})
        user_turns = _notes_for_call(call, include_only_user=True)
        notes.extend(user_turns)
        for note in user_turns:
            text = note["Text"]
            rate, unit = _supplier_quote(text)
            if rate is None:
                continue
            rows.append({
                "Quote ID": f"{_call_id(call)}:{note['Turn Index']}", "Call ID": _call_id(call), "PO_ID": po_id,
                "Supplier ID": _clean(po.get("SupplierID")), "Supplier Name": _clean(supplier.get("SupplierName")),
                "ProductID": _clean(po.get("ProductID")), "Product Name": _clean(product.get("ProductName")),
                "Quoted Rate (INR)": rate, "Rate Unit": unit, "Quote Status": "REPORTED",
                "Verification Status": "supplier_statement_unverified", "Quote Timestamp": _clean(call.get("created_at")),
                "Raw Quote Text": text, "Original PO Cost Per Unit (INR)": _decimal(po.get("CostPerUnit")),
            })
    current = {}
    for row in sorted(rows, key=lambda row: row["Quote Timestamp"]):
        current[(row["Supplier ID"], row["ProductID"], row["Rate Unit"])] = row
    return {"Suppliers": supplier_base, "Current Quotes": list(current.values()), "Supplier Quotes": rows,
            "Call Notes": list({(row["Call ID"], row["Turn Index"]): row for row in notes}.values())}


def _http_url(value: Any) -> str:
    text = _clean(value)
    parsed = urlparse(text)
    return text if parsed.scheme in {"http", "https"} and parsed.netloc else ""


def _pricing(products: Sequence[Any], market_cache: Any) -> dict[str, list[dict[str, Any]]]:
    products_list = [dict(item) for item in products if isinstance(item, Mapping)]
    by_id = {_clean(item.get("ProductID")): item for item in products_list}
    catalog_rows = [{"ProductID": _clean(p.get("ProductID")), "Product Name": _clean(p.get("ProductName")), "Selling Price (INR)": _decimal(p.get("DefaultSellingPrice")), "Unit / Pack": _clean(p.get("UnitOfMeasurement") or p.get("unit")), "Price Type": "ORIGINAL BUSINESS DATASET SELLING PRICE"} for p in products_list]
    source: Mapping[str, Any] = market_cache if isinstance(market_cache, Mapping) else {}
    if isinstance(source.get("products"), list):
        product_snapshot = [item for item in source["products"] if isinstance(item, Mapping)]
    else:
        results = source.get("results") if isinstance(source.get("results"), Mapping) else source
        good = source.get("good") if isinstance(source.get("good"), Mapping) else {}
        product_snapshot = []
        for pid, product in by_id.items():
            result = results.get(pid) if isinstance(results, Mapping) else None
            if not isinstance(result, Mapping) or (not result.get("offers") and isinstance(good.get(pid), Mapping)):
                result = good.get(pid, result)
            result = result if isinstance(result, Mapping) else {}
            product_snapshot.append({"product_id": pid, "name": product.get("ProductName"), "catalog_unit": product.get("UnitOfMeasurement"), "status": result.get("status", "NOT_CHECKED"), "last_checked_at": result.get("completed_at") or result.get("started_at"), "offers": result.get("offers") or [], "last_error": result.get("error")})
    rows: list[dict[str, Any]] = []
    for item in sorted(product_snapshot, key=lambda row: _clean(row.get("product_id"))):
        pid = _clean(item.get("product_id") or item.get("ProductID"))
        product = by_id.get(pid, {})
        offers = item.get("offers") if isinstance(item.get("offers"), list) else []
        valid_offers = [offer for offer in offers if isinstance(offer, Mapping)]
        if not valid_offers:
            rows.append({"ProductID": pid, "Product Name": _clean(item.get("name") or product.get("ProductName")), "Status": _clean(item.get("status")) or "NOT_CHECKED", "Research Timestamp": _clean(item.get("last_checked_at")), "Offer Price (INR)": None, "Currency": "", "Pack / Unit": _clean(item.get("catalog_unit") or product.get("UnitOfMeasurement")), "Source URL": "", "Source Product ID": pid, "Quote Status": "CACHED / NO OFFER", "Error": _clean(item.get("last_error"))})
            continue
        seen_urls: set[str] = set()
        for offer in valid_offers:
            source_url = _http_url(offer.get("url") or offer.get("source_url"))
            if source_url and source_url in seen_urls:
                continue
            if source_url:
                seen_urls.add(source_url)
            rows.append({"ProductID": pid, "Product Name": _clean(item.get("name") or product.get("ProductName")), "Status": _clean(item.get("status")) or "QUOTED", "Research Timestamp": _clean(offer.get("captured_at") or offer.get("observed_at") or item.get("last_checked_at")), "Offer Price (INR)": _decimal(offer.get("price")), "Currency": _clean(offer.get("currency")) or "INR", "Pack / Unit": _clean(item.get("catalog_unit") or product.get("UnitOfMeasurement")), "Source URL": _http_url(offer.get("url") or offer.get("source_url")), "Source Product ID": pid, "Quote Status": "CACHED ANAKIN OFFER — NOT LIVE", "Error": _clean(item.get("last_error"))})
            rows[-1]["Matched Source Text"] = _clean(offer.get("matched_text"))
            rows[-1]["Source Pack / Unit"] = _clean(offer.get("unit") or offer.get("pack"))
            rows[-1]["Unit Note"] = "Catalog unit is not confirmation of the source offer pack; inspect matched source text and URL"
            latest = (source.get("results") or {}).get(pid, {})
            rows[-1]["Latest Research Status"] = latest.get("status", item.get("status"))
            rows[-1]["Latest Research Error"] = latest.get("error", "")
    history = []
    for result in _dedup(source.get("research_history") or [], ("id",)):
        history.append({"Research ID": result.get("id"), "ProductID": result.get("product_id"), "Product": result.get("product"),
                        "Query": result.get("query"), "Status": result.get("status"), "Started At": result.get("started_at"),
                        "Completed At": result.get("completed_at"), "Raw Research Record": json.dumps(result, ensure_ascii=False, sort_keys=True),
                        "Source": "Saved Anakin research; not live"})
    return {"Market Prices": rows, "Original Catalog Prices": catalog_rows, "Research History": history}


def _split_rows(rows: Sequence[Mapping[str, Any]], columns: Sequence[str]) -> list[dict[str, Any]]:
    expanded: list[dict[str, Any]] = []
    for original in rows:
        row = {key: re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", lambda m: f"\\u{ord(m.group()):04x}", value) if isinstance(value, str) else value
               for key, value in original.items()}
        long_keys = {key for key in columns if isinstance(row.get(key), str) and len(row[key]) > MAX_CELL_TEXT}
        if not long_keys:
            expanded.append(row)
            continue
        parts = max((len(row[key]) + MAX_CELL_TEXT - 1) // MAX_CELL_TEXT for key in long_keys)
        for part in range(parts):
            chunk = {key: (value[part * MAX_CELL_TEXT:(part + 1) * MAX_CELL_TEXT] if key in long_keys else value if part == 0 else "")
                     for key, value in row.items()}
            chunk["Text Part"] = part + 1
            expanded.append(chunk)
    return expanded


def _excel_value(cell: Any, key: str) -> None:
    if cell.value is None:
        return
    if isinstance(cell.value, (int, float)) and any(token in key.casefold() for token in ("inr", "amount", "price", "rate", "spend", "cost")):
        cell.number_format = _CURRENCY_FORMAT
    elif isinstance(cell.value, (int, float)) and any(token in key.casefold() for token in ("count", "quantity", "score", "index")):
        cell.number_format = _INTEGER_FORMAT
    if isinstance(cell.value, str):
        cell.data_type = "s"
        cell.alignment = Alignment(wrap_text=True, vertical="top")


def _write_sheet(book: Workbook, title: str, rows: Sequence[Mapping[str, Any]], *, hidden: bool = False) -> int:
    sheet = book.create_sheet(title)
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    if not columns:
        columns = ["No records"]
    rows = _split_rows(rows, columns)
    if any("Text Part" in row for row in rows):
        columns.append("Text Part")
    sheet.append(columns)
    for cell in sheet[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = Border(bottom=_THIN_GREEN)
    for row in rows:
        sheet.append([row.get(column) for column in columns])
        for index, column in enumerate(columns, start=1):
            _excel_value(sheet.cell(sheet.max_row, index), column)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{max(sheet.max_row, 1)}"
    sheet.sheet_state = "hidden" if hidden else "visible"
    widths = {column: min(42, max(12, len(column) + 2)) for column in columns}
    for index, column in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = widths[column]
    return len(rows)


class ExcelExports:
    """Thread-safe exporter for the three fixed Vyapaar AI workbooks."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory).expanduser().resolve()
        self._lock = threading.RLock()

    def path(self, key: str) -> Path:
        try:
            return self.directory / _ALLOWED[key]
        except KeyError as exc:
            raise KeyError(f"Unknown Excel export key: {key!r}") from exc

    def _build(self, key: str, sheets: Mapping[str, Sequence[Mapping[str, Any]]], revision: str, updated_at: str) -> tuple[bytes, int, list[str]]:
        book = Workbook()
        default = book.active
        book.remove(default)
        row_count = 0
        visible_sheets: list[str] = []
        for title, rows in sheets.items():
            row_count += _write_sheet(book, title, rows)
            visible_sheets.append(title)
        meta_rows = [{"Revision": revision, "Updated At": updated_at, "Workbook Key": key, "Notice": "Regenerated application snapshot; no formulas, links, live calls, or source mutations."}]
        _write_sheet(book, "__ExportMeta", meta_rows, hidden=True)
        book.properties.creator = "Vyapaar AI"
        book.properties.title = f"Vyapaar AI {key} export"
        book.properties.subject = "Read-only regenerated application snapshot"
        book.properties.created = datetime(2000, 1, 1, tzinfo=timezone.utc)
        book.properties.modified = datetime(2000, 1, 1, tzinfo=timezone.utc)
        output = tempfile.SpooledTemporaryFile(max_size=2_000_000, mode="w+b")
        try:
            book.save(output)
            output.seek(0)
            return output.read(), row_count, visible_sheets
        finally:
            output.close()

    def _existing_metadata(self, path: Path) -> tuple[str, str]:
        if not path.exists():
            return "", ""
        try:
            book = load_workbook(path, read_only=True, data_only=False)
            try:
                if "__ExportMeta" in book.sheetnames:
                    sheet = book["__ExportMeta"]
                    return _clean(sheet.cell(2, 1).value), _clean(sheet.cell(2, 2).value)
            finally:
                book.close()
        except Exception:
            return "", ""
        return "", ""

    def _atomic_write(self, path: Path, content: bytes) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(mode="wb", dir=self.directory, prefix=f".{path.name}.", suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            for attempt in range(30):
                try:
                    os.replace(str(temporary), str(path))
                    temporary = None
                    return
                except PermissionError:
                    if attempt == 29:
                        raise
                    time.sleep(0.05)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink()
                except OSError:
                    pass

    def sync(self, calls: Sequence[Any], outcomes: Sequence[Any], products: Sequence[Any], purchase_orders: Sequence[Any], suppliers: Sequence[Any], market_cache: Mapping[str, Any] | None) -> dict[str, Any]:
        with self._lock:
            calls_d = _dedup(calls, ("id", "execution_id"))
            outcomes_d = _dedup(outcomes, ("event_id", "request_id"))
            products_d = _dedup(products, ("ProductID", "product_id"))
            pos_d = _dedup(purchase_orders, ("PO_ID", "po_id"))
            suppliers_d = _dedup(suppliers, ("SupplierID", "supplier_id"))
            payload = {"calls": calls_d, "outcomes": outcomes_d, "products": products_d, "purchase_orders": pos_d, "suppliers": suppliers_d, "market_cache": market_cache or {}}
            revision = _sha(payload)
            updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
            collections = _collections(calls_d, outcomes_d)
            supplier_book = _suppliers(calls_d, products_d, pos_d, suppliers_d)
            pricing = _pricing(products_d, market_cache or {})
            all_books = {"collections": collections, "suppliers": supplier_book, "pricing": pricing}
            revision = _sha(all_books)
            files: list[dict[str, Any]] = []
            for key, sheets in all_books.items():
                path = self.path(key)
                file_revision = _sha({"key": key, "sheets": sheets})
                existing_revision, existing_updated_at = self._existing_metadata(path)
                file_updated_at = existing_updated_at if existing_revision == file_revision and existing_updated_at else updated_at
                if existing_revision != file_revision:
                    content, row_count, visible_sheets = self._build(key, sheets, file_revision, updated_at)
                    self._atomic_write(path, content)
                else:
                    row_count = sum(len(_split_rows(rows, list({key for row in rows for key in row}))) for rows in sheets.values())
                    visible_sheets = list(sheets)
                data = path.read_bytes()
                files.append({"key": key, "name": _ALLOWED[key], "row_count": row_count, "updated_at": file_updated_at, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "sheets": visible_sheets})
            result_updated_at = max(item["updated_at"] for item in files) if files else updated_at
            return {"revision": revision, "updated_at": result_updated_at, "files": files}


__all__ = ["ExcelExports"]
