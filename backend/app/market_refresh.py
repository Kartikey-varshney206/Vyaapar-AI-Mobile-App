"""Finite user-triggered Anakin refreshes; GET polling never triggers paid searches."""
from __future__ import annotations
import copy
import json
import os
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from .market_watch import build_catalog_snapshot, filter_snapshot


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MarketRefresh:
    def __init__(self, products, categories, cfg, runner, path):
        self.products = list(products)
        self.by_id = {p["ProductID"]: p for p in self.products}
        self.categories, self.cfg, self.runner = categories, cfg, runner
        self.path = Path(path)
        self.lock = threading.RLock()
        self.results, self.good, self.previous = {}, {}, {}
        self.job = None
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
            self.results = state.get("results", {})
            self.good = state.get("good", {})
            self.previous = state.get("previous", {})
        except (OSError, ValueError, AttributeError):
            pass

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps({"results": self.results, "good": self.good, "previous": self.previous}, ensure_ascii=False, allow_nan=False)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as file:
                temporary = file.name
                file.write(data)
            for attempt in range(30):
                try:
                    os.replace(temporary, self.path)
                    return
                except PermissionError:
                    if attempt == 29:
                        raise
                    time.sleep(.1)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)

    def record(self, result):
        pid = result.get("product_id")
        if pid not in self.by_id:
            return
        with self.lock:
            if result.get("status") in {"DONE", "PARTIAL"} and result.get("offers"):
                prior = self.good.get(pid)
                capture = lambda r: r.get("id") or (r.get("started_at"), r.get("completed_at"))
                if prior and capture(prior) != capture(result):
                    row = build_catalog_snapshot([self.by_id[pid]], self.categories, {pid: prior})["products"][0]
                    self.previous[pid] = row
                self.good[pid] = copy.deepcopy(result)
            self.results[pid] = copy.deepcopy(result)
            self._save()

    def snapshot(self, q="", category_id=None):
        with self.lock:
            snap = build_catalog_snapshot(self.products, self.categories, self.results,
                previous_snapshot={"products": list(self.previous.values())})
            snap = filter_snapshot(snap, q=q, category_id=category_id)
            snap["catalog_total"] = len(self.products)
            snap["anakin_configured"] = bool(self.cfg("ANAKIN_API_KEY"))
            snap["refresh_job"] = copy.deepcopy(self.job)
            snap["note"] = "Anakin source quotes refreshed on demand, not a continuous market tick feed. Confirm brand, pack and unit in the source."
            return snap

    def refresh(self, product_id=None):
        if product_id is not None and product_id not in self.by_id:
            raise ValueError("Product not found")
        if not self.cfg("ANAKIN_API_KEY"):
            raise ValueError("Anakin API key is not configured")
        ids = [product_id] if product_id else list(self.by_id)
        with self.lock:
            if self.job and self.job["status"] == "RUNNING":
                return copy.deepcopy(self.job)
            self.job = {"id": uuid.uuid4().hex, "status": "RUNNING", "total": len(ids), "done": 0,
                "errors": 0, "started_at": now(), "last_product": None, "error": None}
            response = copy.deepcopy(self.job)
        threading.Thread(target=self._run, args=(ids,), name="vyapaar-market-refresh", daemon=True).start()
        return response

    def _run(self, ids):
        failed_in_a_row = 0
        try:
            for pid in ids:
                result = self.runner(self.by_id[pid], self.cfg)
                self.record(result)
                failed = result.get("status") == "FAILED"
                failed_in_a_row = failed_in_a_row + 1 if failed else 0
                with self.lock:
                    self.job["done"] += 1
                    self.job["errors"] += int(failed)
                    self.job["last_product"] = self.by_id[pid]["ProductName"]
                    self.job["error"] = result.get("error") if failed else None
                error = str(result.get("error", ""))
                if failed and (failed_in_a_row >= 2 or any(code in error for code in ("401", "403", "429"))):
                    with self.lock:
                        self.job["status"] = "BLOCKED"
                    break
                time.sleep(.4)
            with self.lock:
                if self.job["status"] == "RUNNING":
                    self.job["status"] = "COMPLETED"
                self.job["completed_at"] = now()
        except Exception as error:
            with self.lock:
                self.job["status"] = "BLOCKED"
                self.job["error"] = f"Market refresh failed: {error}"
                self.job["completed_at"] = now()
