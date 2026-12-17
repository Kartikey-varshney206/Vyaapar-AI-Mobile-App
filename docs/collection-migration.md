# Collections migration — Kartikey / ElevenLabs–Twilio

## What changed

New Collection calls now use ElevenLabs agent `agent_collection_example`, named Kartikey, through ElevenLabs' native Twilio outbound API. There is no Bolna fallback. Aarav (Supplier) and Priya (Ledger) still use Bolna. Existing records without a provider field are treated as legacy Bolna calls. Boss voice keeps agent `agent_advisor_example` and its original configuration.

The native Android app displays Kartikey and provider-specific call details. Call confirmation remains required. Dataset phone numbers are blocked, including normalized new phone exports. Use only a consenting test recipient; the default recipient is not the caller ID.

## New Collection data

All ten supplied Markdown files were copied byte-for-byte into `datasets/collections/snapshot-2025-06-01/`. Downloads originals and `datasets/aligned/` were not modified. The new snapshot is intentionally excluded from Git publication until publication is requested.

The snapshot has 3,000 invoices: 250 pending and 2,750 paid. Outstanding is **₹4,33,16,203.22**. Only **144** invoices are overdue as of **1 June 2025**, with overdue outstanding **₹2,54,14,226.01**; 106 are not overdue. The authoritative balance is `invoices_receivables.AmountOutstanding`. `payments_received` is not subtracted again. New worklist/profile data enriches Collection contacts, language, channel and risk. Supplier, sales, growth and ledger data retain their existing source.

The dataset is historical/demo data. Payment dates, received payments and AI-call logs include generated values, not bank-verified activity. 86 promises, 603 interactions and 75 historical call logs contain dates after the snapshot. They remain supplied reference history; they do not change the balance or become live provider calls. The 250-row worklist has 154 missing/invalid phones and 96 exact float-string phone exports. Derived display values normalize those 96 numbers without changing the files or inventing missing numbers.

The strict importer checks table cell counts, declared row counts, duplicate IDs, invoice/customer relationships, payment totals, worklist balances, overdue dates, aging totals and profile outstanding/open/overdue aggregates using Decimal amounts. All 8,381 rows were validated. The JSON report includes columns, origin labels and SHA-256 provenance for all ten files.

To import an authorized copy on another machine:

```powershell
python backend/scripts/import_collection_snapshot.py --source "C:/path/to/collections_agent"
```

Do not use the old date-alignment script on this snapshot. To use current production balances later, replace this Collection repository through an approved Databricks/backend integration rather than silently advancing historical dates.

## Backend configuration

Set these in `backend/.env`, never in Kotlin or an APK:

```dotenv
ELEVENLABS_COLLECTION_AGENT_ID=agent_collection_example
ELEVENLABS_COLLECTION_API_KEY=
ELEVENLABS_COLLECTION_PHONE_NUMBER_ID=
COLLECTION_TOOL_API_KEY=
COLLECTION_TOOLS_PUBLIC_URL=
ELEVENLABS_COLLECTION_TOOLS_READY=false
```

A blank Collection key falls back to `ELEVENLABS_API_KEY`. Do not change `ELEVENLABS_AGENT_ID`, which belongs to Boss. The phone ID is the imported ElevenLabs Twilio number identifier, not a telephone number, Twilio SID, or test recipient. No separate Twilio auth token is required in this adapter when native integration is already configured in ElevenLabs.

A random, backend-only `COLLECTION_TOOL_API_KEY` was created locally without displaying it. Use a secret header in ElevenLabs. The tool URL must be authenticated public HTTPS. Set `ELEVENLABS_COLLECTION_TOOLS_READY=true` only after both tools, headers and runtime variables are actually configured and tested. Restart the backend after `.env` changes. Configuration presence is not proof of live connectivity.

Safe read-only diagnostic:

```powershell
python backend/scripts/check_collection_provider.py
```

The Collection key was saved backend-only and verified on 1 December 2026: agent and phone-number GET requests returned HTTP 200. The uniquely assigned Twilio phone ID `example_elevenlabs_collection_phone_number_id` was discovered and saved automatically. Both authenticated tools were created/attached and their URLs, secret-header references and runtime ID bindings verified by API read-back. The exact requested opening and reviewed prompt were uploaded, preserving voice and knowledge base. Direct public HTTPS checks passed and the backend was reloaded with no Collection configuration blockers. No real call was placed. See `collection-connection-status.md` for the current temporary URL and untested speech/delivery limits.

## Public tool service — expose this, not the whole demo API

The main demo API uses dummy login and includes calling/admin routes. Do not tunnel or publicly expose all of port 8000. A separate FastAPI entry point exposes only the two authenticated Collection tools, with documentation endpoints disabled:

```powershell
cd backend
python -m uvicorn app.main:collection_tool_app --host 127.0.0.1 --port 8001
```

The port-8001 entry point is a two-route proxy to the main process on loopback port 8000. All authentication, session verification and state writes execute in that one main process, avoiding independent JSON writers. The gateway rejects oversized requests and exposes no main/demo/admin API routes. Multi-machine production deployments require shared transactional state rather than copying JSON files.

A temporary authenticated HTTPS tunnel is now configured. Cloudflare provisioning returned HTTP 429; the working fallback uses localhost.run with Windows OpenSSH. Use `backend/start_collection_services.bat` after stopping the existing service terminal to start/reuse the backend, refresh the two tool URLs, verify HTTPS, and reload the identified main process. No call is placed by setup. Keep the PC and terminal running; the free hostname can change. A LAN address such as `http://192.0.2.10:8000/` still cannot be used by ElevenLabs cloud tools. See `collection-https-setup.md`; this is not permanent hosting.

### Headers on both ElevenLabs server tools

Configure `X-Collection-Tool-Key` as a secret static header containing the backend `COLLECTION_TOOL_API_KEY`. Configure `X-Collection-Session` as a dynamic-variable header bound to `secret__collection_tool_token`. The call adapter passes this secret runtime variable; never place it in the prompt, first message or body schema. It is hidden from the app and bound to one customer/invoice/call for two hours. A dashboard/widget preview cannot use these tools without a valid backend-created session.

### Tool 1: get_collection_context

Use POST `{COLLECTION_TOOLS_PUBLIC_URL}/api/collection-tools/get_collection_context`, JSON body:

```json
{
  "customer_id": "{{customer_id}}",
  "invoice_id": "{{invoice_id}}",
  "identity_confirmed": true,
  "convenient_to_speak": true
}
```

Bind the two ID properties to their runtime variables, not free-form model choices. The boolean properties are supplied by the model only after actual person confirmation and convenience agreement. Description: "After the intended person confirms identity and agrees to speak, verify this call's selected invoice/customer pair. Do not discuss payment details before a successful verified response."

The response returns `verified`, matching IDs, `outstanding_amount` as a decimal string, `due_date`, `currency`, `status`, `days_overdue` and `meta`. Verification means matching this historical/demo snapshot, not strong identity authentication or current payment verification. Missing credentials/session, wrong IDs, opt-out, premature requests or changed snapshot fail closed.

### Tool 2: record_collection_outcome

Use POST `{COLLECTION_TOOLS_PUBLIC_URL}/api/collection-tools/record_collection_outcome`, JSON body with required `customer_id`, `invoice_id`, and `outcome`. Bind IDs to runtime variables. The model supplies the reported outcome and optional fields only when discussed.

Allowed outcomes: `WRONG_PERSON`, `THIRD_PARTY`, `CALLBACK_REQUESTED`, `OPT_OUT`, `CONTEXT_UNAVAILABLE`, `NO_PENDING_BALANCE`, `PROMISE_TO_PAY`, `REPORTED_PAID`, `DISPUTED`, `EXTENSION_REQUESTED`, `PARTIAL_PAYMENT_REQUESTED`, `DECLINED`.

Optional fields: `notes`, `promised_date` in YYYY-MM-DD, `promised_amount` as a positive decimal amount up to the snapshot balance, `reported_payment_date` in YYYY-MM-DD, `payment_reference`, `callback_time`, `dispute_reason`, and `request_id` for retry deduplication. Unknown fields are rejected. A payment promise requires both customer-provided amount and date; ask for clarification rather than guessing. Financial outcomes require the context tool to have succeeded. Busy, wrong-person and opt-out can be recorded before financial lookup.

Description: "Record customer reports and follow-up requests only. Never approve settlements, extensions or partial-payment arrangements; never mark an invoice paid. Confirm saving only when success=true."

Outcomes are saved in `backend/state/collection_outcomes.json`, separately from financial records. Opt-outs persist in `collection_opt_outs.json` and prevent future Collection calls to the customer or recipient. Reported payment, disputes and extension/partial requests are flagged for owner review. No automated reminder, payment link, fee, legal notice or callback scheduling is performed.

## App/data endpoints

`GET /api/collections` retains the old response shape with new snapshot metadata. `GET /api/collections/{invoice}` adds supplied payments, promises, historical logs, policy references and separately recorded tool outcomes. `GET /api/collections/summary` exposes aging, reference policy/templates and validation provenance. Dashboard and Boss Collection balances use the same repository, with separate snapshot labels so they are not confused with the aligned sales period.

`POST /api/calls/preview` identifies the provider and configuration blockers without dialling. `POST /api/calls` requires explicit confirmation and refuses missing Collection config, demo phones, opted-out recipients, and settled invoices. ElevenLabs `success:false` is failure even on HTTP 200. Submission timeouts are acceptance-unknown; check provider history before retrying. Polling preserves conversation IDs, Twilio SID, transcript and reported analysis; completed conversation never means paid invoice. No provider recording URL is invented.

## Testing and limits

Run from `backend/`:

```powershell
python -m unittest discover -s tests -v
```

Tests use temporary runtime state and mocked provider HTTP. They cover source integrity, API totals, routing, legacy Bolna polling, Boss separation, explicit confirmation, phone blocking, failure/timeout handling, tool auth, matching IDs, person/convenience gating, session expiry, opt-out, outcome deduplication and unchanged financial balances. They do not test Twilio delivery, real ElevenLabs speech or the saved live prompt.

Final local results on 1 December 2026: all 25 backend tests passed, and `:app:assembleDebug` completed successfully. The backend was reloaded and returned HTTP 200 on both localhost and Ethernet `192.0.2.10:8000`, with no Collection configuration blockers. The delivered APK is `VyapaarAI-collections-elevenlabs-debug.apk` (17,748,432 bytes); the previous APK was retained as `VyapaarAI-v1.0-hackathon-debug.apk`.

Through the actual public HTTPS origin, the main API/docs returned 404, unauthenticated tool requests returned 401, the identity/convenience gate returned 403, and authenticated context returned 200 with the supplied snapshot amount/due date. An incomplete promise returned 422 without saving an outcome. The labelled development session was removed afterward. These were direct HTTP checks, not actual ElevenLabs conversation-runtime invocations. Live voice behavior and phone delivery remain untested.

The Android build uses Android Studio's bundled JDK and the D-drive Gradle cache. Build success is not phone-runtime verification. Existing installed app preferences may keep an old backend URL; update it in Profile or the login connection field to `http://192.0.2.10:8000/` only if the phone can route to that Ethernet network.

For production, replace dummy login with real authorization, strengthen identity checks beyond one name question, enforce tenant isolation, use transactional shared storage/audit logs and rate limits, and integrate approved current Databricks data. The uploaded prompt preserves the requested opening and refuses unverified figures or settlement approvals. This historical demo snapshot must not be presented as current real debt. Latest migration/setup changes remain local and were not committed or pushed.
