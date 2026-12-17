# Vyapaar AI Mobile App

Vyapaar AI is an Android workspace for small businesses. It combines a Kotlin and Jetpack Compose app with a FastAPI backend for dashboards, inventory, pricing, supplier workflows, collections, and ledger tasks.

## v1.4 Excel baseline

This release adds downloadable Excel reports for Collections, supplier quotes, and market prices, plus after-call updates.

Start the API with `backend/run_backend.bat`. Enter the backend address printed by the launcher in the Android app.


## Build and configure

1. Install Python 3.11+ and run `python -m pip install -r backend/requirements.txt`.
2. Copy `backend/.env.example` to `backend/.env`. Configure the owner password hash and any provider credentials you use. Store all secrets on the backend.
3. Open the Android project in Android Studio with SDK 35 and JDK 17, or run `gradlew.bat :app:assembleDebug` on Windows.
4. Download tagged builds and source history from the [Releases page](https://github.com/Kartikey-varshney206/Vyaapar-AI-Mobile-App/releases).

The repository bundles a synthetic Collections fixture and contact-sanitized business demo CSVs. A private Collection snapshot can be supplied locally with `COLLECTION_DATA_DIR`. Demo phone numbers and accounts are unsuitable for live calls.
