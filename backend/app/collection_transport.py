"""Scoped Cloudflare tunnel DNS workaround. Never alter system DNS or disable TLS."""
import ipaddress
import re
import threading
import time

import httpx

_CACHE = {}
_LOCK = threading.Lock()
_CLOUDFLARE = re.compile(r"^[a-z0-9-]+\.trycloudflare\.com$")


def resolve_public_cloudflare(host):
    if not _CLOUDFLARE.fullmatch(host):
        raise ValueError("Encrypted DNS resolution is limited to the issued Cloudflare tunnel")
    with _LOCK:
        cached = _CACHE.get(host)
        if cached and cached[1] > time.monotonic():
            return cached[0]
    # Only the public tunnel hostname is sent; never customer data or credentials.
    with httpx.Client(timeout=4, follow_redirects=False) as client:
        r = client.get("https://dns.google/resolve", params={"name": host, "type": "A"})
        r.raise_for_status()
    data = r.json()
    for answer in data.get("Answer", []) if data.get("Status") == 0 else []:
        if answer.get("type") != 1:
            continue
        ip = ipaddress.ip_address(answer["data"])
        if ip.version != 4 or not ip.is_global:
            continue
        ttl = max(1, min(300, int(answer.get("TTL", 30))))
        with _LOCK:
            _CACHE[host] = (str(ip), time.monotonic() + ttl)
        return str(ip)
    raise httpx.ConnectError("The issued Cloudflare tunnel has no public DNS address")


class PublicGatewayTransport(httpx.BaseTransport):
    """HTTPX/httpcore's supported sni_hostname extension keeps TLS name checks.

    Only a trycloudflare.com hostname is pinned to its encrypted-DNS public IP.
    All other destinations use normal resolution. No global socket monkeypatch,
    hosts-file edit, unverified certificate, proxy or secret command-line argument.
    """
    def __init__(self, resolver=resolve_public_cloudflare, delegate=None):
        self.resolver = resolver
        self.delegate = delegate or httpx.HTTPTransport(verify=True)

    def handle_request(self, request):
        host = request.url.host
        if request.url.scheme == "https" and request.url.port in (None, 443) and _CLOUDFLARE.fullmatch(host):
            address = self.resolver(host)
            headers = request.headers.copy()
            headers["Host"] = host
            original_timeout = request.extensions.get("timeout", {})
            forwarded = httpx.Request(request.method, request.url.copy_with(host=address),
                headers=headers, stream=request.stream,
                extensions={**request.extensions, "sni_hostname": host, "timeout": original_timeout})
            return self.delegate.handle_request(forwarded)
        return self.delegate.handle_request(request)

    def close(self):
        self.delegate.close()
