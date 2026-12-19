"""Config loading. A missing limit is an error - never 'unlimited'."""
import json
import os
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent.parent
EXPECTED_PID = "101951839"      # CJ promotional property "Zviratkum.cz" (verified 6. 12. 2026, docs/cj-integration.md)
FEED_NETWORKS = ("ehub", "affiliateport", "dognet", "tradedoubler", "alza")   # imported by fetch_feeds.py, not the CJ API
REQUIRED_LIMITS = ("max_partners", "max_products", "max_offers", "max_offers_per_partner", "max_api_calls", "max_gtin_queries", "max_import_seconds",
                   "max_partner_seconds", "max_response_bytes", "max_retries", "max_build_files", "max_build_bytes",
                   "stale_after_hours", "drop_after_days", "shrink_guard", "history_days", "history_min_points", "max_db_operations",
                   "max_feed_shops", "max_offers_per_feed_shop", "max_feed_bytes", "max_feed_seconds",
                   "max_extra_products", "max_extra_bytes")


def _load(rel):
    return json.loads((APP / rel).read_text())


def limits(path="config/limits.json"):
    d = _load(path)
    missing = [k for k in REQUIRED_LIMITS if k not in d or d[k] is None]
    if missing:
        raise SystemExit(f"config/limits.json: missing limits {missing} (a missing limit never means unlimited)")
    for k in REQUIRED_LIMITS:
        if not isinstance(d[k], (int, float)) or d[k] < 0:
            raise SystemExit(f"config/limits.json: {k} must be a non-negative number")
    return d


def features():
    return _load("config/features.json")


def check_shop(s):
    """CJ: numeric advertiser CID (verified by partners.py). AffiliatePort: numeric offer id (status checked in the AP
    partner API before adding) + feed key ap_<offer>. eHub: 8-hex public campaign id (a_bid, resolved from the eHub
    publisher API, never guessed) + the key of its feed URL in FEEDS_JSON. Dognet: our channel deep link (Dognet picks the
    campaign by the shop domain) + feed key dn_<name>. Tradedoubler: numeric program id and product feed id (from the
    products API for our token) + feed key td_<fid>. Alza: own affiliate links (idp + zviratkum banner in
    zv/feeds.py) + feed key alza_<feed id>."""
    if s.get("network") == "cj":
        ok = str(s.get("advertiser", "")).isdigit()
    elif s.get("network") == "ehub":
        ok = bool(re.fullmatch(r"[0-9a-f]{8}", s.get("a_bid") or "")) and bool(re.fullmatch(r"eh_[a-z0-9]+", s.get("feed_key") or ""))
    elif s.get("network") == "affiliateport":
        ok = bool(re.fullmatch(r"\d{2,6}", str(s.get("offer") or ""))) and s.get("feed_key") == f"ap_{s.get('offer')}"
    elif s.get("network") == "dognet":
        ok = bool(re.fullmatch(r"dn_[a-z0-9]+", s.get("feed_key") or ""))
    elif s.get("network") == "tradedoubler":
        ok = bool(re.fullmatch(r"\d{3,8}", str(s.get("program") or ""))) and bool(re.fullmatch(r"\d{3,8}", str(s.get("fid") or ""))) \
            and s.get("feed_key") == f"td_{s.get('fid')}"
    elif s.get("network") == "alza":
        ok = bool(re.fullmatch(r"alza_\d+", s.get("feed_key") or "")) and s.get("domain") == "alza.cz"
    else:
        ok = False
    if not ok or not re.fullmatch(r"[a-z0-9-]{2,32}", s.get("id") or "") or not s.get("domain"):
        raise SystemExit(f"shop {s.get('id')}: unsupported network or missing ids")


def shops(only=None, network="cj"):
    """Enabled shops of one network (default CJ: the CJ import and the partner check only see CJ shops)."""
    all_ = [s for s in _load("data/shops.json")["shops"] if s.get("enabled")]
    for s in all_:
        check_shop(s)
    nets = (network,) if isinstance(network, str) else network
    all_ = [s for s in all_ if nets is None or s["network"] in nets]
    if only:
        all_ = [s for s in all_ if s["id"] in only]
    return all_


def all_shops():
    return {s["id"]: s for s in _load("data/shops.json")["shops"]}


def keywords():
    return _load("data/keywords.json")


def path_ok(shop, path):
    inc, exc = shop.get("include"), shop.get("exclude")
    if inc and not re.search(inc, path or ""):
        return False
    if exc and re.search(exc, path or ""):
        return False
    return True


def load_local_env():
    """Local development only: read ~/ai/credentials/.zviratkum-credentials.env into os.environ (values never printed)."""
    p = Path(os.environ.get("ZV_CRED_FILE", "/home/kenny/ai/credentials/.zviratkum-credentials.env"))
    if not p.exists():
        return False
    for line in p.read_text().splitlines():
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
    return True
