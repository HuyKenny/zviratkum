#!/usr/bin/env python3
"""Submit the sitemap URLs to IndexNow (Bing, Seznam, Yandex). The key is public by design (served as /<key>.txt)."""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist"
key = os.environ.get("INDEXNOW_KEY", "")
if not re.fullmatch(r"[a-f0-9]{16,64}", key):
    sys.exit("INDEXNOW_KEY missing")
urls = re.findall(r"<loc>([^<]+)</loc>", (DIST / "sitemap.xml").read_text())[:10000]
body = json.dumps({"host": "zviratkum.cz", "key": key, "keyLocation": f"https://zviratkum.cz/{key}.txt", "urlList": urls}).encode()
req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, headers={"Content-Type": "application/json; charset=utf-8"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        print("indexnow", r.status, len(urls))
except urllib.error.HTTPError as e:
    print("indexnow HTTP", e.code)
