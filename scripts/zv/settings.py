"""Config loading. A missing limit is an error - never 'unlimited'."""
import json
import os
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent.parent
EXPECTED_PID = "101951839"      # CJ promotional property "Zviratkum.cz" (verified 6. 12. 2026, docs/cj-integration.md)
REQUIRED_LIMITS = ("max_partners", "max_products", "max_offers", "max_offers_per_partner", "max_api_calls", "max_gtin_queries", "max_import_seconds",
                   "max_partner_seconds", "max_response_bytes", "max_retries", "max_build_files", "max_build_bytes",
                   "stale_after_hours", "drop_after_days", "shrink_guard", "history_days", "history_min_points", "max_db_operations")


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


def shops(only=None):
    all_ = [s for s in _load("data/shops.json")["shops"] if s.get("enabled")]
    for s in all_:
        if s.get("network") != "cj" or not str(s.get("advertiser", "")).isdigit():
            raise SystemExit(f"shop {s.get('id')}: only CJ shops with a numeric advertiser id are supported")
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
