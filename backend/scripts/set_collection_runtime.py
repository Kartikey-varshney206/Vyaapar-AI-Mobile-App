"""Disable only Collection calling; keep LAN APIs and credentials unchanged."""
import argparse
import sys
from pathlib import Path

backend = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend))
from app.collection_connectivity import write_runtime

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="")
parser.add_argument("--disable", action="store_true", required=True)
args = parser.parse_args()
write_runtime(backend / "state", args.url, False, "Collection tunnel stopped or URL refresh in progress")
