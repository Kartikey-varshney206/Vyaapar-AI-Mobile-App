import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import clover_portal as portal


class CloverPortalTests(unittest.TestCase):
    def test_supplier_activation_order_response_and_access_boundaries(self):
        with tempfile.TemporaryDirectory() as folder, (
            patch.object(portal, "DATABASE", Path(folder) / "clover.sqlite3")
        ), patch.dict(portal.main.ENV, {"CLOVER_OWNER_PASSWORD_HASH": portal.hash_password("owner-testing-only")}):
            owner = TestClient(portal.app, base_url="https://clover.test")
            supplier = TestClient(portal.app, base_url="https://clover.test")
            stranger = TestClient(portal.app, base_url="https://clover.test")
            self.assertEqual(owner.get("/api/dashboard").status_code, 401)
            owner_login = {"account": portal.OWNER, "password": "owner-testing-only"}
            self.assertEqual(owner.post("/api/login", json={**owner_login, "role": "supplier"}).status_code, 401)
            self.assertEqual(owner.post("/api/login", json={**owner_login, "role": "owner"}).status_code, 200)
            self.assertEqual(owner.get("/api/dashboard").status_code, 200)
            self.assertTrue(any(item["existing"] for item in owner.get("/api/suppliers").json()))
            for client, name in [(supplier, "Example Cartons"), (stranger, "Other Supplier")]:
                account = owner.post("/api/suppliers", json={"name": name}).json()["id"]
                code = owner.post(f"/api/suppliers/{account}/invite").json()["code"]
                activation = {"code": code, "password": "supplier-testing-only"}
                self.assertEqual(client.post("/api/activate", json=activation).json()["account"], account)
                self.assertEqual(client.post("/api/activate", json=activation).status_code, 400)
                self.assertEqual(client.post("/api/login", json={"account": name.lower(), "password": activation["password"],
                                                                 "role": "supplier"}).status_code, 200)
            supplier_id = supplier.get("/api/me").json()["id"]
            self.assertEqual(supplier.get("/api/dashboard").status_code, 403)
            self.assertEqual(supplier.get("/api/suppliers").status_code, 403)
            profile = {"contact": "Sample Contact", "email": "contact@example.invalid", "phone": "+91000000000",
                       "address": "Sample Road", "categories": "Cartons", "delivery_area": "Bengaluru"}
            self.assertEqual(supplier.put("/api/profile", json=profile).status_code, 200)
            linked = next(item for item in owner.get("/api/suppliers").json() if item["id"] == supplier_id)
            self.assertTrue(linked["onboarded"])
            self.assertFalse(linked["existing"])
            sample_order = {"supplier_id": supplier_id, "items": "5 cartons", "delivery_at": "2026-12-18T16:00:00+05:30"}
            key = owner.post("/api/orders", json=sample_order).json()["id"]
            self.assertEqual(stranger.get("/api/orders").json(), [])
            self.assertEqual(stranger.post(f"/api/orders/{key}/decision", json={"state": "Accepted"}).status_code, 404)
            self.assertEqual(supplier.get("/api/orders").json()[0]["state"], "Awaiting supplier")
            self.assertEqual(supplier.post(f"/api/orders/{key}/decision", json={"state": "Accepted"}).status_code, 200)
            self.assertEqual(supplier.post(f"/api/orders/{key}/decision", json={"state": "Declined"}).status_code, 409)
            self.assertEqual(owner.get("/api/orders").json()[0]["state"], "Accepted")

            base_call = {
                "purpose": "SUPPLIER", "status": "COMPLETED", "excel_transcript_verified": True,
                "supplier_order_transcript_final": True,
                "phone": profile["phone"], "target": {"supplier_id": supplier_id, "order_workflow": "request_supplier_approval"},
            }
            transcripts = [
                {**base_call, "id": "rice-order", "transcript": "Assistant: I want rice.\nUser: Okay."},
                {**base_call, "id": "price-only", "transcript": "Assistant: Can you send us a quote for rice?"},
                {**base_call, "id": "supplier-speaking", "transcript": "User: I want rice."},
                {**base_call, "id": "wrong-phone", "phone": "+91111111111", "transcript": "Assistant: I want rice."},
                {**base_call, "id": "unverified", "excel_transcript_verified": False, "transcript": "Assistant: I want rice."},
                {**base_call, "id": "partial", "supplier_order_transcript_final": False, "transcript": "Assistant: I want rice."},
            ]
            with patch.object(portal.main, "calls_list", return_value=transcripts):
                portal.reconcile_supplier_call_orders()
                portal.reconcile_supplier_call_orders()
            automatic, = [order for order in supplier.get("/api/orders").json() if order["source_call"]]
            self.assertEqual(automatic["source_call"], "rice-order")
            self.assertEqual(automatic["items"], "rice")
            self.assertIsNone(automatic["delivery_at"])
            self.assertEqual(stranger.get("/api/orders").json(), [])
            endpoint = f"/api/orders/{automatic['id']}/decision"
            self.assertEqual(supplier.post(endpoint, json={"state": "Accepted"}).status_code, 422)
            promised = (datetime.now(portal.INDIA) + timedelta(days=2)).replace(microsecond=0).isoformat()
            self.assertEqual(stranger.post(endpoint, json={"state": "Accepted", "delivery_at": promised}).status_code, 404)
            self.assertEqual(supplier.post(endpoint, json={"state": "Accepted", "delivery_at": promised}).status_code, 200)
            updated, = [order for order in owner.get("/api/orders").json() if order["source_call"]]
            self.assertEqual(updated["state"], "Accepted")
            self.assertEqual(updated["delivery_at"], promised)

    def test_call_suggestion_requires_explicit_quantities_and_delivery(self):
        call = {"created_at": "2026-12-17T17:15:00+05:30", "transcript_turns": [
            {"role": "agent", "text": "Please send 5 cartons of mango juice and 10 bags of rice."},
            {"role": "user", "text": "I will deliver tomorrow at 4 pm."},
            {"role": "user", "text": "Could we instead deliver 2026-12-19 at 11 am?"},
        ]}
        self.assertEqual(portal.order_suggestion(call), {
            "suggested_items": "10 bags of rice\n5 cartons of mango juice",
            "suggested_delivery": "2026-12-18T16:00",
        })
