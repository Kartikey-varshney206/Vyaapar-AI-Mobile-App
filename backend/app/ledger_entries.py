"""User-stated Ledger receivable drafts.

This module is intentionally separate from the supplied financial datasets.  It
only records explicit statements made by a user/caller as ``PENDING_REVIEW``
drafts; it never verifies a debt or writes invoice/Databricks records.
"""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
import threading
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .transcripts import normalize_transcript


DEFAULT_PATH = Path(__file__).resolve().parents[1] / "state" / "ledger_entries.json"

# The parser accepts deliberately small, explicit vocabularies.  In particular,
# it does not try to infer a person from an arbitrary sentence or infer the
# direction of a transfer from a bare amount.
_NUMBER_WORDS: dict[str, int] = {
    # English
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    # Common Hindi/Hinglish cardinal words.
    "ek": 1,
    "do": 2,
    "teen": 3,
    "tin": 3,
    "char": 4,
    "chaar": 4,
    "paanch": 5,
    "panch": 5,
    "chhe": 6,
    "cheh": 6,
    "chhah": 6,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
    "gyarah": 11,
    "barah": 12,
    "terah": 13,
    "chaudah": 14,
    "pandrah": 15,
    "solah": 16,
    "satrah": 17,
    "atharah": 18,
    "unnis": 19,
    "bees": 20,
    "tees": 30,
    "chalis": 40,
    "pachas": 50,
    "saath": 60,
    "sattar": 70,
    "assi": 80,
    "nabbe": 90,
    # Devanagari forms useful in speech transcripts.
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पाँच": 5,
    "पांच": 5,
    "छह": 6,
    "छः": 6,
    "सात": 7,
    "आठ": 8,
    "नौ": 9,
    "दस": 10,
    "ग्यारह": 11,
    "बारह": 12,
    "तेरह": 13,
    "चौदह": 14,
    "पंद्रह": 15,
    "सोलह": 16,
    "सत्रह": 17,
    "अठारह": 18,
    "उन्नीस": 19,
    "बीस": 20,
    "तीस": 30,
    "चालीस": 40,
    "पचास": 50,
    "साठ": 60,
    "सत्तर": 70,
    "अस्सी": 80,
    "नब्बे": 90,
}
_SCALE_WORDS: dict[str, int] = {
    "hundred": 100,
    "thousand": 1_000,
    "hazaar": 1_000,
    "lakh": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "crore": 10_000_000,
    "करोड़": 10_000_000,
    "करोड़": 10_000_000,
    "सौ": 100,
    "हजार": 1_000,
    "हज़ार": 1_000,
    "लाख": 100_000,
}
_WORD_ALTERNATIVES = sorted(
    {re.escape(word) for word in (*_NUMBER_WORDS.keys(), *_SCALE_WORDS.keys())},
    key=len,
    reverse=True,
)
_WORD_AMOUNT_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(_WORD_ALTERNATIVES) + r")(?:[\s-]+(?:" + "|".join(_WORD_ALTERNATIVES) + r"))* (?!\w)",
    re.IGNORECASE | re.VERBOSE,
)
_NUMERIC_AMOUNT_RE = re.compile(
    r"(?<![\w.])(?:₹|rs\.?|inr)?\s*"
    r"((?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?)(?![\w,]|\.\d)",
    re.IGNORECASE,
)

_CURRENCY_WORDS = r"(?:rupees?|rs\.?|rup(?:aye|ay|ia|ies)|रुपये|रुपए|रुपिया|रुपये)"
_UNSUPPORTED_CURRENCY_RE = re.compile(
    r"(?:[$€£]|\b(?:usd|us\s*dollars?|dollars?|eur|euros?|gbp|pounds?|aed|dirhams?|yen|jpy)\b)",
    re.IGNORECASE,
)
_NEGATIVE_RE = re.compile(
    r"\b(?:not|no|never|doesn['’]?t|didn['’]?t|isn['’]?t|aren['’]?t|nahi|nahin|nhi|mat|minus|negative)\b",
    re.IGNORECASE,
)
_NEGATIVE_AMOUNT_RE = re.compile(r"(?<!\w)-\s*(?:₹|rs\.?|inr)?\s*\d", re.IGNORECASE)
_HYPOTHETICAL_RE = re.compile(
    r"\b(?:if|what\s+if|could|would|might|maybe|perhaps|can|should|suppose|whether|kya|agar|shayad|kitna|how\s+much)\b",
    re.IGNORECASE,
)
_REPAID_RE = re.compile(
    r"\b(?:repaid|paid\s+back|paid|settled|cleared|returned|received|reimburse[sd]?|chuka(?:a|diya|diye)|wapas|bhar\s+diya|payment\s+done)\b",
    re.IGNORECASE,
)
_CORRECTION_RE = re.compile(
    r"\b(?:actually|correction|correct(?:ion)?|instead|rather|meant|sorry|lekin|but)\b",
    re.IGNORECASE,
)
_HINDI_UNCERTAIN_RE = re.compile(r"(?:नहीं|नही|नकारात्मक|अगर|शायद|क्या|लेकिन|बल्कि|चुका|चुकी|चुके|दिया|वापस)")
_QUESTION_START_RE = re.compile(r"^(?:does|do|did|is|are|was|were|has|have|why|when|who|what|how)\s", re.IGNORECASE)
_NON_MONEY_SUFFIX_RE = re.compile(r"^(?:apples?|mangoes?|tomatoes?|items?|units?|kgs?|kilograms?|litres?|liters?|bags?|pieces?|days?|hours?|minutes?)\b", re.IGNORECASE)

# A non-greedy party capture stops at the first explicit direction cue.
_PARTY_FRAGMENT = r"(?P<party>[A-Za-z\u0900-\u097F][A-Za-z\u0900-\u097F .'-]{0,78}?)"
_ENGLISH_DIRECTION_PATTERNS = (
    re.compile(r"^" + _PARTY_FRAGMENT + r"\s+ow(?:es|e)\s+(?:me|us)\b", re.IGNORECASE),
    re.compile(r"^" + _PARTY_FRAGMENT + r"\s+(?:has|have|needs?)\s+to\s+pay\s+(?:me|us)\b", re.IGNORECASE),
    re.compile(r"^" + _PARTY_FRAGMENT + r"\s+(?:must|will)\s+pay\s+(?:me|us)\b", re.IGNORECASE),
    re.compile(r"^" + _PARTY_FRAGMENT + r"\s+is\s+required\s+to\s+pay\s+(?:me|us)\b", re.IGNORECASE),
)
_OWED_BY_RE = re.compile(
    r"^(?:i|we)\s+(?:am|are)\s+owed\b.*?\s+by\s+" + _PARTY_FRAGMENT + r"$",
    re.IGNORECASE,
)
_HINDI_DIRECTION_RE = re.compile(r"^" + _PARTY_FRAGMENT + r"\s+(?P<tail>(?:se|से|mujhe|hume|humein|मुझे|हमें|ke\s+paas|के\s+पास|par|पर)(?=\s).*)$", re.IGNORECASE)

_FORBIDDEN_PARTIES = {
    "i", "me", "my", "mine", "we", "us", "our", "you", "your", "he", "she", "they", "them",
    "main", "mujhe", "mera", "meri", "mere", "hum", "ham", "hume", "humein", "aap", "aapka",
    "someone", "somebody", "anyone", "anybody", "person", "customer", "client", "user", "unknown",
    "says", "said", "thinks", "thought", "told", "believes", "does", "do", "did", "please", "note", "record", "add", "that", "ko", "को",
}


def _clean_text(text: Any) -> Optional[str]:
    if not isinstance(text, str):
        return None
    cleaned = re.sub(r"\s+", " ", text.strip())
    return cleaned or None


def _valid_party(value: str) -> Optional[str]:
    party = re.sub(r"\s+", " ", value.strip(" ,.;:!?-"))
    if not party or len(party) > 80 or re.search(r"\d", party):
        return None
    tokens = re.findall(r"[A-Za-z\u0900-\u097F]+(?:['’-][A-Za-z\u0900-\u097F]+)?", party)
    if not tokens or len(tokens) > 5 or " ".join(tokens).lower() != re.sub(r"\s+", " ", party).lower():
        return None
    if any(token.casefold() in _FORBIDDEN_PARTIES for token in tokens):
        return None
    return party


def _number_word_value(value: str) -> Optional[int]:
    tokens = [token.casefold() for token in re.findall(r"[A-Za-z\u0900-\u097F]+", value)]
    if not tokens:
        return None
    total = 0
    current = 0
    saw_number = False
    previous_base = None
    previous_scale = float("inf")
    for token in tokens:
        if token in _NUMBER_WORDS:
            value = _NUMBER_WORDS[token]
            if previous_base is not None and not (previous_base >= 20 and previous_base % 10 == 0 and 0 < value < 10):
                return None
            current += value
            previous_base = value
            saw_number = True
            continue
        scale = _SCALE_WORDS.get(token)
        if scale is None:
            return None
        if scale >= previous_scale:
            return None
        previous_scale = scale
        previous_base = None
        saw_number = True
        if scale == 100:
            current = max(current, 1) * scale
        else:
            total += max(current, 1) * scale
            current = 0
    result = total + current
    return result if saw_number and result > 0 else None


def _amount_candidates(text: str) -> list[tuple[int, int, float | int]]:
    # Validate whole numeric tokens first; never salvage just the final group
    # of a malformed amount such as 12345,12345.
    for token in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        whole = token.split(".", 1)[0]
        if "," in whole and not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})", whole):
            return []
        if "." in token and len(token.split(".", 1)[1]) > 2:
            return []
    candidates: list[tuple[int, int, float | int]] = []
    for match in _NUMERIC_AMOUNT_RE.finditer(text):
        raw = match.group(1).replace(",", "")
        if "." in raw and len(raw.split(".")[1]) > 2:
            continue
        try:
            value = float(raw)
        except ValueError:
            continue
        if not math.isfinite(value) or value <= 0:
            continue
        candidates.append((match.start(), match.end(), int(value) if value.is_integer() else value))
    for match in _WORD_AMOUNT_RE.finditer(text):
        value = _number_word_value(match.group(0))
        if value is not None and math.isfinite(float(value)):
            candidates.append((match.start(), match.end(), value))

    # A numeric token and a word token may overlap only in malformed mixed
    # expressions.  Keep both in that case so the statement is rejected as
    # ambiguous rather than silently choosing one amount.
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates


def _hindi_direction(tail: str) -> bool:
    lower = tail.casefold()
    # Common Hinglish forms: "X se ... lene hain", "X mujhe ... dena hai",
    # "X ke paas mere ... hain", and "X par mere ... baki hain".
    if re.search(r"^(?:se|से)(?=\s).*?(?:^|\s)(?:lene|lena|लेने|लेना)(?=\s|$)", lower):
        return True
    if re.search(r"^(?:mujhe|hume|humein|मुझे|हमें)(?=\s).*?(?:^|\s)(?:dena|dene|देना|देने)(?=\s|$)", lower):
        return True
    if re.search(r"^(?:ke\s+paas|के\s+पास)(?=\s).*?(?:^|\s)(?:mere|hamare|मेरे|हमारे)(?=\s).*?(?:^|\s)(?:hai|hain|है|हैं)(?=\s|$)", lower):
        return True
    if re.search(r"^(?:par|पर)(?=\s).*?(?:^|\s)(?:mere|hamare|मेरे|हमारे)(?=\s).*?(?:^|\s)(?:baki|baaki|बाकी)(?=\s|$)", lower):
        return True
    return False


def _party_for_statement(text: str) -> Optional[str]:
    for pattern in _ENGLISH_DIRECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            return _valid_party(match.group("party"))

    owed_match = _OWED_BY_RE.search(text.rstrip(" .,;"))
    if owed_match:
        return _valid_party(owed_match.group("party"))

    hindi_match = _HINDI_DIRECTION_RE.search(text)
    if hindi_match and _hindi_direction(hindi_match.group("tail")):
        return _valid_party(hindi_match.group("party"))
    return None


def parse_receivable_statement(text: Any) -> Optional[dict[str, Any]]:
    """Parse one explicit user statement describing money owed to the owner.

    The result is a draft-shaped object, not evidence that a debt exists.  The
    parser intentionally returns ``None`` for questions, hypotheticals,
    negative/repaid statements, corrections, unsupported currencies, unclear
    speakers/direction, or anything with more than one amount.
    """
    statement = _clean_text(text)
    if statement is None:
        return None
    if "?" in statement or _UNSUPPORTED_CURRENCY_RE.search(statement) or _QUESTION_START_RE.search(statement) or _HINDI_UNCERTAIN_RE.search(statement):
        return None
    if _NEGATIVE_RE.search(statement) or _NEGATIVE_AMOUNT_RE.search(statement) or _HYPOTHETICAL_RE.search(statement):
        return None
    if _REPAID_RE.search(statement) or _CORRECTION_RE.search(statement):
        return None

    party = _party_for_statement(statement)
    if party is None:
        return None

    amounts = _amount_candidates(statement)
    if len(amounts) != 1:
        return None
    if _NON_MONEY_SUFFIX_RE.search(statement[amounts[0][1]:].lstrip()):
        return None
    amount = amounts[0][2]
    if isinstance(amount, bool) or not math.isfinite(float(amount)) or not 0 < float(amount) <= 1_000_000_000_000:
        return None
    return {"party": party, "amount": amount, "currency": "INR", "statement": statement}


class LedgerEntries:
    """Thread-safe, atomic persistence for user-stated Ledger drafts."""

    _locks_guard = threading.Lock()
    _locks: dict[str, threading.RLock] = {}

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else DEFAULT_PATH
        self.path = self.path.expanduser().resolve()
        with self._locks_guard:
            self._lock = self._locks.setdefault(str(self.path), threading.RLock())

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Could not read Ledger state: {self.path}") from exc
        if isinstance(value, dict):
            value = value.get("entries", [])
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            raise RuntimeError(f"Invalid Ledger state: {self.path}")
        return [dict(item) for item in value]

    def _write(self, entries: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=str(self.path.parent),
                prefix=f".{self.path.name}.", suffix=".tmp", delete=False,
            ) as handle:
                temporary = Path(handle.name)
                json.dump(entries, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(str(temporary), str(self.path))
        finally:
            if temporary is not None and temporary.exists():
                try:
                    temporary.unlink()
                except OSError:
                    pass

    @staticmethod
    def _copy(entry: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
        return dict(entry) if entry is not None else None

    def capture_statement(
        self, text: Any, source: str = "BOSS_VOICE", source_id: Any = None,
    ) -> dict[str, Any]:
        parsed = parse_receivable_statement(text)
        if parsed is None:
            return {"created": False, "entry": None, "reason": "parser_rejected"}

        normalized_source = str(source).strip() if source is not None else ""
        normalized_source = normalized_source or "BOSS_VOICE"
        normalized_source_id = None if source_id is None else str(source_id).strip() or None
        with self._lock:
            entries = self._read()
            if normalized_source_id is not None:
                existing = next((item for item in entries if item.get("source_id") == normalized_source_id), None)
                if existing is not None:
                    return {"created": False, "entry": self._copy(existing), "reason": "duplicate_source_id"}
            entry = {
                "id": uuid.uuid4().hex,
                "party": parsed["party"],
                "amount": parsed["amount"],
                "currency": parsed["currency"],
                "statement": parsed["statement"],
                "status": "PENDING_REVIEW",
                "source": normalized_source,
                "source_id": normalized_source_id,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            entries.append(entry)
            self._write(entries)
        return {"created": True, "entry": self._copy(entry)}

    def list_entries(self) -> list[dict[str, Any]]:
        with self._lock:
            entries = self._read()
        indexed = list(enumerate(entries))
        indexed.sort(key=lambda item: (str(item[1].get("created_at", "")), item[0]), reverse=True)
        return [dict(entry) for _, entry in indexed]

    def dismiss(self, entry_id: str) -> dict[str, Any]:
        with self._lock:
            entries = self._read()
            for entry in entries:
                if entry.get("id") == entry_id:
                    entry["status"] = "DISMISSED"
                    self._write(entries)
                    return dict(entry)
        raise ValueError(f"Ledger entry not found: {entry_id}")

    @staticmethod
    def _completed(record: Mapping[str, Any]) -> bool:
        statuses = (record.get("status"), record.get("raw_status"))
        return any(str(status).strip().casefold() == "completed" for status in statuses if status is not None)

    @staticmethod
    def _actual_priya(record: Mapping[str, Any]) -> bool:
        explicit = [record.get("agent"), record.get("agent_role"), record.get("agent_name")]
        explicit = [str(value).casefold() for value in explicit if value is not None and str(value).strip()]
        if not explicit:
            # In the existing call format, purpose=LEDGER selects Priya.
            return True
        return any("priya" in value or "ledger" in value for value in explicit)

    def ingest_call(self, record: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Create drafts only from completed, actual Bolna/Priya Ledger calls.

        Turn indexes are zero-based and refer to the normalized transcript
        sequence, making ``<call-id>:<index>`` stable across refresh/webhook
        replays.  Only turns explicitly normalized as ``role == 'user'`` are
        eligible; agent and unknown-speaker text is never attributed to the
        caller.
        """
        if not isinstance(record, Mapping):
            return []
        if str(record.get("purpose", "")).strip().upper() != "LEDGER":
            return []
        if str(record.get("provider", "bolna")).strip().casefold() != "bolna":
            return []
        if not self._completed(record) or not self._actual_priya(record):
            return []
        call_id = record.get("id") or record.get("execution_id")
        if call_id is None or not str(call_id).strip():
            return []

        raw_transcript = record.get("transcript_turns") or record.get("transcript")
        turns = normalize_transcript(raw_transcript)
        created: list[dict[str, Any]] = []
        for index, turn in enumerate(turns):
            if turn.get("role") != "user":
                continue
            result = self.capture_statement(
                turn.get("text"), source="BOLNA_PRIYA", source_id=f"{str(call_id).strip()}:{index}"
            )
            if result["created"] and result["entry"] is not None:
                created.append(result["entry"])
        return created


__all__ = ["LedgerEntries", "parse_receivable_statement"]
