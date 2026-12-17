"""All provider HTTP requests are mocked. No real outbound calls are made."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app import main
from app.collection_data import CollectionStore, money, normalize_phone, read_markdown_table


class CollectionMigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.original_state = main.STATE
        main.STATE = Path(self.tmp.name)
        self.env = patch.dict(main.ENV, {
            "ELEVENLABS_COLLECTION_API_KEY": "unit-test-key-not-real",
            "ELEVENLABS_COLLECTION_PHONE_NUMBER_ID": "phone-test",
            "COLLECTION_TOOL_API_KEY": "test-tool-auth-key-32-characters-long",
            "COLLECTION_TOOLS_PUBLIC_URL": "https://tools.example.test",
            "ELEVENLABS_COLLECTION_TOOLS_READY": "true",
            "BOLNA_API_KEY": "unit-test-bolna-not-real",
            "ELEVENLABS_AGENT_ID": "boss-test-agent",
        })
        self.env.start()
        self.client = TestClient(main.app)
        self.transport = patch.object(main.collection_tool_app.state, "backend_transport", httpx.ASGITransport(app=main.app), create=True)
        self.transport.start()
        self.preflight = patch("app.main.collection_connectivity", return_value={"available": True, "reason": "mocked connectivity", "elapsed_ms": 0})
        self.preflight_mock = self.preflight.start()
        self.tool_client = TestClient(main.collection_tool_app)
        self.invoice = main.COLLECTIONS.pending[0]
        self.iid, self.cid = self.invoice["InvoiceID"], self.invoice["CustomerID"]
        self.body = {"purpose": "COLLECTION", "target_id": self.iid, "phone": "+12025550149", "confirm": True}

    def tearDown(self):
        self.transport.stop()
        self.preflight.stop()
        self.env.stop()
        main.STATE = self.original_state
        self.tmp.cleanup()

    def response(self, data, code=200):
        return httpx.Response(code, json=data)

    def start_mock_call(self):
        with patch("app.elevenlabs_collection.httpx.post", return_value=self.response({"success": True, "conversation_id": "conv-test", "callSid": "CA-test"})) as post:
            response = self.client.post("/api/calls", json=self.body)
            self.assertEqual(response.status_code, 200, response.text)
            token = post.call_args.kwargs["json"]["conversation_initiation_client_data"]["dynamic_variables"]["secret__collection_tool_token"]
        return response.json(), {"X-Collection-Tool-Key": main.CFG("COLLECTION_TOOL_API_KEY"), "X-Collection-Session": token}

    def context_body(self, **extra):
        return {"customer_id": self.cid, "invoice_id": self.iid, "identity_confirmed": True, "convenient_to_speak": True, **extra}

    @unittest.skipIf(main.COLLECTIONS.path.name == "demo-collections", "Requires the private Collection snapshot")
    def test_snapshot_integrity_and_exact_totals(self):
        store = main.COLLECTIONS
        self.assertIsNone(store.error)
        self.assertTrue(store.report["valid"])
        self.assertEqual(store.report["pending_count"], 250)
        self.assertEqual(store.report["overdue_count"], 144)
        self.assertEqual(store.report["outstanding"], "43316203.22")
        self.assertEqual(store.report["overdue_outstanding"], "25414226.01")
        self.assertEqual(store.report["invoice_status_counts"], {"Pending": 250, "Paid": 2750})
        self.assertEqual(sum(x["rows"] for x in store.provenance.values()), 8381)

    @unittest.skipIf(main.COLLECTIONS.path.name == "demo-collections", "Requires the private Collection snapshot")
    def test_new_source_all_overdue_and_high_filters(self):
        all_rows = self.client.get("/api/collections?filter=all").json()
        overdue = self.client.get("/api/collections?filter=overdue").json()
        high = self.client.get("/api/collections?filter=high").json()
        self.assertEqual(all_rows["meta"]["as_of"], "2025-06-01")
        self.assertEqual(all_rows["count"], 250)
        self.assertEqual(overdue["count"], 144)
        self.assertTrue(all(x["risk_tier"] == "High" for x in high["items"]))
        self.assertEqual(all_rows["total"], 43316203.22)

    @unittest.skipIf(main.COLLECTIONS.path.name == "demo-collections", "Requires the private Collection snapshot")
    def test_detail_and_all_ten_table_references(self):
        detail = self.client.get(f"/api/collections/{self.iid}").json()
        for key in ("receivable", "risk_profile", "interactions", "payments", "promises", "historical_call_logs", "policy", "outcomes", "calls", "meta"):
            self.assertIn(key, detail)
        summary = self.client.get("/api/collections/summary").json()
        self.assertEqual(len(summary["aging"]), 5)
        self.assertEqual(len(summary["policy"]), 6)
        self.assertEqual(len(summary["reminder_templates"]), 33)
        self.assertEqual(summary["validation"]["tables"].keys(), main.COLLECTIONS.t.keys())

    @unittest.skipIf(main.COLLECTIONS.path.name == "demo-collections", "Requires the private Collection snapshot")
    def test_dashboard_and_boss_use_collection_snapshot(self):
        db = self.client.get("/api/dashboard").json()
        pending = next(k for k in db["kpis"] if k["key"] == "pending")
        self.assertEqual(pending["value"], 43316203.22)
        self.assertEqual(db["collection_meta"]["as_of"], "2025-06-01")
        context = self.client.get("/api/advisor/context").json()["text"]
        self.assertIn("2025-06-01", context)
        chat = self.client.post("/api/advisor/chat", json={"message": "pending payments"}).json()["text"]
        self.assertIn("144 invoices", chat)
        self.assertIn("Kartikey", chat)
        self.assertIn("demo", chat)

    def test_phone_normalization_never_invents(self):
        self.assertEqual(normalize_phone("12025550125.0"), "+12025550125")
        self.assertEqual(normalize_phone(""), "")
        self.assertEqual(normalize_phone("invalid"), "")
        self.assertEqual(normalize_phone("2025550149"), "+2025550149")  # no implicit country code

    def test_strict_parser_rejects_broken_cell_counts(self):
        path = Path(self.tmp.name) / "broken.md"
        path.write_text("Rows: 1\n| A | B |\n|---|---|\n| x | y | z |\n")
        with self.assertRaises(ValueError):
            read_markdown_table(path)

    def test_missing_source_fails_without_old_source_fallback(self):
        missing = CollectionStore(Path(self.tmp.name) / "missing")
        self.assertIsNotNone(missing.error)
        self.assertEqual(missing.pending, [])

    def test_preview_uses_kartikey_no_amount_before_tool(self):
        preview = self.client.post("/api/calls/preview", json=self.body).json()
        self.assertEqual(preview["provider"], "elevenlabs")
        self.assertIn("Kartikey", preview["agent"])
        self.assertEqual(preview["user_data"]["customer_id"], self.cid)
        for prohibited in ("amount_due", "due_date", "part_payment_allowed", "secret__collection_tool_token"):
            self.assertNotIn(prohibited, preview["user_data"])

    def test_confirmation_required_before_http(self):
        with patch("httpx.post") as post:
            r = self.client.post("/api/calls", json={**self.body, "confirm": False})
            self.assertEqual(r.status_code, 400)
            post.assert_not_called()

    def test_all_dataset_phone_numbers_blocked(self):
        with patch("httpx.post") as post:
            phone = next(iter(main.COLLECTIONS.dataset_phones))
            r = self.client.post("/api/calls", json={**self.body, "phone": phone})
            self.assertEqual(r.status_code, 400)
            post.assert_not_called()

    def test_missing_collection_config_no_bolna_fallback(self):
        with patch.dict(main.ENV, {"ELEVENLABS_COLLECTION_PHONE_NUMBER_ID": ""}), patch("httpx.post") as post:
            r = self.client.post("/api/calls", json=self.body)
            self.assertEqual(r.status_code, 503)
            self.assertIn("ElevenLabs", r.text)
            post.assert_not_called()

    def test_outbound_exact_schema_separate_ids_and_hidden_session(self):
        call, headers = self.start_mock_call()
        self.assertEqual(call["provider"], "elevenlabs")
        self.assertEqual(call["agent_id"], "agent_collection_example")
        self.assertEqual(call["conversation_id"], "conv-test")
        self.assertEqual(call["twilio_call_sid"], "CA-test")
        self.assertNotIn(headers["X-Collection-Session"], json.dumps(call))
        with patch("httpx.post", return_value=self.response({"success": True, "conversation_id": "conv-two"})) as post:
            self.client.post("/api/calls", json=self.body)
            self.assertEqual(post.call_args.args[0], "https://api.elevenlabs.io/v1/convai/twilio/outbound-call")
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["agent_phone_number_id"], "phone-test")
            self.assertEqual(payload["to_number"], self.body["phone"])
            self.assertNotIn("recipient_phone_number", payload)

    def test_success_false_not_queued(self):
        with patch("httpx.post", return_value=self.response({"success": False, "message": "Twilio unavailable"})):
            call = self.client.post("/api/calls", json=self.body).json()
            self.assertEqual(call["status"], "FAILED")
            self.assertIsNone(call["conversation_id"])

    def test_unauthorized_provider_response(self):
        with patch("httpx.post", return_value=self.response({"detail": "unauthorized"}, 401)):
            call = self.client.post("/api/calls", json=self.body).json()
            self.assertEqual(call["status"], "FAILED")
            self.assertIn("401", call["error"])
            self.assertNotIn("unit-test-key", json.dumps(call))

    def test_timeout_acceptance_unknown(self):
        with patch("httpx.post", side_effect=httpx.ReadTimeout("timeout")):
            call = self.client.post("/api/calls", json=self.body).json()
            self.assertEqual(call["status"], "SUBMISSION_UNKNOWN")

    def test_supplier_ledger_stay_on_bolna_and_boss_id_unchanged(self):
        self.assertEqual(self.client.get("/api/health").json()["integrations"]["elevenlabs_agent"], "boss-test-agent")
        for purpose, target in (("SUPPLIER", main.DATA.t["purchase_orders"][0]["PO_ID"]), ("LEDGER", "ledger")):
            agent = {**main.BOLNA_AGENTS[purpose], "id": "bolna-test-agent"}
            with (patch.dict(main.BOLNA_AGENTS, {purpose: agent}),
                  patch("httpx.post", return_value=self.response({"execution_id": "bolna-test", "status": "queued"})) as post):
                r = self.client.post("/api/calls", json={**self.body, "purpose": purpose, "target_id": target})
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(r.json()["provider"], "bolna")
                self.assertEqual(post.call_args.args[0], "https://api.bolna.ai/call")
                self.assertNotIn("conversation_initiation_client_data", post.call_args.kwargs["json"])

    def test_legacy_collection_record_polls_bolna(self):
        call = {"id": "legacy", "purpose": "COLLECTION", "status": "QUEUED", "execution_id": "old-bolna"}
        with patch("httpx.get", return_value=self.response({"status": "completed", "transcript": "legacy text"})) as get:
            main.refresh_call(call)
            self.assertEqual(get.call_args.args[0], "https://api.bolna.ai/executions/old-bolna")
            self.assertEqual(call["status"], "COMPLETED")

    def test_elevenlabs_processing_done_and_analysis_not_payment(self):
        call, _ = self.start_mock_call()
        for raw, expected in (("processing", "PROCESSING"), ("done", "COMPLETED")):
            with patch("httpx.get", return_value=self.response({"conversation_id": "conv-test", "agent_id": call["agent_id"], "status": raw,
                "transcript": [{"role": "agent", "message": "Hello"}, {"role": "user", "message": "I paid"}],
                "analysis": {"call_successful": "success", "transcript_summary": "Customer reported payment"}, "metadata": {"call_duration_secs": 15}})):
                result = main.refresh_call(call)
                self.assertEqual(result["status"], expected)
                self.assertIn("user: I paid", result["transcript"])
                self.assertIsNone(result["recording_url"])
        self.assertEqual(main.COLLECTIONS.invoices[self.iid]["Status"], "Pending")

    def test_tools_require_static_key_and_call_session(self):
        r = self.tool_client.post("/api/collection-tools/get_collection_context", json=self.context_body())
        self.assertEqual(r.status_code, 401)
        _, headers = self.start_mock_call()
        r = self.tool_client.post("/api/collection-tools/get_collection_context", json=self.context_body(), headers={**headers, "X-Collection-Session": "wrong"})
        self.assertEqual(r.status_code, 401)

    def test_context_requires_identity_convenience_and_matching_pair(self):
        _, headers = self.start_mock_call()
        path = "/api/collection-tools/get_collection_context"
        self.assertEqual(self.tool_client.post(path, json=self.context_body(identity_confirmed=False), headers=headers).status_code, 403)
        self.assertEqual(self.tool_client.post(path, json=self.context_body(convenient_to_speak=False), headers=headers).status_code, 403)
        self.assertEqual(self.tool_client.post(path, json=self.context_body(customer_id="CUST0000"), headers=headers).status_code, 403)
        data = self.tool_client.post(path, json=self.context_body(), headers=headers).json()
        self.assertTrue(data["verified"])
        self.assertEqual(data["outstanding_amount"], self.invoice["AmountOutstanding"])
        self.assertEqual(data["meta"]["as_of"], "2025-06-01")

    def test_outcome_requires_context_and_never_modifies_balances(self):
        _, headers = self.start_mock_call()
        original = copy.deepcopy(main.COLLECTIONS.invoices[self.iid])
        body = {"customer_id": self.cid, "invoice_id": self.iid, "outcome": "PROMISE_TO_PAY", "promised_date": "2026-12-03", "promised_amount": "1000.00", "request_id": "event-1"}
        path = "/api/collection-tools/record_collection_outcome"
        self.assertEqual(self.tool_client.post(path, json=body, headers=headers).status_code, 409)
        self.tool_client.post("/api/collection-tools/get_collection_context", json=self.context_body(), headers=headers)
        first = self.tool_client.post(path, json=body, headers=headers).json()
        self.assertTrue(first["success"])
        self.assertFalse(first["financial_records_changed"])
        second = self.tool_client.post(path, json=body, headers=headers).json()
        self.assertTrue(second["duplicate"])
        self.assertEqual(len(main.jload("collection_outcomes.json", [])), 1)
        self.assertEqual(original, main.COLLECTIONS.invoices[self.iid])
        bad = {**body, "request_id": "event-2", "promised_amount": "99999999"}
        self.assertEqual(self.tool_client.post(path, json=bad, headers=headers).status_code, 422)
        self.assertEqual(self.tool_client.post(path, json={**body, "status": "Paid"}, headers=headers).status_code, 422)

    def test_optout_before_context_prevents_future_calls(self):
        _, headers = self.start_mock_call()
        body = {"customer_id": self.cid, "invoice_id": self.iid, "outcome": "OPT_OUT"}
        r = self.tool_client.post("/api/collection-tools/record_collection_outcome", json=body, headers=headers)
        self.assertTrue(r.json()["success"])
        with patch("httpx.post") as post:
            self.assertEqual(self.client.post("/api/calls", json=self.body).status_code, 409)
            post.assert_not_called()
        self.assertEqual(self.tool_client.post("/api/collection-tools/get_collection_context", json=self.context_body(), headers=headers).status_code, 403)

    def test_public_tool_app_does_not_expose_main_api(self):
        for path in ("/api/calls", "/api/admin/reload", "/api/dashboard", "/docs", "/openapi.json"):
            self.assertEqual(self.tool_client.get(path).status_code, 404)

    def test_gateway_rejects_other_paths_and_large_requests(self):
        self.assertEqual(self.tool_client.post("/api/collection-tools/admin", json={}).status_code, 404)
        self.assertEqual(self.tool_client.post("/api/collection-tools/get_collection_context", content=b"x" * 8193).status_code, 413)

    def test_call_session_expiry(self):
        _, headers = self.start_mock_call()
        digest = hashlib.sha256(headers["X-Collection-Session"].encode()).hexdigest()
        sessions = main.jload("collection_sessions.json", {})
        sessions[digest]["expires_at"] = 0
        main.jsave("collection_sessions.json", sessions)
        self.assertEqual(self.tool_client.post("/api/collection-tools/get_collection_context", json=self.context_body(), headers=headers).status_code, 401)


    def test_dead_tunnel_prevents_submission_and_session_creation(self):
        self.preflight_mock.return_value = {"available": False, "reason": "Collection gateway HTTP 502"}
        with patch("app.elevenlabs_collection.httpx.post") as post:
            r = self.client.post("/api/calls", json=self.body)
            self.assertEqual(r.status_code, 503)
            self.assertIn("not submitted", r.text)
            post.assert_not_called()
        self.assertEqual(main.calls_list(), [])
        self.assertEqual(main.jload("collection_sessions.json", {}), {})

    def test_dead_tunnel_blocks_preview_despite_ready_configuration(self):
        self.preflight_mock.return_value = {"available": False, "reason": "Collection gateway HTTP 502"}
        result = self.client.post("/api/calls/preview", json=self.body).json()
        self.assertFalse(result["can_call"])
        self.assertIn("Collection gateway HTTP 502", result["config_blockers"])

    def test_dynamic_transport_readiness_disables_calls_without_restart(self):
        from app.collection_connectivity import write_runtime
        write_runtime(main.STATE, "https://new.example.test", False, "refresh in progress")
        with patch("app.elevenlabs_collection.httpx.post") as post:
            self.assertEqual(self.client.post("/api/calls", json=self.body).status_code, 503)
            post.assert_not_called()
        write_runtime(main.STATE, "https://new.example.test", True, "verified")
        self.assertEqual(main.collection_config()("COLLECTION_TOOLS_PUBLIC_URL"), "https://new.example.test")
        self.assertEqual(main.collection_config()("ELEVENLABS_COLLECTION_API_KEY"), "unit-test-key-not-real")

    def test_probe_admin_requires_key_and_is_not_public(self):
        path = "/api/admin/collection-connectivity-session"
        self.assertEqual(self.client.post(path).status_code, 401)
        self.assertEqual(self.tool_client.post(path).status_code, 404)
        self.assertEqual(self.tool_client.delete(path).status_code, 404)

    def test_probe_cannot_write_outcome_or_delete_a_real_call_session(self):
        _, real_headers = self.start_mock_call()
        original = copy.deepcopy(main.jload("collection_sessions.json", {}))
        path = "/api/admin/collection-connectivity-session"
        static = {"X-Collection-Tool-Key": main.CFG("COLLECTION_TOOL_API_KEY")}
        s = self.client.post(path, headers=static).json()
        headers = {**static, "X-Collection-Session": s["token"]}
        body = {"customer_id": s["customer_id"], "invoice_id": s["invoice_id"], "outcome": "CALLBACK_REQUESTED"}
        self.assertEqual(self.tool_client.post("/api/collection-tools/record_collection_outcome", json=body, headers=headers).status_code, 422)
        self.assertEqual(main.jload("collection_outcomes.json", []), [])
        self.assertEqual(self.client.delete(path, headers=real_headers).status_code, 403)
        self.assertTrue(self.client.delete(path, headers=headers).json()["removed"])
        self.assertEqual(main.jload("collection_sessions.json", {}), original)


    @unittest.skipIf(main.COLLECTIONS.path.name == "demo-collections", "Requires the private Collection snapshot")
    def test_original_failing_invoice_pair_is_verifiable(self):
        self.invoice = main.COLLECTIONS.invoices["INV01115"]
        self.iid, self.cid = "INV01115", "CUST0262"
        self.assertEqual(self.invoice["CustomerID"], self.cid)
        self.body["target_id"] = self.iid
        _, headers = self.start_mock_call()
        r = self.tool_client.post("/api/collection-tools/get_collection_context", json=self.context_body(), headers=headers)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["verified"])
        self.assertEqual(r.json()["outstanding_amount"], str(money(self.invoice["AmountOutstanding"])))
        self.assertEqual(r.json()["due_date"], self.invoice["DueDate"])


if __name__ == "__main__":
    unittest.main()
