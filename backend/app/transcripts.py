"""Transcript normalization for call records.

The providers do not expose one stable transcript shape: ElevenLabs returns a
list of turn objects while Bolna commonly returns text (and some integrations
return JSON encoded versions of either).  This module deliberately does not
interpret, correct, or enrich spoken text.  It only identifies explicit
speaker/role labels and copies provider timestamps when they are available.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, Optional


_ROLE_ALIASES = {
    "agent": "agent",
    "assistant": "agent",
    "bot": "agent",
    "operator": "agent",
    "representative": "agent",
    "representative agent": "agent",
    "ai": "agent",
    "user": "user",
    "caller": "user",
    "customer": "user",
    "client": "user",
    "human": "user",
}

# These are intentionally limited to text-bearing fields.  A provider's
# ``name`` or ``label`` is a speaker label, not spoken text.
_TEXT_KEYS = ("text", "message", "content", "transcript", "utterance", "value")
_ROLE_KEYS = ("role", "speaker_role", "participant_role", "author_role", "type", "author")
_SPEAKER_KEYS = ("speaker", "speaker_label", "speaker_name", "participant", "participant_name", "display_name")
_TIMESTAMP_KEYS = (
    "timestamp_seconds",
    "time_in_call_secs",
    "time_in_call_seconds",
    "start_time_seconds",
    "start_seconds",
    "offset_seconds",
    "timestamp",
    "start_time",
    "start",
    "offset",
)
_CONTAINER_KEYS = ("transcript_turns", "turns", "messages", "transcript", "conversation")


def _role(value: Any) -> str:
    if value is None:
        return "unknown"
    text = str(value).strip().lower().replace("_", " ").replace("-", " ")
    return _ROLE_ALIASES.get(text, "unknown")


def _text(value: Any) -> Optional[str]:
    if value is None or isinstance(value, (Mapping, list, tuple)):
        return None
    # Do not normalize punctuation, whitespace inside the utterance, Hindi,
    # currency, identifiers, or references.  Only use strip to reject blanks.
    result = value if isinstance(value, str) else str(value)
    return result if result.strip() else None


def _speaker(item: Mapping[str, Any]) -> Optional[str]:
    for key in _SPEAKER_KEYS:
        value = item.get(key)
        if value is not None and not isinstance(value, (Mapping, list, tuple)):
            value = str(value).strip()
            if value:
                return value
    return None


def _number_seconds(value: Any) -> Optional[float | int]:
    """Return a provider-supplied numeric/timecode value, never a made-up one."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Mapping):
        for key in ("seconds", "value", "offset_seconds"):
            if key in value:
                return _number_seconds(value[key])
        return None
    if isinstance(value, (int, float)):
        return value
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate:
        return None
    # Accept a simple provider timecode (MM:SS or HH:MM:SS), which is an
    # actual timestamp, but do not parse dates or otherwise infer a timestamp.
    if re.fullmatch(r"\d{1,3}:\d{2}(?:\.\d+)?", candidate):
        minutes, seconds = candidate.split(":", 1)
        return int(minutes) * 60 + float(seconds)
    if re.fullmatch(r"\d{1,3}:\d{2}:\d{2}(?:\.\d+)?", candidate):
        hours, minutes, seconds = candidate.split(":", 2)
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    try:
        number = float(candidate)
    except ValueError:
        return None
    return int(number) if number.is_integer() else number


def _timestamp(item: Mapping[str, Any]) -> Optional[float | int]:
    for key in _TIMESTAMP_KEYS:
        if key not in item:
            continue
        value = _number_seconds(item[key])
        if value is not None:
            # Explicit millisecond fields are converted to seconds; this is a
            # unit conversion of provider metadata, not timestamp invention.
            if key.endswith("_ms"):
                value = value / 1000
            return value
    # Some providers nest the start marker.
    for key in ("timing", "metadata"):
        nested = item.get(key)
        if isinstance(nested, Mapping):
            value = _timestamp(nested)
            if value is not None:
                return value
    return None


def _turn_from_mapping(item: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    text_value = next((item[key] for key in _TEXT_KEYS if key in item), None)
    text = _text(text_value)
    if text is None:
        return None

    role_value = next((item[key] for key in _ROLE_KEYS if key in item), None)
    speaker = _speaker(item)
    role = _role(role_value)
    # A provider may use speaker="agent" instead of role="agent".  Only map
    # recognized role words; a real person's name remains unknown.
    if role == "unknown" and speaker is not None:
        role = _role(speaker)

    turn: dict[str, Any] = {"role": role}
    if speaker is not None:
        turn["speaker"] = speaker
    turn["text"] = text
    timestamp = _timestamp(item)
    if timestamp is not None:
        turn["timestamp_seconds"] = timestamp
    return turn


def _plain_lines(value: str) -> list[dict[str, Any]]:
    """Parse explicit role/speaker prefixes without assigning unknown text."""
    if not value.strip():
        return []

    # A short prefix before ':' is an explicit label.  This supports Agent,
    # User, Customer, named participants, and unknown labels without inventing
    # a speaker for ordinary unlabelled prose.
    labelled = re.compile(r"^\s*([^:\n]{1,80}?)\s*:\s?(.*)$")
    turns: list[dict[str, Any]] = []
    pending: Optional[dict[str, Any]] = None
    pending_labelled = False

    for line in value.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        match = labelled.match(content)
        if match and match.group(1).strip() and not match.group(1).strip().endswith((".", "?", "!")):
            if pending is not None:
                turns.append(pending)
            label, spoken = match.group(1).strip(), match.group(2)
            pending = {"role": _role(label), "speaker": label, "text": spoken}
            pending_labelled = True
            if not spoken.strip():
                # Keep the explicit turn open so its following lines remain
                # part of it, while avoiding an empty turn in the result.
                pending["text"] = ""
            continue

        if pending is not None and pending_labelled:
            # A continuation after an explicit label belongs to that explicit
            # turn; it is not attributed to an invented speaker.
            pending["text"] += ("\n" if pending["text"] else "") + content
        else:
            if pending is not None:
                turns.append(pending)
            pending = {"role": "unknown", "text": content}
            pending_labelled = False

    if pending is not None:
        turns.append(pending)

    result = []
    for turn in turns:
        if not turn["text"].strip():
            continue
        result.append(turn)
    return result


def _normalize(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []

    if isinstance(value, str):
        candidate = value.strip()
        if candidate:
            try:
                decoded = json.loads(candidate)
            except (TypeError, ValueError, json.JSONDecodeError):
                decoded = None
            if decoded is not None and decoded is not value:
                # A JSON string containing a plain string should still be
                # treated as plain text, not recursively reparsed forever.
                if not isinstance(decoded, str) or decoded != value:
                    return _normalize(decoded)
        return _plain_lines(value)

    if isinstance(value, Mapping):
        turn = _turn_from_mapping(value)
        if turn is not None:
            return [turn]
        for key in _CONTAINER_KEYS:
            if key in value:
                return _normalize(value[key])
        # A compact object may use role names as keys: {"agent": "..."}.
        role_turns: list[dict[str, Any]] = []
        for key, item in value.items():
            role = _role(key)
            if role != "unknown":
                text = _text(item)
                if text is not None:
                    role_turns.append({"role": role, "speaker": str(key), "text": text})
        return role_turns

    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        result: list[dict[str, Any]] = []
        for item in value:
            if isinstance(item, Mapping):
                turn = _turn_from_mapping(item)
                if turn is not None:
                    result.append(turn)
                else:
                    result.extend(_normalize(item))
            else:
                result.extend(_normalize(item))
        return result

    text = _text(value)
    return _plain_lines(text) if text is not None else []


def normalize_transcript(value: Any) -> list[dict[str, Any]]:
    """Normalize a provider transcript to ``role/speaker/text/timestamp_seconds`` turns.

    ``speaker`` and ``timestamp_seconds`` are omitted unless explicitly
    supplied (or an explicit plain-text label is present).  The returned list
    and dictionaries are new objects and can safely be attached to a response.
    """
    return _normalize(value)


def readable_transcript(turns: Sequence[Mapping[str, Any]]) -> str:
    """Render normalized turns for a human-readable transcript panel."""
    lines: list[str] = []
    for turn in turns:
        text = _text(turn.get("text"))
        if text is None:
            continue
        speaker = turn.get("speaker")
        if speaker:
            prefix = str(speaker)
        else:
            role = turn.get("role")
            prefix = "Agent" if role == "agent" else "User" if role == "user" else None
        lines.append(f"{prefix}: {text}" if prefix else text)
    return "\n".join(lines)


def call_view(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a response copy with transcript metadata and readable text.

    The stored raw ``transcript`` value is never modified.  If an adapter has
    already retained structured ``transcript_turns`` (for example, the live
    ElevenLabs refresh), those turns are preferred so provider timestamps are
    not lost by reparsing its flattened transcript string.
    """
    result = dict(record)
    existing = record.get("transcript_turns")
    source = existing if isinstance(existing, list) and existing else record.get("transcript")
    turns = normalize_transcript(source)
    result["transcript_turns"] = turns
    result["transcript_text"] = readable_transcript(turns)
    return result


__all__ = ["call_view", "normalize_transcript", "readable_transcript"]
