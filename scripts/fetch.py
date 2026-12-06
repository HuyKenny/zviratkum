#!/usr/bin/env python3
"""Import pet-supply offers from our approved CJ partners into data/raw/<shop>.json.gz (sanitised offers only).

    python3 scripts/fetch.py --dry-run          # plan + budget, no network
    python3 scripts/fetch.py                    # all enabled shops in data/shops.json
    python3 scripts/fetch.py superzoo reedog    # only these shop ids

Pilot scope (deliberate): per shop, CJ `shoppingProducts` keyword queries from data/keywords.json (dogs and cats first),
one page each, capped by config/limits.json. This is NOT the whole CJ catalogue.

Safety (docs/operations.md):
- one instance at a time (lock file), global + per-shop time budget, API call budget, retries with backoff (403/429)
- a shop's file is replaced only after ALL its queries succeeded and the result did not shrink below shrink_guard;
  otherwise the previous file stays (its offers then age into "stale" by their fetch time)
- only shops on the allowlist that partners.py verified as joined + active (when data/state/partners.json exists)
- logs show shop ids, counts and error classes only - this repo and its Actions logs are PUBLIC
Env: CJ_API_KEY (secret), CJ_CID, CJ_PID.
"""
import argparse
import fcntl
import gzip
import json
import os
import signal
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import cj, offers as OF, settings  # noqa: E402

RAW = APP / "data/raw"
TRANSPORT = cj.urllib_transport      # replaced by tests with a fake CJ
SLEEP = time.sleep
STATE = APP / "data/state"
FIELDS = ("id brand title gtin mpn link imageLink productType availability condition price{ amount currency } "
          "salePrice{ amount currency } shipping{ price{ amount currency } } unitPricingMeasure lastUpdated description "
          'linkCode(pid:"%s"){ clickUrl }')


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def gql_str(s):
    return json.dumps(str(s), ensure_ascii=False)


def verified_shops(shops, pid=None):
    """Drop shops partners.py found not joined / not active. Without a report (first run) the allowlist stands."""
    p = STATE / "partners.json"
    if not p.exists():
        return shops, {}
    try:
        rep = json.loads(p.read_text())
    except (ValueError, OSError):
        sys.exit("partner verification report unreadable")
    identity = rep.get("pid") or {}
    if not identity.get("ok") or str(identity.get("id", "")) != str(pid or settings.EXPECTED_PID):
        sys.exit("partner report has no verified website PID")
    ok = {a for a, v in rep.get("advertisers", {}).items() if v.get("joined") and v.get("active")}
    out, skipped = [], {}
    for s in shops:
        if s["advertiser"] in ok:
            out.append(s)
        else:
            skipped[s["id"]] = "not verified as joined+active"
    return out, skipped


def previous_count(shop_id):
    p = RAW / f"{shop_id}.json.gz"
    if not p.exists():
        return 0
    try:
        return len(json.loads(gzip.decompress(p.read_bytes()))["offers"])
    except Exception:
        return 0


def write_atomic(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()))
    os.replace(tmp, path)


class ShopTimeout(Exception):
    pass


def _alarm(signum, frame):
    raise ShopTimeout()


def fetch_shop(client, shop, keywords, limits, cid, pid, now_iso):
    """Fetch every configured keyword, then sample unique offers fairly across its result buckets.

    A full early bucket must not consume the shop cap before later equipment queries run. The caller only
    commits after this function returns, so a failed late query still preserves the previous shop cache.
    """
    per_kw = min(int(keywords.get("per_keyword", 100)), 1000)
    candidates, rejected, buckets = {}, {}, deque()
    cap = limits["max_offers_per_partner"]
    for kw in keywords["keywords"]:
        q = ('{ shoppingProducts(companyId:%s, partnerIds:[%s], currency:"CZK", keywords:[%s], limit:%d){ resultList{ %s } } }'
             % (gql_str(cid), gql_str(shop["advertiser"]), gql_str(kw), per_kw, FIELDS % pid))
        data = client.gql(q)
        bucket = {}
        for p in (data.get("shoppingProducts") or {}).get("resultList") or []:
            o, why = OF.normalize_cj(p, shop, pid, now_iso)
            if not o:
                rejected[why] = rejected.get(why, 0) + 1
                continue
            if not settings.path_ok(shop, o["cat"]):
                rejected["category"] = rejected.get("category", 0) + 1
                continue
            candidates.setdefault(o["oid"], o)
            bucket.setdefault(o["oid"], None)
        if bucket:
            buckets.append(deque(bucket))
        client.sleep(0.6)
    got = {}
    while buckets and len(got) < cap:
        bucket = buckets.popleft()
        while bucket:
            oid = bucket.popleft()
            if oid not in got:
                got[oid] = candidates[oid]
                break
        if bucket:
            buckets.append(bucket)
    return list(got.values()), rejected


FOOD_HINT = ("granul", "krmiv", "kapsič", "konzerv", "paštik", "vaničk", "pamls", "stelivo")


def gtin_pass(client, shops, results, limits, cid, pid, now_iso):
    """Second, bounded pass: for food/litter GTINs seen in only one shop, ask CJ for the same GTIN at our OTHER
    allowlisted partners (one query per GTIN, joined partners only). Without it a keyword sample rarely puts the same
    product in two shops, and there is nothing to compare. Capped by max_gtin_queries."""
    by_adv = {s["advertiser"]: s for s in shops}
    seen = {}
    for sid, offs in results.items():
        for o in offs:
            if o["gtin"] and any(h in o["t"].lower() for h in FOOD_HINT):
                seen.setdefault(o["gtin"], set()).add(sid)
    todo = [g for g, ss in seen.items() if len(ss) == 1][: limits["max_gtin_queries"]]
    added = 0
    fields = "advertiserId " + FIELDS % pid
    for g in todo:
        q = ('{ shoppingProducts(companyId:%s, gtin:%s, currency:"CZK", partnerStatus:JOINED, limit:20){ resultList{ %s } } }'
             % (gql_str(cid), gql_str(g.lstrip("0")), fields))
        try:
            data = client.gql(q)
        except cj.ApiError:
            continue
        for p in (data.get("shoppingProducts") or {}).get("resultList") or []:
            shop = by_adv.get(str(p.get("advertiserId")))
            if not shop or shop["id"] not in results or len(results[shop["id"]]) >= limits["max_offers_per_partner"]:
                continue
            o, why = OF.normalize_cj(p, shop, pid, now_iso)
            if not o or not settings.path_ok(shop, o["cat"]) or o["gtin"] != g:
                continue
            if all(x["oid"] != o["oid"] for x in results[shop["id"]]):
                results[shop["id"]].append(o)
                added += 1
        client.sleep(0.4)
    return {"queried": len(todo), "offers_added": added}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("shops", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    limits = settings.limits()
    shops = settings.shops(a.shops)
    keywords = settings.keywords()
    if len(shops) > limits["max_partners"]:
        sys.exit(f"{len(shops)} shops > max_partners {limits['max_partners']}")
    est = len(shops) * len(keywords["keywords"]) + limits["max_gtin_queries"]
    log(f"plan: {len(shops)} shops x {len(keywords['keywords'])} queries + <= {limits['max_gtin_queries']} GTIN queries = {est} API calls (budget {limits['max_api_calls']}), "
        f"<= {limits['max_offers_per_partner']} offers/shop, <= {limits['max_import_seconds']} s")
    if est > limits["max_api_calls"]:
        sys.exit("plan exceeds max_api_calls - lower keywords or shops")
    if a.dry_run:
        for s in shops:
            log(f"  would fetch {s['id']} (advertiser {s['advertiser']})")
        return 0
    if not os.environ.get("GITHUB_ACTIONS"):
        settings.load_local_env()
    if not os.environ.get("CJ_API_KEY"):
        sys.exit("CJ_API_KEY missing")
    cid, pid = os.environ.get("CJ_CID", ""), os.environ.get("CJ_PID", "")
    if not cid.isdigit() or not pid.isdigit():
        sys.exit("CJ_CID / CJ_PID missing or not numeric")
    if pid != settings.EXPECTED_PID:
        sys.exit("CJ_PID differs from the verified website property; import refused")
    RAW.mkdir(parents=True, exist_ok=True)
    STATE.mkdir(parents=True, exist_ok=True)
    with open(RAW / ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("another import is running")
        return run_import(shops, keywords, limits, cid, pid)


def run_import(shops, keywords, limits, cid, pid):
    shops, skipped = verified_shops(shops, pid)
    client = cj.Client(os.environ["CJ_API_KEY"], limits, transport=TRANSPORT, sleep=SLEEP)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = {"started": now_iso, "pid_checked": pid == settings.EXPECTED_PID, "shops": {}, "skipped": skipped}
    signal.signal(signal.SIGALRM, _alarm)
    results = {}                       # shop id -> offers fetched completely in this run
    stop = False
    for shop in shops:
        t0 = time.time()
        r = {"status": "failed", "offers": 0}
        signal.alarm(limits["max_partner_seconds"])
        try:
            got, rejected = fetch_shop(client, shop, keywords, limits, cid, pid, now_iso)
            signal.alarm(0)
            r["rejected"] = rejected
            results[shop["id"]] = got
            r["status"] = "fetched"
            r["offers"] = len(got)
        except ShopTimeout:
            r["status"] = "kept_previous:timeout"
        except cj.BudgetExceeded as e:
            r["status"] = f"kept_previous:{e}"
            stop = True
        except cj.ApiError as e:
            r["status"] = f"kept_previous:{e}"
        finally:
            signal.alarm(0)
        r["seconds"] = round(time.time() - t0, 1)
        report["shops"][shop["id"]] = r
        log(f"{shop['id']}: {r['status']} ({r['offers']} offers, {r['seconds']} s)")
        if stop:
            log("budget reached - stopping, previous data stays")
            break
    if not stop and results:
        try:
            report["gtin_pass"] = gtin_pass(client, shops, results, limits, cid, pid, now_iso)
        except cj.BudgetExceeded as e:
            report["gtin_pass"] = {"stopped": str(e)}       # keyword results stay valid; the extra offers are simply fewer
    # Kept data from failed/skipped/non-requested shops still consumes the offer
    # budget. Count the resulting dataset, not just this run's successful writes.
    total = sum(previous_count(s["id"]) for s in settings.shops())
    for shop in shops:
        r = report["shops"].get(shop["id"])
        if shop["id"] not in results:
            continue
        got = results[shop["id"]]
        prev = previous_count(shop["id"])
        next_total = total - prev + len(got)
        if next_total > limits["max_offers"]:
            r["status"] = "kept_previous:max_offers"
        elif not got:
            r["status"] = "kept_previous:empty"
        elif prev and len(got) < prev * limits["shrink_guard"]:
            r["status"] = f"kept_previous:shrunk {len(got)}<{prev}"
        else:
            write_atomic(RAW / f"{shop['id']}.json.gz", {"shop": shop["id"], "fetched_at": now_iso, "complete": True,
                                                          "count": len(got), "offers": got})
            r["status"] = "ok"
            total = next_total
        r["offers"] = len(got)
    report["api_calls"] = client.calls
    report["finished"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (STATE / "fetch-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    log(f"api calls: {client.calls}")
    ok = [s for s, r in report["shops"].items() if r["status"] == "ok"]
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main())
