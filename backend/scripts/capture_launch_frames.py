"""Capture native launcher frames without activating a microphone or submitting data."""
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADB = r"D:\AndroidStudio\Sdk\platform-tools\adb.exe"
BASE = [ADB, "-s", "ZD222MS68W"]
OUT = ROOT / "docs" / "ui-smoke"
OUT.mkdir(parents=True, exist_ok=True)
ops = subprocess.check_output(BASE + ["shell", "cmd", "appops", "get", "com.vyapaar.ai", "RECORD_AUDIO"]).decode(errors="replace")
if "(running)" in ops:
    raise SystemExit("Microphone is active; do not interrupt the owner's conversation.")
subprocess.run(BASE + ["shell", "am", "start", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", "-n", "com.vyapaar.ai/.MainActivity"], check=True, capture_output=True)
for index, pause in enumerate((.2, .35, .35), start=1):
    time.sleep(pause)
    (OUT / f"v13-launch-{index}.png").write_bytes(subprocess.check_output(BASE + ["exec-out", "screencap", "-p"]))
print("Captured three launcher frames in docs/ui-smoke.")
