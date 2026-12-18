# Vyapaar AI Mobile App

Vyapaar AI is an Android workspace for small businesses. It combines a Kotlin and Jetpack Compose app with a FastAPI backend for dashboards, inventory, pricing, supplier workflows, collections, and ledger tasks.

## v1.7 Supplier Orders

- Role-based owner and supplier sign-in, invitations, and supplier onboarding.
- Verified supplier call requests become approval requests for the called supplier. The owner sees the supplier-confirmed delivery time.
- Product price comparison, Khata photo onboarding and search, voice integrations, and an authenticated browser workspace.

Run [StartVyapaar.bat](StartVyapaar.bat) on Windows. Enter the printed Android **Backend URL** in **Profile → Backend URL → Save & test**. Use the separate browser URL for the web preview. See [web deployment](docs/web-hosting.md) for container and Cloudflare options.


## Build and configure

1. Install Python 3.11+ and run `python -m pip install -r backend/requirements.txt`.
2. Copy `backend/.env.example` to `backend/.env`. Configure the owner password hash and any provider credentials you use. Store all secrets on the backend.
3. Open the Android project in Android Studio with SDK 35 and JDK 17, or run `gradlew.bat :app:assembleDebug` on Windows.
4. Download tagged builds and source history from the [Releases page](https://github.com/Kartikey-varshney206/Vyaapar-AI-Mobile-App/releases).

The repository bundles a synthetic Collections fixture and contact-sanitized business demo CSVs. A private Collection snapshot can be supplied locally with `COLLECTION_DATA_DIR`. Demo phone numbers and accounts are unsuitable for live calls.
