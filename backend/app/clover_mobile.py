"""Owner-only browser endpoints backed by the Android application's services."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from . import main

router = APIRouter(prefix="/api")

# Keep the web origin's allowlist explicit. The demo Android login, health
# details, unauthenticated webhooks and admin routes do not belong on it.
for path, handler, method in (
    ("/agents", main.agents, "GET"),
    ("/products", main.products, "GET"),
    ("/product-prices/check", main.check_product_prices, "POST"),
    ("/price-advisor/research", main.research, "POST"),
    ("/price-advisor/history", main.research_history, "GET"),
    ("/growth/baseline", main.growth_baseline, "GET"),
    ("/growth/simulate", main.simulate, "POST"),
    ("/suppliers/{sid}", main.supplier, "GET"),
    ("/collections", main.collections, "GET"),
    ("/collections/summary", main.collection_summary, "GET"),
    ("/collections/{invoice_id}", main.collection, "GET"),
    ("/ledger", main.ledger, "GET"),
    ("/ledger/voice-entry", main.ledger_voice_entry, "POST"),
    ("/ledger/entries/{entry_id}/dismiss", main.ledger_dismiss, "POST"),
    ("/approvals", main.approvals, "GET"),
    ("/approvals/{action_id}", main.decide, "POST"),
    ("/calls/{cid}", main.get_call, "GET"),
    ("/excel/status", main.excel_status, "GET"),
    ("/excel/files/{key}", main.excel_download, "GET"),
    ("/advisor/context", main.advisor_context, "GET"),
):
    router.add_api_route(path, handler, methods=[method])


@router.get("/calls")
def calls():
    return [main.call_view(call) for call in main.calls_list()]


@router.post("/calls/preview")
def preview_call(body: main.CallIn):
    preview = main.call_preview(body)
    if preview["provider"] == "bolna" and not (
        main.CFG("BOLNA_API_KEY") and main.BOLNA_AGENTS[body.purpose]["id"]
    ):
        preview["can_call"] = False
        preview["config_blockers"].append("The selected Bolna phone agent is not configured.")
    return preview


@router.post("/calls")
def place_call(body: main.CallIn):
    return main.call_view(main.make_call(body))


@router.post("/advisor/chat")
def advisor_chat(body: main.ChatIn):
    return main.advisor_chat(body, main.CFG("CLOVER_KHATA_TOKEN"))


@router.get("/advisor/session")
def advisor_session():
    agent = main.CFG("ELEVENLABS_AGENT_ID")
    key = main.CFG("ELEVENLABS_API_KEY")
    if not agent or not key:
        raise HTTPException(503, "Configure the ElevenLabs Advisor agent and API key on the server.")
    try:
        response = httpx.get("https://api.elevenlabs.io/v1/convai/conversation/get-signed-url",
                             params={"agent_id": agent}, headers={"xi-api-key": key}, timeout=15)
        response.raise_for_status()
        signed_url = response.json()["signed_url"]
        endpoint = urlsplit(signed_url)
        if endpoint.scheme != "wss" or endpoint.hostname != "api.elevenlabs.io":
            raise ValueError("Unexpected voice endpoint")
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(502, "ElevenLabs could not create a signed Advisor session.") from error
    return {"ws_url": signed_url}


def khata_token():
    token = main.CFG("CLOVER_KHATA_TOKEN")
    if not token:
        raise HTTPException(503, "Link the owner’s Khata store using CLOVER_KHATA_TOKEN on the server.")
    return token


@router.post("/khata/suggest")
def khata_suggest(body: main.KhataSuggestionRequest):
    return main.suggest_khata_rows(body)


@router.post("/khata/pages")
def khata_save(body: main.KhataPage):
    return main.save_khata_page(body, khata_token())


@router.get("/khata/search")
def khata_find(q: str = Query(default="", max_length=160)):
    return main.search_khata(q, khata_token())


@router.post("/khata/scan")
async def scan_khata(request: Request, language: str = Query(default="eng", pattern="^(eng|hin|eng\\+hin)$")):
    media_type = request.headers.get("content-type", "").split(";")[0]
    suffixes = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    if media_type not in suffixes:
        raise HTTPException(415, "Choose a JPEG, PNG or WebP photo.")
    image = bytearray()
    async for chunk in request.stream():
        if len(image) + len(chunk) > 8 * 1024 * 1024:
            raise HTTPException(413, "Choose a photo under 8 MB.")
        image.extend(chunk)
    if not image:
        raise HTTPException(400, "Choose a photo first.")
    return await run_in_threadpool(recognize_khata, image, suffixes[media_type], language)


def recognize_khata(image, suffix, language):
    with TemporaryDirectory(prefix="clover-khata-") as directory:
        source = Path(directory) / f"page{suffix}"
        source.write_bytes(image)
        try:
            result = subprocess.run(
                [main.CFG("CLOVER_TESSERACT", "tesseract"), str(source), "stdout", "-l", language, "--psm", "6"],
                capture_output=True, timeout=20, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise HTTPException(503, "Photo OCR is unavailable. You can enter or paste the page text.") from error
        if result.returncode:
            raise HTTPException(422, "The photo could not be read. Check its format and the installed OCR language.")
        text = result.stdout.decode("utf-8", errors="replace").strip()[:16000]
        return {"text": text, "entries": main.suggest_khata_rows(main.KhataSuggestionRequest(text=text))}
