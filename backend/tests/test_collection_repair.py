"""Pure/mock transport tests. No real API calls, phone calls or customer outcomes."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app.collection_connectivity import probe, runtime_config, write_runtime, wait_for_scoped_gateway
from app.collection_agent_config import coherent_workflow, DIALOGUE_INSTRUCTION


class ConnectivityTests(unittest.TestCase):
    def cfg(self, name, default=""):
        return {"COLLECTION_TOOLS_PUBLIC_URL": "https://tools.example.test",
                "ELEVENLABS_COLLECTION_TOOLS_READY": "true", "PRIVATE_KEY": "unchanged"}.get(name, default)

    def test_only_expected_backend_401_is_available(self):
        def respond(req):
            self.assertEqual(req.url.path, "/api/collection-tools/get_collection_context")
            self.assertNotIn("x-collection-tool-key", req.headers)
            self.assertNotIn("x-collection-session", req.headers)
            self.assertEqual(json.loads(req.content)["invoice_id"], "CONNECTIVITY-PROBE")
            return httpx.Response(401, json={"detail": "Invalid Collection tool credentials"})
        self.assertTrue(probe(self.cfg, httpx.MockTransport(respond))["available"])

    def test_provider_502_and_wrong_401_fail_closed(self):
        for code, data in ((502, {"detail": "no tunnel"}), (401, {"detail": "different proxy"}), (200, {"verified": True}), (503, {"detail": "backend down"})):
            with self.subTest(code=code, data=data):
                result = probe(self.cfg, httpx.MockTransport(lambda req: httpx.Response(code, json=data)))
                self.assertFalse(result["available"])

    def test_connection_timeout_fails_closed(self):
        def timeout(req):
            raise httpx.ReadTimeout("simulated", request=req)
        self.assertFalse(probe(self.cfg, httpx.MockTransport(timeout))["available"])

    def test_invalid_origin_cannot_send_a_request(self):
        for url in ("http://tools.example.test", "https://user:pass@example.test", "https://example.test/other", "https://example.test?secret=x", "invalid"):
            with self.subTest(url=url):
                def forbidden(req):
                    self.fail("Invalid origin caused HTTP")
                self.assertFalse(probe(lambda name, default="": url, httpx.MockTransport(forbidden))["available"])

    def test_runtime_url_refresh_preserves_secrets_and_readiness(self):
        with tempfile.TemporaryDirectory() as folder:
            write_runtime(folder, "https://second.example.test", True, "verified")
            cfg = runtime_config(self.cfg, folder)
            self.assertEqual(cfg("COLLECTION_TOOLS_PUBLIC_URL"), "https://second.example.test")
            self.assertEqual(cfg("PRIVATE_KEY"), "unchanged")
            self.assertEqual(cfg("ELEVENLABS_COLLECTION_TOOLS_READY"), "true")
            self.assertNotIn("PRIVATE_KEY", (Path(folder) / "collection_tool_runtime.json").read_text())
            write_runtime(folder, "https://second.example.test", False, "tunnel stopped")
            self.assertEqual(runtime_config(self.cfg, folder)("ELEVENLABS_COLLECTION_TOOLS_READY"), "false")

    def test_corrupt_runtime_status_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "collection_tool_runtime.json").write_text("partial invalid JSON")
            self.assertEqual(runtime_config(self.cfg, folder)("ELEVENLABS_COLLECTION_TOOLS_READY"), "false")


    def test_windows_sharing_lock_retries_then_saves_atomically(self):
        import os
        original_replace = os.replace
        attempts = []
        def temporarily_locked(source, target):
            attempts.append(1)
            if len(attempts) < 3:
                raise PermissionError("simulated Windows sharing lock")
            return original_replace(source, target)
        with tempfile.TemporaryDirectory() as folder:
            with patch("app.collection_connectivity.os.replace", side_effect=temporarily_locked), patch("app.collection_connectivity.time.sleep"):
                write_runtime(folder, "https://verified.example.test", True, "verified")
            self.assertEqual(len(attempts), 3)
            self.assertEqual(runtime_config(self.cfg, folder)("ELEVENLABS_COLLECTION_TOOLS_READY"), "true")


    def test_new_hostname_registration_retries_then_verifies_both_tools(self):
        health_attempts = []
        paths = []
        def respond(req):
            paths.append(req.url.path)
            if req.url.path == "/api/health":
                health_attempts.append(1)
                if len(health_attempts) < 3:
                    raise httpx.ConnectError("simulated DNS registration", request=req)
                return httpx.Response(404, json={"detail": "Not found"})
            return httpx.Response(401, json={"detail": "Invalid Collection tool credentials"})
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            self.assertTrue(wait_for_scoped_gateway("https://new.example.test", client, sleeper=lambda seconds: None))
        self.assertEqual(len(health_attempts), 3)
        self.assertIn("/api/collection-tools/record_collection_outcome", paths)

    def test_bootstrap_has_bounded_attempts(self):
        requests = []
        def respond(req):
            requests.append(1)
            return httpx.Response(502, text="no tunnel")
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            with self.assertRaises(RuntimeError):
                wait_for_scoped_gateway("https://new.example.test", client, attempts=3, sleeper=lambda seconds: None)
        self.assertEqual(len(requests), 3)


class WorkflowTests(unittest.TestCase):
    def workflow(self):
        return {"nodes": {"start_node": {"type": "start", "edge_order": ["start"]},
                          "verify": {"type": "override_agent", "additional_prompt": "bad disclosure", "edge_order": ["identity"], "conversation_config": {"agent": {"prompt": {"built_in_tools": {}}}}, "additional_tool_ids": []},
                          "payment": {"type": "override_agent", "additional_prompt": "latest balance", "edge_order": []}},
                "edges": {"start": {"source": "start_node", "target": "verify", "forward_condition": {"type": "unconditional"}},
                          "identity": {"source": "verify", "target": "payment", "forward_condition": {"type": "llm", "condition": "identity confirmed"}}},
                "subgraphs": {}, "frames": {}, "version": 1}

    def test_one_dialogue_no_extra_llm_edges_no_input_mutation(self):
        original = self.workflow()
        unchanged = copy.deepcopy(original)
        fixed = coherent_workflow(original)
        self.assertEqual(original, unchanged)
        self.assertEqual(len(fixed["nodes"]), 2)
        self.assertEqual(len(fixed["edges"]), 1)
        self.assertEqual(fixed["nodes"]["verify"]["conversation_config"], {})
        self.assertEqual(fixed["nodes"]["verify"]["additional_prompt"], DIALOGUE_INSTRUCTION)
        self.assertIn("verified=true", DIALOGUE_INSTRUCTION)
        self.assertIn("convenience", DIALOGUE_INSTRUCTION)
        self.assertIn("opt-out", DIALOGUE_INSTRUCTION)
        self.assertEqual(coherent_workflow(fixed), fixed)

    def test_unique_tool_nodes_are_not_silently_removed(self):
        w = self.workflow()
        w["nodes"]["payment"]["additional_tool_ids"] = ["unique-special-tool"]
        with self.assertRaises(ValueError):
            coherent_workflow(w)


if __name__ == "__main__":
    unittest.main()
