"""Mock-only tests of scoped DNS/TLS routing; no real resolver or phone requests."""
import unittest
from unittest.mock import patch

import httpx
from app.collection_transport import PublicGatewayTransport, resolve_public_cloudflare


class CollectionTransportTests(unittest.TestCase):
    def test_original_host_and_tls_name_are_preserved(self):
        seen = []
        def respond(req):
            seen.append(req)
            self.assertEqual(req.url.host, "104.16.231.132")
            self.assertEqual(req.headers["host"], "example-test.trycloudflare.com")
            self.assertEqual(req.extensions["sni_hostname"], "example-test.trycloudflare.com")
            self.assertEqual(req.headers["x-collection-session"], "mock-session-not-real")
            return httpx.Response(401, json={"detail": "Invalid Collection tool credentials"})
        transport = PublicGatewayTransport(resolver=lambda host: "104.16.231.132", delegate=httpx.MockTransport(respond))
        with httpx.Client(transport=transport) as client:
            r = client.post("https://example-test.trycloudflare.com/api/collection-tools/get_collection_context", json={"customer_id": "probe", "invoice_id": "probe"}, headers={"X-Collection-Session": "mock-session-not-real"})
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.request.url.host, "example-test.trycloudflare.com")
        self.assertEqual(len(seen), 1)

    def test_unrelated_service_is_not_resolved_or_rewritten(self):
        def forbidden(host):
            self.fail("An unrelated service was intercepted")
        def respond(req):
            self.assertEqual(req.url.host, "api.elevenlabs.io")
            self.assertNotIn("sni_hostname", req.extensions)
            return httpx.Response(200, json={})
        with httpx.Client(transport=PublicGatewayTransport(resolver=forbidden, delegate=httpx.MockTransport(respond))) as client:
            self.assertEqual(client.get("https://api.elevenlabs.io/test").status_code, 200)

    def test_encrypted_dns_scope_rejects_non_cloudflare_host(self):
        with self.assertRaises(ValueError):
            resolve_public_cloudflare("private.internal")

    def test_private_dns_answers_are_not_accepted(self):
        response = httpx.Response(200, json={"Status": 0, "Answer": [{"type": 1, "data": "127.0.0.1", "TTL": 300}]}, request=httpx.Request("GET", "https://dns.google/resolve"))
        with patch("app.collection_transport.httpx.Client") as client:
            client.return_value.__enter__.return_value.get.return_value = response
            with self.assertRaises(httpx.ConnectError):
                resolve_public_cloudflare("private-answer-test.trycloudflare.com")


if __name__ == "__main__":
    unittest.main()
