#!/usr/bin/env python3
"""Submit changed URLs to IndexNow (Bing, Seznam, Yandex). The key is public by design (served as /<key>.txt).

URLs come from data/state/indexnow.json (pages whose <lastmod> is today, written by build.py); without it, from the
sitemaps. At most 10,000 URLs per run (the IndexNow request limit)."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
DIST = APP / "dist"
CHANGED = APP / "data/state/indexnow.json"
key = os.environ.get("INDEXNOW_KEY", "")
if not re.fullmatch(r"[a-f0-9]{16,64}", key):
    sys.exit("INDEXNOW_KEY missing")
if CHANGED.exists():
    urls = json.loads(CHANGED.read_text())
else:
    urls = [u for f in sorted(DIST.glob("sitemap-*.xml")) for u in re.findall(r"<loc>([^<]+)</loc>", f.read_text())]
# listings and content first: they lead crawlers to the products
urls = sorted(urls, key=lambda u: ("/produkt/" in u, u))[:10000]
if not urls:
    print("indexnow: nothing changed")
    sys.exit(0)
body = json.dumps({"host": "zviratkum.cz", "key": key, "keyLocation": f"https://zviratkum.cz/{key}.txt", "urlList": urls}).encode()
req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, headers={"Content-Type": "application/json; charset=utf-8"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        print("indexnow", r.status, len(urls))
except urllib.error.HTTPError as e:
    print("indexnow HTTP", e.code)
