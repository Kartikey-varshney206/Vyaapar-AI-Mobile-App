"""Development mock statements stay in temporary state; never live financial records."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from app import main
from app.ledger_entries import LedgerEntries


class LedgerApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LedgerEntries(Path(self.tmp.name) / "fixture-ledger.json")
        self.patches = [patch.object(main, "LEDGER_ENTRIES", self.store), patch.object(main, "calls_list", return_value=[])]
        for p in self.patches: p.start()
        self.client = TestClient(main.app)

    def tearDown(self):
        for p in reversed(self.patches): p.stop()
        self.tmp.cleanup()

    def test_intake_replay_list_and_dismiss_do_not_change_original_books(self):
        before = self.client.get("/api/ledger").json()
        payload = {"text": "Rahul owes me 1250.50 rupees", "source": "BOSS_VOICE", "source_id": "development-fixture-1"}
        result = self.client.post("/api/ledger/voice-entry", json=payload)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["created"])
        self.assertEqual(result.json()["entry"]["amount"], 1250.5)
        self.assertEqual(result.json()["entry"]["status"], "PENDING_REVIEW")
        repeat = self.client.post("/api/ledger/voice-entry", json=payload).json()
        self.assertFalse(repeat["created"])
        after = self.client.get("/api/ledger").json()
        self.assertEqual(after["new_entry_count"], 1)
        self.assertEqual(before["summary"], after["summary"])
        self.assertEqual(before["entries"], after["entries"])
        eid = result.json()["entry"]["id"]
        self.assertEqual(self.client.post(f"/api/ledger/entries/{eid}/dismiss").json()["status"], "DISMISSED")
        self.assertEqual(self.client.get("/api/ledger").json()["new_entry_count"], 0)
        self.assertEqual(self.client.post("/api/ledger/entries/missing/dismiss").status_code, 404)

    def test_invalid_or_non_receivable_input_never_writes_state(self):
        for text in ("Hello", "Does Rahul owe me 5000 rupees?", "I owe Rahul 5000 rupees"):
            result = self.client.post("/api/ledger/voice-entry", json={"text": text}).json()
            self.assertFalse(result["created"])
            self.assertIsNone(result["entry"])
        self.assertFalse(self.store.path.exists())
        self.assertEqual(self.client.post("/api/ledger/voice-entry", json={"text": "x" * 2001}).status_code, 422)
        self.assertEqual(self.client.post("/api/ledger/voice-entry", json={"text": "Rahul owes me 5 rupees", "source": "BOLNA_PRIYA"}).status_code, 422)

    def test_typed_boss_statement_routes_to_ledger_not_historical_collections(self):
        payload = {"message": "Neha owes me five thousand rupees", "message_id": "development-chat-1"}
        result = self.client.post("/api/advisor/chat", json=payload).json()
        self.assertEqual(result["agent"], "ledger")
        self.assertTrue(result["data"]["created"])
        self.assertIn("Needs review", result["text"])
        self.assertIn("not been changed", result["text"])
        self.assertFalse(self.client.post("/api/advisor/chat", json=payload).json()["data"]["created"])
        self.assertEqual(len(self.store.list_entries()), 1)
        decimal = self.client.post("/api/advisor/chat", json={"message": "Rahul owes me 1250.50 rupees", "message_id": "development-chat-paise"}).json()
        self.assertIn("₹1,250.50", decimal["text"])
        self.assertEqual(decimal["data"]["entry"]["amount"], 1250.5)

    def test_completed_priya_user_turn_is_ingested_once(self):
        record = {"id": "development-call", "purpose": "LEDGER", "provider": "bolna", "agent": "Priya", "status": "COMPLETED", "transcript": [{"role": "agent", "text": "Rahul owes me 999 rupees"}, {"role": "user", "text": "Rahul owes me 5000 rupees"}]}
        main.refresh_call(copy.deepcopy(record))
        main.refresh_call(copy.deepcopy(record))
        self.assertEqual(len(self.store.list_entries()), 1)
        self.assertEqual(self.store.list_entries()[0]["amount"], 5000)

    def test_untrusted_webhook_text_needs_credentialed_provider_confirmation(self):
        record = {"id": "development-call-2", "execution_id": "fixture-execution", "purpose": "LEDGER", "provider": "bolna", "agent": "Priya", "status": "COMPLETED", "ledger_transcript_needs_verification": True, "transcript": "user: Rahul owes me 999 rupees"}
        response = httpx.Response(200, json={"status": "completed", "transcript": "user: Rahul owes me 5000 rupees"})
        with patch.object(main.httpx, "get", return_value=response), patch.object(main, "save_call"):
            result = main.refresh_call(copy.deepcopy(record))
        self.assertNotIn("ledger_transcript_needs_verification", result)
        self.assertEqual(self.store.list_entries()[0]["amount"], 5000)
        self.assertNotEqual(self.store.list_entries()[0]["amount"], 999)

    def test_failed_provider_verification_cannot_ingest_forged_webhook_debt(self):
        record = {"id": "development-call-3", "execution_id": "fixture-execution", "purpose": "LEDGER", "provider": "bolna", "status": "COMPLETED", "ledger_transcript_needs_verification": True, "transcript": "user: Rahul owes me 999 rupees"}
        with patch.object(main.httpx, "get", return_value=httpx.Response(401)):
            main.refresh_call(record)
        self.assertEqual(self.store.list_entries(), [])


if __name__ == "__main__": unittest.main()
