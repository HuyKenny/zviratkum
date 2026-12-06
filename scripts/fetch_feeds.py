#!/usr/bin/env python3
"""Import offers from the shops' own XML feeds (eHub campaigns, AffiliatePort offers) into data/raw/<shop>.json.gz.

    python3 scripts/fetch_feeds.py --dry-run     # plan, no network
    python3 scripts/fetch_feeds.py               # every enabled shop with network "ehub" in data/shops.json
    python3 scripts/fetch_feeds.py krmeni baron  # only these shop ids

Env: FEEDS_JSON = {"<feed_key>": "<url>"} (GitHub secret; locally ~/ai/credentials/.zviratkum-feeds.json).
Feed URLs carry tokens and this repo and its Actions logs are PUBLIC: every URL is masked first, logs show shop ids,
counts and exception class names only. Safety (docs/operations.md): one instance (lock), per-feed byte cap and timeout,
global time budget, a shop file is replaced only after its whole feed parsed and the result did not shrink below
shrink_guard - otherwise the previous file stays and its offers age into "stale".
"""
import argparse
import concurrent.futures as cf
import fcntl
import gzip
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import feeds as F, settings  # noqa: E402

RAW = APP / "data/raw"
STATE = APP / "data/state"
UA = "Mozilla/5.0 (compatible; ZviratkumFeed/1.0; +https://zviratkum.cz/obchody/)"
LOCAL_FEEDS = Path(os.environ.get("ZV_FEEDS_FILE", "/home/kenny/ai/credentials/.zviratkum-feeds.json"))


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def feed_map():
    raw = os.environ.get("FEEDS_JSON")
    if not raw and not os.environ.get("GITHUB_ACTIONS") and LOCAL_FEEDS.exists():
        raw = LOCAL_FEEDS.read_text()
    try:
        feeds = json.loads(raw or "{}")
    except ValueError:
        sys.exit("FEEDS_JSON is not valid JSON")
    if os.environ.get("GITHUB_ACTIONS"):
        for u in feeds.values():          # GitHub masks a secret only as a whole string
            print(f"::add-mask::{u}", flush=True)
            for part in re.findall(r"[A-Za-z0-9_\-]{16,}", u):
                print(f"::add-mask::{part}", flush=True)
    return feeds


def download(url, max_bytes, timeout):
    f = tempfile.TemporaryFile(dir=RAW)        # on disk next to the data: /tmp can be a small RAM disk
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/xml,text/xml,*/*"})
    got = 0
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=60) as r:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            got += len(chunk)
            if got > max_bytes:
                raise OverflowError("feed larger than max_feed_bytes")
            if time.time() - t0 > timeout:
                raise TimeoutError("feed download took longer than max_feed_seconds")
            f.write(chunk)
    f.seek(0)
    return f


def parse_shop(shop, fileobj, cap, now_iso):
    offers, rejected = {}, {}
    for kind, d in F.iter_items(fileobj):
        o, why = F.normalize_feed(kind, d, shop, now_iso)
        if not o:
            rejected[why] = rejected.get(why, 0) + 1
            continue
        if not settings.path_ok(shop, o["cat"]) or (shop.get("title_exclude") and re.search(shop["title_exclude"], o["t"])):
            rejected["category"] = rejected.get("category", 0) + 1
            continue
        offers.setdefault(o["oid"], o)
    got = list(offers.values())
    if len(got) > cap:            # keep what can be compared and bought: in stock, with a GTIN, with a picture
        got.sort(key=lambda o: (o["av"] != "in_stock", not o["gtin"], not o["img"], o["oid"]))
        rejected["over_cap"] = len(got) - cap
        got = got[:cap]
    return got, rejected


def previous_count(shop_id):
    p = RAW / f"{shop_id}.json.gz"
    try:
        return len(json.loads(gzip.decompress(p.read_bytes()))["offers"]) if p.exists() else 0
    except Exception:
        return 0


def write_atomic(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()))
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("shops", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    limits = settings.limits()
    shops = settings.shops(a.shops, network=("ehub", "affiliateport"))
    if len(shops) > limits["max_feed_shops"]:
        sys.exit(f"{len(shops)} feed shops > max_feed_shops {limits['max_feed_shops']}")
    log(f"plan: {len(shops)} feed shops, <= {limits['max_offers_per_feed_shop']} offers/shop, <= {limits['max_feed_bytes'] // 1_000_000} MB/feed, "
        f"<= {limits['max_feed_seconds']} s in total")
    if a.dry_run:
        for s in shops:
            log(f"  would read {s['id']} ({s['feed_key']}, {s['network']} {s.get('a_bid') or s.get('offer')})")
        return 0
    feeds = feed_map()
    RAW.mkdir(parents=True, exist_ok=True)
    STATE.mkdir(parents=True, exist_ok=True)
    with open(RAW / ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("another import is running")
        return run(shops, feeds, limits)


def run(shops, feeds, limits):
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    started = time.time()
    report = {"started": now_iso, "shops": {}}
    todo = [s for s in shops if feeds.get(s["feed_key"])]
    for s in shops:
        if s not in todo:
            report["shops"][s["id"]] = {"status": "kept_previous:no_feed_url", "offers": previous_count(s["id"])}
            log(f"{s['id']}: feed URL missing - previous data stays")

    def fetch(shop):
        """Download and parse one feed in the same worker, so at most a few temp files exist at a time."""
        t0 = time.time()
        if time.time() - started > limits["max_feed_seconds"]:
            return shop, None, None, "time_budget", 0
        try:
            f = download(feeds[shop["feed_key"]], limits["max_feed_bytes"], limits["max_feed_seconds"])
        except Exception as e:                 # class name only: messages can contain the URL
            return shop, None, None, type(e).__name__ + (f" {e.code}" if hasattr(e, "code") else ""), time.time() - t0
        try:
            got, rejected = parse_shop(shop, f, limits["max_offers_per_feed_shop"], now_iso)
            return shop, got, rejected, None, time.time() - t0
        except Exception as e:
            return shop, None, None, "parse:" + type(e).__name__, time.time() - t0
        finally:
            f.close()

    with cf.ThreadPoolExecutor(3) as ex:
        for fut in cf.as_completed([ex.submit(fetch, s) for s in todo]):
            shop, got, rejected, err, secs = fut.result()
            r = {"status": "failed", "offers": 0, "seconds": round(secs, 1)}
            report["shops"][shop["id"]] = r
            if err:
                r["status"] = f"kept_previous:{err}"
                log(f"{shop['id']}: {err} - previous data stays")
                continue
            prev = previous_count(shop["id"])
            r.update(rejected=rejected, offers=len(got))
            if not got:
                r["status"] = "kept_previous:empty"
            elif prev and len(got) < prev * limits["shrink_guard"]:
                r["status"] = f"kept_previous:shrunk {len(got)}<{prev}"
            else:
                write_atomic(RAW / f"{shop['id']}.json.gz", {"shop": shop["id"], "fetched_at": now_iso, "complete": True,
                                                              "count": len(got), "offers": got})
                r["status"] = "ok"
            log(f"{shop['id']}: {r['status']} ({len(got)} offers, {r['seconds']} s)")
    report["seconds"] = round(time.time() - started, 1)
    (STATE / "feed-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    ok = [s for s, r in report["shops"].items() if r["status"] == "ok"]
    log(f"feeds ok: {len(ok)}/{len(shops)} in {report['seconds']} s")
    return 0 if ok or not shops else 3


if __name__ == "__main__":
    sys.exit(main())
