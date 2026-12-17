from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.excel_exports import ExcelExports


PRODUCTS = [{
    "ProductID": "P-1", "ProductName": "Tomato 1kg", "DefaultSellingPrice": "60",
    "UnitOfMeasurement": "kg", "SupplierID": "S-1",
}]
POS = [{"PO_ID": "PO-1", "ProductID": "P-1", "SupplierID": "S-1", "QuantityOrdered": "10", "CostPerUnit": "42", "TotalAmountSpent": "420"}]
SUPPLIERS = [{"SupplierID": "S-1", "SupplierName": "Fresh Supplier", "ContactPerson": "Asha", "ContactEmail": "a@example.test", "Phone": "+919876543210", "PrimaryCategory": "Produce", "ReliabilityScore": "90"}]


def collection_call(text: str, *, call_id: str = "C-1", verified: bool = True, status: str = "COMPLETED", created_at: str = "2026-12-01T23:30:00+05:30", **extra):
    return {
        "id": call_id, "purpose": "COLLECTION", "provider": "elevenlabs", "status": status,
        "created_at": created_at, "target": {"customer_id": "CU-1", "invoice_id": "INV-1", "name": "Shop"},
        "transcript_turns": [{"role": "agent", "text": "Please tell me your plan."}, {"role": "user", "text": text}],
        "excel_transcript_verified": verified, **extra,
    }


def outcome(*, call_id: str = "C-1", outcome_name: str = "PROMISE_TO_PAY", **extra):
    return {"event_id": f"E-{call_id}", "call_id": call_id, "customer_id": "CU-1", "invoice_id": "INV-1", "outcome": outcome_name, "notes": "reported by customer", "recorded_at": "2026-12-02T00:00:00Z", "source": "elevenlabs-server-tool", "verification_status": "customer_report_only", **extra}


def supplier_call(text: str, *, call_id: str = "S-C-1", verified: bool = True):
    return {
        "id": call_id, "purpose": "SUPPLIER", "provider": "bolna", "status": "COMPLETED",
        "created_at": "2026-12-01T10:00:00+05:30", "target": {"supplier_id": "S-1", "po_id": "PO-1"},
        "transcript_turns": [{"role": "agent", "text": "Our old quote was ₹40/kg."}, {"role": "user", "text": text}],
        "excel_transcript_verified": verified,
    }


class ExcelExportTests(unittest.TestCase):
    def test_formula_injection_is_literal_and_paths_are_fixed(self):
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            result = export.sync([], [], [{**PRODUCTS[0], "ProductName": "=HYPERLINK(\"https://bad\",\"bad\")"}], [], [], {})
            self.assertEqual(export.path("collections").name, "VyapaarAI-Collections.xlsx")
            with self.assertRaises(KeyError):
                export.path("../../outside")
            book = load_workbook(export.path("pricing"), data_only=False)
            self.assertEqual(book["Original Catalog Prices"][2][1].data_type, "s")
            self.assertTrue(str(book["Original Catalog Prices"][2][1].value).startswith("="))

    def test_lakh_today_and_years_keep_raw_statement_and_review_flag(self):
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            result = export.sync(
                [collection_call("I can pay ₹1 lakh today, and the remaining amount in two years.")],
                [outcome()], PRODUCTS, POS, SUPPLIERS, {},
            )
            book = load_workbook(export.path("collections"), data_only=False)
            sheet = book["Collections"]
            headers = [cell.value for cell in sheet[1]]
            row = dict(zip(headers, [cell.value for cell in sheet[2]]))
            self.assertEqual(row["Promised Amount (INR)"], 100000)
            self.assertEqual(row["Promised Date"], "2026-12-01")
            self.assertEqual(row["Needs Review"], "YES")
            self.assertIn("remaining amount in two years", row["Raw Customer Statement"])

    def test_ambiguous_plan_and_unverified_transcript_are_not_structured(self):
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            export.sync([collection_call("₹50,000 today or tomorrow", verified=False)], [outcome()], PRODUCTS, POS, SUPPLIERS, {})
            book = load_workbook(export.path("collections"), data_only=False)
            rows = list(book["Notes"].iter_rows(min_row=2, values_only=True))
            self.assertEqual(rows, [])
            row = dict(zip([cell.value for cell in book["Collections"][1]], [cell.value for cell in book["Collections"][2]]))
            self.assertEqual(row["Promised Amount (INR)"], None)
            self.assertEqual(row["Needs Review"], "YES")

    def test_supplier_only_user_quote_is_structured_and_agent_quote_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            export.sync([supplier_call("Current rate is ₹55 per kg. We can deliver next week.")], [], PRODUCTS, POS, SUPPLIERS, {})
            book = load_workbook(export.path("suppliers"), data_only=False)
            sheet = book["Supplier Quotes"]
            self.assertEqual(sheet.max_row, 2)
            headers = [cell.value for cell in sheet[1]]
            row = dict(zip(headers, [cell.value for cell in sheet[2]]))
            self.assertEqual(row["Quoted Rate (INR)"], 55)
            self.assertEqual(row["Rate Unit"], "kg")
            self.assertNotIn("old quote", row["Raw Quote Text"])
            notes = list(book["Call Notes"].iter_rows(values_only=True))
            self.assertEqual(len(notes), 2)

    def test_cache_schema_preserves_empty_and_blocked_status_and_original_urls(self):
        cache = {"results": {
            "P-1": {"id": "job-1", "status": "FAILED", "error": "blocked", "started_at": "2026-12-01T01:00:00Z", "completed_at": "2026-12-01T01:01:00Z", "offers": []},
        }, "good": {}}
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            export.sync([], [], PRODUCTS, POS, SUPPLIERS, cache)
            book = load_workbook(export.path("pricing"), data_only=False)
            values = list(book["Market Prices"].iter_rows(min_row=2, values_only=True))
            self.assertEqual(values[0][2], "FAILED")
            self.assertEqual(values[0][10], "blocked")
            cached = {"products": [{"product_id": "P-1", "name": "Tomato 1kg", "status": "QUOTED", "last_checked_at": "2026-12-01T01:00:00Z", "offers": [{"price": 70, "currency": "INR", "url": "https://shop.test/tomato", "captured_at": "2026-12-01T01:00:00Z"}]}]}
            export.sync([], [], PRODUCTS, POS, SUPPLIERS, cached)
            book = load_workbook(export.path("pricing"), data_only=False)
            values = list(book["Market Prices"].iter_rows(min_row=2, values_only=True))
            self.assertIn("https://shop.test/tomato", values[0])
            self.assertIn(values[0][10], (None, ""))
            book.close()

    def test_idempotency_revision_and_update(self):
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            first = export.sync([], [], PRODUCTS, POS, SUPPLIERS, {})
            first_bytes = Path(export.path("pricing")).read_bytes()
            second = export.sync([], [], PRODUCTS, POS, SUPPLIERS, {})
            self.assertEqual(first["revision"], second["revision"])
            self.assertEqual(first["files"][2]["sha256"], second["files"][2]["sha256"])
            self.assertEqual(first_bytes, Path(export.path("pricing")).read_bytes())
            third = export.sync([], [], [{**PRODUCTS[0], "DefaultSellingPrice": "61"}], POS, SUPPLIERS, {})
            self.assertNotEqual(first["revision"], third["revision"])

    def test_reopen_and_long_text_split(self):
        long_text = "Customer statement: " + ("कृपया भुगतान करें। " * 3000)
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            result = export.sync([collection_call(long_text)], [outcome()], PRODUCTS, POS, SUPPLIERS, {})
            for item in result["files"]:
                book = load_workbook(export.path(item["key"]), read_only=False, data_only=False)
                self.assertIn("__ExportMeta", book.sheetnames)
                self.assertTrue(book.sheetnames)
            book = load_workbook(export.path("collections"), data_only=False)
            chunks = [row[0].value for row in book["Notes"].iter_rows(min_row=2) if row[0].value]
            self.assertGreater(len(chunks), 1)
            self.assertTrue(all(len(value) <= 30000 for value in chunks))

    def test_concurrent_sync_is_serialized_and_valid(self):
        with tempfile.TemporaryDirectory() as folder:
            export = ExcelExports(folder)
            errors = []
            def run(index: int):
                try:
                    export.sync([], [], [{**PRODUCTS[0], "DefaultSellingPrice": str(60 + index)}], POS, SUPPLIERS, {})
                except Exception as exc:  # pragma: no cover - assertion below reports it
                    errors.append(exc)
            threads = [threading.Thread(target=run, args=(index,)) for index in range(6)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(errors, [])
            book = load_workbook(export.path("pricing"), data_only=False)
            self.assertIn("Original Catalog Prices", book.sheetnames)
            self.assertEqual(book["Original Catalog Prices"].max_row, 2)


if __name__ == "__main__":
    unittest.main()
