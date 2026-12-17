import copy
import hashlib
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import main
from app.excel_exports import ExcelExports
from app.post_call_sync import PostCallSync


class PostCallTests(unittest.TestCase):
    def test_active_call_refreshes_and_old_queue_is_not_treated_as_live(self):
        now = datetime.now()
        rows = [{"id": "active-fixture", "purpose": "SUPPLIER", "status": "IN_PROGRESS", "execution_id": "fixture-only", "created_at": now.isoformat()},
                {"id": "old-fixture", "purpose": "COLLECTION", "status": "QUEUED", "execution_id": "fixture-only", "created_at": (now - timedelta(hours=5)).isoformat()}]
        refreshed, exported = [], []
        worker = PostCallSync(lambda: rows, lambda c, **kw: refreshed.append((c["id"], kw)), lambda: exported.append(True))
        worker.step()
        self.assertEqual([r[0] for r in refreshed], ["active-fixture"])
        self.assertEqual(exported, [True])

    def test_completed_legacy_call_backfills_once_and_webhook_requires_confirmation(self):
        rows = [{"id": "completed-fixture", "purpose": "SUPPLIER", "status": "COMPLETED", "execution_id": "fixture-only"}]
        refreshed = []
        worker = PostCallSync(lambda: rows, lambda c, **kw: refreshed.append(kw), lambda: None)
        worker.step(); worker.step()
        self.assertEqual(refreshed, [{"force_excel": True}])
        rows[0]["excel_transcript_needs_verification"] = True
        worker.step()
        self.assertEqual(len(refreshed), 2)

    def test_excel_api_fixed_paths_checksums_and_no_business_mutations(self):
        with tempfile.TemporaryDirectory() as folder:
            before = copy.deepcopy(main.DATA.t)
            with patch.object(main, "EXCEL_EXPORTS", ExcelExports(Path(folder))), patch.object(main, "jload", side_effect=lambda name, default: default), patch.object(main, "calls_list", return_value=[]):
                client = TestClient(main.app)
                status = client.get("/api/excel/status")
                self.assertEqual(status.status_code, 200, status.text)
                self.assertEqual(len(status.json()["files"]), 3)
                for key in ["collections", "suppliers", "pricing"]:
                    response = client.get(f"/api/excel/files/{key}")
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(hashlib.sha256(response.content).hexdigest(), response.headers["x-excel-sha256"])
                    self.assertTrue(response.content.startswith(b"PK"))
                self.assertEqual(client.get("/api/excel/files/unknown").status_code, 404)
                self.assertEqual(client.get("/api/excel/files/calls.json").status_code, 404)
                self.assertEqual(client.get("/api/excel/files/..%2F.env").status_code, 404)
            self.assertEqual(before, main.DATA.t)


if __name__ == "__main__":
    unittest.main()
