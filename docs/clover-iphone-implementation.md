# Clover Enterprise iPhone web app

Build a responsive web app that opens in Safari and can be added to the iPhone Home Screen. Reuse the FastAPI dashboard calculations, supplier data and Bolna transcript ingestion. Keep the Android build available during rollout.

## Local preview

From `backend/`, run `python -m uvicorn app.clover_portal:app --host 127.0.0.1 --port 8010` and open `http://localhost:8010/` on the development laptop. The portal reads `CLOVER_OWNER_PASSWORD_HASH` from the ignored backend environment file. Sessions use secure cookies. Use the Cloudflare HTTPS hostname for phone testing.

The preview includes the owner dashboard, supplier directory and invitations, onboarding, order review and dispatch, and the supplier inbox with accept and decline. Owners can select a completed verified supplier call and review the proposed order. The transcript parser only prefills explicit quantities and unambiguous delivery times it recognizes. Direct dialing from the portal, Web Push, and full parity with the Android agent screens are follow-up implementation steps.

To configure the public origin, point the named tunnel at port 8010. If the deployment must work while the laptop is off, deploy the portal and its state to a persistent origin first. Keep the current Android backend on port 8000 out of this tunnel.

## 1. Web hosting

Serve the web assets and the protected API on one HTTPS hostname. A named Cloudflare Tunnel can route the hostname to a dedicated FastAPI web app that listens on loopback. The legacy Android API has a demo login and stays outside the public tunnel. For availability when the laptop is off, run the web app, call processing and database on an always-on origin. Set up backups before importing live data.

Add a web manifest, Home Screen icon, mobile navigation, and a service worker for push and static assets. Keep authenticated business responses out of service-worker caches. Test Safari and the installed Home Screen version.

## 2. Accounts and suppliers

- Create exactly one owner named **Clover Enterprise**. Provision the supplied password through a server-side secret or password hash. Use secure sessions, login throttling and server-side role checks.
- Use the existing dataset’s supplier IDs to identify accounts. Import supplier profiles without assigning passwords from CSV fields. The owner issues a single-use activation link to a verified contact. Treat demo contacts as fixtures.
- Give the owner a **Suppliers** tab with **Existing suppliers**, **New suppliers**, and **Add supplier**. List newly created suppliers on the owner dashboard as soon as they are saved, with their onboarding status.
- On the supplier’s first sign-in, collect company and contact details, business email and phone, address, product categories and delivery area. GSTIN is optional. Restrict suppliers to their own profile, orders and notifications.

## 3. Dashboard

Reproduce the current owner's dashboard on the web using the same date filters, revenue, gross profit, collections, low-stock cards, sales chart, agents and top products. Preserve the current distinction between historical collections and current purchasing activity. Add **New suppliers** and **Deliveries**. Keep the supplier view focused on orders, onboarding and notifications.

## 4. Calls, orders and notifications

1. Attach the supplier’s ID to each outbound order call. Reuse the existing Bolna integration and verified completed transcripts. Add support for choosing a supplier directly when an existing purchase order is unavailable.
2. Extract line items, quantities, units, quoted prices, delivery window, and any delivery instructions from the customer and supplier turns. Keep the transcript and source excerpts for owner review. Resolve relative dates in Asia/Kolkata using the call timestamp. An unclear or missing date remains blank for review.
3. Create a review draft. The owner checks the supplier and delivery details, then sends it. Repeated notifications or transcript polling must reuse the same draft and avoid duplicate orders.
4. Save the order and the supplier's in-app notification in one database transaction. The supplier sees the items, quantities, due date and time, and **Accept** or **Decline**. An acceptance means the supplier commits to fulfill the order. It does not mark the items delivered.
5. Show the latest supplier response, response time and delivery window in the owner dashboard. Keep a status history for corrections and disagreements.
6. Add optional Web Push for suppliers. On iPhone, the supplier installs the Home Screen app and taps an enable-notifications control. The in-app inbox is available independently of push. See [Apple’s Web Push requirements](https://developer.apple.com/documentation/usernotifications/sending-web-push-notifications-in-web-apps-and-browsers).

## 5. Release checks

- Confirm that a supplier cannot open the owner dashboard or another supplier’s orders, notifications, transcripts, or profile, even by guessing an ID.
- Create and activate a new supplier. Complete onboarding on a phone and confirm that the owner sees the new details.
- Use a fixture transcript with multiple line items and a relative delivery date. Replay it and verify one order and one supplier notification. Test a call with ambiguous quantities, unverified transcript, or no delivery date.
- Accept and decline from supplier sessions, refresh both accounts, and verify the owner sees the saved state. Test an expired activation link, notification permission denied, and Safari Home Screen installation.
- Publish when Cloudflare account and hostname access, persistent hosting, and the authenticated origin are ready. See [Cloudflare Tunnel routing](https://developers.cloudflare.com/tunnel/concepts/routing/).
