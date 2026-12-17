import tempfile
import unittest
from pathlib import Path
from openpyxl import load_workbook
from app.excel_statements import money_hints, plans_for_call, supplier_quote
from app.excel_exports import ExcelExports


class StatementTests(unittest.TestCase):
    def call(self):
        return {"id": "fixture", "purpose": "COLLECTION", "provider": "elevenlabs", "status": "COMPLETED", "excel_transcript_verified": True,
                "created_at": "2026-12-01T23:59:00+05:30", "target": {"invoice_id": "fixture-invoice", "customer_id": "fixture-customer", "name": "Fixture only"}}

    def test_numeric_lakh_and_spoken_hindi(self):
        for text in ["1 lakh today", "₹1 lakh today", "one lakh today", "एक लाख आज", "1 लाख आज"]:
            self.assertEqual(money_hints(text), [100000], text)
        self.assertEqual(money_hints("500 rupees today and 2 years later"), [500])
        self.assertEqual(money_hints("2 years and 10 kg"), [])
        self.assertEqual(money_hints("₹1.999"), [])
        self.assertEqual(money_hints("₹12,345,12345"), [])

    def test_every_explicit_installment_and_unknown_years(self):
        text = "I will pay 1 lakh today, and ₹50,000 tomorrow, and the remaining amount in two years"
        summary, stages = plans_for_call(self.call(), [{"role": "user", "text": text}])
        self.assertIsNone(summary[0]["Promised Amount (INR)"])
        self.assertEqual([r["Reported Amount (INR)"] for r in stages], [100000, 50000, None])
        self.assertEqual([r["Reported Due Date"] for r in stages], ["2026-12-01", "2026-12-02", ""])
        self.assertIn("two years", stages[2]["Date / Duration Text"])
        self.assertEqual(summary[0]["Raw Customer Statement"], text)

    def test_after_midnight_uses_real_user_turn_offset(self):
        _, stages = plans_for_call(self.call(), [{"role": "user", "text": "I will pay ₹100 today", "timestamp_seconds": 120}])
        self.assertEqual(stages[0]["Reported Due Date"], "2026-12-02")

    def test_questions_negation_and_agent_are_not_promises(self):
        for text in ["I will not pay ₹100 today", "I might pay ₹100 today", "Can I pay ₹100 today?", "I already paid ₹100 today"]:
            summary, stages = plans_for_call(self.call(), [{"role": "user", "text": text}])
            if summary:
                self.assertIsNone(summary[0]["Promised Amount (INR)"])
        self.assertEqual(plans_for_call(self.call(), [{"role": "agent", "text": "I will pay ₹100 today"}]), ([], []))

    def test_supplier_spoken_rate_not_questions_or_old_quotes(self):
        self.assertEqual(supplier_quote("Current rate is ₹55 per kg"), (55, "kg"))
        self.assertEqual(supplier_quote("Rate is 55 rupees per kg"), (55, "kg"))
        self.assertEqual(supplier_quote("पचास रुपये प्रति किलो"), (50, "किलो"))
        for text in ["Can you give ₹55/kg?", "I will not give ₹55/kg", "Old rate was ₹50/kg; new rate is ₹60/kg", "₹500 for 5 kg", "Delivery in 2 years"]:
            self.assertEqual(supplier_quote(text), (None, ""), text)

    def test_without_tool_outcome_still_records_promises_and_all_notes(self):
        with tempfile.TemporaryDirectory() as folder:
            call = self.call()
            call["transcript_turns"] = [{"role": "user", "text": "Hello"}, {"role": "agent", "text": "When will you pay?"},
                                        {"role": "user", "text": "I will pay 1 lakh today and the rest in two years"}]
            export = ExcelExports(folder)
            export.sync([call], [], [], [], [], {})
            book = load_workbook(export.path("collections"))
            self.assertEqual(book["Collections"].max_row, 2)
            self.assertEqual(book["Notes"].max_row, 4)
            self.assertEqual(book["Installments"].max_row, 3)
            book.close()

    def test_supplier_all_turns_and_latest_rate(self):
        with tempfile.TemporaryDirectory() as folder:
            call = {**self.call(), "purpose": "SUPPLIER", "provider": "bolna", "target": {"po_id": "fixture-po"},
                    "transcript_turns": [{"role": "user", "text": "Hello"}, {"role": "user", "text": "Rate is ₹55/kg"}, {"role": "user", "text": "Now rate is ₹60/kg"}]}
            export = ExcelExports(folder)
            export.sync([call], [], [{"ProductID": "fixture-product"}], [{"PO_ID": "fixture-po", "ProductID": "fixture-product", "SupplierID": "fixture-supplier"}], [{"SupplierID": "fixture-supplier"}], {})
            book = load_workbook(export.path("suppliers"))
            self.assertEqual(book["Call Notes"].max_row, 4)
            self.assertEqual(book["Supplier Quotes"].max_row, 3)
            headers = [c.value for c in book["Current Quotes"][1]]
            current = dict(zip(headers, [c.value for c in book["Current Quotes"][2]]))
            self.assertEqual(current["Quoted Rate (INR)"], 60)
            book.close()


if __name__ == "__main__":
    unittest.main()
