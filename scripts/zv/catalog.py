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
from collections import Counter, deque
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
    # "live": already published last build. Keeping URLs stable matters for indexing more than a marginal swap.
    return (-len([o for o in v["offers"] if o["eligible"]]), not v.get("live"), v["size"] is None, not v["fresh"], not v["img"], v["title"])


def _shop_queue(variants, indexes):
    """Keep rank order within each shop and interleave shops deterministically."""
    shops = {}
    for index in indexes:
        shops.setdefault(variants[index]["offers"][0]["shop"], deque()).append(index)
    queues = [queue for _, queue in sorted(shops.items())]
    result = deque()
    while queues:
        for queue in queues:
            result.append(queue.popleft())
        queues = [queue for queue in queues if queue]
    return result


def select(variants, cap, reserve=0.15, *, preserved=frozenset()):
    """Protect comparable products first, then use the existing reserve for breadth.

    Main categories and reviewed child types with six fresh variants receive
    round-robin opportunities to reach six published products. One selection can
    satisfy several deficits. Remaining places retain category/shop fairness;
    neither the product cap nor the protected multi-shop share is increased.
    """
    from . import listings as L       # local: listings uses catalogue-shaped records

    if cap <= 0:
        return []
    eligible = [sum(bool(o["eligible"]) for o in v["offers"]) for v in variants]
    multi = sorted((i for i in range(len(variants)) if eligible[i] > 1),
                   key=lambda i: _rank(variants[i]))
    picked = multi[:cap - int(cap * reserve)]
    selected = set(picked)
    if len(picked) >= cap:
        return [variants[i] for i in picked]
    fresh = sorted((i for i, v in enumerate(variants) if v["fresh"]),
                   key=lambda i: _rank(variants[i]))
    specs = {}
    for species in L.SPECIES_SLUG:
        for spec in L.selections(species):
            specs.setdefault((species, spec["parent"]), []).append(spec)
    groups, buckets = {}, {}
    food_categories = {"krmivo", "granule", "mokre-krmivo"}
    for index in fresh:
        v = variants[index]
        species, category = v.get("species"), v.get("category")
        if eligible[index] <= 1:
            buckets.setdefault((species or "", category or ""), []).append(index)
        intended = T.intended_species(v["title"])
        targets = intended if len(intended) > 1 else ((species,) if species in L.SPECIES_SLUG else ())
        parents = (category, "krmivo") if category in food_categories - {"krmivo"} else (category,)
        for target in targets:
            for parent in parents:
                if not parent:
                    continue
                groups.setdefault((0, target, parent, ""), []).append(index)
                for spec in specs.get((target, parent), ()):
                    if L.matches_selection(v, spec):
                        groups.setdefault((1, target, parent, spec["slug"]), []).append(index)

    # Queues are built once; counters update through a reverse membership index.
    # This avoids rescanning all products for each reserved place.
    deficits, memberships = [], {}
    covered_parents = {(key[1], key[2]) for key, indexes in groups.items()
                       if key[0] == 1 and len(indexes) >= 6}
    for key, indexes in sorted(groups.items()):
        # A viable child already supplies its parent's six-product minimum.
        # Giving both a turn would favour the parent's first alphabetical type.
        if key[0] == 0 and (key[1], key[2]) in covered_parents:
            continue
        if len(indexes) < 6 and key not in {(0, "kocka", "klece", ""),
                                             (1, "kone", "jezdectvi", "masky-proti-hmyzu")}:
            continue
        count = sum(index in selected for index in indexes)
        if count >= 6:
            continue
        number = len(deficits)
        deficits.append({"count": count, "queue": _shop_queue(
            variants, (index for index in indexes if index not in selected))})
        for index in indexes:
            memberships.setdefault(index, []).append(number)
    active = list(range(len(deficits)))
    while active and len(picked) < cap:
        remaining = []
        for number in active:
            deficit = deficits[number]
            queue = deficit["queue"]
            if deficit["count"] >= 6:
                continue
            while queue and queue[0] in selected:
                queue.popleft()
            if not queue:
                continue
            index = queue.popleft()
            selected.add(index)
            picked.append(index)
            for member in memberships.get(index, ()):
                deficits[member]["count"] += 1
            if deficit["count"] < 6 and queue:
                remaining.append(number)
            if len(picked) >= cap:
                break
        active = remaining

    # Previously linked exact variants can return from the capped-out catalogue.
    # Preserve category minima and the protected multi-shop share before using
    # a free reserve slot. Never promote an expired or out-of-stock price.
    if preserved:
        for index in fresh:
            if len(picked) >= cap:
                break
            if index not in selected and eligible[index] and variants[index]["slug"] in preserved:
                selected.add(index)
                picked.append(index)

    queues = [_shop_queue(variants, indexes) for key, indexes in sorted(
        buckets.items(), key=lambda item: (not all(item[0]), item[0]))]
    while queues and len(picked) < cap:
        remaining = []
        for queue in queues:
            while queue and queue[0] in selected:
                queue.popleft()
            if not queue:
                continue
            index = queue.popleft()
            selected.add(index)
            picked.append(index)
            if queue:
                remaining.append(queue)
            if len(picked) >= cap:
                break
        queues = remaining
    # A reserve need not remain empty when no single-shop products can use it.
    for index in multi:
        if len(picked) >= cap:
            break
        if index not in selected:
            selected.add(index)
            picked.append(index)
    return [variants[i] for i in picked]


def build(raw_by_shop, prev_state, limits, shops, now=None, extras=None, *, preserved=frozenset()):
    """raw_by_shop: {shop_id: {"fetched_at": iso, "offers": [...]}}; prev_state: dict from the last run (or {}).
    Returns (variants, state, report). extras (a list) receives the capped-out variants that still have a current
    offer, best first: they get no page of their own, only a card in listing data (see docs/catalog-extras.md)."""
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
    # Only existing key-to-slug bindings count. Never give a new same-name
    # product priority on the basis of its title alone.
    preserved = preserved.intersection(slugs.values()) if preserved else frozenset()
    live = set(prev_state.get("published") or {})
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
        # A shop may vote for a cage without specifying the animal. Another shop
        # can supply the species, so reconcile the resulting pair with the clean name.
        if cls["category"] == "klece":
            cls["category"] = T.enclosure_category(cls["species"], cls["category"], title)
        cls["vet_diet"] = any(o["cls"]["vet_diet"] for o in offs)
        # Same exact variant, known matching classification, product names only.
        # Longer shop names may document a type omitted from the shortest title.
        # These are internal matching evidence, never descriptions or client data.
        category_titles = []
        seen_titles = {title.casefold()}
        if cls["species"] and cls["category"]:
            for o in offs:
                if any(o["cls"][field] != cls[field] for field in ("species", "category")):
                    continue
                candidate = clean_title(o["t"])
                if candidate and candidate.casefold() not in seen_titles:
                    category_titles.append(candidate)
                    seen_titles.add(candidate.casefold())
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
            "key": key, "slug": slugs[key], "title": title, "category_titles": category_titles, "brand": brand, **cls,
            "size": size, "size_src": size_src, "ulabel": U.unit_label(size),
            "u_min": U.unit_price_h(min_h, size) if min_h else None,
            "alt_u_min": (U.unit_price_h(min_h, {"total": size["alt"]["total"], "unit": size["alt"]["unit"]}) if size and size.get("alt") and min_h else None),
            "gtin": key[2:16] if key.startswith("g:") else None,
            "img": next((o["img"] for o in offs if o.get("img")), ""),
            "desc": desc_o.get("d") or "", "desc_shop": desc_o["shop"] if desc_o.get("d") else None,
            "offers": out_offers, "min_h": min_h, "n_shops": len(out_offers), "fresh": bool(elig),
            "history": h, "first_seen": first_seen[key], "line": line_key(brand, title), "live": slugs[key] in live,
        })
    if preserved:
        active = {v["slug"] for v in variants if v["slug"] in preserved and v["fresh"]}
        report["preserved_active"] = len(active)
    # cap: products with more shops, a known size and fresh offers first (never by commission - we do not know it)
    if len(variants) > limits["max_products"]:
        report["variants_capped"] = len(variants) - limits["max_products"]
        chosen = select(variants, limits["max_products"], preserved=preserved)
        if extras is not None:
            picked = {v["key"] for v in chosen}
            extras.extend(sorted((v for v in variants if v["key"] not in picked and v["fresh"]), key=_rank))
        variants = chosen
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
