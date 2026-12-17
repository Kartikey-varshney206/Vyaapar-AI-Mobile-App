"""Reported statements only. No financial mutations, LLM calls or inferred installments."""
import math
import re
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from .ledger_entries import _amount_candidates, _SCALE_WORDS, _UNSUPPORTED_CURRENCY_RE

IST = ZoneInfo("Asia/Kolkata")
CURRENCY = r"(?:₹|rs\.?|inr|rupees?|rupaye|rupay|रुपये|रुपए|रुपिया)"
SCALES = {**_SCALE_WORDS, "crores": 10000000, "thousands": 1000}
SCALE_RE = "|".join(sorted(map(re.escape, SCALES), key=len, reverse=True))
FUTURE = re.compile(r"\b(?:will\s+pay|(?:can|going\s+to|plan\s+to|planning\s+to)\s+pay|i['’]ll\s+pay|pay\s+you|dunga|doonga|dungi|karunga|karungi)\b|(?:दूंगा|दूँगा|दूंगी|दूँगी|दे\s+दू|करूँगा|करूंगा|चुकाऊंगा)", re.I)
PLAN = re.compile(r"\b(?:instal+ments?|remaining|balance|monthly|next\s+year|years?|months?)\b|(?:किस्त|बाकी|साल|वर्ष|महीने)", re.I)
UNCERTAIN = re.compile(r"\b(?:not|won['’]?t|cannot|can['’]?t|never|might|maybe|if|or|instead|actually|old|previous|last\s+rate|used\s+to)\b|(?:नहीं|नही|शायद|अगर|पुराना|पिछला)|\?", re.I)


def money_hints(text):
    if _UNSUPPORTED_CURRENCY_RE.search(text) or re.search(r"-\s*(?:₹|rs\.?|inr)\s*\d|(?:₹|rs\.?|inr)\s*-\s*\d", text, re.I):
        return []
    for token in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        whole = token.split(".")[0]
        if ("," in whole and not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})", whole)) or ("." in token and len(token.split(".")[1]) > 2):
            return []
    found, occupied = [], []
    for match in re.finditer(r"(?<![\w.])(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d{1,2})?)\s*(" + SCALE_RE + r")(?!\w)", text, re.I):
        value = Decimal(match.group(1).replace(",", "")) * SCALES[match.group(2).casefold()]
        if 0 < value <= Decimal("1000000000000"):
            found.append((match.start(), float(value)))
            occupied.append(match.span())
    for start, end, value in _amount_candidates(text):
        if any(start < b and end > a for a, b in occupied):
            continue
        snippet = text[start:end]
        prefix, suffix = text[max(0, start - 12):start], text[end:]
        monetary = (re.search(CURRENCY, snippet, re.I) or re.search(CURRENCY + r"\s*$", prefix, re.I)
                    or re.match(r"\s*" + CURRENCY + r"(?!\w)", suffix, re.I)
                    or re.search(r"(?<!\w)(?:" + SCALE_RE + r")(?!\w)", snippet, re.I))
        # Scaled quantities are still not money: e.g. "one lakh kg".
        if re.match(r"\s*(?:kgs?|kilograms?|years?|months?|days?|units?|items?|साल|किलो|दिन)(?!\w)", suffix, re.I):
            monetary = False
        if monetary and math.isfinite(float(value)) and 0 < value <= 1e12:
            found.append((start, float(value)))
    return [value for _, value in sorted(found)]


def reference_time(call, turn=None):
    raw = call.get("provider_started_at") or call.get("created_at") or ""
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        moment = moment.replace(tzinfo=IST) if moment.tzinfo is None else moment.astimezone(IST)
        seconds = (turn or {}).get("timestamp_seconds")
        if isinstance(seconds, (float, int)) and math.isfinite(seconds) and 0 <= seconds <= 21600:
            moment += timedelta(seconds=seconds)
        return moment
    except (TypeError, ValueError):
        return None


def date_hints(text, call, turn=None):
    reference = reference_time(call, turn)
    dates = []
    for match in re.finditer(r"(?<!\w)(today|tomorrow|aaj|आज|kal|कल)(?!\w)|(?<!\d)(20\d{2}-\d{2}-\d{2})(?!\d)", text, re.I):
        relative, absolute = match.groups()
        if absolute:
            try:
                dates.append(datetime.fromisoformat(absolute).date().isoformat())
            except ValueError:
                pass
        elif reference:
            dates.append((reference.date() + timedelta(days=int(relative.casefold() in {"tomorrow", "kal", "कल"}))).isoformat())
    return dates


def plans_for_call(call, turns):
    summaries, installments = [], []
    target = call.get("target") or {}
    for index, turn in enumerate(turns):
        text = turn.get("text") or ""
        if turn.get("role") != "user" or not (FUTURE.search(text) or PLAN.search(text)):
            continue
        amounts, dates = money_hints(text), date_hints(text, call, turn)
        uncertain = bool(UNCERTAIN.search(text))
        explicit = bool(FUTURE.search(text)) and not uncertain
        common = {"Call ID": call.get("id", ""), "Customer ID": target.get("customer_id", ""),
                  "Invoice ID": target.get("invoice_id", ""), "Customer Name": target.get("name", ""),
                  "Source": call.get("excel_transcript_source") or call.get("provider", ""),
                  "Verification Status": "customer_report_only", "Raw Customer Statement": text}
        summaries.append({**common, "Event ID": f"transcript:{call.get('id')}:{index}",
                          "Outcome": "TRANSCRIPT_REPORTED_PROMISE" if explicit else "CUSTOMER_PLAN_STATEMENT",
                          "Promised Amount (INR)": amounts[0] if explicit and len(amounts) == 1 else None,
                          "Promised Date": dates[0] if explicit and len(dates) == 1 else "",
                          "Installment Plan": text if PLAN.search(text) else "",
                          "Recorded At": reference_time(call, turn).isoformat() if reference_time(call, turn) else "",
                          "Needs Review": "YES" if uncertain or len(amounts) != 1 or len(dates) != 1 or PLAN.search(text) else "NO"})
        clauses = [s for s in re.split(r"\s+(?:and|aur|और|then)\s+|;|\n|,(?!\d)", text, flags=re.I) if s.strip()]
        for stage, clause in enumerate(clauses, 1):
            values, due = money_hints(clause), date_hints(clause, call, turn)
            if not values and not PLAN.search(clause):
                continue
            installments.append({**common, "Plan Row ID": f"transcript:{call.get('id')}:{index}:{stage}",
                                 "Stage": stage, "Reported Amount (INR)": values[0] if explicit and len(values) == 1 else None,
                                 "Reported Due Date": due[0] if explicit and len(due) == 1 else "",
                                 "Date / Duration Text": clause,
                                 "Needs Review": "YES" if uncertain or len(values) != 1 or len(due) != 1 else "NO",
                                 "Status": "REPORTED — NOT PAYMENT RECEIVED"})
    return summaries, installments


def supplier_quote(text):
    if UNCERTAIN.search(text):
        return None, ""
    values = money_hints(text)
    units = re.findall(CURRENCY + r"\s*(?:\d[\d,]*(?:\.\d{1,2})?\s*)?(?:/|per\s+|प्रति\s+)?(kg|kgs|kilograms?|g|gm|grams?|l|ltr|litres?|liters?|units?|pieces?|pcs|packs?|किलो|किलोग्राम|लीटर|प्रति\s+किलो)(?!\w)", text, re.I)
    if len(values) != 1 or len(units) != 1:
        return None, ""
    return values[0], units[0].casefold()
