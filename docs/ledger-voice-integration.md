# Ledger voice-entry integration

This feature is implemented in the existing native Kotlin app and FastAPI backend. It records explicit user-stated receivables as `PENDING_REVIEW` notes in `backend/state/ledger_entries.json`. It does not edit the original datasets, Databricks tables, invoice values or recorded book balances.

## Implemented paths

The Home microphone and AI Advisor Voice screen use the Boss's existing ElevenLabs session. `LedgerTranscriptEvents` accepts only actual `user_transcript` events; agent responses and partial/unknown events are excluded. Each final user statement is submitted asynchronously through Retrofit, so Ledger HTTP processing does not block audio playback/capture. A backend-confirmed save produces a native notice and contextual update telling the Boss the note is unverified and awaiting review.

Typed Boss statements are routed to Ledger before the historical Collection-summary branch. Native chat requests include a stable message ID. Ledger's **Add statement** dialog is a manual fallback using the same parser, not a separate fake-data path.

Completed Priya/Bolna Ledger calls are ingested through existing call refresh. Only explicitly normalized user-role turns are considered. The legacy unauthenticated Bolna webhook cannot directly create a Ledger note: it marks the transcript for a subsequent credentialed Bolna GET. Until actual provider transcript content is obtained, draft ingestion is blocked.

Ledger displays **New entries**, a count, person, exact rupee amount, original statement, source, local timestamp and **Needs review**. While visible it refreshes approximately every four seconds, with concurrent refresh guarded. A confirmed dismissal removes the note from the active list; original book entries are untouched.

## API

`GET /api/ledger` keeps the existing `summary`, `pending`, `entries` and `calls` and adds:

```json
{"new_entries": [], "new_entry_count": 0}
```

`new_entries` contains pending-review notes only, bounded by the existing limit. `new_entry_count` is the full pending-review count. No draft amounts are included in `sales_invoiced`, `purchases`, `expenses` or `net`.

`POST /api/ledger/voice-entry` accepts `text` (1–2000 characters), `source` (`BOSS_VOICE` or `MANUAL_STATEMENT`) and optional `source_id` (up to 160 characters). A successful parse returns `{created: true, entry: {...}}`. A replay returns `created: false`, the existing entry and `duplicate_source_id`. Rejection returns `{created: false, entry: null, reason: "parser_rejected"}` without a write. Invalid request shapes return 422. Storage failures must not be reported as successful saves.

`POST /api/ledger/entries/{id}/dismiss` changes only the note to `DISMISSED`, or returns 404 if absent.

`POST /api/advisor/chat` also accepts optional `message_id`; clear typed receivable statements return an actual Ledger save response with a review-status explanation.

## Parser coverage

The following are **usage/test examples**, not production debts:

- `Rahul owes me 5000 rupees`
- `Neha Sharma owes me five thousand rupees`
- `I am owed ₹1,250 by Kavita`
- `Rahul Sharma se paanch hazaar rupaye lene hain`
- `राहुल शर्मा मुझे 1250.50 रुपये देने हैं`

The parser requires a clear name, positive amount and receivable direction. It supports common English/Hinglish/Devanagari number words and INR values, including paise. It rejects questions, hypothetical/negative/repaid statements, unsupported currencies, corrections, conflicting amounts, ambiguous direction, missing/generic people, nonfinite values and non-money quantities. `I owe Rahul ...` is a payable, not a receivable, and is not recorded.
Amounts are bounded to INR 1,000,000,000,000, with no more than two decimal places. Malformed comma grouping and larger values are rejected rather than partially parsed or silently rounded.

It is deliberately bounded, not general natural-language accounting. Mixed expressions such as `5 thousand`, pronouns such as “this person” without a name, cross-turn inference, dates, partial-payment arithmetic and arbitrary number-word grammars are not guessed. Use a complete statement with the name and amount in the same final utterance, or the manual dialog. Parser rejection is not evidence of a saved note.

## Persistence and IDs

The store uses shared per-path thread locks and atomic temporary-file replacement. This is designed for the current single backend worker; it is not a multi-process database. State and private statements are excluded from Git.

Boss IDs combine a fresh voice-session UUID and a SHA-256 fingerprint of normalized statement text. Replayed identical text in one session is idempotent; a new session has a new ID. Priya IDs are `<call-id>:<normalized-turn-index>`. Native manual/chat requests retain request IDs across retries. Identical person/amount alone is not used as a global debt identity.

## Source files and tests

Backend: `app/ledger_entries.py`, API/call hooks in `app/main.py`, `tests/test_ledger_entries.py`, `tests/test_ledger_api.py`. Android: `voice/LedgerTranscriptEvents.kt`, `ElevenLabsVoice.kt`, `AdvisorScreen.kt`, `HomeVoice.kt`, `LedgerViewModel.kt`, `OpsScreens.kt`, models and Retrofit interface.

Run from `backend/`:

```powershell
python -B scripts/run_backend_tests.py
```

The runner isolates new Ledger state in a temporary directory. API tests use explicitly mocked statements/provider responses, not live business records. They verify unchanged book totals, replay persistence, rejection, dismissal, caller-role guards and provider confirmation after an untrusted webhook. Native unit tests cover event eligibility, session-specific IDs and backward-compatible JSON models.

No note is automatically approved or posted to Databricks. Verified accounting requires a separate, explicitly authorized review/posting workflow. The existing dummy-login API remains a local hackathon service, not production authentication.
