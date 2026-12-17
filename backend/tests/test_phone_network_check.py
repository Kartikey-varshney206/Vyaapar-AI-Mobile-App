"""Pure response-parser tests. No ADB, network, calls or shared state."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "scripts" / "verify_phone_backend.py"
spec = importlib.util.spec_from_file_location("phone_network_check", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PhoneNetworkCheckTests(unittest.TestCase):
    RESPONSE = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{"ok":true,"integrations":{"collection_agent":"test-only"}}'

    def test_standard_health_response(self):
        status, verified = module.parse_response(self.RESPONSE)
        self.assertEqual(status, b"HTTP/1.1 200 OK")
        self.assertTrue(verified)

    def test_windows_adb_crcrlf_expansion(self):
        status, verified = module.parse_response(self.RESPONSE.replace(b"\r\n", b"\r\r\n"))
        self.assertEqual(status, b"HTTP/1.1 200 OK")
        self.assertTrue(verified)

    def test_non_success_http_is_not_verified(self):
        self.assertFalse(module.parse_response(self.RESPONSE.replace(b"200 OK", b"400 Bad Request"))[1])

    def test_unrelated_or_unhealthy_service_is_not_verified(self):
        self.assertFalse(module.parse_response(b'HTTP/1.1 200 OK\r\n\r\n{"ok":true}')[1])
        self.assertFalse(module.parse_response(self.RESPONSE.replace(b'"ok":true', b'"ok":false'))[1])

    def test_missing_truncated_or_invalid_body_fails_closed(self):
        for raw in (b"", b"HTTP/1.1 200 OK\r\n", b"HTTP/1.1 200 OK\r\n\r\n{", b"HTTP/1.1 200 OK\r\n\r\n[]"):
            with self.subTest(raw=raw):
                self.assertFalse(module.parse_response(raw)[1])


if __name__ == "__main__":
    unittest.main()
