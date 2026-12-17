"""Pure market-watch snapshot building for the Vyapaar AI catalog.

This module deliberately does not import ``app.main`` and does not perform I/O.
The parent route/job can call :func:`build_catalog_snapshot` after running one
Anakin search per selected catalog row.  A catalog price is never treated as a
live market quote, and a percentage change is emitted only when the same
product ID and the same source URL have quoted prices in two captures.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Mapping, Optional, Sequence
from urllib.parse import urlparse

SCHEMA_VERSION = "market-watch.v1"
PROVIDER = "anakin"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _number(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 and math.isfinite(n) else None


def _http_url(value: Any) -> Optional[str]:
    url = _text(value)
    parsed = urlparse(url)
    return url if parsed.scheme in {"http", "https"} and parsed.netloc else None


def _category_name(categories: Mapping[str, Any], category_id: str) -> str:
    value = categories.get(category_id, "")
    if isinstance(value, Mapping):
        return _text(value.get("CategoryName") or value.get("name"))
    return _text(value)


def _catalog_price(product: Mapping[str, Any]) -> Optional[float]:
    return _number(product.get("DefaultSellingPrice", product.get("catalog_price")))


def _product_id(product: Mapping[str, Any]) -> str:
    return _text(product.get("ProductID") or product.get("product_id"))


def _product_name(product: Mapping[str, Any]) -> str:
    return _text(product.get("ProductName") or product.get("name"))


def _category_id(product: Mapping[str, Any]) -> str:
    return _text(product.get("CategoryID") or product.get("category_id"))


def _research_success(result: Mapping[str, Any]) -> bool:
    """Whether a research result is usable as a successful provider capture."""
    return _text(result.get("status")).upper() in {"DONE", "PARTIAL", "NO_RESULTS"}


def _offer_view(offer: Mapping[str, Any], captured_at: str) -> Optional[dict[str, Any]]:
    """Normalize one adapter offer; reject incomplete/unverifiable quotes."""
    price = _number(offer.get("price"))
    url = _http_url(offer.get("url") or offer.get("source_url"))
    if price is None or url is None:
        return None
    observed_at = _text(
        offer.get("captured_at")
        or offer.get("observed_at")
        or offer.get("last_updated")
        or captured_at
    ) or captured_at
    return {
        "price": price,
        "currency": _text(offer.get("currency") or "INR"),
        "url": url,
        "source": _text(offer.get("source") or urlparse(url).netloc),
        "title": _text(offer.get("title")),
        "snippet": _text(offer.get("snippet")),
        "matched_text": _text(offer.get("matched_text")),
        "observed_at": observed_at,
        "price_type": "anakin_scraped_quote",
    }


def _sources(result: Mapping[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for source in result.get("sources") or []:
        if not isinstance(source, Mapping):
            continue
        url = _http_url(source.get("url"))
        if not url or url in seen:
            continue
        seen.add(url)
        out.append({
            "url": url,
            "title": _text(source.get("title")),
            "snippet": _text(source.get("snippet")),
            "date": _text(source.get("date")) or None,
            "last_updated": _text(source.get("last_updated")) or None,
        })
    return out


def _previous_offer_map(previous_item: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Index prior valid quotes by source URL, never by merchant or pack size."""
    offers = previous_item.get("offers") or []
    return {
        url: offer
        for offer in offers
        if isinstance(offer, Mapping)
        and (url := _http_url(offer.get("url")))
        and _number(offer.get("price")) is not None
    }


def _change(current: Mapping[str, Any], previous_item: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    """Return a guarded change object for an exact product/source match."""
    if not previous_item:
        return {"status": "NOT_COMPARABLE", "reason": "no_previous_capture", "change_pct": None}
    prior = _previous_offer_map(previous_item).get(_text(current.get("url")))
    if not prior:
        return {
            "status": "NOT_COMPARABLE",
            "reason": "same_product_source_url_not_found",
            "change_pct": None,
            "source_url": current.get("url"),
        }
    old_price = _number(prior.get("price"))
    new_price = _number(current.get("price"))
    if old_price is None or new_price is None:
        return {
            "status": "NOT_COMPARABLE",
            "reason": "missing_positive_price",
            "change_pct": None,
            "source_url": current.get("url"),
        }
    pct = round((new_price - old_price) / old_price * 100, 2)
    return {
        "status": "UP" if pct > 0 else "DOWN" if pct < 0 else "UNCHANGED",
        "reason": "same_product_and_source_url",
        "change_pct": pct,
        "previous_price": old_price,
        "current_price": new_price,
        "source_url": current.get("url"),
        "previous_observed_at": prior.get("observed_at"),
        "observed_at": current.get("observed_at"),
    }


def _previous_items(previous_snapshot: Optional[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    if not previous_snapshot:
        return {}
    return {
        _text(item.get("product_id")): item
        for item in previous_snapshot.get("products", [])
        if isinstance(item, Mapping) and _text(item.get("product_id"))
    }


def _filter_item(item: Mapping[str, Any], product_id: Optional[str], category_id: Optional[str], query: str) -> bool:
    if product_id and item.get("product_id") != product_id:
        return False
    if category_id and item.get("category_id") != category_id:
        return False
    if query:
        haystack = " ".join(str(item.get(k, "")) for k in ("product_id", "name", "category", "category_id")).lower()
        if query.lower() not in haystack:
            return False
    return True


def filter_snapshot(
    snapshot: Mapping[str, Any],
    *,
    product_id: Optional[str] = None,
    category_id: Optional[str] = None,
    q: str = "",
) -> dict[str, Any]:
    """Return a filtered copy while retaining truthful snapshot counts/metadata."""
    rows = [
        item for item in snapshot.get("products", [])
        if isinstance(item, Mapping) and _filter_item(item, product_id, category_id, q.strip())
    ]
    out = dict(snapshot)
    out["products"] = rows
    out["filters"] = {"product_id": product_id, "category_id": category_id, "q": q}
    out["counts"] = _counts(rows)
    return out


def _counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    return {
        "total": len(rows),
        "quoted": sum(1 for row in rows if row.get("status") == "QUOTED"),
        "no_quote": sum(1 for row in rows if row.get("status") == "NO_QUOTE"),
        "error": sum(1 for row in rows if row.get("status") == "ERROR"),
        "not_checked": sum(1 for row in rows if row.get("status") == "NOT_CHECKED"),
    }


def build_catalog_snapshot(
    products: Sequence[Mapping[str, Any]],
    categories: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    research_by_product: Optional[Mapping[str, Mapping[str, Any]]] = None,
    *,
    captured_at: Optional[str] = None,
    previous_snapshot: Optional[Mapping[str, Any]] = None,
    errors: Optional[Mapping[str, str]] = None,
    not_checked: Optional[set[str] | Sequence[str]] = None,
    product_id: Optional[str] = None,
    category_id: Optional[str] = None,
    q: str = "",
) -> dict[str, Any]:
    """Build a JSON-safe snapshot for every actual product row in ``products``.

    ``research_by_product`` maps the exact catalog ProductID to the existing
    research response shape (``status``, ``offers``, ``sources``, timestamps).
    Missing entries are explicitly ``NOT_CHECKED`` unless listed in ``errors``.
    A successful search with no extractable quoted price is ``NO_QUOTE``.
    """
    captured_at = captured_at or _now_iso()
    research_by_product = research_by_product or {}
    errors = errors or {}
    checked_not = {_text(x) for x in (not_checked or [])}
    if isinstance(categories, Mapping):
        category_map = categories
    else:
        category_map = {
            _text(row.get("CategoryID") or row.get("category_id")): row
            for row in categories
            if isinstance(row, Mapping)
        }
    previous = _previous_items(previous_snapshot)
    rows: list[dict[str, Any]] = []

    for product in products:
        pid, name, cid = _product_id(product), _product_name(product), _category_id(product)
        result = research_by_product.get(pid)
        product_error = _text(errors.get(pid)) or None
        offers: list[dict[str, Any]] = []
        sources: list[dict[str, Any]] = []
        if isinstance(result, Mapping):
            result_failed = _text(result.get("status")).upper() == "FAILED"
            sources = _sources(result)
            for raw_offer in ([] if result_failed else result.get("offers") or []):
                if isinstance(raw_offer, Mapping):
                    normalized = _offer_view(raw_offer, captured_at)
                    if normalized and normalized["url"] not in {x["url"] for x in offers}:
                        offers.append(normalized)
            completed = _text(result.get("completed_at") or result.get("started_at")) or None
            if result_failed and not product_error:
                product_error = _text(result.get("error")) or "Anakin research failed"
        else:
            completed = None

        if product_error:
            status = "ERROR"
        elif offers:
            status = "QUOTED"
        elif result is not None and _research_success(result):
            status = "NO_QUOTE"
        elif pid in checked_not:
            status = "NOT_CHECKED"
        else:
            status = "NOT_CHECKED"

        latest = offers[0] if offers else None
        latest_quote = dict(latest) if latest else None
        if latest_quote:
            latest_quote.pop("snippet", None)
            latest_quote.pop("matched_text", None)
        row = {
            "product_id": pid,
            "name": name,
            "category_id": cid,
            "category": _category_name(category_map, cid),
            "catalog_price": _catalog_price(product),
            "catalog_currency": "INR",
            "catalog_unit": _text(product.get("UnitOfMeasurement") or product.get("unit")),
            "catalog_price_type": "catalog_selling_price",
            "status": status,
            "checked": status in {"QUOTED", "NO_QUOTE", "ERROR"},
            "last_checked_at": completed if result is not None else None,
            "last_error": product_error,
            "latest_quote": latest_quote,
            "offers": offers,
            "sources": sources,
            "change": _change(latest, previous.get(pid)) if latest else {
                "status": "NOT_COMPARABLE",
                "reason": "no_current_quote",
                "change_pct": None,
            },
        }
        rows.append(row)

    filtered = [row for row in rows if _filter_item(row, product_id, category_id, q.strip())]
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": PROVIDER,
        "captured_at": captured_at,
        "catalog_source": "DATA.products / aligned products or Databricks",
        "price_policy": {
            "catalog_price_is_not_live": True,
            "live_quote_requires_anakin_source": True,
            "change_requires_same_product_id_and_source_url": True,
            "unavailable_price_is_null": True,
        },
        "filters": {"product_id": product_id, "category_id": category_id, "q": q},
        "counts": _counts(filtered),
        "products": filtered,
    }


__all__ = ["SCHEMA_VERSION", "build_catalog_snapshot", "filter_snapshot"]
