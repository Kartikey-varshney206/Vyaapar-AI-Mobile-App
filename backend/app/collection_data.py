"""Read-only repository for the ten owner-supplied Collection Markdown tables.
No date shifting, random records, payment reconciliation, or provider calls.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

TABLE_IDS = {
    "invoices_receivables": "InvoiceID", "pending_payments_worklist": "InvoiceID",
    "customer_risk_profile": "CustomerID", "payments_received": "PaymentID",
    "payment_promises": "PromiseID", "collections_interactions": "InteractionID",
    "ai_call_logs": "CallID", "aging_summary": "AgingBucket",
    "collection_policy": "Stage", "reminder_templates": "TemplateID",
}
REQUIRED = {
    "invoices_receivables": {"InvoiceID", "CustomerID", "InvoiceDate", "DueDate", "Status", "TotalInvoiceValue", "AmountPaid", "AmountOutstanding", "DaysOverdueAsOf", "AgingBucket"},
    "pending_payments_worklist": {"InvoiceID", "CustomerID", "AmountPending", "DaysOverdue", "ContactName", "DisplayName", "PhoneE164", "Language", "ApprovalRequired"},
    "customer_risk_profile": {"CustomerID", "ContactName", "DisplayName", "PhoneE164", "TotalOutstanding", "OpenInvoices", "OverdueInvoices"},
    "payments_received": {"PaymentID", "InvoiceID", "CustomerID", "PaymentDate", "AmountPaid"},
    "payment_promises": {"PromiseID", "InvoiceID", "CustomerID", "PromiseLoggedDate", "PromisedPaymentDate", "PromisedAmount", "Outcome"},
    "collections_interactions": {"InteractionID", "InvoiceID", "CustomerID", "Date", "Channel", "ActionType"},
    "ai_call_logs": {"CallID", "InteractionID", "InvoiceID", "CustomerID", "Date", "CallOutcome"},
    "aging_summary": {"AsOfDate", "AgingBucket", "Invoices", "Outstanding"},
    "collection_policy": {"Stage", "DaysOverdueFrom", "DaysOverdueTo", "RiskTierApplies", "OwnerApprovalRequired"},
    "reminder_templates": {"TemplateID", "Stage", "Channel", "Language", "MessageBody", "Placeholders"},
}


def money(value) -> Decimal:
    result = Decimal(str(value or "0"))
    if not result.is_finite():
        raise ValueError("Non-finite amount")
    return result.quantize(Decimal("0.01"))


def integer(value) -> int:
    return int(Decimal(str(value or "0")))


def normalize_phone(raw: str) -> str:
    """Repair exact float-string export artefacts; never infer a missing number."""
    text = str(raw or "").strip()
    if re.fullmatch(r"\d+\.0", text):
        text = text[:-2]
    text = re.sub(r"[\s()-]", "", text)
    if re.fullmatch(r"[1-9]\d{9,14}", text):
        text = "+" + text
    return text if re.fullmatch(r"\+[1-9]\d{9,14}", text) else ""


def read_markdown_table(path: Path) -> tuple[list[dict[str, str]], dict]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    declared = re.search(r"Rows:\s*([\d,]+)", text)
    origin = re.search(r"Origin:\s*(.*?)\s*\|\s*Rows:", text)
    table_lines = [(i + 1, line.strip()) for i, line in enumerate(lines) if line.strip().startswith("|")]
    if len(table_lines) < 2:
        raise ValueError(f"{path.name}: missing Markdown table")

    def cells(line):
        return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line[1:-1])]

    headers = cells(table_lines[0][1])
    if len(headers) != len(set(headers)):
        raise ValueError(f"{path.name}: duplicate column")
    separators = cells(table_lines[1][1])
    if len(separators) != len(headers) or not all(re.fullmatch(r":?-{3,}:?", c) for c in separators):
        raise ValueError(f"{path.name}: invalid header separator")
    rows = []
    for lineno, line in table_lines[2:]:
        values = cells(line)
        if len(values) != len(headers):
            raise ValueError(f"{path.name}:{lineno}: expected {len(headers)} cells, got {len(values)}")
        rows.append(dict(zip(headers, values)))
    count = int(declared[1].replace(",", "")) if declared else None
    if count is not None and len(rows) != count:
        raise ValueError(f"{path.name}: declares {count} rows, contains {len(rows)}")
    return rows, {"filename": path.name, "sha256": hashlib.sha256(raw).hexdigest(),
                  "declared_rows": count, "rows": len(rows), "columns": headers,
                  "origin": origin[1] if origin else "unspecified"}


class CollectionStore:
    def __init__(self, path: Path):
        self.path = path
        self.error = None
        self.t = {}
        self.load()

    def load(self):
        self.error = None
        try:
            self.t, self.provenance = {}, {}
            for name in TABLE_IDS:
                rows, meta = read_markdown_table(self.path / f"{name}.md")
                missing = REQUIRED[name] - set(meta["columns"])
                if missing:
                    raise ValueError(f"{name}: missing columns {sorted(missing)}")
                self.t[name], self.provenance[name] = rows, meta
            asofs = {a["AsOfDate"] for a in self.t["aging_summary"]}
            if len(asofs) != 1:
                raise ValueError("Aging table must have exactly one snapshot date")
            self.as_of = asofs.pop()
            date.fromisoformat(self.as_of)
            self.invoices = {p["InvoiceID"]: p for p in self.t["invoices_receivables"]}
            self.risk = {r["CustomerID"]: r for r in self.t["customer_risk_profile"]}
            self.worklist = {p["InvoiceID"]: p for p in self.t["pending_payments_worklist"]}
            self.pending = [{**p, "AmountPending": p["AmountOutstanding"], "DaysOverdue": p["DaysOverdueAsOf"]}
                            for p in self.t["invoices_receivables"] if money(p["AmountOutstanding"]) > 0]
            self.report = self.validate()
            if self.report["errors"]:
                raise ValueError("Collection validation failed: " + "; ".join(self.report["errors"][:5]))
            self.dataset_phones = {normalize_phone(r.get("PhoneE164", ""))
                                   for n in ("customer_risk_profile", "pending_payments_worklist") for r in self.t[n]} - {""}
        except (OSError, ValueError, InvalidOperation) as exc:
            self.error = str(exc)
            self.pending = []
            self.dataset_phones = set()

    def require(self):
        if self.error:
            raise ValueError(self.error)

    def meta(self):
        self.require()
        return {"source": "local-collection-snapshot", "source_detail": "Ten supplied Collections Markdown datasets",
                "as_of": self.as_of, "date_offset_days": 0, "data_is_demo": True,
                "note": "Supplied historical/demo snapshot; dates unchanged. Payment dates, received payments and AI-call logs include generated data. Later follow-ups are not reconciled payments."}

    def contact(self, invoice):
        r = self.risk.get(invoice["CustomerID"], {})
        w = self.worklist.get(invoice["InvoiceID"], {})
        return {**r, **{k: v for k, v in w.items() if v != ""}}

    def policy(self, invoice):
        c = self.contact(invoice)
        # Use a signed calendar difference for pre-due courtesy stages.
        days = (date.fromisoformat(self.as_of) - date.fromisoformat(invoice["DueDate"])).days
        return [p for p in self.t["collection_policy"] if integer(p["DaysOverdueFrom"]) <= days <= integer(p["DaysOverdueTo"])
                and (p["RiskTierApplies"] == "Any" or c.get("RiskTier", "") in p["RiskTierApplies"].split("/"))]

    def related(self, table, invoice_id):
        return [p for p in self.t[table] if p.get("InvoiceID") == invoice_id]

    def validate(self):
        errors, warnings = [], []
        def check(ok, message):
            if not ok:
                errors.append(message)
        for name, key in TABLE_IDS.items():
            ids = [r[key] for r in self.t[name]]
            check(all(ids) and len(ids) == len(set(ids)), f"{name}: blank/duplicate {key}")
        pending_ids = {p["InvoiceID"] for p in self.pending}
        check(pending_ids == set(self.worklist), "Worklist and outstanding invoice IDs differ")
        for p in self.t["invoices_receivables"]:
            iid = p["InvoiceID"]
            check(p["CustomerID"] in self.risk, f"{iid}: missing customer profile")
            total, paid, outstanding = (money(p[k]) for k in ("TotalInvoiceValue", "AmountPaid", "AmountOutstanding"))
            check(total == paid + outstanding and min(total, paid, outstanding) >= 0, f"{iid}: invoice balance mismatch")
            check((p["Status"] == "Pending") == (outstanding > 0), f"{iid}: status/balance mismatch")
            expected_days = max(0, (date.fromisoformat(self.as_of) - date.fromisoformat(p["DueDate"])).days) if outstanding > 0 else 0
            check(integer(p["DaysOverdueAsOf"]) == expected_days, f"{iid}: supplied overdue differs from as-of date")
            if iid in self.worklist:
                w = self.worklist[iid]
                check(w["CustomerID"] == p["CustomerID"] and money(w["AmountPending"]) == outstanding,
                      f"{iid}: worklist customer/amount mismatch")
                check(integer(w["DaysOverdue"]) == expected_days, f"{iid}: worklist overdue mismatch")
        for table in ("payments_received", "payment_promises", "collections_interactions", "ai_call_logs"):
            for row in self.t[table]:
                inv = self.invoices.get(row["InvoiceID"])
                check(inv is not None and inv["CustomerID"] == row["CustomerID"], f"{table}: invoice/customer foreign-key mismatch")
        interactions = {i["InteractionID"] for i in self.t["collections_interactions"]}
        check(all(c["InteractionID"] in interactions for c in self.t["ai_call_logs"]), "Call logs: missing interaction foreign key")
        paid_by_invoice = defaultdict(Decimal)
        for p in self.t["payments_received"]:
            paid_by_invoice[p["InvoiceID"]] += money(p["AmountPaid"])
        check(all(paid_by_invoice[iid] == money(p["AmountPaid"]) for iid, p in self.invoices.items()), "Payment totals differ from invoice AmountPaid")
        total = sum((money(p["AmountOutstanding"]) for p in self.pending), Decimal(0))
        check(total == sum((money(a["Outstanding"]) for a in self.t["aging_summary"]), Decimal(0)), "Aging total mismatch")
        for a in self.t["aging_summary"]:
            rows = [p for p in self.pending if p["AgingBucket"] == a["AgingBucket"]]
            check(len(rows) == integer(a["Invoices"]) and sum((money(p["AmountOutstanding"]) for p in rows), Decimal(0)) == money(a["Outstanding"]), f"Aging bucket {a['AgingBucket']} mismatch")
        by_customer = defaultdict(list)
        for p in self.t["invoices_receivables"]:
            by_customer[p["CustomerID"]].append(p)
        for cid, r in self.risk.items():
            rows = by_customer[cid]
            outstanding = sum((money(p["AmountOutstanding"]) for p in rows), Decimal(0))
            check(money(r["TotalOutstanding"]) == outstanding, f"{cid}: risk outstanding mismatch")
            check(integer(r["OpenInvoices"]) == sum(money(p["AmountOutstanding"]) > 0 for p in rows), f"{cid}: risk open count mismatch")
            check(integer(r["OverdueInvoices"]) == sum(money(p["AmountOutstanding"]) > 0 and integer(p["DaysOverdueAsOf"]) > 0 for p in rows), f"{cid}: risk overdue count mismatch")
        later = {}
        for table, fields in (("payment_promises", ("PromiseLoggedDate", "PromisedPaymentDate")),
                              ("collections_interactions", ("Date",)), ("ai_call_logs", ("Date",))):
            later[table] = sum(any(r.get(f, "") > self.as_of for f in fields) for r in self.t[table])
            if later[table]:
                warnings.append(f"{table}: {later[table]} records have dates after {self.as_of}; preserved as supplied, not reconciled into balances")
        phone_rows = self.t["pending_payments_worklist"]
        missing_phones = sum(not normalize_phone(r["PhoneE164"]) for r in phone_rows)
        exported_float_phones = sum(bool(re.fullmatch(r"\d+\.0", r["PhoneE164"])) for r in phone_rows)
        warnings += [f"Worklist has {missing_phones} missing/invalid phones and {exported_float_phones} float-string phone exports; normalized views only, all dataset phones blocked",
                     "Generated payments and historical call logs are reference/demo data, not real provider operations",
                     "Policy/templates are reference-only: no automatic fees, payment links, settlements or legal notices"]
        return {"valid": not errors, "as_of": self.as_of, "tables": self.provenance, "errors": errors, "warnings": warnings,
                "invoice_status_counts": dict(Counter(p["Status"] for p in self.t["invoices_receivables"])),
                "pending_count": len(self.pending), "overdue_count": sum(integer(p["DaysOverdue"]) > 0 for p in self.pending),
                "outstanding": str(total), "overdue_outstanding": str(sum((money(p["AmountOutstanding"]) for p in self.pending if integer(p["DaysOverdue"]) > 0), Decimal(0))),
                "generated_payment_total": str(sum(paid_by_invoice.values(), Decimal(0))), "post_snapshot_records": later}
