"""Exercise Android roles and call routing using isolated state and mock providers."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import android_server, clover_portal as clover, main


def check():
    config = {
        "CLOVER_OWNER_PASSWORD_HASH": clover.hash_password("fixture-owner-password"),
        "BOLNA_API_KEY": "fixture-bolna",
        "ELEVENLABS_COLLECTION_API_KEY": "fixture-elevenlabs",
        "ELEVENLABS_COLLECTION_PHONE_NUMBER_ID": "fixture-phone",
        "COLLECTION_TOOL_API_KEY": "fixture-tools-key-at-least-32-characters",
        "ELEVENLABS_COLLECTION_TOOLS_READY": "true",
        "COLLECTION_TOOLS_PUBLIC_URL": "https://fixture.invalid",
    }
    with TemporaryDirectory() as directory:
        root = Path(directory)
        with (patch.object(main, "STATE", root), patch.object(clover, "DATABASE", root / "portal.sqlite3"),
              patch.dict(main.ENV, config),
              patch.dict(main.BOLNA_AGENTS, {
                  "SUPPLIER": {"name": "Aarav", "role": "Supplier", "id": "fixture-supplier"},
                  "LEDGER": {"name": "Priya", "role": "Ledger", "id": "fixture-ledger"},
              }), patch.object(main, "collection_connectivity", return_value={"available": True})):
            client = TestClient(android_server.app)
            assert client.get("/api/dashboard").status_code == 401
            login = client.post("/api/mobile/login", json={
                "account": clover.OWNER, "role": "owner", "password": "fixture-owner-password",
            })
            login.raise_for_status()
            owner = {"Authorization": "Bearer " + login.json()["token"]}
            assert client.get("/api/dashboard", headers=owner).status_code == 200
            supplier_id = client.post("/api/mobile/suppliers", headers=owner, json={"name": "Fixture Supply"}).json()["id"]
            invite = client.post(f"/api/mobile/suppliers/{supplier_id}/invite", headers=owner).json()["code"]
            client.post("/api/mobile/activate", json={"code": invite, "password": "fixture-supplier-password"}).raise_for_status()
            user = client.post("/api/mobile/login", json={
                "account": "Fixture Supply", "role": "supplier", "password": "fixture-supplier-password",
            })
            user.raise_for_status()
            supplier = {"Authorization": "Bearer " + user.json()["token"]}
            assert client.get("/api/dashboard", headers=supplier).status_code == 403
            assert client.get("/api/mobile/suppliers", headers=supplier).status_code == 403
            recipient = "+12025550149"
            client.put("/api/mobile/profile", headers=supplier, json={
                "contact": "Fixture Contact", "email": "fixture@example.invalid", "phone": recipient,
                "address": "Fixture Road", "categories": "Packaging", "delivery_area": "Test area",
            }).raise_for_status()
            order = client.post("/api/mobile/orders", headers=owner, json={
                "supplier_id": supplier_id, "items": "5 cartons", "delivery_at": "2027-01-20T16:00:00+05:30",
            }).json()
            assert client.get("/api/mobile/orders", headers=supplier).json()[0]["state"] == "Awaiting supplier"
            client.post(f"/api/mobile/orders/{order['id']}/decision", headers=supplier,
                        json={"state": "Accepted"}).raise_for_status()
            assert client.get("/api/mobile/orders", headers=owner).json()[0]["state"] == "Accepted"
            print("Android owner/supplier permissions, onboarding and order acceptance passed.")

            collection_id = next(key for key, invoice in main.collection_data().invoices.items()
                                 if main.money(invoice["AmountOutstanding"]) > 0)
            targets = {"COLLECTION": collection_id, "SUPPLIER": main.DATA.t["purchase_orders"][0]["PO_ID"], "LEDGER": "ledger"}
            for purpose, target in targets.items():
                call_body = {"purpose": purpose, "target_id": target, "phone": recipient}
                preview = client.post("/api/mobile/calls/preview", headers=owner, json=call_body)
                assert preview.json()["can_call"], preview.json()
                assert client.post("/api/calls", headers=owner, json=call_body).status_code == 400
                provider = "elevenlabs" if purpose == "COLLECTION" else "bolna"
                payload = {"success": True, "conversation_id": "mock-collection"} if provider == "elevenlabs" else {"execution_id": f"mock-{purpose.lower()}", "status": "queued"}
                mock_response = httpx.Response(200, json=payload)
                with patch("httpx.post", return_value=mock_response) as submit:
                    response = client.post("/api/calls", headers=owner, json={**call_body, "confirm": True})
                    response.raise_for_status()
                    assert response.json()["status"] == "QUEUED" and response.json()["provider"] == provider
                    submit.assert_called_once()
                    destination_field = "to_number" if provider == "elevenlabs" else "recipient_phone_number"
                    assert submit.call_args.kwargs["json"][destination_field] == recipient
                print(f"{purpose.title()} call preview and mocked {provider} submission passed.")

            new_order = {"supplier_id": supplier_id, "recipient_phone": recipient, "order_details": "5 cartons"}
            assert client.post("/api/mobile/supplier-order-call", headers=owner, json=new_order).json()["can_call"]
            with patch("httpx.post", return_value=httpx.Response(200, json={"execution_id": "mock-new-supplier"})) as submit:
                response = client.post("/api/mobile/supplier-order-call", headers=owner, json={**new_order, "confirm": True})
                assert response.json()["target"]["supplier_id"] == supplier_id
                submit.assert_called_once()
            print("New supplier order call kept the correct supplier ID and mocked the provider request.")

            product = main.DATA.t["products"][0]["ProductName"]
            prompts = {
                "advisor": "How are sales this week?",
                "growth": "Simulate a 10% price increase",
                "price": f"Compare online prices for {product}",
                "supplier": "Which suppliers have low stock?",
                "collection": "Which collections are overdue?",
                "ledger": "Show my ledger status",
                "approvals": "Show pending approvals",
            }
            with (patch("httpx.post", side_effect=AssertionError("Unexpected outbound request")),
                  patch("httpx.get", side_effect=AssertionError("Unexpected provider request")),
                  patch.object(main.LEDGER_ENTRIES, "capture_statement", side_effect=AssertionError("Unexpected ledger write"))):
                for agent, message in prompts.items():
                    reply = client.post("/api/mobile/advisor/dry-run", headers=owner, json={"message": message})
                    assert reply.json()["agent"] == agent, reply.json()
                    print(f"Master dry run selected {agent}.")
            print("No real calls or provider sessions were opened.")


if __name__ == "__main__":
    check()
