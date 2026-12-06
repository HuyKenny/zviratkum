"""Indicative public postage tariffs. Product weight is not parcel weight."""
import math
import re
from urllib.parse import urlsplit


def amount(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def source_url(value):
    try:
        url = urlsplit(value or "")
        return value if url.scheme == "https" and url.hostname and not url.username and not url.password else ""
    except ValueError:
        return ""


def quote(shipping, goods_h=None, weight_g=None, title=""):
    """Return a lower-bound tariff, never a guaranteed delivered basket total.

    At a parcel weight boundary choose the larger band: net product weight
    leaves no allowance for packaging. Unknown weight retains an explicit
    from-price and the published limit instead of pretending it is unlimited.
    """
    result = {"known": False, "h": None, "fromH": None, "note": "Cenu dopravy ověřte v obchodě."}
    if not isinstance(shipping, dict) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", shipping.get("verified", "")):
        return result
    result.update(sourceUrl=source_url(shipping.get("sourceUrl")), verified=shipping["verified"])
    if shipping.get("note"):
        result["note"] = shipping["note"]
    goods_h = goods_h if amount(goods_h) else None
    weight_g = weight_g if amount(weight_g) else None
    minimum = shipping.get("minOrderH")
    if amount(minimum) and goods_h is not None and goods_h < minimum:
        result.update(note="Obchod má minimální hodnotu objednávky.", minOrderH=minimum)
        return result
    pattern = shipping.get("excludedTitlePattern")
    if pattern and title and re.search(pattern, title, re.IGNORECASE):
        result["note"] = shipping.get("excludedNote", "Toto zboží má zvláštní podmínky dopravy; cenu ověřte v košíku obchodu.")
        return result
    candidates, free_options = [], []
    pricing_goods = goods_h if goods_h is not None else (minimum if amount(minimum) else 0)
    for method in shipping.get("methods", []):
        if not isinstance(method, dict):
            continue
        if amount(method.get("minGoodsH")) and pricing_goods < method["minGoodsH"]:
            continue
        if amount(method.get("maxGoodsH")) and pricing_goods > method["maxGoodsH"]:
            continue
        if weight_g is not None:
            if amount(method.get("minWeightG")) and weight_g < method["minWeightG"]:
                continue
            if amount(method.get("maxWeightG")) and weight_g >= method["maxWeightG"]:
                continue
        free = method.get("freeFromH")
        if amount(free):
            free_options.append(method)
        qualifies = amount(free) and goods_h is not None and (goods_h > free if method.get("freeAbove") else goods_h >= free)
        price = 0 if qualifies else method.get("priceH")
        if not amount(price):
            continue
        surcharges = [s["priceH"] for s in method.get("surcharges", [])
                      if amount(s.get("aboveG")) and amount(s.get("priceH")) and weight_g is not None and weight_g >= s["aboveG"]]
        candidates.append((price + max(surcharges, default=0), method))
    if not candidates:
        if free_options:
            free_method = min(free_options, key=lambda m: m["freeFromH"])
            result.update(freeFromH=free_method["freeFromH"], freeAbove=bool(free_method.get("freeAbove")))
        if shipping.get("methods") and not shipping.get("note"):
            result["note"] = "Pro tuto objednávku není doložený použitelný tarif. Ověřte cenu v obchodě."
        return result
    price, method = min(candidates, key=lambda item: item[0])
    note = [method.get("label", "")]
    if amount(method.get("maxWeightG")):
        note.append("Limit zásilky " + f'{method["maxWeightG"] / 1000:g}'.replace(".", ",") + " kg včetně obalu.")
    note += [method.get("note", ""), shipping.get("note", "")]
    result.update(fromH=price, note=" ".join(dict.fromkeys(part for part in note if part)), label=method.get("label", ""))
    for key in ("freeFromH", "maxWeightG"):
        if amount(method.get(key)):
            result[key] = method[key]
    if method.get("freeAbove"):
        result["freeAbove"] = True
    if amount(minimum):
        result["minOrderH"] = minimum
    return result
