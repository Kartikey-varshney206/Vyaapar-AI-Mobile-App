"""Application-owned post-call monitor. Never initiates phone calls."""
from datetime import datetime, timezone
import threading
import time

TERMINAL = {"COMPLETED", "FAILED", "NO_ANSWER", "BUSY", "CANCELLED"}


def age_seconds(call):
    try:
        raw = call.get("created_at")
        if not isinstance(raw, str):
            return None
        created = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        current = datetime.now(created.tzinfo) if created.tzinfo else datetime.now()
        return max(0, (current - created).total_seconds())
    except (KeyError, ValueError, TypeError):
        return None


class PostCallSync:
    def __init__(self, calls, refresh, export, interval=6):
        self.calls, self.refresh, self.export, self.interval = calls, refresh, export, interval
        self.stop_event = threading.Event()
        self.wake_event = threading.Event()
        self.thread = None
        self.backfilled = set()
        self.last_error, self.last_check = None, None
        self.after_refresh = None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, name="vyapaar-post-call-excel", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.wake_event.set()
        if self.thread:
            self.thread.join(timeout=2)

    def wake(self):
        self.wake_event.set()

    def step(self):
        for call in self.calls():
            if self.stop_event.is_set():
                break
            if not call.get("execution_id"):
                continue
            status, age = call.get("status"), age_seconds(call)
            # Old queued records are not treated as ongoing calls or auto-redialled.
            active = status not in TERMINAL and age is not None and age <= 7200
            backfill = (status == "COMPLETED" and call.get("purpose") in {"COLLECTION", "SUPPLIER"}
                        and not call.get("excel_transcript_verified") and call["id"] not in self.backfilled)
            final_age = age_seconds({"created_at": call.get("excel_finalization_started_at")})
            order_needs_final = (call.get("target", {}).get("order_workflow") == "request_supplier_approval"
                                 and not call.get("supplier_order_transcript_final"))
            final_retry = (status == "COMPLETED" and (call.get("excel_ready") is False or order_needs_final)
                           and final_age is not None and final_age <= 300)
            if active or backfill or final_retry or call.get("excel_transcript_needs_verification"):
                try:
                    self.refresh(call, force_excel=backfill or final_retry or bool(call.get("excel_transcript_needs_verification")))
                finally:
                    if backfill:
                        self.backfilled.add(call["id"])
        if self.after_refresh:
            self.after_refresh()
        self.export()
        self.last_check = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.last_error = None

    def run(self):
        while not self.stop_event.is_set():
            try:
                self.step()
            except Exception as error:
                self.last_error = f"Post-call refresh/export failed: {type(error).__name__}"
            self.wake_event.wait(self.interval)
            self.wake_event.clear()

    def status(self):
        return {"running": bool(self.thread and self.thread.is_alive()), "interval_seconds": self.interval,
                "last_check": self.last_check, "last_error": self.last_error}
