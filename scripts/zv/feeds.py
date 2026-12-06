"""Shop XML feeds (Heureka SHOPITEM, Google Merchant RSS/Atom) -> the same slim, sanitised offers as zv.offers.normalize_cj.

Feeds are untrusted input. Text becomes plain text, the product URL must be https on the shop's own domain, the image
https on the shop's domain or a listed image host, and the buy link is built here as an eHub click link with the
shop's public campaign id (a_bid). Nothing else from the feed is kept; the raw XML is never stored.
"""
import re
from urllib.parse import quote, urlparse
from xml.etree import ElementTree as ET

from . import units
from .offers import availability, clean_text, https_host, offer_hash

EHUB_AID = "052443b7"          # public: part of every eHub click link of our publisher account
EHUB_CLICK = "https://ehub.cz/system/scripts/click.php?a_aid={aid}&a_bid={bid}&desturl="
_BID = re.compile(r"[0-9a-f]{8}")


def local(tag):
    return tag.rsplit("}", 1)[-1]


def iter_items(fileobj):
    """Yield (kind, fields) per product; a field keeps its first value. Memory stays flat (elements are cleared)."""
    for _, el in ET.iterparse(fileobj, events=("end",)):
        kind = local(el.tag)
        if kind not in ("item", "SHOPITEM", "entry"):
            continue
        d = {}
        for ch in el:
            d.setdefault(local(ch.tag), (ch.text or "").strip())
        el.clear()
        yield kind, d


def price_h(s):
    """'1 299,00 CZK' / '1299.00' -> (halere or None, currency)."""
    s = (s or "").strip()
    cur = (re.search(r"[A-Za-z]{3}", s) or [""])[0].upper()
    num = re.sub(r"[^\d,.]", "", s).replace(",", ".")
    if num.count(".") > 1:
        head, _, tail = num.rpartition(".")
        num = head.replace(".", "") + "." + tail
    return units.money_h(num), cur


def ehub_link(shop, url):
    if not _BID.fullmatch(shop.get("a_bid") or ""):
        raise ValueError(f"shop {shop.get('id')}: a_bid must be the 8-hex public campaign id")
    return EHUB_CLICK.format(aid=EHUB_AID, bid=shop["a_bid"]) + quote(url, safe="")


def ehub_click_ok(go, shop):
    """True only for OUR eHub click link of THIS shop's campaign pointing at the shop's own https domain."""
    pre = EHUB_CLICK.format(aid=EHUB_AID, bid=shop.get("a_bid") or "")
    if not go.startswith(pre) or not _BID.fullmatch(shop.get("a_bid") or ""):
        return False
    from urllib.parse import unquote
    return bool(https_host(unquote(go[len(pre):]), {shop["domain"]}))


def _heureka_av(d):
    v = (d.get("DELIVERY_DATE") or "").strip()
    if (d.get("STORE_STATE") or "").lower() in ("0", "false", "out of stock", "vyprodano", "nedostupne"):
        return "out_of_stock"
    if v.isdigit():
        return "in_stock" if int(v) <= 3 else "preorder"      # Heureka: 0 = skladem; a week+ is not "in stock"
    return "in_stock" if v.lower() in ("skladem", "") else "unknown"


def normalize_feed(kind, d, shop, fetched_at):
    """-> (offer, None) or (None, reason)."""
    if kind == "SHOPITEM":
        oid = d.get("ITEM_ID") or d.get("ID") or d.get("PRODUCTID")
        title = d.get("PRODUCTNAME") or d.get("PRODUCT") or d.get("NAME")
        url, img = d.get("URL"), d.get("IMGURL") or d.get("IMAGE_MAIN")
        price, cur = price_h(d.get("PRICE_VAT") or d.get("PRICE"))
        cur = (d.get("CURRENCY") or cur or "CZK").upper()
        was = None
        gtin, brand = d.get("EAN"), d.get("MANUFACTURER")
        path = d.get("CATEGORYTEXT") or d.get("CATEGORY_FULL") or ""
        desc = d.get("DESCRIPTION") or d.get("SHORTDESCRIPTION")
        av = _heureka_av(d)
        mpn = d.get("PRODUCTNO")
    else:
        oid, title, url, img = d.get("id"), d.get("title"), d.get("link"), d.get("image_link")
        regular, cur = price_h(d.get("price"))
        sale, _ = price_h(d.get("sale_price"))
        price, was = (sale, regular) if sale and regular and sale < regular else (regular, None)
        cur = cur or "CZK"
        gtin, brand, mpn = d.get("gtin"), d.get("brand"), d.get("mpn")
        path = d.get("product_type") or d.get("google_product_category") or ""
        desc = d.get("description")
        av = availability(d.get("availability") or "in stock")
        if (d.get("condition") or "new").lower() not in ("new", ""):
            return None, "condition"
    if cur != "CZK":
        return None, "currency"
    if not price:
        return None, "price"
    title = clean_text(title, 200)
    if not title:
        return None, "title"
    url = (url or "").replace("&amp;", "&").strip()
    if url.startswith("http://"):
        url = "https://" + url[7:]          # every feed shop serves https; the link must never downgrade
    if not https_host(url, {shop["domain"]}):
        return None, "url_host"
    img = (img or "").replace("&amp;", "&").strip()
    img = img if https_host(img, {shop["domain"], *shop.get("img_hosts", [])}) else ""
    path = " | ".join(clean_text(x, 80) for x in re.split(r"\s*(?:\||>)\s*", path) if x.strip())
    o = {
        "shop": shop["id"],
        "oid": clean_text(oid, 80),
        "t": title,
        "b": clean_text(brand, 60),
        "gtin": units.valid_gtin(gtin),
        "mpn": clean_text(mpn, 60),
        "p": price,
        "was": was,
        "av": av,
        "go": ehub_link(shop, url),
        "img": img,
        "cat": path,
        "d": clean_text(desc, 700),
        "ship": None,                      # feeds state a flat carrier price, not the shop's real conditions
        "unit": None,
        "upd": None,
        "at": fetched_at,
    }
    if not o["oid"]:
        return None, "id"
    o["h"] = offer_hash(o)
    return o, None


def host_of(url):
    return (urlparse(url).hostname or "").lower()
