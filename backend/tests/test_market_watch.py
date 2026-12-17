from __future__ import annotations

import sys
import unittest
from pathlib import Path

# Allow ``python -B backend/tests/test_market_watch.py`` from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.anakin_prices import run_research
from app.market_watch import build_catalog_snapshot, filter_snapshot


PRODUCTS = [
    {
        "ProductID": "PROD001",
        "ProductName": "Tomato 1kg (Pack of 1)",
        "CategoryID": "CAT001",
        "DefaultSellingPrice": "60",
        "UnitOfMeasurement": "Unit",
    },
    {
        "ProductID": "PROD002",
        "ProductName": "Tomato 1kg (Pack of 2)",
        "CategoryID": "CAT001",
        "DefaultSellingPrice": "114",
        "UnitOfMeasurement": "Unit",
    },
    {
        "ProductID": "PROD003",
        "ProductName": "Pulses 1kg",
        "CategoryID": "CAT002",
        "DefaultSellingPrice": "200",
        "UnitOfMeasurement": "Unit",
    },
]
CATEGORIES = {
    "CAT001": {"CategoryName": "Fresh Groceries"},
    "CAT002": {"CategoryName": "Packaged Foods"},
}


def result(pid, *, status="DONE", price=65, url="https://shop.example/tomato-1"):
    offers = []
    sources = []
    if status == "DONE":
        offers = [{
            "source": "shop.example",
            "url": url,
            "price": price,
            "matched_text": f"₹{price}",
            "captured_at": "2026-12-01T10:00:00Z",
        }]
        sources = [{"url": url, "title": "Tomato listing", "snippet": f"Tomato price ₹{price}"}]
    return {
        "id": "search-id",
        "status": status,
        "product": pid,
        "product_id": pid,
        "offers": offers,
        "sources": sources,
        "started_at": "2026-12-01T09:59:00Z",
        "completed_at": "2026-12-01T10:00:00Z",
        **({"error": "provider unavailable"} if status == "FAILED" else {}),
    }


class MarketWatchTests(unittest.TestCase):
    def test_every_catalog_row_is_preserved_and_catalog_price_is_distinct(self):
        snapshot = build_catalog_snapshot(PRODUCTS, CATEGORIES, captured_at="2026-12-01T10:00:00Z")
        self.assertEqual([row["product_id"] for row in snapshot["products"]], ["PROD001", "PROD002", "PROD003"])
        self.assertEqual(snapshot["counts"]["total"], 3)
        self.assertEqual(snapshot["products"][0]["catalog_price"], 60.0)
        self.assertIsNone(snapshot["products"][0]["latest_quote"])
        self.assertEqual(snapshot["products"][0]["status"], "NOT_CHECKED")
        self.assertEqual(snapshot["products"][0]["catalog_price_type"], "catalog_selling_price")

    def test_quote_no_quote_error_and_not_checked_states_are_explicit(self):
        snapshot = build_catalog_snapshot(
            PRODUCTS,
            CATEGORIES,
            {"PROD001": result("PROD001"), "PROD002": result("PROD002", status="NO_RESULTS"), "PROD003": result("PROD003", status="FAILED")},
            errors={"PROD003": "Anakin request failed"},
        )
        rows = {row["product_id"]: row for row in snapshot["products"]}
        self.assertEqual(rows["PROD001"]["status"], "QUOTED")
        self.assertEqual(rows["PROD001"]["latest_quote"]["price"], 65.0)
        self.assertEqual(rows["PROD002"]["status"], "NO_QUOTE")
        self.assertEqual(rows["PROD003"]["status"], "ERROR")
        self.assertEqual(rows["PROD003"]["last_error"], "Anakin request failed")
        self.assertIsNone(rows["PROD002"]["latest_quote"])

    def test_change_requires_same_product_and_same_source_url(self):
        previous = build_catalog_snapshot(
            [PRODUCTS[0]], CATEGORIES, {"PROD001": result("PROD001", price=60)}, captured_at="2026-11-30T10:00:00Z"
        )
        current = build_catalog_snapshot(
            [PRODUCTS[0]], CATEGORIES, {"PROD001": result("PROD001", price=66)},
            captured_at="2026-12-01T10:00:00Z", previous_snapshot=previous,
        )
        change = current["products"][0]["change"]
        self.assertEqual(change["status"], "UP")
        self.assertEqual(change["change_pct"], 10.0)
        self.assertEqual(change["reason"], "same_product_and_source_url")

        different_source = build_catalog_snapshot(
            [PRODUCTS[0]], CATEGORIES, {"PROD001": result("PROD001", price=70, url="https://other.example/tomato")},
            previous_snapshot=previous,
        )
        self.assertIsNone(different_source["products"][0]["change"]["change_pct"])
        self.assertEqual(different_source["products"][0]["change"]["status"], "NOT_COMPARABLE")

    def test_same_source_on_different_product_id_is_not_a_comparison(self):
        previous = build_catalog_snapshot(
            [PRODUCTS[0]], CATEGORIES, {"PROD001": result("PROD001", price=60)}, captured_at="2026-11-30T10:00:00Z"
        )
        current = build_catalog_snapshot(
            [PRODUCTS[1]], CATEGORIES, {"PROD002": result("PROD002", price=120)}, previous_snapshot=previous
        )
        self.assertEqual(current["products"][0]["change"]["status"], "NOT_COMPARABLE")
        self.assertIsNone(current["products"][0]["change"]["change_pct"])

    def test_filtering_keeps_truthful_rows_and_recomputes_counts(self):
        snapshot = build_catalog_snapshot(
            PRODUCTS, CATEGORIES, {"PROD001": result("PROD001")}
        )
        filtered = filter_snapshot(snapshot, category_id="CAT001", q="pack of 2")
        self.assertEqual([row["product_id"] for row in filtered["products"]], ["PROD002"])
        self.assertEqual(filtered["counts"]["total"], 1)
        self.assertEqual(filtered["filters"]["category_id"], "CAT001")

    def test_invalid_quote_never_becomes_a_zero_or_unlinked_price(self):
        snapshot = build_catalog_snapshot(
            [PRODUCTS[0]], CATEGORIES,
            {"PROD001": {"status": "DONE", "offers": [{"price": 0, "url": "not-a-url"}], "sources": []}},
        )
        row = snapshot["products"][0]
        self.assertEqual(row["status"], "NO_QUOTE")
        self.assertIsNone(row["latest_quote"])
        self.assertIsNone(row["change"]["change_pct"])

    def test_adapter_uses_documented_endpoint_header_and_payload(self):
        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"id": "abc", "results": [{
                    "url": "https://shop.example/tomato",
                    "title": "Tomato 1kg",
                    "snippet": "Current price ₹65",
                    "date": "2026-12-01",
                }]}

        class FakeClient:
            def __init__(self):
                self.calls = []

            def post(self, *args, **kwargs):
                self.calls.append((args, kwargs))
                return FakeResponse()

        client = FakeClient()
        out = run_research(PRODUCTS[0], {"ANAKIN_API_KEY": "test-key"}, client=client)
        self.assertEqual(out["status"], "DONE")
        self.assertEqual(out["offers"][0]["price"], 65.0)
        self.assertEqual(client.calls[0][0][0], "https://api.anakin.io/v1/search")
        self.assertEqual(client.calls[0][1]["headers"]["X-API-Key"], "test-key")
        self.assertEqual(client.calls[0][1]["json"], {"prompt": "Tomato 1kg (Pack of 1) price in India buy online", "limit": 10})

    def test_adapter_blocks_missing_key_and_rejects_bare_numbers(self):
        blocked = run_research(PRODUCTS[0], {}, client=object())
        self.assertEqual(blocked["status"], "FAILED")
        self.assertIn("not configured", blocked["error"])

        class BareNumberResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"results": [{"url": "https://shop.example/x", "title": "Tomato", "snippet": "1kg only 65"}]}

        class BareNumberClient:
            def post(self, *args, **kwargs):
                return BareNumberResponse()

        no_quote = run_research(PRODUCTS[0], {"ANAKIN_API_KEY": "test-key"}, client=BareNumberClient())
        self.assertEqual(no_quote["status"], "PARTIAL")
        self.assertEqual(no_quote["offers"], [])


if __name__ == "__main__":
    unittest.main()
