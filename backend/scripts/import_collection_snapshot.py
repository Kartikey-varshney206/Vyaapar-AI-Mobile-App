"""Copy the supplied tables byte-for-byte, then validate them. Originals stay untouched."""
import argparse
import json
import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.collection_data import CollectionStore, TABLE_IDS

parser = argparse.ArgumentParser()
parser.add_argument("--source", type=Path)
parser.add_argument("--destination", type=Path, default=BACKEND.parent / "datasets" / "collections" / "snapshot-2025-06-01")
parser.add_argument("--report", type=Path, default=BACKEND.parent / "docs" / "collection-data-validation.json")
args = parser.parse_args()
if args.source:
    args.destination.mkdir(parents=True, exist_ok=True)
    for name in TABLE_IDS:
        source, target = args.source / f"{name}.md", args.destination / f"{name}.md"
        if target.exists() and target.read_bytes() != source.read_bytes():
            raise SystemExit(f"Refusing to overwrite different snapshot: {target}")
        if not target.exists():
            shutil.copy2(source, target)
store = CollectionStore(args.destination)
report = getattr(store, "report", {"valid": False, "errors": [store.error]})
args.report.parent.mkdir(parents=True, exist_ok=True)
args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps({k: v for k, v in report.items() if k != "tables"}, indent=2))
raise SystemExit(1 if store.error else 0)
