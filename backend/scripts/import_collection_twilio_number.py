"""Explicit setup command. Imports a phone number but never places a call."""

import argparse
import getpass
import os
import re
from pathlib import Path

import httpx

URL = "https://api.elevenlabs.io/v1/convai/phone-numbers"
BACKEND = Path(__file__).resolve().parents[1]


def read_settings(path):
    if not path.exists():
        return {}
    return dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()
                if "=" in line and not line.lstrip().startswith("#"))


def store_settings(path, values):
    original = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [line for line in original if line.partition("=")[0].strip() not in values]
    lines.extend(f"{name}={value}" for name, value in values.items())
    temporary = path.with_suffix(".pending")
    try:
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def get_config(name, local, prompt):
    return (os.environ.get(name) or local.get(name) or getpass.getpass(prompt)).strip()


def import_number(client, number, sid, token):
    response = client.get(URL)
    response.raise_for_status()
    matches = [entry for entry in response.json() if entry.get("phone_number") == number]
    if matches:
        if len(matches) != 1 or matches[0].get("provider") != "twilio":
            raise ValueError("The phone number has a conflicting ElevenLabs entry.")
        if matches[0].get("supports_outbound") is False:
            raise ValueError("The existing ElevenLabs phone entry does not support outbound calls.")
        return matches[0].get("phone_number_id")
    response = client.post(URL, json={"provider": "twilio", "phone_number": number,
                                      "label": "Clover Enterprise Collections", "sid": sid, "token": token})
    response.raise_for_status()
    return response.json().get("phone_number_id")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Authorize the import into ElevenLabs and save the local configuration.")
    args = parser.parse_args()
    if not args.apply:
        parser.error("This is a setup command. Rerun with --apply only when ready to configure the provider.")
    path = BACKEND / ".env"
    settings = read_settings(path)
    key = get_config("ELEVENLABS_COLLECTION_API_KEY", settings, "ElevenLabs collection API key: ")
    sid = get_config("CLOVER_TWILIO_ACCOUNT_SID", settings, "Twilio account SID: ")
    token = get_config("CLOVER_TWILIO_AUTH_TOKEN", settings, "Twilio auth token: ")
    number = get_config("CLOVER_TWILIO_PHONE_NUMBER", settings, "Twilio phone number (E.164): ")
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}", sid) or not re.fullmatch(r"\+[1-9][0-9]{7,14}", number):
        parser.error("Use an AC-prefixed Twilio account SID and a valid E.164 number.")
    if not key or not token or any(char in key for char in "\r\n#"):
        parser.error("The ElevenLabs key and Twilio auth token are required.")
    try:
        with httpx.Client(headers={"xi-api-key": key}, timeout=20) as client:
            phone_id = import_number(client, number, sid, token)
    except httpx.HTTPStatusError as error:
        parser.exit(1, f"ElevenLabs phone setup failed (HTTP {error.response.status_code}). Check account access and number ownership.\n")
    except (httpx.HTTPError, TypeError, AttributeError, ValueError) as error:
        parser.exit(1, f"ElevenLabs phone setup could not finish ({type(error).__name__}). Check whether the number was imported before retrying.\n")
    if not isinstance(phone_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", phone_id):
        parser.exit(1, "ElevenLabs did not return a valid phone number ID. Check the provider dashboard.\n")
    store_settings(path, {"ELEVENLABS_COLLECTION_API_KEY": key, "ELEVENLABS_COLLECTION_PHONE_NUMBER_ID": phone_id})
    print("Collection phone setup saved locally. Verify the separate HTTPS collection tools before enabling calls.")


if __name__ == "__main__":
    run()
