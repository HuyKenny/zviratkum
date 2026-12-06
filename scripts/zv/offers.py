"""Turn one untrusted CJ product record into a slim, sanitised offer (or reject it with a reason).

Feeds are untrusted input: text is reduced to plain text, URLs must be https on an expected host, the tracking link
must be a CJ click link carrying OUR verified PID. Nothing else from the record is kept (the raw feed is never stored).
"""
import hashlib
import html
import json
import re
from urllib.parse import urlparse

from . import units

CJ_CLICK_HOSTS = {"www.anrdoezrs.net", "www.jdoqocy.com", "www.tkqlhce.com", "www.dpbolvw.net", "www.kqzyfj.com",
                  "anrdoezrs.net", "jdoqocy.com", "tkqlhce.com", "dpbolvw.net", "kqzyfj.com"}
_TAG = re.compile(r"<[^>]*>")
_WS = re.compile(r"\s+")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PII = re.compile(r"@|%40|\bjmeno\b|\bemail\b|\bphone\b|\btel\b", re.I)


def clean_text(s, limit):
    """HTML -> plain text: drop <script>/<style> with their content, strip tags, unescape entities, collapse spaces.
    The result is still escaped again when rendered; this only keeps markup and junk out of the data."""
    if not s:
        return ""
    s = re.sub(r"(?is)<(script|style|iframe|object)[^>]*>.*?</\1\s*>", " ", str(s))
    s = _TAG.sub(" ", s)
    s = html.unescape(s)
    s = _TAG.sub(" ", s)               # entities that decoded into tags
    s = _CTRL.sub("", s)
    s = _WS.sub(" ", s).strip()
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


def https_host(url, allowed=None):
    try:
        u = urlparse(url or "")
    except ValueError:
        return None
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        return None
    h = u.hostname.lower()
    if allowed is not None and h not in allowed and not any(h.endswith("." + a) for a in allowed):
        return None
    return h


def cj_click_ok(url, pid):
    """True only for a CJ click link https://<cj host>/click-<OUR PID>-<ad id>... ."""
    if not https_host(url, CJ_CLICK_HOSTS):
        return False
    m = re.match(r"^/click-(\d+)-(\d+)", urlparse(url).path)
    return bool(m and m.group(1) == str(pid))


def sid_ok(sid):
    """A SID may only be a short constant technical label - never a name, e-mail, pet profile or other personal data."""
    return bool(re.fullmatch(r"[a-z0-9_-]{1,32}", sid or "")) and not _PII.search(sid)


def availability(v):
    v = (v or "").strip().lower().replace(" ", "_")
    if v in ("in_stock", "instock", "skladem"):
        return "in_stock"
    if v in ("out_of_stock", "outofstock", "discontinued", "sold_out"):
        return "out_of_stock"
    if v in ("preorder", "backorder", "pre_order"):
        return "preorder"
    return "unknown"


def normalize_cj(p, shop, pid, fetched_at):
    """-> (offer, None) or (None, reason)."""
    price = units.money_h((p.get("price") or {}).get("amount"))
    cur = ((p.get("price") or {}).get("currency") or "").upper()
    if cur != "CZK":
        return None, "currency"
    if price is None:
        return None, "price"
    if (p.get("condition") or "new").lower() not in ("new", ""):
        return None, "condition"
    sale = units.money_h((p.get("salePrice") or {}).get("amount"))
    click = (p.get("linkCode") or {}).get("clickUrl") or ""
    if not cj_click_ok(click, pid):
        return None, "tracking_link"
    title = clean_text(p.get("title"), 200)
    if not title:
        return None, "title"
    img = p.get("imageLink") or ""
    img = img if https_host(img, {shop["domain"], *shop.get("img_hosts", [])} | IMG_HOSTS) else ""
    path = " | ".join(clean_text(x, 80) for x in (p.get("productType") or []) if x)
    ship = (p.get("shipping") or {}).get("price") or {}
    ship_h = units.money_h(ship.get("amount")) if (ship.get("currency") or "").upper() == "CZK" else None
    o = {
        "shop": shop["id"],
        "oid": clean_text(p.get("id"), 80),
        "t": title,
        "b": clean_text(p.get("brand"), 60),
        "gtin": units.valid_gtin(p.get("gtin")),
        "mpn": clean_text(p.get("mpn"), 60),
        "p": sale if sale and sale < price else price,
        "was": price if sale and sale < price else None,
        "av": availability(p.get("availability")),
        "go": click,
        "img": img,
        "cat": path,
        "d": clean_text(p.get("description"), 1200),
        "ship": ship_h,                    # what the feed states for one parcel; free-shipping thresholds are NOT in CJ data
        "unit": clean_text(p.get("unitPricingMeasure"), 20) or None,
        "upd": (p.get("lastUpdated") or "")[:25] or None,
        "at": fetched_at,
    }
    o["h"] = offer_hash(o)
    return o, None


def offer_hash(o):
    keys = ("shop", "oid", "t", "gtin", "p", "was", "av", "go", "img", "ship")
    return hashlib.sha1(json.dumps([o.get(k) for k in keys], ensure_ascii=False).encode()).hexdigest()[:16]


IMG_HOSTS = {"cdn.superzoo.cz", "i00.eu", "binbox.rossmann.cz", "www.lidl.cz", "lidl.cz", "www.lidl-shop.cz"}
