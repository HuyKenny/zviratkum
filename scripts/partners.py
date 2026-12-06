#!/usr/bin/env python3
"""Verify, read-only, that (1) CJ_PID is OUR active website property and (2) every allowlisted advertiser is joined + active.

    python3 scripts/partners.py            # writes data/state/partners.json, prints ids + statuses only

APIs: Promotional Properties (accounts.api.cj.com/graphql) and Advertiser Lookup (advertiser-ids=<allowlist>).
Never joins a program, never changes anything in CJ. Exit 1 when the PID is not verified (the build then must not
publish tracking links: fetch.py refuses to run without a verified report in CI).
"""
import json
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import cj, settings  # noqa: E402

TRANSPORT, SLEEP = cj.urllib_transport, __import__("time").sleep     # module variables so tests can inject a fake CJ


def safe_xml(body):
    """CJ answers XML. Refuse DTDs / entities outright (no external entities, no entity expansion), cap the size."""
    head = body[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in body.lower():
        raise cj.ApiError("XML with DTD/entities refused")
    return ET.fromstring(body)


def check_pid(client, cid, pid):
    # A name containing "zviratkum" does not prove which website owns a PID.
    # Search by ID, then verify the exact returned ID, account, type and URL.
    for offset in range(0, 900, 100):
        q = ('{ promotionalProperties(publisherId: %s, search: %s, status: ACTIVE, limit: 100, offset: %d) '
             '{ totalCount resultList { id publisherId name status propertyTypeDetails '
             '{ type ... on PromotionalPropertyWebsiteDetails { websiteUrl } } } } }') % (json.dumps(cid), json.dumps(pid), offset)
        data = client.gql(q, url=cj.ACCOUNTS_URL)
        page = data.get("promotionalProperties") or {}
        rows = page.get("resultList") or []
        for p in rows:
            if str(p.get("id")) != str(pid):
                continue
            detail = p.get("propertyTypeDetails") or {}
            website = detail.get("websiteUrl") or ""
            try:
                parsed = urlsplit(website if "://" in website else "https://" + website)
                domain_ok = (parsed.scheme in ("http", "https") and parsed.hostname in ("zviratkum.cz", "www.zviratkum.cz")
                             and not parsed.username and not parsed.password and parsed.port in (None, 80, 443))
            except (TypeError, ValueError):
                domain_ok = False
            return {"id": str(pid), "name": str(p.get("name") or "")[:120], "status": p.get("status"),
                    "type": detail.get("type"), "website": website[:250],
                    "ok": (p.get("status") == "ACTIVE" and str(p.get("publisherId")) == str(cid)
                           and detail.get("type") == "WEBSITE" and domain_ok)}
        total = page.get("totalCount")
        if not rows or len(rows) < 100 or (isinstance(total, int) and offset + len(rows) >= total):
            break
    return {"id": str(pid), "ok": False, "status": "not found in our account"}


def check_advertisers(client, cid, ids):
    out = {}
    url = cj.LOOKUP_URL + "?" + urlencode({"requestor-cid": cid, "advertiser-ids": ",".join(ids), "records-per-page": 100, "page-number": 1})
    root = safe_xml(client.request(url, accept="application/xml"))
    for ad in root.iter("advertiser"):
        aid = (ad.findtext("advertiser-id") or "").strip()
        out[aid] = {"name": (ad.findtext("advertiser-name") or "").strip()[:80],
                    "joined": (ad.findtext("relationship-status") or "").strip().lower() == "joined",
                    "active": (ad.findtext("account-status") or "").strip().lower() == "active",
                    "program_url": (ad.findtext("program-url") or "").strip()[:120]}
    for aid in ids:
        out.setdefault(aid, {"joined": False, "active": False, "name": None, "note": "not returned by lookup"})
    return out


CACHE_MAX_AGE_H = 168      # a verified report from the encrypted state stays usable for 7 days when CJ does not answer


def cached_report(path, pid, now=None):
    """Last verified report (restored from the encrypted state), only if it verified THIS pid recently."""
    try:
        rep = json.loads(path.read_text())
        checked = datetime.strptime(rep["checked"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (OSError, ValueError, KeyError, TypeError):
        return None, None
    age_h = ((now or datetime.now(timezone.utc)) - checked).total_seconds() / 3600
    pid_rep = rep.get("pid") or {}
    if not (0 <= age_h <= CACHE_MAX_AGE_H and pid_rep.get("ok") is True and str(pid_rep.get("id")) == str(pid)):
        return None, age_h
    return rep, age_h


def main():
    if not os.environ.get("GITHUB_ACTIONS"):
        settings.load_local_env()
    token, cid, pid = os.environ.get("CJ_API_KEY"), os.environ.get("CJ_CID", ""), os.environ.get("CJ_PID", "")
    if not token or not cid.isdigit() or not pid.isdigit():
        sys.exit("CJ_API_KEY / CJ_CID / CJ_PID missing")
    limits = dict(settings.limits())
    limits.update(max_api_calls=14, max_retries=2, max_import_seconds=110, request_timeout=25)
    client = cj.Client(token, limits, transport=TRANSPORT, sleep=SLEEP)
    shops = settings.shops()
    out = APP / "data/state/partners.json"
    if pid != settings.EXPECTED_PID:
        print("CJ_PID differs from the verified zviratkum.cz property")
        return 1
    try:
        rep = {"checked": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "pid": check_pid(client, cid, pid)}
        rep["advertisers"] = check_advertisers(client, cid, [s["advertiser"] for s in shops])
    except (cj.ApiError, cj.BudgetExceeded) as e:
        rep, age_h = cached_report(out, pid)
        if rep is None:
            print(f"CJ did not answer ({e}); no verified report younger than {CACHE_MAX_AGE_H} h - refusing")
            return 1
        print(f"CJ did not answer ({e}); using the last verified report, cached (age {age_h:.0f} h)")
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"PID {pid}: {'verified' if rep['pid']['ok'] else 'NOT verified'} ({rep['pid'].get('status')})")
    for s in shops:
        a = rep["advertisers"].get(s["advertiser"], {"joined": False, "active": False})
        print(f"  {s['id']}: joined={a['joined']} active={a['active']}")
    return 0 if rep["pid"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
