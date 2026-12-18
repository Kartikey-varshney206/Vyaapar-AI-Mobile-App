"""Small, testable adapter for the documented Anakin Search API.

The adapter intentionally does not write research history.  Existing routes can
continue to persist its returned response using their current ``jload/jsave``
logic, while a catalog refresh can collect responses by exact ProductID.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Mapping, Optional
from urllib.parse import urlparse

import httpx

ANAKIN_DEFAULT_BASE_URL = "https://api.anakin.io/v1"
PRICE_RE = re.compile(
    r"(?P<currency>₹|INR|Rs\.?|रु\.?)[\s]*"
    r"(?P<value>[0-9]+(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?)",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _cfg(cfg: Any, key: str, default: str = "") -> str:
    if callable(cfg):
        return str(cfg(key, default) or default)
    if isinstance(cfg, Mapping):
        return str(cfg.get(key) or default)
    return default


def _value(product: Any, *keys: str) -> str:
    if isinstance(product, Mapping):
        for key in keys:
            if product.get(key) not in (None, ""):
                return str(product[key]).strip()
        return ""
    return str(product or "").strip()


def _url(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    parsed = urlparse(text)
    return text if parsed.scheme in {"http", "https"} and parsed.netloc else None


def _source(item: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    url = _url(item.get("url"))
    if not url:
        return None
    return {
        "title": item.get("title"),
        "url": url,
        "snippet": item.get("snippet"),
        "date": item.get("date"),
        "last_updated": item.get("last_updated"),
    }


def _extract_quote(text: str) -> Optional[tuple[float, str]]:
    """Extract only an explicitly currency-marked amount.

    Bare numbers are rejected because they can be pack sizes, dates, ratings,
    EMI amounts, or model-generated context rather than a quoted price.
    """
    for match in PRICE_RE.finditer(text or ""):
        value = float(match.group("value").replace(",", ""))
        if value <= 0 or not math.isfinite(value):
            continue
        before = text[max(0, match.start() - 24):match.start()]
        after = text[match.end():match.end() + 24]
        if (re.search(r"\b(?:save|discount(?: of)?|cashback(?: of)?|savings(?: of)?)[ \t]*[:(-]?[ \t]*$", before, re.I)
                or re.match(r"[ \t]*(?:off|cashback|discount|savings)\b", after, re.I)):
            continue
        # Avoid obvious monthly EMI/shipping figures when the returned text
        # puts the marker immediately in a non-product-price context.
        around = text[max(0, match.start() - 32): match.end() + 48].lower()
        if any(token in around for token in ("emi", "per month", "/month", "shipping charge", "delivery charge", "delivery fee", "orders under", "orders above", "packaging charge", "subtotal")):
            continue
        return value, match.group(0)
    return None


UNIT_RE = re.compile(r"(?:(\d+)\s*[x×]\s*)?(\d+(?:\.\d+)?)\s*[-_]?\s*(kg|gm|g|ml|litres?|liters?|ltr|l)\b", re.I)


def _units(text: str) -> set[tuple[str, float]]:
    units = set()
    for count, value, unit in UNIT_RE.findall(text):
        unit = unit.lower()
        family = "weight" if unit in {"kg", "g", "gm"} else "volume"
        quantity = float(value) * float(count or 1) * (1000 if unit in {"kg", "l", "ltr", "litre", "litres", "liter", "liters"} else 1)
        units.add((family, quantity))
    return units


def _product_quote(name: str, raw: Mapping[str, Any]) -> Optional[tuple[float, str]]:
    """Conservative product/quantity context: never use another row or related SKU."""
    title = str(raw.get("title") or "")
    snippet = str(raw.get("snippet") or "")
    snippet = re.split(r"similar products|related products|recommended with|you may also like|top 10 products|why shop from|shipping policy", snippet, maxsplit=1, flags=re.I)[0]
    base_name = re.sub(r"\([^)]*\)", "", name)
    identity = UNIT_RE.sub(" ", base_name)
    words = [w.lower() for w in re.findall(r"[^\W_]+", identity)
             if (len(w) > 1 or w.isdecimal()) and w.lower() not in {"pack", "of", "and", "with", "pcs", "pieces", "units"}]
    def matches(value):
        return bool(words) and all(re.search(r"\b" + re.escape(w) + r"(?:s|es)?\b", value, re.I) for w in words)
    expected = _units(base_name)
    pack = re.search(r"pack\s+of\s+(\d+)", name, re.I)
    if pack:
        expected = {(family, quantity * int(pack.group(1))) for family, quantity in expected}
    lines = snippet.splitlines()
    # Multi-product market tables must select the actual product's row.
    table = [line for line in lines if "|" in line and PRICE_RE.search(line)]
    if table:
        for line in table:
            if matches(line) and (not expected or _units(line) == expected):
                return _extract_quote(line)
        return None
    if not matches(title) and not any(matches(line) for line in lines):
        return None
    # Explicit variant price rows override a differently sized default variant.
    if expected:
        for i, line in enumerate(lines):
            if _units(line) == expected:
                quote = _extract_quote(line)
                if quote:
                    return quote
                if i + 1 < len(lines) and re.match(r"\s*(?:(?:sale|current|regular)\s+price|price\s*:)?\s*(?:₹|INR|Rs\.?|रु\.?)", lines[i + 1], re.I):
                    quote = _extract_quote(lines[i + 1])
                    if quote:
                        return quote
        # Only an exact declared product/URL size or a single unambiguous size
        # permits falling back to the primary product price.
        declared = _units(title + " " + str(raw.get("url") or ""))
        all_units = _units(snippet)
        if declared != expected and all_units != expected:
            return None
    price_text = title + "\n" + snippet
    sale = re.search(r"(?:sale|current)\s+price[^\n]{0,20}(?:₹|INR|Rs\.?)\s*[\d,.]+", snippet, re.I)
    return _extract_quote(sale.group(0) if sale else price_text)


def _failed(name: str, product_id: Optional[str], prompt: str, started: str, error: str) -> dict[str, Any]:
    return {
        "id": None,
        "status": "FAILED",
        "product": name,
        "product_id": product_id,
        "query": prompt,
        "offers": [],
        "sources": [],
        "summary": None,
        "started_at": started,
        "completed_at": _now_iso(),
        "engine": "Anakin /v1/search",
        "note": "No live price is available because the Anakin search failed; catalog price is not substituted.",
        "error": error,
    }


def run_research(product: Any, cfg: Any, *, client: Any = httpx, compare_retailers: bool = False) -> dict[str, Any]:
    """Run one exact-product Anakin search and return the legacy response shape.

    ``product`` may be a DATA.products row or a plain product name. ``cfg`` may
    be the existing ``CFG`` callable or a mapping. ``client`` is injectable for
    tests and must expose ``post(url, headers=..., json=..., timeout=...)``.
    """
    product_id = _value(product, "ProductID", "product_id") or None
    name = _value(product, "ProductName", "name")
    if not name:
        return _failed("", product_id, "", _now_iso(), "product name is required")
    prompt = f"{name} price in India buy online"
    if compare_retailers:
        prompt += " across different online stores and marketplaces, with prices for the exact product and pack size"
    started = _now_iso()
    key = _cfg(cfg, "ANAKIN_API_KEY")
    if not key:
        return _failed(name, product_id, prompt, started, "ANAKIN_API_KEY is not configured")
    base = _cfg(cfg, "ANAKIN_BASE_URL", ANAKIN_DEFAULT_BASE_URL).rstrip("/")
    try:
        response = client.post(
            f"{base}/search",
            headers={"X-API-Key": key, "Content-Type": "application/json"},
            json={"prompt": prompt, "limit": 20 if compare_retailers else 10},
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, Mapping):
            raise ValueError("Anakin returned a non-object JSON response")
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        return _failed(name, product_id, prompt, started, f"Anakin request failed: {exc}")

    offers: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for raw in payload.get("results") or []:
        if not isinstance(raw, Mapping):
            continue
        source = _source(raw)
        if source and source["url"] not in seen_urls:
            seen_urls.add(source["url"])
            sources.append(source)
        if not source:
            continue
        quote = _product_quote(name, raw)
        if not quote:
            continue
        price, matched = quote
        offers.append({
            "source": urlparse(source["url"]).netloc,
            "url": source["url"],
            "price": price,
            "currency": "INR",
            "matched_text": matched,
            "captured_at": raw.get("last_updated") or raw.get("date") or started,
            "title": source["title"],
            "snippet": source["snippet"],
        })

    catalog_price = None
    if isinstance(product, Mapping):
        try:
            value = float(product.get("DefaultSellingPrice", product.get("catalog_price")))
            catalog_price = value if value > 0 and math.isfinite(value) else None
        except (TypeError, ValueError):
            pass
    summary = None
    if offers and catalog_price:
        prices = [offer["price"] for offer in offers]
        average = sum(prices) / len(prices)
        diff = round((catalog_price - average) / average * 100, 1)
        relation = "above" if diff > 0 else "below" if diff < 0 else "equal to"
        summary = {
            "min": min(prices),
            "max": max(prices),
            "avg": round(average, 2),
            "your_price": catalog_price,
            "your_price_type": "catalog_selling_price",
            "diff_vs_avg_pct": diff,
            "insight": f"Catalog price ₹{catalog_price:g} is {abs(diff)}% {relation} the average of {len(offers)} sourced Anakin quotes.",
        }
    return {
        "id": payload.get("id"),
        "status": "DONE" if offers else ("PARTIAL" if sources else "NO_RESULTS"),
        "product": name,
        "product_id": product_id,
        "query": prompt,
        "offers": offers,
        "sources": sources,
        "summary": summary,
        "started_at": started,
        "completed_at": _now_iso(),
        "engine": "Anakin /v1/search",
        "note": "Currency-marked quotes must match product and declared quantity context. Catalog price is separate. Verify brand, availability and location on the source; fetched search results are not a continuous price feed.",
    }


__all__ = ["ANAKIN_DEFAULT_BASE_URL", "PRICE_RE", "run_research"]
