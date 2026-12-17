"""
Vyapaar AI — dataset date alignment (Option A).

Rules (see docs/build-checklist.md, Stage 1):
  * Original CSVs in datasets/ are NEVER modified. Output -> datasets/aligned/.
  * No rows added or removed. Amounts, quantities, IDs, names unchanged.
  * ONE uniform day offset applied to every date column, so the latest real
    event in the dataset lands on AS_OF (today). Relative gaps are preserved.
  * Only derived fields are recomputed from shifted dates + real rows:
      pending_payments.DaysOverdue, customer_risk_profile overdue aggregates.
  * Phone numbers normalised to E.164 (+91XXXXXXXXXX).
  * *_backup.csv files are not used (non-backup files are canonical).
  * Everything done is written to datasets/aligned/alignment_log.json.

Usage:  python backend/scripts/align_dataset.py [--as-of YYYY-MM-DD]
"""
import argparse
import csv
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "datasets"
OUT = SRC / "aligned"

# table -> date columns to shift
DATE_COLUMNS = {
    "approval_queue": ["ProposedDate"],
    "categories": [],
    "collections_interactions": ["Date"],
    "customers": [],
    "customer_risk_profile": [],
    "employees": ["HireDate"],
    "expenses": ["ExpenseDate"],
    "growth_initiatives": ["StartDate", "CheckInDate"],
    "inventory": [],
    "invoices": ["InvoiceDate"],
    "pending_payments": ["InvoiceDate", "DueDate"],
    "price_history": ["ChangeDate"],
    "products": [],
    "purchase_orders": ["PODate"],
    "sales_raw": ["SalesDate"],
    "suppliers": [],
    "supplier_interactions": ["Date"],
}

# Tables whose dates are *recorded events* (used to find the anchor).
# growth_initiatives is excluded: "Planned" start dates are future plans.
EVENT_TABLES = [
    "approval_queue", "collections_interactions", "expenses", "invoices",
    "pending_payments", "price_history", "purchase_orders", "sales_raw",
    "supplier_interactions",
]
EVENT_EXCLUDE_COLS = {("pending_payments", "DueDate")}  # due dates are not events

PHONE_COLUMNS = {"customers": "Phone", "customer_risk_profile": "Phone", "suppliers": "Phone"}


def read(name):
    with open(SRC / f"{name}.csv", newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


def write(name, fields, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def parse(d):
    return datetime.strptime(d, "%Y-%m-%d").date() if d else None


def norm_phone(p):
    digits = re.sub(r"\D", "", p or "")
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    if len(digits) == 11 and digits.startswith("0"):
        return "+91" + digits[1:]  # strip national trunk prefix
    if len(digits) == 10:
        return "+91" + digits
    return p  # leave unknown formats untouched (logged)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of", default=date.today().isoformat())
    as_of = parse(ap.parse_args().as_of)

    tables = {n: read(n) for n in DATE_COLUMNS}

    # 1. anchor = latest recorded event date
    anchor, anchor_src = None, None
    for t in EVENT_TABLES:
        for c in DATE_COLUMNS[t]:
            if (t, c) in EVENT_EXCLUDE_COLS:
                continue
            for row in tables[t][1]:
                d = parse(row[c])
                if d and (anchor is None or d > anchor):
                    anchor, anchor_src = d, f"{t}.{c}"
    offset = (as_of - anchor).days
    log = {
        "as_of": as_of.isoformat(),
        "anchor_original": anchor.isoformat(),
        "anchor_source": anchor_src,
        "offset_days": offset,
        "rules": __doc__.strip().splitlines()[2:12],
        "tables": {},
        "derived_recomputed": [],
        "phones_unparsed": [],
    }

    # 2. shift dates + normalise phones
    for name, (fields, rows) in tables.items():
        mins, maxs = {}, {}
        for row in rows:
            for c in DATE_COLUMNS[name]:
                d = parse(row[c])
                if d:
                    nd = d + timedelta(days=offset)
                    row[c] = nd.isoformat()
                    mins[c] = min(mins.get(c, nd), nd)
                    maxs[c] = max(maxs.get(c, nd), nd)
            pc = PHONE_COLUMNS.get(name)
            if pc:
                new = norm_phone(row[pc])
                if not new.startswith("+91"):
                    log["phones_unparsed"].append(f"{name}:{row[pc]}")
                row[pc] = new
        log["tables"][name] = {
            "rows": len(rows),
            "date_ranges": {c: [mins[c].isoformat(), maxs[c].isoformat()] for c in mins},
        }

    # 3. recompute pending_payments.DaysOverdue against as_of
    # 2b. risk-profile phones lost leading zeros (numeric export) -> take from customers.csv
    cust_phone = {r["CustomerID"]: r["Phone"] for r in tables["customers"][1]}
    fixed = 0
    for row in tables["customer_risk_profile"][1]:
        p = cust_phone.get(row["CustomerID"])
        if p and p != row["Phone"]:
            row["Phone"] = p
            fixed += 1
    log["phones_unparsed"] = [x for x in log["phones_unparsed"] if not x.startswith("customer_risk_profile:")]
    log["derived_recomputed"].append(
        f"customer_risk_profile.Phone taken from customers.Phone by CustomerID ({fixed} rows differed)")

    pf, prow = tables["pending_payments"]
    for row in prow:
        row["DaysOverdue"] = str(max(0, (as_of - parse(row["DueDate"])).days))
    log["derived_recomputed"].append(
        "pending_payments.DaysOverdue = max(0, as_of - DueDate)")

    # 4. recompute customer_risk_profile overdue aggregates from pending_payments
    agg = {}
    for row in prow:
        if int(row["DaysOverdue"]) > 0:
            a = agg.setdefault(row["CustomerID"], [])
            a.append((float(row["AmountPending"]), int(row["DaysOverdue"])))
    rf, rrows = tables["customer_risk_profile"]
    for row in rrows:
        a = agg.get(row["CustomerID"], [])
        row["OverdueInvoiceCount"] = str(len(a))
        row["TotalOverdueAmount"] = f"{sum(x for x, _ in a):.2f}"
        row["AvgDaysOverdue"] = f"{(sum(d for _, d in a) / len(a)) if a else 0:.1f}"
        row["MaxDaysOverdue"] = str(max((d for _, d in a), default=0))
    log["derived_recomputed"].append(
        "customer_risk_profile.{OverdueInvoiceCount,TotalOverdueAmount,AvgDaysOverdue,MaxDaysOverdue} "
        "recomputed from pending_payments; PaymentReliabilityScore, RiskTier, PreferredChannel kept from source")

    for name, (fields, rows) in tables.items():
        write(name, fields, rows)
    with open(OUT / "alignment_log.json", "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
    print(json.dumps({k: log[k] for k in ("as_of", "anchor_original", "anchor_source", "offset_days")}, indent=2))
    for t, v in log["tables"].items():
        print(t, v)
    print("phones unparsed:", len(log["phones_unparsed"]))


if __name__ == "__main__":
    main()
