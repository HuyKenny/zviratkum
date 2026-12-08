#!/usr/bin/env python3
"""Import offers from the shops' own feeds (eHub campaigns, AffiliatePort offers, Dognet shops, Tradedoubler product
feeds) into data/raw/<shop>.json.gz.

    python3 scripts/fetch_feeds.py --dry-run     # plan, no network
    python3 scripts/fetch_feeds.py               # every enabled feed shop (settings.FEED_NETWORKS) in data/shops.json
    python3 scripts/fetch_feeds.py krmeni baron  # only these shop ids

Env: FEEDS_JSON = {"<feed_key>": "<url>"} (GitHub secret; locally ~/ai/credentials/.zviratkum-feeds.json). A Tradedoubler
key holds the products API URL "https://api.tradedoubler.com/1.0/products.json;fid=<fid>?token=<token>"; the API answers at
most offset + pageSize <= 1000 per query, so the feed is read in price bands of <= 1000 products.
Feed URLs carry tokens and this repo and its Actions logs are PUBLIC: every URL is masked first, logs show shop ids,
counts and exception class names only. Safety (docs/operations.md): one instance (lock), per-feed byte cap and timeout,
global time budget, a shop file is replaced only after its whole feed parsed and the result did not shrink below
shrink_guard - otherwise the previous file stays and its offers age into "stale".
"""
import argparse
import concurrent.futures as cf
import csv
import fcntl
import gzip
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from urllib.parse import unquote
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import feeds as F, settings, units  # noqa: E402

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


_AW_ID = re.compile(r"pclick\.php\?p=(\d+)")
_BUNDLE = re.compile(r"(?i)výhodn\w* balení|zdarma|\+|\bsad[ay]\b|\bmix\b|\bset\b|zkušební|dárk|kombi|balíček")


def awin_eans(fileobj):
    """Awin product feed (gzip CSV with aw_product_id + ean) -> {aw_product_id: GTIN}. Only used to add EANs to a shop
    whose own feed lacks them; prices and links never come from here."""
    out = {}
    with gzip.open(fileobj) as gz:
        for row in csv.DictReader(io.TextIOWrapper(gz, encoding="utf-8", newline="")):
            g = units.valid_gtin(row.get("ean") or row.get("product_GTIN"))
            if g and (row.get("aw_product_id") or "").isdigit():
                out.setdefault(row["aw_product_id"], g)
    return out


def add_eans(offers, eans):
    """Zoohit: its AffiliatePort feed links are Awin clicks (pclick.php?p=<aw_product_id>), the Awin feed has the EAN."""
    added = 0
    for o in offers:
        # The Awin EAN is often the single unit's: a bundle or a pack without a stated size would be merged with the
        # single item and compared at a wrong price. Only an explicit size lets the catalogue split packs safely.
        if o["gtin"] or _BUNDLE.search(o["t"]) or not units.parse_size(o["t"]):
            continue
        m = _AW_ID.search(unquote(unquote(o["go"])))
        g = eans.get(m.group(1)) if m else None
        if g:
            o["gtin"] = g
            o["h"] = F.offer_hash(o)
            added += 1
    return added


TD_WINDOW = 1000


def td_query(base, page, size, lo, hi, max_bytes):
    """One products API call; the token stays inside the URL and never reaches a log line."""
    if ";fid=" not in base or not base.startswith("https://api.tradedoubler.com/"):
        raise ValueError("Tradedoubler feed URL must be the products.json;fid=... API URL")
    url = base.replace(";fid=", f";page={page};pageSize={size};minPrice={lo};maxPrice={hi};fid=", 1)
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                body = r.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise OverflowError("Tradedoubler page larger than max_feed_bytes")
            return json.loads(body)
        except OverflowError:
            raise
        except Exception as e:                 # noqa: BLE001 - retried, then re-raised (class name only is logged)
            last = e
            time.sleep(3 * (attempt + 1))
    raise last


def td_items(base, limits, deadline, stats):
    """Every product of a Tradedoubler feed as ("td", fields): split the price range until each band holds <= TD_WINDOW
    products; a 1 CZK band with more keeps its first window (counted in stats["td_window_cut"])."""
    def bands(lo, hi):
        if time.time() > deadline:
            raise TimeoutError("feed download took longer than max_feed_seconds")
        total = (td_query(base, 1, 1, lo, hi, limits["max_feed_bytes"]).get("productHeader") or {}).get("totalHits", 0)
        if not total:
            return
        if total <= TD_WINDOW or hi - lo <= 1:
            if total > TD_WINDOW:
                stats["td_window_cut"] = stats.get("td_window_cut", 0) + total - TD_WINDOW
            yield lo, hi
            return
        mid = (lo + hi) // 2
        yield from bands(lo, mid)
        yield from bands(mid + 1, hi)

    size = 500
    for lo, hi in bands(0, 1_000_000):
        for page in range(1, TD_WINDOW // size + 1):
            if time.time() > deadline:
                raise TimeoutError("feed download took longer than max_feed_seconds")
            prods = td_query(base, page, size, lo, hi, limits["max_feed_bytes"]).get("products") or []
            for p in prods:
                if isinstance(p, dict):
                    yield "td", F.td_fields(p)
            if len(prods) < size:
                break


def parse_shop(shop, items, cap, now_iso):
    """items: (kind, fields) pairs - F.iter_items(<xml file>) or td_items(...)."""
    offers, rejected = {}, {}
    if hasattr(items, "read"):
        items = F.iter_items(items)
    for kind, d in items:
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
    shops = settings.shops(a.shops, network=settings.FEED_NETWORKS)
    if len(shops) > limits["max_feed_shops"]:
        sys.exit(f"{len(shops)} feed shops > max_feed_shops {limits['max_feed_shops']}")
    log(f"plan: {len(shops)} feed shops, <= {limits['max_offers_per_feed_shop']} offers/shop, <= {limits['max_feed_bytes'] // 1_000_000} MB/feed, "
        f"<= {limits['max_feed_seconds']} s in total")
    if a.dry_run:
        for s in shops:
            log(f"  would read {s['id']} ({s['feed_key']}, {s['network']} {s.get('a_bid') or s.get('offer') or s.get('program') or ''})")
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
        if shop["network"] == "tradedoubler":
            stats = {}
            try:
                items = list(td_items(feeds[shop["feed_key"]], limits, started + limits["max_feed_seconds"], stats))
                got, rejected = parse_shop(shop, items, limits["max_offers_per_feed_shop"], now_iso)
            except Exception as e:             # class name only: messages can contain the URL
                return shop, None, None, type(e).__name__ + (f" {e.code}" if hasattr(e, "code") else ""), time.time() - t0
            rejected.update(stats)
            return shop, got, rejected, None, time.time() - t0
        try:
            f = download(feeds[shop["feed_key"]], limits["max_feed_bytes"], limits["max_feed_seconds"])
        except Exception as e:                 # class name only: messages can contain the URL
            return shop, None, None, type(e).__name__ + (f" {e.code}" if hasattr(e, "code") else ""), time.time() - t0
        try:
            got, rejected = parse_shop(shop, f, limits["max_offers_per_feed_shop"], now_iso)
            eans = {}
            for k in shop.get("ean_feed_keys") or []:      # optional; a failed EAN feed only means fewer matches
                if feeds.get(k):
                    try:
                        with download(feeds[k], limits["max_feed_bytes"], limits["max_feed_seconds"]) as ef:
                            for aw_id, g in awin_eans(ef).items():
                                eans.setdefault(aw_id, g)
                    except Exception as e:
                        rejected["ean_feed_failed"] = type(e).__name__
            if eans:
                rejected["ean_added"] = add_eans(got, eans)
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
