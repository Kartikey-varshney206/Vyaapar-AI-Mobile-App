# Anakin market watch integration

## Scope and provider verification

`backend/app/market_watch.py` is a pure snapshot builder. It does not import `app.main`, call the network, or write state. The parent route/job should obtain the actual `DATA.t["products"]` and `DATA.categories`, run bounded searches, and pass the returned responses into the builder.

Anakin's official API reference was checked on 2026-12-01:

- API reference: <https://anakin.io/docs/api-reference>
- Search reference: <https://anakin.io/docs/api-reference/search/search>

The documented contract is `POST https://api.anakin.io/v1/search`, `X-API-Key: ...`, and JSON `{ "prompt": "...", "limit": 5 }` (maximum 20). The response is `{ "id": ..., "results": [{ "url", "title", "snippet", "date", "last_updated" }] }`. `backend/app/anakin_prices.py` preserves this contract and uses `limit: 10`, matching the existing research endpoint. No unsupported provider endpoint or response field is required.

No live provider search was performed during this implementation. The live-call blocker is intentional: configured credential presence and the current provider account were not verified in order to avoid exposing the backend secret, and this subtask is limited to mocked validation. Therefore the code makes no claim that a live quote is currently available. A user-triggered test may run at most two searches with the configured backend key and must surface `FAILED`/`NO_RESULTS` rather than substitute catalog prices.

## Exact integration functions

### `app.anakin_prices.run_research(product, cfg, *, client=httpx)`

- `product` can be one actual `DATA.products` row or a product name string.
- `cfg` can be the existing `CFG` callable or a mapping containing `ANAKIN_API_KEY` and optional `ANAKIN_BASE_URL`.
- `client` is injectable for tests; the production default is `httpx`.
- The return shape keeps the existing research fields: `id`, `status`, `product`, `product_id`, `query`, `offers`, `sources`, `summary`, `started_at`, `completed_at`, `engine`, `note`; failed calls additionally include `error`.
- It returns `FAILED` when the key is absent or the request/JSON response fails, `NO_RESULTS` when no source is returned, `PARTIAL` when sources exist but no currency-marked quote was extracted, and `DONE` when one or more sourced quotes are extracted.
- It extracts only explicit `₹`, `INR`, `Rs`, or `रु` amounts from returned title/snippet text. Bare numbers are intentionally rejected because they can be pack sizes, dates, ratings, EMI values, or unrelated generated text. Every accepted offer has an HTTP(S) URL.
- It never persists history; an existing route may continue to persist the returned object through `jload("research.json", [])`/`jsave(...)`.

### `app.market_watch.build_catalog_snapshot(...)`

Signature:

```python
build_catalog_snapshot(
    products,
    categories,
    research_by_product=None,
    *,
    captured_at=None,
    previous_snapshot=None,
    errors=None,
    not_checked=None,
    product_id=None,
    category_id=None,
    q="",
)
```

`research_by_product` maps the exact `ProductID` to the result from `run_research`. Every input product row is retained, including duplicate names and different pack sizes, unless an explicit filter is provided. Missing research is `NOT_CHECKED`; successful research with no extractable quote is `NO_QUOTE`; a failed result or supplied error is `ERROR`; a valid current quote is `QUOTED`.

### `app.market_watch.filter_snapshot(snapshot, *, product_id=None, category_id=None, q="")`

Use this for subsequent product/category/search filtering without rebuilding or changing the underlying captured values. It recomputes filtered `counts` and retains the original `captured_at`.

## Kotlin-facing response schema

Top-level fields:

```json
{
  "schema_version": "market-watch.v1",
  "provider": "anakin",
  "captured_at": "ISO-8601",
  "catalog_source": "DATA.products / aligned products or Databricks",
  "price_policy": {
    "catalog_price_is_not_live": true,
    "live_quote_requires_anakin_source": true,
    "change_requires_same_product_id_and_source_url": true,
    "unavailable_price_is_null": true
  },
  "filters": {"product_id": null, "category_id": null, "q": ""},
  "counts": {"total": 0, "quoted": 0, "no_quote": 0, "error": 0, "not_checked": 0},
  "products": []
}
```

Each `products[]` row has:

- `product_id`, `name`, `category_id`, `category`, `catalog_unit`
- `catalog_price` and `catalog_currency` — the database's `DefaultSellingPrice`; never a live-market value
- `catalog_price_type: "catalog_selling_price"`
- `status`: `QUOTED`, `NO_QUOTE`, `ERROR`, or `NOT_CHECKED`
- `checked`, `last_checked_at`, and `last_error` (null when not applicable)
- `latest_quote` — null unless a valid Anakin-sourced quote exists. When present it includes `price`, `currency`, `url`, `source`, `title`, `observed_at`, and `price_type: "anakin_scraped_quote"`.
- `offers[]` — all valid URL-linked quotes for this exact product capture, with `matched_text` and `snippet` retained for auditability.
- `sources[]` — source links and title/snippet/date metadata even when a source contained no extractable price.
- `change` — always an object, but `change_pct` is null unless the current quote and a previous quote match the same `product_id` and exact `source_url`. `status` is `UP`, `DOWN`, `UNCHANGED`, or `NOT_COMPARABLE`; reasons include `no_current_quote`, `no_previous_capture`, and `same_product_source_url_not_found`.

The UI must render `null` as unavailable, not as zero. It must not call a catalog price a current market price and must not show a change percentage for a non-comparable quote.

## Bounded full-catalog refresh guidance

The parent should own the job/route and decide whether to refresh all 400 product rows or a user-selected subset. For a full refresh, iterate the actual product rows from `DATA.t["products"]`, use each exact `ProductID`, and collect one `run_research` response per row. Do not use a synthetic list such as only pulses/tomatoes: those can be highlighted with a category/product filter, but all database rows belong in the snapshot.

Recommended safety behavior:

1. Require an explicit user action for a full refresh; do not trigger it from app startup.
2. Bound concurrency and request count, enforce a job timeout, and retain per-product `FAILED`/`NOT_CHECKED` states when the run stops.
3. Do not retry blindly after an unknown timeout; preserve the last known response and error state.
4. Save the completed capture atomically in the parent-owned state layer, then pass it as `previous_snapshot` on the next capture.
5. For a first capture, render all changes as `NOT_COMPARABLE`; never compare against `DefaultSellingPrice`, `price_history`, a different merchant URL, or another pack size.
6. If Anakin is unavailable or not configured, return the complete catalog with `ERROR`/`NOT_CHECKED` rows and null live quote fields. Do not fabricate success, prices, or percentages.

## Tests

`backend/tests/test_market_watch.py` uses no network calls. It covers all-row preservation, explicit status states, null-unavailable prices, exact source/product comparison, filters, documented endpoint/header/payload, missing-key blockers, and rejection of bare numeric text. Run from the repository root with:

```text
python -B backend/tests/test_market_watch.py
```
