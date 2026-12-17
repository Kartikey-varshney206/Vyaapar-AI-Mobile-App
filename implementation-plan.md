# Vyapaar AI — Native Android Application
## Implementation Plan (v2.1 — App-First, Three Bolna Agents, Verified Credentials)

> **Deliverable:** A native Android application built in **Android Studio** with Kotlin + Jetpack Compose. There is **no website** to build, host, or maintain as part of this project. Any existing website is only a reference for brand/feature ideas — never a deliverable and never wrapped in a WebView.
> **Build tool:** Android Studio (Gradle wrapper included so the project opens, syncs, and runs from Android Studio, or via `./gradlew` on the command line).
> **Status:** Planning only. No application code written yet.

---

## 1. Executive summary

Vyapaar AI is a five-agent, AI-powered business platform for Indian SMEs. This project delivers **one native Android app** that gives a business owner five specialist agents plus one orchestrator, all inside a single Material 3 experience.

### The agents in this app

| # | Agent | What it does in the app | Powered by |
|---|---|---|---|
| 1 | **Price Advisor** | Competitor-price research and comparison for a product | **Anakin** (web scraping), via backend |
| 2 | **Growth Simulator** | What-if pricing scenarios → estimated revenue/gross-profit impact | **Databricks** business data, via backend |
| 3 | **Supplier Intelligence** | Supplier records, search, details, and **supplier calls by Aarav** | Databricks + **Bolna agent "Aarav (Supplier)"** |
| 4 | **Collection Agent** | Overdue receivables, **collection calls by Meera**, commitments, outcomes | Databricks + **Bolna agent "Meera (Collections)"** |
| 5 | **Ledger Agent** | Ledger entries, pending/unrecorded entries, and **ledger-update calls to the owner/staff by Priya** | Databricks + **Bolna agent "Priya (Ledger)"** |
| 6 | **AI Advisor (Boss Agent)** | Central chat + voice assistant that delegates to agents 1–5 | **ElevenLabs** voice + backend orchestration |

### The three Bolna voice agents (all included)

Bolna is the outbound-calling platform for **business calls**. It is separate from ElevenLabs, which is only the Boss Agent's conversational voice.

| Bolna agent | Role | Used by | Example call |
|---|---|---|---|
| **Meera (Collections)** | Payment follow-up | Collection Agent | "Call Ramesh about ₹18,500 overdue since 12 Nov" |
| **Aarav (Supplier)** | Supplier communication | Supplier Intelligence | "Call Sharma Textiles to confirm the pending order and price" |
| **Priya (Ledger)** | Ledger update with owner/staff | Ledger Agent | "Call me about the 6 ledger entries pending since 20 May" |

All three are routed through the **same backend calling service**, which holds the Bolna agent IDs. The app never stores Bolna keys or agent IDs — it sends a *call intent* (who, which type, what context) and receives a call record.

---

## 2A. v2.1 update — credentials verified, dataset added, UI reference added (28 Nov 2026)

### Integration verification (read-only checks; no calls placed, no data changed)

| Service | Result | Still needed |
|---|---|---|
| **Bolna** API key | Valid | — |
| Meera `48f5bf06…` | Found. Prompt variables: `customer_name, shop_name, invoice_number, amount_due, due_date, days_overdue, part_payment_allowed` (+ extracted: `committed_payment_date, part_payment_amount, callback_date, callback_time, payment_date_claimed, payment_mode_claimed`) | Webhook URL |
| Priya `b76dacbc…` | Found. Variables: `owner_name, business_name, last_update_date, pending_entries_count, entry_detail, update_area, callback_time` | Webhook URL |
| Aarav `43fd0361…` | Found. Variables: `contact_person, contact_name, supplier_company, call_purpose, item_category, po_number, quantity_required, expected_delivery_date, payment_terms, last_quoted_price` | Webhook URL |
| Bolna phone numbers | **0 numbers on the account** | A Bolna calling number (or confirm the account default works) |
| **Anakin** API key | Valid (test scrape of example.com returned a job ID with status `pending`, so scraping is **job-based**) | — |
| **ElevenLabs** agent | Found and **public** (first message: "Namaste! I am Vyapaar AI, your business partner…"; text input + transcript enabled) | API key (for signed URLs and history) + server tools that point to our backend |
| **Databricks** host | Reachable (returns 401 without a token, as expected). Catalog: `vyaapar_ai` | Access token, SQL warehouse ID, schema name, Genie space ID (if used) |

Secrets are stored in `backend/.env` (git-ignored). They are **never** placed in the Android app.

### Correction: Priya's role
Priya's variables (`owner_name`, `business_name`, `pending_entries_count`, `entry_detail`) show that she calls the **business owner or staff** to bring the ledger up to date. She does not call customers to confirm balances. The Ledger module is changed to show **pending ledger entries** and a "Ask Priya to call me" action.

### New module found in the data: Approvals
`approval_queue.csv` holds agent-proposed actions (Pricing / Supplier / Collections / Growth) with a `RiskTier` and `Pending Approval` status. This means the owner signs off before an agent acts. The app gets an **Approvals** inbox (approve/reject, with the agent's reasoning shown). High-risk actions always need approval.

### Dataset
19 tables in `datasets/` (see `datasets/README.md`). The data is mapped to agents below. The app reads it **through the backend from Databricks**, not from the CSVs.

| Agent | Tables |
|---|---|
| Dashboard | sales_raw, invoices, expenses, inventory, pending_payments |
| Price Advisor | products, categories, price_history (+ Anakin) |
| Growth Simulator | sales_raw, products, purchase_orders (cost basis), price_history (elasticity), growth_initiatives |
| Supplier / Aarav | suppliers, purchase_orders, supplier_interactions, inventory |
| Collections / Meera | pending_payments, customer_risk_profile, customers, collections_interactions |
| Ledger / Priya | invoices, expenses, purchase_orders (entries) |
| Approvals | approval_queue |

### Design system — from the supplied UI reference (`docs/design/ui-reference-dashboard.png`)

| Token | Value (approximate, from image) | Use |
|---|---|---|
| `ForestGreen` | `#1E4D1F` | Top app bar, floating bottom nav |
| `PrimaryGreen` | `#2E7D32` | Primary buttons ("+ Add New…"), selected states |
| `Lime` | `#A8E063` | Logo badge, selected nav pill, chart fill (hatched) |
| `Surface` | `#F5F7F2` | Screen background |
| `Card` | `#FFFFFF`, 20dp radius, no heavy shadow | KPI and chart cards |
| `PositiveChip` | text `#2E7D32` on `#E8F5E3` | "+1.3% ↗" |
| `NegativeChip` | text `#D32F2F` on `#FDECEC` | "−2.1% ↘" |
| Icon badges | orange / yellow / indigo circles, top-right of each card | KPI category icons |
| Typography | Geometric sans (Plus Jakarta Sans, OFL). Bold numbers 28sp, titles 20sp, labels 13sp | All |

Layout patterns to reproduce:
- **Header:** dark green bar with a lime logo circle, pill search field, bell icon, and avatar.
- **Title row:** "Dashboard" plus a pill primary action button.
- **2×2 KPI grid:** label + info icon, large value, "+X vs last week", and a delta chip.
- **Analytics card:** title, segmented filter pills (Weekly ▾, Metric ▾, ⋯), inline stats with up/down circular badges, and a **hatched band area chart** with a highlighted point and value bubble.
- **Floating pill bottom nav** (dark green): the selected item expands into a lime pill with its label; the others show icons only.

Dashboard KPIs mapped to real data: **Revenue**, **Gross Profit**, **Pending Collections (₹4.33 Cr / 250 invoices)**, and **Low-Stock Items** (inventory below reorder point). Deltas are **week-over-week**, because the data covers only one month.

---

## 2. What changed from v1 (and why)

| v1 assumption | v2 decision |
|---|---|
| Website audit as Phase 1 | **Removed as a phase.** The app is the product. We define screens, data, and flows from this plan + your inputs. |
| Website as "source of truth" | The **backend API + your business rules** are the source of truth. Brand can come from your logo/colors if you share them. |
| One Bolna agent (implicit) | **Three Bolna agents**: Meera, Aarav, Priya — each with its own call type, context payload, and UI entry point. |
| Four specialist modules | **Five specialist modules** (Ledger added for Priya). |
| Generic delivery | **Android Studio–first**: the project is structured to open, sync, and run in Android Studio from day one. |

---

## 3. Missing information (still needed before coding)

The brief still has placeholders. These are blocking items — I will not guess them:

| # | Missing item | Blocks |
|---|---|---|
| M1 | **Backend API base URL** + any docs/OpenAPI spec (or confirmation that we build the backend too) | Retrofit interfaces, all data |
| M2 | **Auth method** (JWT? session? Firebase? phone OTP?) | Login flow, token storage |
| M3 | ~~Bolna agent IDs~~ **Received and verified.** Still need: a Bolna calling number (account has 0) + the languages each agent supports | Call routing |
| M4 | **ElevenLabs Agent ID** + voice settings + whether backend can issue signed URLs | Boss Agent voice |
| M5 | **Databricks** access pattern (which tables/views feed dashboard, suppliers, ledger, receivables) | Data models and field names |
| M6 | **Anakin** API docs + how scraping is triggered (sync or job) | Price Advisor lifecycle |
| M7 | **Brand assets** (logo, colors, fonts) — optional; otherwise I propose a design system for approval | Visual design |
| M8 | ~~Ledger model~~ Resolved from Priya's prompt: pending ledger entries updated with the owner. Confirm which table holds "pending entries" | Ledger screens |
| M9 | **FCM** project (for call-outcome and research-completion pushes) | Notifications |
| M10 | Whether an **existing backend** already wraps Databricks/Anakin/Bolna/ElevenLabs, or we must build one | Scope and timeline |

---

## 4. Technology stack (fixed)

### 4.1 Tooling — Android Studio
- **Android Studio** (Ladybug or newer) as the IDE; project opens via `settings.gradle.kts`.
- **JDK 17** (bundled with recent Android Studio).
- **Gradle 8.x** + **AGP 8.x**, Kotlin **2.x**, KSP for Hilt/Room/Serialization.
- `gradle/libs.versions.toml` version catalog — one place for all versions.
- `minSdk 26`, `targetSdk 35`, `compileSdk 35`.
- Build from Android Studio's **Run** button, or `gradlew.bat assembleDebug` / `installDebug`.
- No Node, no web server, no hosting. Pure native.

### 4.2 Libraries
| Concern | Library |
|---|---|
| UI | Jetpack Compose + Material 3, Navigation Compose |
| DI | Hilt |
| Networking | Retrofit + OkHttp + Kotlinx Serialization |
| Images | Coil |
| Local cache | Room |
| Preferences | DataStore (Proto or Preferences) |
| Secure tokens | EncryptedSharedPreferences (AndroidX Security) or Keystore-wrapped DataStore |
| Background | WorkManager (research polling, cache refresh) |
| Push | Firebase Cloud Messaging (optional, M9) |
| Charts | A Compose-native chart library (e.g. Vico) |
| Voice | OkHttp WebSocket + `AudioRecord`/`AudioTrack` (Media3) |
| Testing | JUnit5, MockK, Turbine, MockWebServer, Compose UI Test, Roborazzi |

---

## 5. Architecture

### 5.1 Gradle modules (modular monolith)

```
:app                      Application, MainActivity, NavHost, Hilt entry point
:core:common              Result wrapper, dispatchers, ₹ formatting (Indian grouping), date utils
:core:designsystem        Theme, colors, typography, spacing, shared components
:core:network             OkHttp/Retrofit setup, auth interceptor, token refresh, error mapping
:core:datastore           Session + settings preferences
:core:database            Room: cached dashboard, research, chat history
:core:model               Pure Kotlin domain models
:core:domain              Repository interfaces + use cases
:core:data                Repository implementations, API services, DTOs, mappers
:feature:auth
:feature:dashboard
:feature:priceadvisor
:feature:growthsimulator
:feature:supplier
:feature:collection
:feature:ledger
:feature:calling          Shared call UI: confirm sheet, call status timeline, call log
:feature:advisor          Boss Agent chat + ElevenLabs voice
:feature:settings
:feature:merchantbox
```

Rule: `feature:* → core:domain → core:model`. `core:data` is wired only in DI. Nothing depends on `:app`.

### 5.2 Layer pattern per feature
```
ui/          Compose screens + components + sealed UiState (Loading, Success, Empty, Error, Refreshing)
presentation/ ViewModel exposing StateFlow<UiState> + Channel<UiEvent>
domain/      Use cases (ResearchPrices, RunScenario, GetSuppliers, GetLedger,
             InitiateCall, GetCallStatus, SendAdvisorMessage…)
data/        Repository impl + ApiService + DTO + mapper
```

### 5.3 Navigation graph (bottom navigation: 5 destinations)

```
Splash → Login → Business selection (if multi-business) → Main

Main:
 ├─ Home      → Dashboard (KPIs, charts, activity)
 ├─ Agents    → Agent hub (6 cards with live status)
 │    ├─ Price Advisor        → search → research progress → comparison + insights
 │    ├─ Growth Simulator     → scenario builder → result (baseline vs simulated)
 │    ├─ Supplier Intelligence→ list (search/filter) → detail → "Call supplier (Aarav)"
 │    ├─ Collection Agent     → overdue list → customer → "Call customer (Meera)"
 │    └─ Ledger Agent         → pending entries + ledger list → entry detail → "Ask Priya to call me"
 ├─ Calls     → Call center: all calls (Meera/Aarav/Priya), statuses, outcomes, transcripts
 ├─ Advisor   → chat thread + voice overlay (ElevenLabs)
 └─ Profile   → business info, Merchant AI Box, notifications, language, logout
```

`feature:calling` supplies the reusable call lifecycle UI used by Supplier, Collection, and Ledger.

### 5.4 Domain models

```kotlin
Business(id, name, type, gstin?, address, currency = INR)

AgentKind = PRICE_ADVISOR | GROWTH_SIMULATOR | SUPPLIER | COLLECTION | LEDGER | ADVISOR
AgentStatus(kind, health: ONLINE|DEGRADED|OFFLINE, lastRunAt?)

DashboardSnapshot(revenue30d, grossProfit30d, receivablesTotal, payableTotal,
                  overdueCount, topProducts, recentActivity, updatedAt)

PriceResearch(id, product, status: QUEUED|RUNNING|DONE|PARTIAL|FAILED,
              competitors: List<CompetitorPrice>, insights, sources, createdAt)
CompetitorPrice(sourceName, url, price, currency, capturedAt)

SimulationScenario(id, baseline: FinancialSnapshot, inputs: PriceChangeInput,
                   result: FinancialSnapshot, assumptions, isEstimate = true)

Supplier(id, name, category, contactPerson, phone, paymentTerms,
         lastOrderAt, products)

Receivable(id, customerId, customerName, phone, amount, dueDate,
           overdueDays, status: PENDING|PARTIAL|PAID|DISPUTED)

LedgerAccount(id, customerId, customerName, phone, balance, lastTransactionAt,
              entries: List<LedgerEntry>)
LedgerEntry(id, date, description, debit, credit, runningBalance, type)

// One unified call model for all three Bolna agents
CallIntent(customerOrSupplierId, targetKind: CUSTOMER|SUPPLIER,
           purpose: COLLECTION | SUPPLIER | LEDGER, context: CallContext)
CallRecord(id, bolnaCallId?, purpose, agentName, targetName, phone,
           status: QUEUED|RINGING|IN_PROGRESS|COMPLETED|NO_ANSWER|BUSY|FAILED,
           outcome?, commitment?, transcript?, recordingUrl?, startedAt, endedAt)

AdvisorMessage(id, role, text, agentTrace: List<AgentInvocation>, audioUrl?, createdAt)
```

---

## 6. The three Bolna agents — detailed design

### 6.1 Routing model
The app sends a **call intent**; the backend maps `purpose` → Bolna agent:

| App `purpose` | Bolna agent | Context the backend should send |
|---|---|---|
| `COLLECTION` | **Meera (Collections)** | Customer name, outstanding amount, due date, days overdue, business name |
| `SUPPLIER` | **Aarav (Supplier)** | Supplier name, last order reference, pending quantity/amount, business name |
| `LEDGER` | **Priya (Ledger)** | owner_name, business_name, last_update_date, pending_entries_count, entry_detail, update_area |

Agent IDs, prompts, and voice settings stay **in backend config** — never in the APK.

### 6.2 Call flow (identical for all three, different agent)
1. User opens the entity (customer / supplier / ledger account) and taps **"Call"**.
2. Confirmation bottom sheet shows **exactly** what will be said and to whom: agent name, phone number, purpose, key amount. User must confirm.
3. `POST /calls` with the call intent → backend validates business ownership → calls Bolna → returns a `CallRecord` with status **`QUEUED`**.
4. App navigates to the call status screen: `QUEUED → RINGING → IN_PROGRESS → COMPLETED/NO_ANSWER/FAILED`.
5. Updates arrive via **FCM** (preferred) and/or polling every 15 s while the screen is open.
6. On completion, the app shows outcome, commitment (amount + promised date), and transcript (if the backend provides one).

**Hard rule:** a call is never displayed as "completed" just because the API returned 200. It shows `QUEUED` until a real status arrives.

### 6.3 Per-agent UI notes
- **Meera (Collections):** call card appears on the receivable; outcome updates the receivable status (e.g. "Promised ₹5,000 by 30 Nov"). Follow-up scheduling shown if backend supports it.
- **Aarav (Supplier):** call card on supplier detail; outcome logged against the supplier (order confirmation, price confirmation, unavailable).
- **Priya (Ledger):** a call card in the Ledger module calls the **owner or staff**; the outcome records which pending entries were confirmed or updated.

### 6.4 Languages & consent
Where configured in Bolna, each agent can handle Hindi, Kannada, and Hinglish. The app displays the language the call used (if returned by backend) and requires explicit confirmation before any outbound call.

### 6.5 Call Center screen (`feature:calling`)
A single list of all calls across the three agents:
- Filters: agent (Meera/Aarav/Priya), status, date range, purpose.
- Row: agent chip, target name, purpose, status badge, outcome summary, time.
- Detail: full timeline, transcript, commitment, retry.

---

## 7. The Ledger Agent (Priya) — module design

Because Priya is a distinct agent, Ledger is a first-class module, not a tab inside Collections.

- **Ledger list:** customers with balances, search, sort by balance/last activity, filter "owing me" / "I owe".
- **Ledger detail:** running balance, entry list (date, description, debit, credit, balance), last confirmed date.
- **Actions:** "Ask Priya to call me" (ledger update call), share/export statement (if backend supports).
- **AI insight strip:** short summary from the Boss Agent/backend where available (e.g. "6 entries pending since 20 May").
- Data comes from Databricks via backend. No ledger data is invented client-side.

---

## 8. Other integrations

### 8.1 Price Advisor — Anakin
- `POST /price-advisor/research` → job id → poll with backoff (2s → 5s → 10s) or FCM.
- States: `Queued`, `Scraping (n/m sources)`, `Completed`, `Partially completed`, `Failed`.
- Results show source name, URL, price, and captured timestamp. Missing fields show "Not available" — never filled in.

### 8.2 Growth Simulator — Databricks
- Inputs: price change % (slider + exact field), product or category scope.
- Output: baseline vs simulated revenue and gross profit, with charts.
- Every result is visibly labelled **"Simulated estimate"**.

### 8.3 AI Advisor — ElevenLabs
- `POST /advisor/sessions` returns a short-lived signed URL (ElevenLabs key stays on the backend).
- WebSocket voice session: 16 kHz PCM in via `AudioRecord`, playback via `AudioTrack`/Media3.
- State machine: `Idle → Connecting → Listening → Thinking → Speaking → Interrupted → Reconnecting → Ended → Error`.
- Barge-in, reconnect with backoff, text fallback on repeated failure, foreground service during sessions.
- Agent-trace chips show which specialist answered ("Meera · Collections · call queued").

---

## 9. Backend contract (proposed — to reconcile with your backend, or build if none exists)

| Area | Endpoint | Notes |
|---|---|---|
| Auth | `POST /auth/login`, `/auth/refresh`, `/auth/logout` | Matches M2 |
| Business | `GET /business/me`, `GET /business/agents/status` | Hub status |
| Dashboard | `GET /business/dashboard` | Aggregate + ETag |
| Price Advisor | `POST /price-advisor/research`, `GET /price-advisor/research/{id}` | Job-based |
| Growth Simulator | `POST /growth-simulator/scenarios`, `GET .../{id}` | Returns baseline + simulated |
| Suppliers | `GET /suppliers`, `GET /suppliers/{id}` | Paginated |
| Collections | `GET /collections/receivables`, `GET /collections/customers/{id}` | |
| Ledger | `GET /ledger/accounts`, `GET /ledger/accounts/{id}` | |
| Calls (all 3 agents) | `POST /calls`, `GET /calls/{id}`, `GET /calls` | Body: `purpose`, target, context |
| Advisor | `POST /advisor/sessions`, `POST /advisor/sessions/{id}/messages` | Signed URL |
| Devices | `POST /devices/fcm-token` | Push |

If your backend already exposes some of these under different paths, we reuse them as-is and only add what's missing.

---

## 10. Android Studio setup checklist (for when we start)

1. Open `D:\AndroidStudio\AndroidStudioProjects\manaus` in Android Studio.
2. `local.properties` — `sdk.dir` (auto-generated) + `API_BASE_URL` (dev flavor only; never a secret).
3. Sync Gradle (version catalog + wrapper included).
4. Run configuration: `app` → device/emulator (API 26+).
5. Flavors: `dev` (staging + clearly-labelled mock data) and `prod`.
6. Release: R8 minify + shrink, signing config via `keystore.properties` (git-ignored).

---

## 11. Build phases

| Phase | Work | Deliverable |
|---|---|---|
| **0** | Confirm M1–M10 | Inputs locked |
| **1** | Project scaffold: modules, Gradle, Hilt, design system, nav shell | App runs with empty screens |
| **2** | Auth + Dashboard | Login and home with real (or clearly labelled dev) data |
| **3** | Price Advisor | Anakin research lifecycle end-to-end |
| **4** | Growth Simulator | Scenario builder + comparison |
| **5** | Supplier Intelligence + **Aarav calls** | Supplier module and supplier calling |
| **6** | Collection Agent + **Meera calls** | Collections and payment follow-ups |
| **7** | Ledger Agent + **Priya calls** | Ledger module and owner ledger-update calls |
| **8** | Call Center (shared) | Unified call log across 3 agents |
| **9** | AI Advisor (chat + ElevenLabs voice) | Boss Agent with delegation |
| **10** | Settings, Merchant AI Box, notifications, polish | Complete app |
| **11** | Testing | Testing report |
| **12** | Delivery | Source, debug APK, docs, checklists |

### Estimated effort
| Phase | Days |
|---|---|
| 1 Scaffold | 3–4 |
| 2 Auth + Dashboard | 3–4 |
| 3 Price Advisor | 3–4 |
| 4 Growth Simulator | 3–4 |
| 5 Supplier + Aarav | 3–4 |
| 6 Collections + Meera | 3–4 |
| 7 Ledger + Priya | 3–4 |
| 8 Call Center | 2 |
| 9 AI Advisor + voice | 5–6 |
| 10 Polish | 2–3 |
| 11–12 Testing + delivery | 4–5 |

**Total: roughly 7–8 weeks**, assuming the backend endpoints exist or are built alongside. If we must build the backend too (M10), add 3–4 weeks.

---

## 12. Testing plan

- **Unit:** every ViewModel state transition, use case, mapper.
- **Network:** MockWebServer — 401→refresh→retry, 4xx/5xx, timeouts.
- **UI:** Compose tests + screenshot tests for loading/success/empty/error on each screen.
- **Calls:** staging Bolna agents — verify `QUEUED` → real status, never fake completion.
- **Voice:** physical device — session start/stop, barge-in, network drop mid-call.
- **Security:** APK scan for secrets; confirm no Bolna/ElevenLabs/Anakin/Databricks keys in the build.
- **Performance:** Macrobenchmark cold start and scroll jank.

---

## 13. Immediate next actions

1. **You send:** see section 14 (remaining items).
2. **I start:** project scaffold in this folder so it opens directly in Android Studio — auth shell, design system, and navigation, using the `dev` flavor with clearly labelled mock data until the real API is ready.

---

*This plan follows the project instructions: native Kotlin/Compose app, five agents preserved plus Ledger, Anakin/Databricks/Bolna/ElevenLabs responsibilities kept distinct, all three Bolna agents (Meera, Aarav, Priya) included, Merchant AI Box treated as a separate hardware product, no fabricated data, no secrets in the APK, and no website deliverable.*

---

## 14. Remaining items needed for the agents to work (as of v2.1)

| # | Item | For | Where to get it | Blocking? |
|---|---|---|---|---|
| R1 | **Databricks personal access token** (or service-principal OAuth client ID/secret) | All data | Databricks → Settings → Developer → Access tokens | **Yes** |
| R2 | **Databricks SQL warehouse ID** | All data | SQL Warehouses → your warehouse → Connection details | **Yes** |
| R3 | **Schema name** inside `vyaapar_ai`, and confirmation that the 19 CSVs are already loaded as tables | All data | Catalog Explorer | **Yes** |
| R4 | **Genie space ID** (only if the Boss Agent should use Genie for free-form questions) | AI Advisor | Genie → space URL | No |
| R5 | **ElevenLabs API key** with Conversational AI read access | Signed URLs, history | ElevenLabs → API keys | Yes, for production |
| R6 | **ElevenLabs agent server tools** that point to our backend (get_dashboard, research_price, run_simulation, get_suppliers, get_collections, request_call) so the Boss Agent can delegate | Orchestration | We define them; you approve, and then they are added to the agent | Yes |
| R7 | **Bolna phone number** (buy or connect one; the account currently has 0) | All 3 call agents | Bolna → Phone numbers | **Yes, for calls** |
| R8 | **Public HTTPS backend URL** for Bolna webhooks (Cloudflare Tunnel or ngrok is fine for dev) | Call outcomes | We set it up | Yes, for call status |
| R9 | **Test phone numbers you own** — the dataset phones are synthetic and will not be dialled | Call testing | You | Yes, for call testing |
| R10 | Backend hosting choice (local PC + tunnel, Render, Railway, GCP, AWS) | Backend | You | Not for dev |
| R11 | Confirm `sales_raw.csv` / `purchase_orders.csv` are canonical (the backups differ) | Data accuracy | You | No |

### Backend decision
No existing backend was found, so the project needs one. **Proposal:** a **Kotlin (Ktor)** backend in `/backend`. It keeps one language across the project, opens in Android Studio / IntelliJ, holds all secrets, talks to Databricks (SQL Statement API), Anakin, Bolna, and ElevenLabs, and receives webhooks. The Android app talks only to this backend.

### Security note
The API keys were shared in chat. They are stored in git-ignored `backend/.env` and will never be placed in the app. After development, rotate the Bolna and Anakin keys and use the new ones in production.
