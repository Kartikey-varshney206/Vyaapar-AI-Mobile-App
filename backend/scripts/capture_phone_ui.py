"""Read-only UI capture: does not tap a microphone, submit calls or change settings."""
import argparse
import subprocess
import time
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = Path(__file__).resolve().parents[2]
ADB = r'D:\AndroidStudio\Sdk\platform-tools\adb.exe'
SERIAL = 'ZD222MS68W'
p = argparse.ArgumentParser()
p.add_argument('name')
a = p.parse_args()
name = ''.join(c for c in a.name if c.isalnum() or c in '-_')
out = ROOT / 'docs' / 'ui-smoke'
out.mkdir(parents=True, exist_ok=True)
subprocess.run([ADB, '-s', SERIAL, 'shell', 'uiautomator', 'dump', '/sdcard/vyapaar-ui-smoke.xml'], check=True, capture_output=True)
xml = subprocess.check_output([ADB, '-s', SERIAL, 'shell', 'cat', '/sdcard/vyapaar-ui-smoke.xml'])
(out / f'{name}.xml').write_bytes(xml)
image = subprocess.check_output([ADB, '-s', SERIAL, 'exec-out', 'screencap', '-p'])
(out / f'{name}.png').write_bytes(image)
for node in ET.fromstring(xml).iter('node'):
    text = node.get('text') or node.get('content-desc')
    if text:
        print(text[:180], '|', node.get('bounds'), '| clickable:', node.get('clickable'), '| enabled:', node.get('enabled'))
print('Screenshot:', out / f'{name}.png')
