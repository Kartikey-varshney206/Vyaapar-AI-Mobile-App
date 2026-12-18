"""Local Android entry point with role-based access over the existing services."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import clover_portal as clover
from . import main
from .clover_mobile import preview_call

app = main.app
router = APIRouter(prefix="/api/mobile")
PUBLIC = {("POST", "/api/mobile/login"), ("POST", "/api/mobile/activate")}
INTERNAL = {"/api/admin/collection-connectivity-session", "/api/webhooks/bolna"}


def bearer(request: Request):
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    return value if scheme.lower() == "bearer" else ""


@app.middleware("http")
async def enforce_android_roles(request, call_next):
    path = request.url.path.rstrip("/")
    method = request.method
    if (method, path) in PUBLIC or method == "OPTIONS":
        return await call_next(request)
    if path in INTERNAL or path.startswith("/api/collection-tools/"):
        # These routes already check provider credentials or validate the
        # transcript with a credentialed lookup before processing it.
        return await call_next(request)
    if path == "/api/health" and method == "GET" and not bearer(request):
        health = main.health()
        return JSONResponse({"ok": True, "source": health["source"],
                             "integrations": {key: health["integrations"][key]
                                              for key in ("collection_agent", "collection_live_status")},
                             "android_roles": True}, headers={"Cache-Control": "no-store"})
    if not (path == "/api" or path.startswith("/api/")):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    try:
        account = await run_in_threadpool(clover.account_for_token, bearer(request))
    except HTTPException:
        return JSONResponse({"detail": "Sign in first."}, status_code=401)
    if account != "owner" and not path.startswith("/api/mobile/"):
        return JSONResponse({"detail": "Owner access required."}, status_code=403)
    request.state.clover_account = account
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def account(request: Request):
    return request.state.clover_account


def owner(key: str = Depends(account)):
    if key != "owner":
        raise HTTPException(403, "Owner access required.")
    return key


@router.post("/login")
def sign_in(data: clover.Login):
    key, token = clover.authenticate(data)
    profile = clover.me(key)
    return JSONResponse({"token": token, **profile}, headers={"Cache-Control": "no-store"})


@router.post("/logout")
def sign_out(request: Request):
    with clover.database(True) as db:
        db.execute("DELETE FROM sessions WHERE credential=?", (clover.digest(bearer(request)),))
    return {"ok": True}


@router.get("/me")
def me(key: str = Depends(account)):
    return clover.me(key)


@router.put("/profile")
def profile(data: clover.SupplierProfile, key: str = Depends(account)):
    return clover.save_profile(data, key)


@router.get("/orders")
def orders(key: str = Depends(account)):
    return clover.orders(key)


@router.post("/orders/{key}/decision")
def decide(key: str, data: clover.Decision, supplier: str = Depends(account)):
    return clover.decide(key, data, supplier)


@router.post("/calls/preview", dependencies=[Depends(owner)])
def phone_preview(data: main.CallIn):
    return preview_call(data)


@router.post("/advisor/dry-run", dependencies=[Depends(owner)])
def dry_run(data: main.ChatIn):
    return main.route_advisor(data, dry_run=True)


router.add_api_route("/activate", clover.activate, methods=["POST"])
for path, endpoint, method in (
    ("/suppliers", clover.suppliers, "GET"),
    ("/suppliers", clover.create_supplier, "POST"),
    ("/suppliers/{key}/invite", clover.invite, "POST"),
    ("/orders", clover.create_order, "POST"),
    ("/supplier-calls", clover.verified_supplier_calls, "GET"),
    ("/supplier-order-call", clover.supplier_order_call, "POST"),
):
    router.add_api_route(path, endpoint, methods=[method], dependencies=[Depends(owner)])

app.include_router(router)
