"""Package sizes, unit prices and money - pure functions, no I/O (tests: tests/test_units.py).

Rules (docs/data-quality.md):
- money is integer haléře (1 Kč = 100 h); never float arithmetic on stored prices
- a size is (amount, unit) with unit g / ml / ks; kg -> g, l -> ml
- a multipack keeps BOTH the count and the content of one piece: "6 x 400 g" = count 6, each 400 g, total 2 400 g
- litres are never converted to kilograms (cat litter is sold by volume; density differs per product)
- unknown is None, never 0
"""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_UNIT = {
    "g": ("g", 1), "gr": ("g", 1), "kg": ("g", 1000), "mg": None,
    "ml": ("ml", 1), "l": ("ml", 1000), "lt": ("ml", 1000), "litr": ("ml", 1000), "litrů": ("ml", 1000), "litry": ("ml", 1000),
    "ks": ("ks", 1), "kusů": ("ks", 1), "kusy": ("ks", 1), "pcs": ("ks", 1), "tablet": ("ks", 1), "tablety": ("ks", 1),
}
_NUM = r"(\d+(?:[.,]\d+)?)"
_U = r"(kg|gr|g|mg|ml|litrů|litry|litr|lt|l|ks|kusů|kusy|pcs)"
# "6 x 400 g", "6x400g", "24 × 85 g", "12 ks x 100 g"
_MULTI = re.compile(rf"(?<![\d.,]){_NUM}\s*(?:ks\s*)?[x×*]\s*{_NUM}\s*{_U}\b", re.I)
# "400 g x 6", "85g × 24"
_MULTI_REV = re.compile(rf"(?<![\d.,]){_NUM}\s*{_U}\s*[x×*]\s*(\d+)\b(?!\s*{_U})", re.I)
_SINGLE = re.compile(rf"(?<![\d.,\w]){_NUM}\s*{_U}(?![\w])", re.I)


def to_decimal(s):
    try:
        return Decimal(str(s).replace(",", ".").replace(" ", "").replace(" ", ""))
    except (InvalidOperation, ValueError):
        return None


def money_h(amount):
    """'209.00' / 209 / '1 299,90' -> 20900 / 20900 / 129990 haléřů; invalid, negative or zero -> None."""
    d = to_decimal(amount) if amount is not None else None
    if d is None or d <= 0:
        return None
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _norm(num, unit):
    u = _UNIT.get(unit.lower())
    if not u:
        return None
    base, mul = u
    d = to_decimal(num)
    if d is None or d <= 0:
        return None
    v = d * mul
    return (int(v) if v == int(v) else float(v)), base


def parse_size(text):
    """Return {'count': n, 'each': amount, 'unit': 'g'|'ml'|'ks', 'total': amount, 'src': matched text} or None.

    The LAST plain size in a title wins only when there is exactly one distinct size; two different sizes in one
    title ("Brit 2 kg + 400 g zdarma") are ambiguous -> None (unknown, not guessed)."""
    if not text:
        return None
    t = text.replace(" ", " ")
    m = _MULTI.search(t)
    if m:
        n, num, unit = m.group(1), m.group(2), m.group(3)
        each = _norm(num, unit)
        cnt = to_decimal(n)
        if each and cnt and cnt == int(cnt) and 1 < cnt <= 200:
            c = int(cnt)
            return {"count": c, "each": each[0], "unit": each[1], "total": _round(each[0] * c), "src": m.group(0)}
    m = _MULTI_REV.search(t)
    if m:
        num, unit, n = m.group(1), m.group(2), m.group(3)
        each = _norm(num, unit)
        c = int(n)
        if each and 1 < c <= 200:
            return {"count": c, "each": each[0], "unit": each[1], "total": _round(each[0] * c), "src": m.group(0)}
    found = []
    for m in _SINGLE.finditer(t):
        v = _norm(m.group(1), m.group(2))
        if v and (v, m.group(0)) not in found:
            found.append((v, m.group(0)))
    sizes = {v for v, _ in found if v[1] != "ks"} or {v for v, _ in found}
    by_unit = {}
    for v in sizes:
        by_unit.setdefault(v[1], set()).add(v)
    if len(sizes) == 2 and set(by_unit) == {"g", "ml"} and all(len(x) == 1 for x in by_unit.values()):
        # "10 l / 4,2 kg": the seller declares volume AND weight - keep both as stated (never convert one into the other)
        g, ml = next(iter(by_unit["g"])), next(iter(by_unit["ml"]))
        return {"count": 1, "each": g[0], "unit": "g", "total": g[0], "src": next(s for x, s in found if x == g),
                "alt": {"unit": "ml", "total": ml[0]}}
    if len(sizes) != 1:
        return None
    v = sizes.pop()
    src = next(s for x, s in found if x == v)
    return {"count": 1, "each": v[0], "unit": v[1], "total": v[0], "src": src}


def _round(x):
    return int(x) if float(x) == int(x) else round(float(x), 3)


def unit_price_h(price_h, size):
    """Price per kg / l / ks in haléře, or None when any input is unknown or zero."""
    if not price_h or not size or not size.get("total"):
        return None
    total = Decimal(str(size["total"]))
    if total <= 0:
        return None
    base = {"g": 1000, "ml": 1000, "ks": 1}[size["unit"]]
    return int((Decimal(price_h) * base / total).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def unit_label(size):
    return {"g": "kg", "ml": "l", "ks": "ks"}[size["unit"]] if size else None


def czk(h, decimals=None):
    """Czech formatting: 129990 -> '1 299,90 Kč', 20900 -> '209 Kč'. NBSP as the thousands separator."""
    if h is None:
        return "neuvedeno"
    neg = h < 0
    h = abs(int(h))
    kc, hal = divmod(h, 100)
    s = f"{kc:,}".replace(",", " ")
    if decimals or (decimals is None and hal):
        s += f",{hal:02d}"
    return ("−" if neg else "") + s + " Kč"


def feeding_cost(price_h, pack_g, daily_g):
    """Food calculator (same formula as static/assets/lib.js):
       per day = price / pack grams * daily grams;  30 days = day * 30;  year = day * 365;  lasts = pack grams / daily grams.
    Returns haléře (rounded half up) and days as a float, or None when an input is missing, zero or negative."""
    try:
        p, g, d = Decimal(price_h), Decimal(str(pack_g)), Decimal(str(daily_g))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if p <= 0 or g <= 0 or d <= 0:
        return None
    day = p / g * d
    q = lambda x: int(x.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return {"day_h": q(day), "month_h": q(day * 30), "year_h": q(day * 365), "lasts_days": float((g / d).quantize(Decimal("0.1")))}


def valid_gtin(code):
    """GTIN-8/12/13/14 with a correct check digit -> normalised 14 digits; anything else -> None."""
    s = re.sub(r"\D", "", str(code or ""))
    if len(s) not in (8, 12, 13, 14) or set(s) == {"0"}:
        return None
    digits = [int(c) for c in s]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    if (10 - total % 10) % 10 != check:
        return None
    return s.zfill(14)
