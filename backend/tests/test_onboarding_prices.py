import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app import main
from app.khata import KhataStore, suggest_entries
from app.product_prices import ProductPrices


class KhataTests(unittest.TestCase):
    def test_paper_photo_amounts_and_page_metadata(self):
        text = """Folio 024
Credit Sales & Receipts Ward 8, Bharatpur | December 2026
10/12/2026 Meera Sharma | Rice 10 kg, invoice K241 | Debit | 825.0O
12/12/2026 Meera Sharma | UPl received, receipt RO | Credit | SOO.00
Closing balance Rs. 3,640.0O (Dr)Carry forward to folio o25"""
        entries = suggest_entries(text)
        self.assertEqual([(row.party, row.amount, row.direction) for row in entries],
                         [("Meera Sharma", "825.00", "Debit"), ("Meera Sharma", "500.00", "Credit")])

    def test_suggests_labeled_name_date_amount_and_hindi_digits(self):
        entry, = suggest_entries("नाम: सीमा | १२/१२/२०२६ चावल उधार ₹१,५००")
        self.assertEqual((entry.party, entry.entry_date, entry.details, entry.amount, entry.direction),
                         ("सीमा", "12/12/2026", "चावल", "1500", "Due"))

    def test_saved_records_are_scoped_idempotent_and_available_to_advisor(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(main, "KHATA", KhataStore(Path(folder) / "khata.sqlite3")):
            client = TestClient(main.app)
            def create(name):
                token = client.post("/api/khata/shops", json={"name": name}).json()["token"]
                return {"X-Khata-Token": token}

            first, second = create("First shop"), create("Second shop")
            payload = {"page_id": str(uuid.uuid4()), "text": "Amit rice ₹1,750",
                       "entries": [{"party": "Amit", "details": "Rice", "amount": "1,750", "direction": "Due"}]}
            for _ in range(2):
                self.assertEqual(client.post("/api/khata/pages", json=payload, headers=first).status_code, 200)
            search = "/api/khata/search?q=amit"
            self.assertEqual(len(client.get(search, headers=first).json()["entries"]), 1)
            self.assertEqual(len(client.get("/api/khata/search", params={"q": "₹१,७५०"}, headers=first).json()["entries"]), 1)
            self.assertEqual(client.get(search, headers=second).json(), {"entries": [], "pages": []})
            self.assertEqual(client.get(search).status_code, 401)
            answer = client.post("/api/advisor/chat", json={"message": "Show khata entries for Amit"}, headers=first)
            self.assertIn("Amit", answer.json()["text"])
            self.assertIn("₹1750.00", answer.json()["text"])


class ProductPriceTests(unittest.TestCase):
    def test_product_search_is_shared_for_two_minutes(self):
        research = Mock(side_effect=lambda name, cfg: {"product": name})
        prices = ProductPrices(None, research)
        self.addCleanup(prices.executor.shutdown)
        with patch("app.product_prices.monotonic", side_effect=[100, 219, 220]):
            self.assertEqual(prices.check(["Salt"])["products"], [{"product": "Salt"}])
            self.assertEqual(prices.check(["sALt"])["products"], [{"product": "Salt"}])
            self.assertEqual(prices.check(["salt"])["refresh_seconds"], 120)
        self.assertEqual(research.call_count, 2)
