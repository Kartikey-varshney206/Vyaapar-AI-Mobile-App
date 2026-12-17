# Vyapaar AI v1.4 — Live Excel files

## Use it on your phone

Open **Home → Excel Files**. The app automatically downloads the three reports while it is visible. Tap **Open** to use Microsoft Excel or another installed XLSX viewer. **Share** opens Android's chooser; it does not send a file until you choose a destination. **Save copy** lets you choose another folder.

On Android 10 and newer, the same reports are also maintained in **Downloads/VyapaarAI**. The app retains its own persistent, hash-verified copies for offline access. An offline file shows the last successfully saved data; it cannot contain newer remote changes until reconnection. Reopen Excel if an already-open viewer retains the previous version. Saved copies chosen through Save copy are independent snapshots, not automatically synchronized destinations.

## Three separate reports

**VyapaarAI-Collections.xlsx** contains customer-reported promises, installment stages, full final call turns and authenticated outcome details. “I will pay 1 lakh today and ₹50,000 tomorrow, and the rest in two years” is retained verbatim. Explicit amounts and today/tomorrow dates are recorded against actual call time, including available turn offsets. An unspecified balance or an unclear schedule stays blank with its original duration/statement, rather than inventing equal installments or a due date. Questions, negatives and conditional statements are not silently converted into accepted promises. Reports are not payment receipts and do not reduce outstanding balances.

**VyapaarAI-Supplier-Quotes.xlsx** contains supplier records, reported current quotes, quote history and supplier call statements. Explicit supplier/user unit rates are linked to the selected purchase order's product and supplier. Agent speech, old prices, questions, disputed/negative quotes and order-total quantities are not treated as new unit rates. Reports do not overwrite approved purchase costs. Unsupported rate wording remains available in Call Notes.

**VyapaarAI-Market-Prices.xlsx** contains actual saved Anakin offers, research times, source URLs and matched source text, alongside distinctly labeled original catalog selling prices and pricing-agent research history. It updates when new research results are saved, without launching paid searches just because a report is opened. Cached offers are labeled cached, and failed/unchecked/empty research remains distinguishable. Source pack size still needs checking against the linked offer; catalog units are not proof of offer equivalence.

## Automatic updates

The FastAPI backend owns a six-second provider/status-and-export monitor. Authenticated collection outcome writes wake it. It follows recent submitted calls even when the Calls page is closed, verifies saved provider transcripts before structured extraction, and retries missing final transcripts for a bounded window. Old queued records are not automatically treated as active calls and are never redialed.

The phone checks report revisions approximately every six seconds while the app is visible. Calls confirmed inside the app start a bounded foreground data-sync service so saving can continue when the user switches apps to take a call. Its notification offers Stop sync; notifications can be enabled on Excel Files. The service does not use the microphone, start new calls or restart on boot. Android may stop it; reopening the app reconciles files. It follows a call for up to 30 minutes, then stops.

This is near-real-time synchronization, not guaranteed instant delivery. The laptop/backend must remain running, the phone must reach its saved backend URL, internet must allow provider reads, and final transcripts/analysis must be available. Calls started outside the app update backend reports but do not automatically start a phone foreground service. Phone updates then resume on opening Vyapaar AI.

## Backend and privacy

Run the existing backend launcher. Install dependencies once with `python -m pip install -r requirements.txt`; openpyxl and tzdata are declared. Use the normal Wi-Fi/hotspot/Ethernet backend URL, never the tool-only public HTTPS URL.

New API routes: `GET /api/excel/status` and `GET /api/excel/files/{collections|suppliers|pricing}`. Downloads include a SHA-256 header, are validated as XLSX on the phone and atomically replace app-private files only after verification. FileProvider exposes only the generated Excel directory and grants read-only access. No broad storage permission is requested.

The main API retains the project's dummy-login/LAN hackathon model; it must not be exposed publicly. Generated reports and private call records remain in ignored `backend/state/`. Downloads reports can be viewed by other file apps on your phone. Original datasets, Databricks, invoices and purchase costs are not changed; editing the exported Excel file does not write back to them.

## Verification

Automated and device verification results are appended below once complete. Fixture promises and quotes are created only in temporary test directories. No assistant-initiated microphone session or paid outbound call is used for this release's smoke test. A full new customer/supplier conversation and an offline/background post-call delivery test require a later consenting manual call.
