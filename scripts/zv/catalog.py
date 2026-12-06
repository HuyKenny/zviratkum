"""Offers -> exact product variants (pure function, tests: tests/test_catalog.py).

Three levels (docs/data-quality.md):
- product line ("řada"): brand + title without the size - only used to link other sizes, never to compare prices
- exact variant: one page; key = valid GTIN, else brand + MPN + size, else one shop's own item
- offer: one shop's price for that variant

Never merged: a GTIN group whose offers state different sizes (split by size), offers without GTIN from different
shops that only look alike. Unknown values stay None.
"""
import hashlib
import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import taxonomy as T
from . import units as U


def parse_time(s):
    if not s:
        return None
    try:
        return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def slugify(s, n=70):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:n].rstrip("-") or "produkt"


def clean_title(t):
    """'Fitmin Cat Purity 400 g | P57208' -> 'Fitmin Cat Purity 400 g' (shop SKU suffixes and empty segments)."""
    parts = [p.strip() for p in (t or "").split("|")]
    parts = [p for p in parts if p and not re.fullmatch(r"P\d{3,}", p)]
    if len(parts) > 1 and len(parts[0]) >= 12:
        parts = parts[:1]
    return " ".join(" | ".join(parts).split())


def norm_words(t):
    t = unicodedata.normalize("NFKD", (t or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def line_key(brand, title):
    """Product line = brand + title without sizes/counts ('Brit Care Adult 3 kg' and '12 kg' share it)."""
    t = norm_words(title)
    t = re.sub(r"\b\d+(?:\s\d+)?\s*(kg|g|gr|ml|l|ks|x)\b", " ", t)
    t = re.sub(r"\b\d+\s*x\b|\bx\s*\d+\b", " ", t)
    t = " ".join(t.split())
    return norm_words(brand) + "|" + t if t else None


def size_of(o):
    """-> (size, provenance). Title first; the feed's unit pricing field second; else (None, 'missing')."""
    s = U.parse_size(o.get("t"))
    if s:
        return s, "title"
    s = U.parse_size(o.get("unit"))
    if s:
        return s, "feed:unitPricingMeasure"
    return None, "missing"


def size_tag(s):
    return f"{s['count']}x{s['each']}{s['unit']}" if s else "?"


def variant_key(o, size):
    if o.get("gtin"):
        return "g:" + o["gtin"]
    mpn = re.sub(r"[^A-Za-z0-9]", "", o.get("mpn") or "").upper()
    if len(mpn) >= 4 and o.get("b") and size:
        return f"m:{norm_words(o['b'])}:{mpn}:{size_tag(size)}"
    return f"t:{o['shop']}:{norm_words(clean_title(o['t']))}:{size_tag(size)}"


def _rank(v):
    return (-len([o for o in v["offers"] if o["eligible"]]), v["size"] is None, not v["fresh"], not v["img"], v["title"])


def select(variants, cap, reserve=0.15):
    """Which products get a page when there are more than the file budget allows (never by commission - we do not
    know it). First everything that can be compared (2+ shops with a current offer), most shops first. The remaining
    places (at least `reserve` of the cap) go round-robin over (species, category) buckets, and inside a bucket round-robin over shops, so one big
    single-shop catalogue cannot crowd out whole categories or the other shops."""
    multi = sorted((v for v in variants if len([o for o in v["offers"] if o["eligible"]]) > 1), key=_rank)
    multi = multi[: cap - int(cap * reserve)]       # keep room for categories that only one shop sells (horses, aquaria)
    rest = [v for v in variants if len([o for o in v["offers"] if o["eligible"]]) <= 1 and v["fresh"]]
    buckets = {}
    for v in sorted(rest, key=_rank):
        b = buckets.setdefault((v["species"] or "", v["category"] or ""), {})
        b.setdefault(v["offers"][0]["shop"], []).append(v)
    queues = []
    for key in sorted(buckets, key=lambda k: (k[0] == "" or k[1] == "", k)):        # classified products first
        by_shop = [list(reversed(x)) for _, x in sorted(buckets[key].items())]
        order = []
        while by_shop:
            for q in by_shop:
                order.append(q.pop())
            by_shop = [q for q in by_shop if q]
        queues.append(list(reversed(order)))
    picked = list(multi)
    while queues and len(picked) < cap:
        for q in queues:
            if len(picked) >= cap:
                break
            picked.append(q.pop())
        queues = [q for q in queues if q]
    return picked


def build(raw_by_shop, prev_state, limits, shops, now=None):
    """raw_by_shop: {shop_id: {"fetched_at": iso, "offers": [...]}}; prev_state: dict from the last run (or {}).
    Returns (variants, state, report)."""
    now = now or datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    stale_h, drop_d = limits["stale_after_hours"], limits["drop_after_days"]
    report = {"offers_in": 0, "offers_dropped_old": 0, "offers_stale": 0, "split_gtin_groups": 0, "variants": 0,
              "variants_capped": 0, "shops": {}}
    groups = {}
    for sid, blob in sorted(raw_by_shop.items()):
        shop = shops.get(sid) or {}
        at = parse_time(blob.get("fetched_at"))
        age_h = (now - at).total_seconds() / 3600 if at else 1e9
        offs = blob.get("offers") or []
        report["offers_in"] += len(offs)
        report["shops"][sid] = {"offers": len(offs), "age_hours": round(age_h, 1), "stale": age_h > stale_h}
        if age_h > drop_d * 24:
            report["offers_dropped_old"] += len(offs)
            report["shops"][sid]["dropped"] = True
            continue
        stale = age_h > stale_h
        if stale:
            report["offers_stale"] += len(offs)
        for o in offs:
            size, src = size_of(o)
            o = dict(o, size=size, size_src=src, stale=stale, cls=T.classify(o.get("cat"), o.get("t"), o.get("d"), shop.get("title_first", False)))
            groups.setdefault(variant_key(o, size), []).append(o)

    # a GTIN group whose offers state DIFFERENT known sizes is split by size (a wrong GTIN must not merge 400 g with 2 kg)
    final = {}
    for key, offs in groups.items():
        tags = {size_tag(o["size"]) for o in offs if o["size"]}
        if key.startswith("g:") and len(tags) > 1:
            report["split_gtin_groups"] += 1
            for o in offs:
                final.setdefault(f"{key}:{size_tag(o['size'])}", []).append(o)
        else:
            final[key] = offs

    slugs = dict(prev_state.get("slugs") or {})
    used = set(slugs.values())
    first_seen = dict(prev_state.get("first_seen") or {})
    history = {k: list(v) for k, v in (prev_state.get("history") or {}).items()}
    cutoff = (now - timedelta(days=limits["history_days"])).strftime("%Y-%m-%d")
    variants = []
    for key, offs in final.items():
        per_shop = {}
        for o in offs:            # one offer per shop: in stock first, then cheapest
            best = per_shop.get(o["shop"])
            rank = (o["av"] != "in_stock", o["p"])
            if best is None or rank < (best["av"] != "in_stock", best["p"]):
                per_shop[o["shop"]] = o
        offs = sorted(per_shop.values(), key=lambda o: (o["stale"], o["av"] != "in_stock", o["p"]))
        titles = [clean_title(o["t"]) for o in offs]
        title = min(titles, key=lambda t: (len(t) < 12, len(t)))
        brand = (Counter(o["b"] for o in offs if o["b"]).most_common(1) or [("", 0)])[0][0]
        cls = {}
        for f in ("species", "category", "food_type", "life_stage", "dog_size"):
            vals = [o["cls"][f] for o in offs if o["cls"][f]]
            cls[f] = Counter(vals).most_common(1)[0][0] if vals else None
        cls["vet_diet"] = any(o["cls"]["vet_diet"] for o in offs)
        sized = [o for o in offs if o["size"]]
        size = sized[0]["size"] if sized else None
        size_src = sized[0]["size_src"] if sized else "missing"
        desc_o = max(offs, key=lambda o: len(o.get("d") or ""))
        out_offers = []
        for o in offs:
            eligible = (not o["stale"]) and o["av"] == "in_stock"
            out_offers.append({"shop": o["shop"], "p": o["p"], "was": o.get("was"), "av": o["av"], "go": o["go"], "ship": o.get("ship"),
                               "at": o["at"], "upd": o.get("upd"), "stale": o["stale"], "eligible": eligible,
                               "u": U.unit_price_h(o["p"], size)})
        elig = [x for x in out_offers if x["eligible"]]
        min_h = min((x["p"] for x in elig), default=None)
        if key not in slugs:
            base = slugify(f"{title}")
            s = base
            if s in used:
                s = f"{base}-{hashlib.sha1(key.encode()).hexdigest()[:6]}"
            slugs[key] = s
            used.add(s)
        first_seen.setdefault(key, today)
        h = [x for x in history.get(key, []) if x[0] >= cutoff and x[0] != today]
        if min_h is not None:
            h.append([today, min_h])
        history[key] = h
        variants.append({
            "key": key, "slug": slugs[key], "title": title, "brand": brand, **cls,
            "size": size, "size_src": size_src, "ulabel": U.unit_label(size),
            "u_min": U.unit_price_h(min_h, size) if min_h else None,
            "alt_u_min": (U.unit_price_h(min_h, {"total": size["alt"]["total"], "unit": size["alt"]["unit"]}) if size and size.get("alt") and min_h else None),
            "gtin": key[2:16] if key.startswith("g:") else None,
            "img": next((o["img"] for o in offs if o.get("img")), ""),
            "desc": desc_o.get("d") or "", "desc_shop": desc_o["shop"] if desc_o.get("d") else None,
            "offers": out_offers, "min_h": min_h, "n_shops": len(out_offers), "fresh": bool(elig),
            "history": h, "first_seen": first_seen[key], "line": line_key(brand, title),
        })
    # cap: products with more shops, a known size and fresh offers first (never by commission - we do not know it)
    if len(variants) > limits["max_products"]:
        report["variants_capped"] = len(variants) - limits["max_products"]
        variants = select(variants, limits["max_products"])
    else:
        variants.sort(key=_rank)
    keep = {v["key"] for v in variants}
    # other sizes of the same line (only variants that are on the site)
    by_line = {}
    for v in variants:
        if v["line"]:
            by_line.setdefault(v["line"], []).append(v)
    for v in variants:
        sib = [x for x in by_line.get(v["line"], []) if x is not v and x["size"] and v["size"] and x["size"]["unit"] == v["size"]["unit"]]
        v["siblings"] = [x["slug"] for x in sorted(sib, key=lambda x: x["size"]["total"])][:8]
    report["variants"] = len(variants)
    report["multi_shop"] = sum(1 for v in variants if v["n_shops"] > 1)
    state = {"slugs": slugs, "first_seen": first_seen,
             "history": {k: v for k, v in history.items() if k in keep or (v and v[-1][0] >= cutoff)}, "built": today}
    return variants, state, report
