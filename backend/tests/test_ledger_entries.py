import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.ledger_entries import LedgerEntries, parse_receivable_statement


class LedgerParserTests(unittest.TestCase):
    def test_clear_english_numeric_and_word_statements(self):
        self.assertEqual(
            parse_receivable_statement("Rahul owes me 5000 rupees"),
            {"party": "Rahul", "amount": 5000, "currency": "INR", "statement": "Rahul owes me 5000 rupees"},
        )
        parsed = parse_receivable_statement("Neha Sharma owes me five thousand rupees.")
        self.assertEqual(parsed["party"], "Neha Sharma")
        self.assertEqual(parsed["amount"], 5000)
        self.assertEqual(parsed["currency"], "INR")

    def test_hinglish_and_devanagari_number_words(self):
        parsed = parse_receivable_statement("Amit se paanch hazaar rupaye lene hain")
        self.assertEqual(parsed["party"], "Amit")
        self.assertEqual(parsed["amount"], 5000)
        parsed = parse_receivable_statement("राहुल मुझे पाँच हजार रुपये देने हैं")
        self.assertEqual(parsed["party"], "राहुल")
        self.assertEqual(parsed["amount"], 5000)

    def test_supported_assertive_variants_are_receivables(self):
        self.assertEqual(parse_receivable_statement("I am owed ₹1,250 by Kavita")["party"], "Kavita")
        self.assertEqual(parse_receivable_statement("Vikram ke paas mere 2,000 rupaye hain")["amount"], 2000)
        self.assertEqual(parse_receivable_statement("Suresh par mere 750 rupaye baki hain")["party"], "Suresh")

    def test_questions_hypotheticals_negative_repaid_and_corrections_rejected(self):
        rejected = [
            "Does Rahul owe me 5000 rupees?",
            "If Rahul owes me 5000 rupees, add it",
            "Rahul does not owe me 5000 rupees",
            "Rahul owed me 5000 rupees but paid it back",
            "Rahul owes me 5000 rupees, actually 4000",
            "Rahul owes me 5000 dollars",
            "Rahul owes me 5000 and Amit owes me 3000",
            "Rahul owes me five thousand maybe",
        ]
        for statement in rejected:
            with self.subTest(statement=statement):
                self.assertIsNone(parse_receivable_statement(statement))

    def test_missing_person_amount_direction_and_self_origin_rejected(self):
        rejected = [
            "I owe Rahul 5000 rupees",
            "We paid Rahul 5000 rupees",
            "Rahul owes me",
            "Rahul owes me 0 rupees",
            "Rahul owes me -5000 rupees",
            "5000 rupees is pending",
            "Someone owes me 5000 rupees",
            "Rahul owes me 5 thousand rupees",
        ]
        for statement in rejected:
            with self.subTest(statement=statement):
                self.assertIsNone(parse_receivable_statement(statement))


    def test_full_hindi_names_and_paise_are_preserved(self):
        self.assertEqual(parse_receivable_statement("Rahul Sharma se paanch hazaar rupaye lene hain")["party"], "Rahul Sharma")
        self.assertEqual(parse_receivable_statement("राहुल शर्मा मुझे 1250.50 रुपये देने हैं")["party"], "राहुल शर्मा")
        self.assertEqual(parse_receivable_statement("Rahul owes me 1250.50 rupees")["amount"], 1250.5)

    def test_unpunctuated_questions_hindi_negatives_and_non_money_rejected(self):
        for statement in (
            "Does Rahul owe me 5000 rupees", "Rahul says Neha owes me 5000 rupees",
            "राहुल मुझे 5000 रुपये नहीं देने हैं", "Rahul ko mujhe 5000 rupaye dena hai",
            "Rahul owes me five five rupees", "Rahul owes me five thousand thousand rupees",
            "Rahul owes me 5000 apples", "Rahul owes me 1.234 rupees", "Rahul owes me 5000abc",
            "Rahul owes me 5,00 rupees", "Rahul owes me 12345,12345 rupees",
            "Rahul owes me 9007199254740993 rupees",
        ):
            with self.subTest(statement=statement):
                self.assertIsNone(parse_receivable_statement(statement))


class LedgerEntriesStateTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tempdir.name) / "ledger-entries.json"
        self.store = LedgerEntries(self.path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_persistence_newest_first_and_dismissal(self):
        first = self.store.capture_statement("Rahul owes me 5000 rupees", source_id="voice-1")
        second = self.store.capture_statement("Neha owes me 2500 rupees", source_id="voice-2")
        self.assertTrue(first["created"])
        self.assertTrue(second["created"])
        reopened = LedgerEntries(self.path)
        entries = reopened.list_entries()
        self.assertEqual([entry["party"] for entry in entries], ["Neha", "Rahul"])
        self.assertEqual(set(entries[0]), {
            "id", "party", "amount", "currency", "statement", "status", "source", "source_id", "created_at",
        })
        dismissed = reopened.dismiss(entries[0]["id"])
        self.assertEqual(dismissed["status"], "DISMISSED")
        self.assertEqual(reopened.list_entries()[0]["status"], "DISMISSED")
        with self.assertRaises(ValueError):
            reopened.dismiss("missing-entry")

    def test_source_id_is_idempotent_but_distinct_unsourced_statements_survive(self):
        first = self.store.capture_statement("Rahul owes me 5000 rupees", source_id="call-7:2")
        duplicate = self.store.capture_statement("Rahul owes me 5000 rupees", source_id="call-7:2")
        self.assertTrue(first["created"])
        self.assertFalse(duplicate["created"])
        self.assertEqual(duplicate["reason"], "duplicate_source_id")
        self.assertEqual(duplicate["entry"]["id"], first["entry"]["id"])
        self.assertTrue(self.store.capture_statement("Rahul owes me 5000 rupees")["created"])
        self.assertTrue(self.store.capture_statement("Rahul owes me 5000 rupees")["created"])
        self.assertEqual(len(self.store.list_entries()), 3)

    def test_parallel_same_source_id_creates_one_and_state_remains_valid(self):
        def capture(_):
            return self.store.capture_statement("Rahul owes me 5000 rupees", source_id="parallel:0")

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(capture, range(40)))
        self.assertEqual(sum(result["created"] for result in results), 1)
        self.assertEqual(len(self.store.list_entries()), 1)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))[0]["source_id"], "parallel:0")


class LedgerCallIngestionTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = LedgerEntries(Path(self.tempdir.name) / "ledger.json")

    def tearDown(self):
        self.tempdir.cleanup()

    def test_only_completed_bolna_priya_user_turns_are_ingested(self):
        record = {
            "id": "call-42",
            "purpose": "LEDGER",
            "provider": "bolna",
            "agent": "Priya",
            "agent_role": "Ledger",
            "status": "COMPLETED",
            "transcript": [
                {"role": "agent", "text": "Rahul owes me 999 rupees"},
                {"role": "unknown", "text": "Amit owes me 800 rupees"},
                {"role": "user", "text": "Rahul owes me 5000 rupees"},
            ],
        }
        created = self.store.ingest_call(record)
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["party"], "Rahul")
        self.assertEqual(created[0]["amount"], 5000)
        self.assertEqual(created[0]["source"], "BOLNA_PRIYA")
        self.assertEqual(created[0]["source_id"], "call-42:2")
        self.assertEqual(self.store.ingest_call(record), [])

    def test_unknown_speaker_agent_origin_wrong_call_and_incomplete_call_never_write(self):
        unknown = {
            "id": "call-unknown", "purpose": "LEDGER", "provider": "bolna", "status": "COMPLETED",
            "transcript": "mystery: Rahul owes me 5000 rupees",
        }
        agent_origin = {
            "id": "call-agent", "purpose": "LEDGER", "provider": "bolna", "agent": "Priya", "status": "COMPLETED",
            "transcript": "agent: Rahul owes me 5000 rupees",
        }
        wrong_call = {
            "id": "call-supplier", "purpose": "SUPPLIER", "provider": "bolna", "status": "COMPLETED",
            "transcript": "user: Rahul owes me 5000 rupees",
        }
        incomplete = {
            "id": "call-incomplete", "purpose": "LEDGER", "provider": "bolna", "status": "IN_PROGRESS",
            "transcript": "user: Rahul owes me 5000 rupees",
        }
        for record in (unknown, agent_origin, wrong_call, incomplete):
            self.assertEqual(self.store.ingest_call(record), [])
        self.assertEqual(self.store.list_entries(), [])


if __name__ == "__main__":
    unittest.main()
