"""Search snippets and structured-data helpers: word-safe clipping, product title/description, GTIN fields, lastmod."""
import hashlib
import re

from . import units as U

TITLE_MAX = 65          # Google shows ~600 px; longer titles are rewritten or cut
DESC_MAX = 155


def clip_words(text, limit, ellipsis="…"):
    """Cut at a word boundary (never mid-word) and drop trailing punctuation; add an ellipsis only when cut."""
    text = re.sub(r"\s+", " ", (text or "").replace(" ", " ")).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - len(ellipsis) + 1]
    cut = cut[:cut.rfind(" ")] if " " in cut else cut[:limit - len(ellipsis)]
    return cut.rstrip(" ,;:–-(") + ellipsis


def plain(text):
    """Structured-data text: no markup at all (feed text is untrusted), whitespace collapsed."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>|[<>]", " ", text or "")).strip()


def shops_count(n):
    """1 obchod, 2-4 obchody, 5+ obchodů."""
    return f"{n} obchod" + ("" if n == 1 else "y" if 1 < n < 5 else "ů")


def price(h):
    return U.czk(h).replace(" ", " ")


def product_title(name, min_h=None, n_shops=0, brand="Zvířátkům"):
    """Name first (it is what people search), then the verifiable price; extras only while they fit."""
    name = re.sub(r"\s+", " ", name).strip()
    if not min_h:
        return clip_words(f"{name} – srovnání cen", TITLE_MAX)
    tail = f": cena od {price(min_h)}"
    if len(name) + len(tail) > TITLE_MAX:
        return clip_words(name, TITLE_MAX - len(tail), ellipsis="") + tail
    title = name + tail
    for extra in ((f" ({shops_count(n_shops)})" if n_shops > 1 else ""), f" | {brand}"):
        if extra and len(title) + len(extra) <= TITLE_MAX:
            title += extra
    return title


def product_description(name, n_offers, min_h=None, max_h=None, unit="", cheapest_shop=""):
    if not min_h:
        return clip_words(f"{name}: přehled nabídek obchodů. Aktuální cenu teď neznáme, ověřte ji v obchodě.", DESC_MAX)
    parts = [f"{name} srovnání cen: " + (f"{shops_count(n_offers)}, " if n_offers > 1 else "") + f"od {price(min_h)}"
             + (f" do {price(max_h)}" if max_h and max_h != min_h else "") + "."]
    if unit:
        parts.append(f"Cena za jednotku {unit}.")
    if cheapest_shop and n_offers > 1:
        parts.append(f"Nejlevněji v obchodě {cheapest_shop}.")
    parts.append("Porovnejte velikosti balení a nakupte přímo u obchodu.")
    text = ""
    for p in parts:                         # whole sentences while they fit, the first one clipped if it must be
        if not text:
            text = clip_words(p, DESC_MAX)
        elif len(text) + 1 + len(p) <= DESC_MAX:
            text += " " + p
    return text


def gtin_fields(gtin):
    """Stored GTINs are 14 digits with leading zeros. Schema.org wants the real length: gtin8/12/13/14."""
    g = re.sub(r"\D", "", gtin or "")
    if len(g) != 14:
        return {}
    if g.startswith("000000"):
        return {"gtin8": g[6:]}
    if g.startswith("00"):
        return {"gtin12": g[2:]}
    if g.startswith("0"):
        return {"gtin13": g[1:]}
    return {"gtin14": g}


_VOLATILE = re.compile(r'<meta name="zv-built"[^>]*>|/assets/[0-9a-f]{12}/|\?v=[0-9a-f]{12}|\d')


def signature(*parts):
    """Content fingerprint for <lastmod>: changes only when the given parts change."""
    return hashlib.sha1(repr(parts).encode()).hexdigest()[:16]


def page_signature(html):
    """Fallback fingerprint of a whole page, ignoring build time, asset version and all digits (times, counts)."""
    return hashlib.sha1(_VOLATILE.sub("", html).encode()).hexdigest()[:16]


def lastmod(prev, path, sig, today):
    """prev: {path: [sig, date]}. Keep the old date while the content fingerprint is unchanged."""
    old = prev.get(path)
    return old[1] if old and old[0] == sig else today
