import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Allow this test file to run directly from the repository root as well as
# with the backend directory as the unittest working directory.
BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.elevenlabs_collection import refresh
from app.transcripts import call_view, normalize_transcript, readable_transcript


class TranscriptNormalizationTests(unittest.TestCase):
    def test_provider_turns_preserve_words_and_only_explicit_metadata(self):
        raw = [
            {"role": "agent", "message": "Namaste, invoice INV-009 ₹12,500 hai.", "time_in_call_secs": 0},
            {"role": "user", "message": "Haan, kal payment karunga — UPI ref 98A.", "time_in_call_secs": 3.5},
            {"role": "mystery", "message": "Unlabelled provider turn."},
        ]
        turns = normalize_transcript(raw)
        self.assertEqual(turns[0], {
            "role": "agent", "text": "Namaste, invoice INV-009 ₹12,500 hai.", "timestamp_seconds": 0,
        })
        self.assertEqual(turns[1]["role"], "user")
        self.assertEqual(turns[1]["timestamp_seconds"], 3.5)
        self.assertEqual(turns[1]["text"], "Haan, kal payment karunga — UPI ref 98A.")
        self.assertEqual(turns[2], {"role": "unknown", "text": "Unlabelled provider turn."})
        self.assertNotIn("speaker", turns[2])

    def test_explicit_provider_speaker_label_is_retained(self):
        turns = normalize_transcript([
            {"speaker": "Kartikey", "role": "assistant", "text": "Aapko yaad dila raha hoon."},
            {"speaker_name": "Ramesh ji", "role": "customer", "text": "Theek hai."},
        ])
        self.assertEqual(turns[0]["role"], "agent")
        self.assertEqual(turns[0]["speaker"], "Kartikey")
        self.assertEqual(turns[1]["role"], "user")
        self.assertEqual(turns[1]["speaker"], "Ramesh ji")

    def test_json_string_containing_turns_is_decoded(self):
        value = '[{"role":"agent","message":"PO PO-42 ready","start_time_seconds":2}]'
        self.assertEqual(normalize_transcript(value), [{
            "role": "agent", "text": "PO PO-42 ready", "timestamp_seconds": 2,
        }])

    def test_json_object_container_and_role_map(self):
        self.assertEqual(
            normalize_transcript({"transcript": [{"role": "user", "content": "₹500 received"}]}),
            [{"role": "user", "text": "₹500 received"}],
        )
        self.assertEqual(
            normalize_transcript({"agent": "Supplier PO-7", "customer": "Yes"}),
            [
                {"role": "agent", "speaker": "agent", "text": "Supplier PO-7"},
                {"role": "user", "speaker": "customer", "text": "Yes"},
            ],
        )

    def test_plain_role_labelled_text_and_continuation(self):
        text = "Agent: Namaste\nInvoice INV-3 ka ₹2,000 baki hai.\nCustomer: Haan, Friday ko."
        turns = normalize_transcript(text)
        self.assertEqual(turns, [
            {"role": "agent", "speaker": "Agent", "text": "Namaste\nInvoice INV-3 ka ₹2,000 baki hai."},
            {"role": "user", "speaker": "Customer", "text": "Haan, Friday ko."},
        ])

    def test_unlabelled_text_is_unknown_without_invented_speaker(self):
        turns = normalize_transcript("Hindi mein baat hui. Ref ABC-19 aur ₹750.")
        self.assertEqual(turns, [{"role": "unknown", "text": "Hindi mein baat hui. Ref ABC-19 aur ₹750."}])
        self.assertNotIn("speaker", turns[0])
        self.assertEqual(readable_transcript(turns), "Hindi mein baat hui. Ref ABC-19 aur ₹750.")

    def test_actual_timecode_is_converted_but_missing_time_is_not_created(self):
        turns = normalize_transcript([
            {"role": "agent", "text": "first", "start_time": "00:01.50"},
            {"role": "user", "text": "second"},
        ])
        self.assertEqual(turns[0]["timestamp_seconds"], 1.5)
        self.assertNotIn("timestamp_seconds", turns[1])

    def test_call_view_is_pure_and_prefers_retained_structured_turns(self):
        record = {
            "id": "c1",
            "transcript": "agent: legacy flattened text",
            "transcript_turns": [{"role": "agent", "speaker": "Kartikey", "text": "Actual words", "timestamp_seconds": 4}],
        }
        before = copy.deepcopy(record)
        view = call_view(record)
        self.assertEqual(record, before)
        self.assertIsNot(view, record)
        self.assertEqual(view["transcript"], "agent: legacy flattened text")
        self.assertEqual(view["transcript_turns"][0]["timestamp_seconds"], 4)
        self.assertEqual(view["transcript_text"], "Kartikey: Actual words")


class ElevenLabsRefreshTests(unittest.TestCase):
    def test_refresh_retains_provider_turns_without_changing_flattened_string(self):
        provider_transcript = [
            {"role": "agent", "message": "Namaste ₹1,200", "time_in_call_secs": 0.25},
            {"role": "user", "message": "Ref UPI-77", "time_in_call_secs": 2},
        ]
        response = SimpleNamespace(
            status_code=200,
            json=lambda: {
                "conversation_id": "conv-1",
                "agent_id": "agent-1",
                "status": "done",
                "transcript": provider_transcript,
                "metadata": {},
                "analysis": {},
            },
        )
        call = {
            "conversation_id": "conv-1", "execution_id": "conv-1", "agent_id": "agent-1",
            "status": "QUEUED", "transcript": "old raw transcript",
        }
        cfg = lambda key, default="": "test-key" if key == "ELEVENLABS_COLLECTION_API_KEY" else default
        with patch("app.elevenlabs_collection.httpx.get", return_value=response):
            result = refresh(call, cfg)
        self.assertEqual(result["transcript"], "agent: Namaste ₹1,200\nuser: Ref UPI-77")
        self.assertEqual(result["transcript_turns"], [
            {"role": "agent", "text": "Namaste ₹1,200", "timestamp_seconds": 0.25},
            {"role": "user", "text": "Ref UPI-77", "timestamp_seconds": 2},
        ])


if __name__ == "__main__":
    unittest.main()
