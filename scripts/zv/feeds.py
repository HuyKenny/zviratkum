"""Shop feeds (Heureka SHOPITEM, Google Merchant RSS/Atom, Tradedoubler products API JSON) -> the same slim, sanitised
offers as zv.offers.normalize_cj.

Feeds are untrusted input. Text becomes plain text, the product URL must be https on the shop's own domain, the image
https on the shop's domain or a listed image host, and the buy link is built here: an eHub click link with the shop's
public campaign id (a_bid), an AffiliatePort link, a Dognet deep link of our channel, a Tradedoubler click link of our
site and the shop's program, or an Alza product URL with our idp and banner. Nothing else from the feed is kept; the raw feed is never stored.
"""
import html
import re
from urllib.parse import parse_qs, quote, unquote, urlparse
from xml.etree import ElementTree as ET

from . import units
from .offers import availability, clean_text, https_host, offer_hash

EHUB_AID = "052443b7"          # public: part of every eHub click link of our publisher account
EHUB_CLICK = "https://ehub.cz/system/scripts/click.php?a_aid={aid}&a_bid={bid}&desturl="
_BID = re.compile(r"[0-9a-f]{8}")
AP_PARTNER = "5453"            # public: our AffiliatePort partner id, part of every tracking link
AP_CLICK = "https://tracking.affiliateport.eu/click?o={offer}&a={partner}&deep_link="
DOGNET_CHID = "FJnvipXS"       # public: our Dognet channel for zviratkum.cz, part of every Dognet deep link
DOGNET_CLICK = f"https://go.dognet.com/?chid={DOGNET_CHID}&url="
TD_SITE = "3038439"            # public: our Tradedoubler site id, in every click link the products API returns for our token
TD_EPI = "zviratkum"           # Tradedoubler shares the site with sporteka.cz: epi() tells the two apart in reports
ALZA_IDP = "9648"              # public: our Alza affiliate id, part of every Alza link
ALZA_BANNER = "145719"         # public: the zviratkum.cz banner of that account (other sites have their own banners)
ALZA_SUFFIX = f"?idp={ALZA_IDP}&banner_id={ALZA_BANNER}"
_TD_CLICK = re.compile(r"https://pdt\.tradedoubler\.com/click\?a\((\d+)\)p\((\d+)\)product\(([\w.-]+)\)ttid\((\d+)\)"
                       r"(?:epi\(([a-z0-9]+)\))?url\(([^()\s]+)\)")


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


def dest_hosts(shop):
    """Where a buy link may land: the shop's domain, plus e.g. the third-party tracker an AffiliatePort feed links to."""
    return {shop["domain"], *shop.get("dest_hosts", [])}


def ap_link(shop, url):
    """AffiliatePort: keep a feed link that is already OUR tracking link of THIS offer; otherwise wrap the product URL.
    -> (destination, buy link) or (None, None)."""
    if not re.fullmatch(r"\d{2,6}", str(shop.get("offer") or "")):
        raise ValueError(f"shop {shop.get('id')}: offer must be the numeric AffiliatePort offer id")
    if https_host(url, {"tracking.affiliateport.eu"}):
        q = parse_qs(urlparse(url).query)
        if q.get("o") != [str(shop["offer"])] or q.get("a") != [AP_PARTNER]:
            return None, None
        url = (q.get("deep_link") or [""])[0]
    if not https_host(url, dest_hosts(shop)):
        return None, None
    return url, AP_CLICK.format(offer=shop["offer"], partner=AP_PARTNER) + quote(url, safe="")


def ap_click_ok(go, shop):
    pre = AP_CLICK.format(offer=shop.get("offer"), partner=AP_PARTNER)
    return go.startswith(pre) and bool(https_host(unquote(go[len(pre):]), dest_hosts(shop)))


def strip_utm(url):
    """Drop the feed's own utm_* tags: Dognet adds its own, two utm_source values would split the shop's reports."""
    u = urlparse(url)
    q = [kv for kv in u.query.split("&") if kv and not kv.lower().startswith("utm_")]
    return u._replace(query="&".join(q)).geturl()


def dognet_link(url):
    return DOGNET_CLICK + quote(url, safe="")


def dognet_click_ok(go, shop):
    """True only for OUR Dognet deep link landing on the shop's own https domain (Dognet picks the campaign by domain)."""
    return go.startswith(DOGNET_CLICK) and bool(https_host(unquote(go[len(DOGNET_CLICK):]), dest_hosts(shop)))


def alza_link(url):
    """Alza: the feed's product URLs carry the feed owner's idp/banner_id. Keep only the https product URL on alza.cz and
    append OUR idp and banner (Alza's deep link = product URL + these two parameters). -> buy link or None."""
    if not https_host(url, {"alza.cz"}):
        return None
    u = urlparse(url)
    return u._replace(path=re.sub(r"/{2,}", "/", u.path), query="", fragment="").geturl() + ALZA_SUFFIX   # some feed URLs have "//"


def alza_click_ok(go, shop):
    """True only for an alza.cz https product link whose ONLY query is our idp + banner."""
    u = urlparse(go or "")
    return bool(https_host(go, {"alza.cz"})) and u.query == ALZA_SUFFIX[1:] and not u.fragment


def _td_parts(go):
    m = _TD_CLICK.fullmatch(go or "")
    return m.groups() if m else None


def td_link(shop, track):
    """Tradedoubler: the feed's click link must be OUR site and THIS shop's program and product feed; it is rebuilt with
    our epi() tag around the shop's own https product URL. -> (destination, buy link) or (None, None)."""
    if not re.fullmatch(r"\d{3,8}", str(shop.get("program") or "")) or not re.fullmatch(r"\d{3,8}", str(shop.get("fid") or "")):
        raise ValueError(f"shop {shop.get('id')}: program and fid must be the numeric Tradedoubler ids")
    g = _td_parts(track)
    if not g:
        return None, None
    site, program, product, ttid, _, dest = g
    url = unquote(dest)
    if site != TD_SITE or program != str(shop["program"]) or not product.startswith(f"{shop['fid']}-") \
            or not https_host(url, dest_hosts(shop)):
        return None, None
    return url, (f"https://pdt.tradedoubler.com/click?a({TD_SITE})p({program})product({product})ttid({ttid})"
                 f"epi({TD_EPI})url({quote(url, safe='')})")


def td_click_ok(go, shop):
    g = _td_parts(go)
    if not g:
        return False
    site, program, product, _, epi, dest = g
    return (site == TD_SITE and program == str(shop.get("program")) and epi == TD_EPI
            and product.startswith(f"{shop.get('fid')}-") and bool(https_host(unquote(dest), dest_hosts(shop))))


def click_ok(go, shop):
    return {"affiliateport": ap_click_ok, "dognet": dognet_click_ok, "tradedoubler": td_click_ok, "alza": alza_click_ok}.get(
        shop.get("network"), ehub_click_ok)(go, shop)


def td_fields(p):
    """One product of the Tradedoubler products API (JSON) -> Google-Merchant-like fields for normalize_feed("td", ...)."""
    o = (p.get("offers") or [{}])[0] or {}
    price = ((o.get("priceHistory") or [{}])[0] or {}).get("price") or {}
    extra = {f.get("name"): str(f.get("value") or "") for f in p.get("fields") or [] if isinstance(f, dict)}
    return {
        "id": str(o.get("sourceProductId") or o.get("id") or ""),
        "title": p.get("name"),
        "track": o.get("productUrl") or "",
        "price": f'{price.get("value") or ""} {price.get("currency") or ""}',
        "gtin": extra.get("ean"),
        "mpn": extra.get("sku"),
        "brand": p.get("brand"),
        "product_type": ((p.get("categories") or [{}])[0] or {}).get("name") or "",
        "description": p.get("description"),
        "availability": o.get("availability") or "",
        "condition": o.get("condition") or "new",
        "image_link": (p.get("productImage") or {}).get("url") or "",
    }


def ehub_click_ok(go, shop):
    """True only for OUR eHub click link of THIS shop's campaign pointing at the shop's own https domain."""
    pre = EHUB_CLICK.format(aid=EHUB_AID, bid=shop.get("a_bid") or "")
    if not go.startswith(pre) or not _BID.fullmatch(shop.get("a_bid") or ""):
        return False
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
    if url.startswith("https%3A"):
        url = unquote(url)                  # AffiliatePort exports put the URL percent-encoded
    if url.startswith("http://"):
        url = "https://" + url[7:]          # every feed shop serves https; the link must never downgrade
    if kind == "td":
        url, go = td_link(shop, d.get("track"))
        if not url:
            return None, "url_host"
    elif shop.get("network") == "affiliateport":
        url, go = ap_link(shop, url)
        if not url:
            return None, "url_host"
    elif shop.get("network") == "alza":
        go = alza_link(url)
        if not go:
            return None, "url_host"
        url = go[:-len(ALZA_SUFFIX)]
    elif shop.get("network") == "dognet":
        if not https_host(url, {shop["domain"]}):
            return None, "url_host"
        url = strip_utm(url)
        go = dognet_link(url)
    else:
        if not https_host(url, {shop["domain"]}):
            return None, "url_host"
        go = ehub_link(shop, url)
    img = (img or "").replace("&amp;", "&").strip()
    img = img if https_host(img, {shop["domain"], *shop.get("img_hosts", [])}) else ""
    path = html.unescape(html.unescape(path or ""))        # some exports escape twice ("&amp;gt;")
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
        "go": go,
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
