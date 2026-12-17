# Vyapaar AI — Build Checklist (what will be done, in order)

Nothing here starts until the owner says **"continue"**. Items marked 🔒 need an input from the owner.

## Stage 0 — Inputs
- 🔒 0.1 Databricks **personal access token** (`dapi…`). The value sent (`9f48d9db…`) is a *Token ID* and was rejected with 401. Generate one under User Settings → Developer → Access tokens → Generate new token, and copy it immediately.
- 🔒 0.2 SQL warehouse ID and schema name (I can read both myself once the token works).
- 🔒 0.3 Bolna phone number, ElevenLabs API key, and your own test phone numbers (needed only for Stages 6–7).
- 0.4 Decision D1 on how dates are aligned (see Stage 1).

## Stage 1 — Dataset alignment (no fake data)
Findings: the data has **no single "today"**. Sales run 1–25 May 2025. Pending-payment `DaysOverdue` implies an as-of date of about 1 Jun 2025, but varies between rows. 603 of 1,117 collection interactions and 85 of 177 supplier interactions come after that, and approvals run to 22 Sep 2025. 106 "pending" rows show 0 days overdue. `AvgDaysOverdue` is 0.0 across the risk profile, even where `MaxDaysOverdue` is set.

Rules:
- Original CSVs and original Databricks tables are **never modified**.
- No records are added or deleted. No amounts, quantities, IDs or names change.
- **One uniform day-offset** is applied to every date column in every table, so gaps between events stay exactly as they are.
- Only **derived** fields are recalculated from the shifted dates and real records: `DaysOverdue`, the risk-profile aggregates (overdue count/amount/avg/max days), and initiative status if a check-in date has passed. The formulas are documented.
- The output goes to new tables (e.g. `vyaapar_ai.app_*`) plus `datasets/aligned/*.csv`, with an `alignment_log` recording the offset and every recalculation.
- The app shows a small **"Demo dataset · dates aligned"** label and the data period.

**D1 — choose the anchor** (no uniform shift can make everything current, because the source events are spread over 5 months):
- **Option A (recommended): latest real event → today (offset +432 days).** Nothing lands in the future. Sales become 7–31 Jul 2026, interactions run to 5 Oct 2026, approvals to 28 Nov 2026 (current), and planned initiatives fall in Dec 2026 / Jan 2027. Overdue days are calculated against today. Dashboards default to the "latest data period" and label its real dates.
- **Option B: last sale → today (offset +551 days).** Sales are "this week", but 603 collection interactions, 85 supplier interactions, later price changes and all approvals would land in the future, which would be false. **Not recommended.**

Other fixes: normalise phones to E.164, use the non-backup files as canonical (the backups are kept but not loaded), and flag synthetic phone numbers as **do-not-dial**.

## Stage 2 — Backend (Kotlin/Ktor, `/backend`)
1. Ktor project, config from `backend/.env`, structured logging, health endpoint.
2. Auth: owner login (JWT + refresh) for one demo business; every query is scoped by business.
3. Databricks client (SQL Statement Execution API) with parameterised queries only.
4. Endpoints: dashboard, products, price-advisor research (Anakin job + polling), growth simulation, suppliers, collections, ledger, approvals (approve/reject), calls, advisor session.
5. Growth Simulator engine: baseline from real sales and purchase-order costs, and elasticity from real `price_history` (VolumeImpactPercent). Every output is labelled as an estimate, and assumptions are listed.
6. Bolna service: maps purpose to Meera/Aarav/Priya, fills each agent's real prompt variables from the data, requires confirmation, and blocks do-not-dial numbers. Webhook receiver plus execution polling; a call shows as completed only on Bolna's `completed` status.
7. ElevenLabs: signed-URL endpoint, plus server-tool endpoints for Boss Agent delegation.
8. Tests: unit tests (simulator maths, date alignment, variable mapping) and integration tests against the real Databricks/Anakin.

## Stage 3 — Android project scaffold (Android Studio)
Gradle KTS, version catalog, modules (`:app`, `:core:*`, `:feature:*`), Hilt, Retrofit, Room, DataStore, Navigation, and a design system from the reference image (forest green, lime, white 20dp cards, delta chips, hatched area chart, floating pill bottom nav, Plus Jakarta Sans).

## Stage 4 — Screens (each with loading/empty/error/success states)
Login → Dashboard → Agents hub → Price Advisor → Growth Simulator → Supplier (Aarav) → Collections (Meera) → Ledger (Priya) → Approvals → Call Center → AI Advisor (chat + voice) → Profile/Settings → Merchant AI Box info.

## Stage 5 — Price Advisor live test (Anakin)

## Stage 6 — Calls live test (Bolna) — only to your own test numbers, with your confirmation

## Stage 7 — AI Advisor live test (ElevenLabs) on a device

## Stage 8 — Testing report, debug APK, docs (setup, API, env template, missing-config list)
