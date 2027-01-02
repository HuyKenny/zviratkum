#!/usr/bin/env python3
"""Build the static site into dist/ from data/raw/*.json.gz (sanitised offers) + data/state/state.json.gz.

    python3 scripts/build.py                 # ZV_ENV=local|staging|production (default local = noindex)
    ZV_SYNTHETIC=1 python3 scripts/build.py  # build from tests/fixtures (CI for pull requests: no secrets, no real data)

Stops (exit 1, nothing deployed) when the output breaks max_build_files / max_build_bytes or holds no product.
"""
import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import catalog as C, settings as S, taxonomy as T, units as U  # noqa: E402
from zv import listings as L, feeds as FD, offers as OF  # noqa: E402
from zv import shipping as SH, seo as SEO, urls as URLS, retired as R  # noqa: E402
from zv import pricestats as PS  # noqa: E402
from zv.category_content import render_guide, guide_for, guide_metrics, buying_guide_links  # noqa: E402
from zv.html import Site, esc, czk, jsonld, icon, SITE, OPERATOR  # noqa: E402
from zv.recommendations import comparable_products, small_food_packs  # noqa: E402
from zv.editorial import build_editorial_pages, load_editorial, home_latest_articles, editorial_profile  # noqa: E402

DIST = Path(os.environ.get("ZV_DIST") or APP / "dist")
STATE = APP / "data/state"
PRAGUE = ZoneInfo("Europe/Prague")
MIN_LIST = 6                 # a listing page needs at least this many products, otherwise it is not published
PER_PAGE = 50
SHARDS = 64                  # client: static/assets/app.js shardOf (last SHA-1 byte & 63)
SPECIES_SLUG = L.SPECIES_SLUG
CAT_SLUG = {c: c for c in T.CATEGORY_LABEL}
SP_DAT = L.SP_DAT
FOOD_G = {"granule", "mokre-krmivo", "krmivo"}
LOAD_EAGER, LOAD_LAZY = 'fetchpriority="high"', 'loading="lazy"'


class Out:
    def __init__(self):
        self.files = 0
        self.bytes = 0
        self.sitemap = []
        self.pages = set()
        self.links = {}
        self.sigs = {}             # path -> content fingerprint for <lastmod>
        self.rank = {}             # product path -> sort key: the first product sitemap carries the most compared products

    def write(self, rel, text, rewrite=True):
        """rewrite: internal listing paths become their public URLs (zv/urls.py) in the file name and the text."""
        if rewrite:
            rel = URLS.public_file(rel)
            text = URLS.public(text) if isinstance(text, str) else text
        p = DIST / rel.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode() if isinstance(text, str) else text
        p.write_bytes(data)
        self.files += 1
        self.bytes += len(data)

    def page(self, path, html, index=False, sig=None):
        path, html = URLS.public(path), URLS.public(html)
        if path in self.pages:
            raise ValueError(f"duplicate public URL: {path}")
        self.pages.add(path)
        # Only same-site HTML routes, excluding assets, query strings and fragment identifiers.
        links = re.findall(r'<a [^>]*?href="(/(?:[a-z0-9-]+/)*)(?=["?#])', html)
        self.links[path] = set(links) - {path}
        self.write(path + "index.html" if path.endswith("/") else path, html, rewrite=False)
        if index:
            if f'<link rel="canonical" href="{SITE}{path}">' not in html:
                raise ValueError(f"sitemap URL is not self-canonical: {path}")
            if os.environ.get("ZV_ENV") == "production" and '<meta name="robots" content="index,follow,max-image-preview:large">' not in html:
                raise ValueError(f"non-indexable sitemap URL: {path}")
            self.sitemap.append(path)
            self.sigs[path] = sig or SEO.page_signature(html)

    def report_links(self):
        # A pair of pages that link only to each other is still unreachable.
        reached, pending = set(), ["/"]
        while pending:
            path = pending.pop()
            if path not in reached:
                reached.add(path)
                pending.extend(self.links.get(path, ()))
        missing = {target for paths in self.links.values() for target in paths if target not in self.pages}
        orphans = set(self.sitemap) - reached
        print(f"SEO: {len(self.sitemap)} canonical sitemap URLs, {len(missing)} missing link targets, "
              f"{len(orphans)} sitemap pages unreachable from home")
        for label, paths in (("missing", missing), ("unlinked", orphans)):
            if paths:
                print(f"SEO {label} (sample): {sorted(paths)[:5]}")
        if missing or orphans:
            raise ValueError("unresolved internal links or unreachable sitemap pages")


def load_raw(synthetic):
    raw = {}
    src = APP / "tests/fixtures/raw" if synthetic else APP / "data/raw"
    for f in sorted(src.glob("*.json*")):
        b = f.read_bytes()
        d = json.loads(gzip.decompress(b) if f.suffix == ".gz" else b)
        if synthetic:              # fixtures are always "just fetched"
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            d["fetched_at"] = now
            for o in d["offers"]:
                o["at"] = now
        raw[d["shop"]] = d
    return raw


def load_state():
    p = STATE / "state.json.gz"
    return json.loads(gzip.decompress(p.read_bytes())) if p.exists() else {}


def approved_shops(shops, synthetic=False, env="local", now=None):
    """Never re-publish cached offers of a disabled or no-longer-joined advertiser."""
    enabled = {sid: s for sid, s in shops.items() if s.get("enabled")}
    if synthetic or env != "production":
        return enabled
    now = now or datetime.now(timezone.utc)
    p = STATE / "partners.json"
    if not p.exists():
        raise SystemExit("partner verification missing: run scripts/partners.py before publishing")
    report = json.loads(p.read_text())
    checked = C.parse_time(report.get("checked"))
    if checked is None or not 0 <= (now - checked).total_seconds() <= 24 * 3600:
        raise SystemExit("partner verification is stale or invalid: verify before publishing")
    pid = report.get("pid") or {}
    if pid.get("ok") is not True or str(pid.get("id")) != S.EXPECTED_PID:
        raise SystemExit("CJ website identity is not verified: refusing to publish")
    advertisers = report.get("advertisers") or {}
    # Feed shops: ids validated by S.check_shop (eHub campaign resolved from our publisher account, AffiliatePort offer,
    # Dognet channel, Tradedoubler program); every link is re-checked against FD.click_ok before the catalogue is built
    return {sid: shop for sid, shop in enabled.items()
            if shop.get("network") in S.FEED_NETWORKS and _feed_shop_ok(shop)
            or advertisers.get(str(shop.get("advertiser")), {}).get("joined") is True
            and advertisers.get(str(shop.get("advertiser")), {}).get("active") is True}


def _feed_shop_ok(shop):
    try:
        S.check_shop(shop)
        return True
    except SystemExit:
        return False


def local_time(iso):
    t = C.parse_time(iso)
    return t.astimezone(PRAGUE).strftime("%-d. %-m. %Y %H:%M") if t else "neznámo"


def cz_date(d):
    y, m, dd = d.split("-")
    return f"{int(dd)}. {int(m)}. {y}"


def img_tag(v, w=240, cls="pimg", eager=False, lazy=True):
    """eager: the page's main image (fetchpriority high); lazy=False: above the fold, loaded normally."""
    if not v.get("img"):
        return f'<div class="{cls} noimg" aria-hidden="true"></div>'
    load = LOAD_EAGER if eager else LOAD_LAZY if lazy else 'loading="eager"'
    return (f'<img class="{cls}" src="{esc(v["img"])}" alt="{esc(v["title"])}" width="{w}" height="{w}" '
            f'{load} decoding="async" referrerpolicy="no-referrer">')


def unit_txt(v, h_key="u_min"):
    if not v.get(h_key) or not v.get("ulabel"):
        return ""
    return f'{czk(v[h_key])}/{v["ulabel"]}'


def size_txt(s):
    if not s:
        return "neuvedeno"
    unit = {"g": "g", "ml": "ml", "ks": "ks"}[s["unit"]]

    def fmt(x, u):
        if u == "g" and x >= 1000:
            return f'{str(round(x / 1000, 3)).rstrip("0").rstrip(".").replace(".", ",")} kg'
        if u == "ml" and x >= 1000:
            return f'{str(round(x / 1000, 3)).rstrip("0").rstrip(".").replace(".", ",")} l'
        return f'{str(x).replace(".", ",")} {u}'
    base = f'{s["count"]} × {fmt(s["each"], unit)} = {fmt(s["total"], unit)}' if s["count"] > 1 else fmt(s["total"], unit)
    if s.get("alt"):
        base += f' / {fmt(s["alt"]["total"], s["alt"]["unit"])}'
    return base


def shop_logo(sh, cls="shop-logo"):
    """Local shop logo (static/img/shops) at a size that balances square and wide marks; empty when we have none."""
    if not sh.get("logo") or not sh.get("lw") or not sh.get("lh"):
        return ""
    h = 22 if sh["lw"] / sh["lh"] > 1.8 else 28
    w = round(sh["lw"] * h / sh["lh"])
    return f'<img class="{cls}" src="{esc(sh["logo"])}" alt="{esc(sh.get("name", ""))}" width="{w}" height="{h}" loading="lazy" decoding="async">'


def shop_strip(live_shops):
    """Keep every active shop in the HTML; enhance the mobile list with a compact preview."""
    if not live_shops:
        return ""
    toggle = (f'<button class="shop-strip-toggle" type="button" aria-expanded="false" '
              f'aria-controls="shop-strip-logos" hidden><span data-shop-toggle-label>Zobrazit všech {len(live_shops)} obchodů</span>'
              '<span class="shop-strip-chevron" aria-hidden="true"></span></button>') if len(live_shops) > 6 else ""
    return ('<section class="shop-strip" aria-labelledby="shop-strip-h"><h2 id="shop-strip-h">Srovnáváme ceny z obchodů</h2>'
            '<ul class="shop-strip-logos" id="shop-strip-logos">'
            + "".join(f'<li>{shop_logo(sh) or esc(sh["name"])}</li>' for sh in live_shops)
            + f'</ul>{toggle}<a class="text-link" href="/obchody/">Jak obchody vybíráme</a></section>')


def shipping_html(shop, goods_h=None, weight_g=None, title=""):
    quote = SH.quote(shop.get("shipping"), goods_h, weight_g, title)
    price = f'od {czk(quote["fromH"])}' if quote["fromH"] is not None else "Ověřte v obchodě"
    if quote.get("minOrderH") and goods_h is not None and goods_h < quote["minOrderH"]:
        price = f'Objednávka od {czk(quote["minOrderH"])}'
    threshold = (f'<span class="shipping-note">Zdarma {"nad" if quote.get("freeAbove") else "od"} {czk(quote["freeFromH"])}</span>'
                 if quote.get("freeFromH") and quote["fromH"] != 0 else "")
    if quote.get("sourceUrl"):
        detail = (f'<details class="shipping-details"><summary>Podmínky</summary><p>{esc(quote["note"])} '
                  'Odhad pro platbu předem. Rozměry a příplatky ověřte v obchodě.</p>'
                  f'<p><a href="{esc(quote["sourceUrl"])}" target="_blank" rel="nofollow noopener">Ceník obchodu</a>'
                  f' · kontrola {cz_date(quote["verified"])}</p></details>')
    else:
        detail = ""
    return f'<div class="shipping-quote"><span class="shipping-price">{esc(price)}</span>{threshold}{detail}</div>'


def card(v, shops, pos=None, usual=None):
    """pos: index on a listing page; the first row loads without lazy-loading (LCP), the very first with high priority.
    usual: the usual price from our history (homepage "Dnes se vyplatí"): a saving badge and a struck-through usual price."""
    best = next((o for o in v["offers"] if o["eligible"]), None)
    price = (f'<span class="price">od {czk(v["min_h"])}</span>' if best else '<span class="price muted">bez aktuální nabídky</span>')
    save = usual - v["min_h"] if best and usual and usual > v["min_h"] else 0
    badge = f'<span class="deal-save">−{PS.whole_kc(save)}</span>' if save else ""
    if save:
        price += f'<span class="deal-usual">obvykle <s>{PS.whole_kc(usual)}</s></span>'
    unit = f'<span class="unit">{unit_txt(v)}</span>' if best and v.get("u_min") else ""
    n = len([o for o in v["offers"] if o["eligible"]])
    shops_txt = f'{n} obchod{"y" if 1 < n < 5 else "ů" if n >= 5 else ""}' if n else "nabídky zastaralé"
    if best and shops.get(best["shop"], {}).get("logo"):
        shops_txt = f'nejlevněji {shop_logo(shops[best["shop"]], "shop-logo sm")}' + (f' · {shops_txt}' if n > 1 else "")
    return (f'<li class="card{" card-deal" if save else ""}" data-price-at="{esc(best["at"] if best else "")}"><a href="/produkt/{esc(v["slug"])}/" class="card-a">{badge}{img_tag(v, eager=pos == 0, lazy=pos is None or pos >= 6)}'
            f'<span class="ttl">{esc(v["title"])}</span></a>'
            f'<span class="meta">{price}{unit}<span class="shops">{shops_txt}</span></span>'
            f'<a class="card-offers" href="/produkt/{esc(v["slug"])}/#nabidky" aria-label="Zobrazit nabídky: {esc(v["title"])}">Zobrazit nabídky {icon("arrow-right")}</a>'
            f'<span class="acts js-only"><button type="button" class="btn-s" data-compare="{esc(v["slug"])}">Porovnat</button>'
            f'<button type="button" class="btn-s" data-list="{esc(v["slug"])}">Do seznamu</button></span></li>')


def history_svg(h):
    pts = [p for _, p in h]
    lo, hi = min(pts), max(pts)
    span = max(hi - lo, 1)
    W, H = 600, 120
    step = W / max(len(pts) - 1, 1)
    path = " ".join(f'{"M" if i == 0 else "L"}{i * step:.1f},{H - 10 - (p - lo) / span * (H - 20):.1f}' for i, p in enumerate(pts))
    return (f'<figure class="hist"><svg viewBox="0 0 {W} {H}" role="img" aria-label="Vývoj nejnižší zaznamenané ceny od {esc(h[0][0])} do {esc(h[-1][0])}">'
            f'<path d="{path}" fill="none" stroke="currentColor" stroke-width="3"/></svg>'
            f'<figcaption>Nejnižší cena, kterou jsme zaznamenali: {czk(lo)} · nejvyšší {czk(hi)} · {len(pts)} denních záznamů od {cz_date(h[0][0])}.</figcaption></figure>')


def deal_box(st, hist, today):
    """'Má smysl čekat?' under the price chart: a verdict from our own daily minimum (zv/pricestats.py). Visible text only."""
    if not st or not st["verdict"]:
        return ""
    cur, usual = st["current"], st["usual"]
    diff = abs(cur - usual)
    kc = PS.whole_kc
    if st["verdict"] == "kup":
        head, cls = "Nemá, kupte teď.", "deal-kup"
        detail = (f'Dnes je o {kc(diff)} levněji než obvykle (obvykle {kc(usual)}).' if cur < 0.98 * usual and diff >= 1000
                  else f'Obvykle stojí {kc(usual)}.')
    elif st["verdict"] == "pockej":
        head, cls, detail = "Spíš počkejte.", "deal-pockej", f'Obvykle stojí {kc(usual)}, dnes o {kc(diff)} víc.'
    else:
        head, cls, detail = "Cena je teď běžná.", "deal-bezne", f'Obvykle stojí kolem {kc(usual)}, výrazně levněji teď není.'
    n, k, m = st["window"], st["known"], st["cheaper"]
    flat = st["high"] <= st["low"]
    if flat:
        low = f'Za posledních {n} {PS.days_word(n)} se cena neměnila.'
    elif st["low_day"] >= today or cur <= st["low"]:
        low = f'Dnešní cena je nejnižší za posledních {n} {PS.days_word(n)}.'
    else:
        low = f'Nejlevněji bylo {cz_date(st["low_day"])} za {czk(st["low"])}.'
    track = f'Cenu sledujeme {k} {PS.days_word(k)}'
    if not flat:
        track += (f', za posledních {n} {PS.days_word(n)} byla levnější {m} {PS.days_word(m)}' if st["verdict"] == "pockej"
                  else f', za posledních {n} {PS.days_word(n)} byla stejně nízká nebo nižší {m} {PS.days_word(m)}')
    rows = PS.changes(hist, today, usual, cur)
    table = ""
    if len(rows) > 1:
        def when(a, b):
            return cz_date(a) if a == b else f'{cz_date(a)} až {cz_date(b)}'
        table = ('<details class="deal-changes"><summary>Jak se cena měnila</summary><table><thead><tr><th scope="col">Kdy</th>'
                 '<th scope="col">Nejnižší cena</th></tr></thead><tbody>'
                 + "".join(f'<tr><td>{when(a, b)}</td><td class="num">{czk(p)}</td></tr>' for a, b, p in rows)
                 + '</tbody></table></details>')
    return (f'<div class="deal-box {cls}"><p class="deal-q">Má smysl čekat?</p><p class="deal-v">{head}</p><p class="deal-d">{detail}</p>'
            f'<p class="deal-l"><b>{low}</b> {track}.</p>{table}'
            '<p class="deal-n">Nejnižší cena ze sledovaných e-shopů podle naší historie. Platí cena v košíku obchodu.</p></div>')


def comparable(v):
    """Indexable product: a current offer in at least two shops (the comparison is the page's reason to exist)."""
    return bool(v.get("fresh")) and len({o["shop"] for o in v.get("offers", []) if o.get("eligible")}) >= 2


def product_page(site, v, shops, limits, features, by_slug, built_iso, species_live=None, category_paths=None, brand_path=None, *, listed=True, deal=None, today=None):
    elig = sorted((o for o in v["offers"] if o["eligible"]), key=lambda o: (o["p"], o["shop"]))
    best = elig[0] if elig else None
    rows = []
    for o in v["offers"]:
        sh = shops.get(o["shop"], {})
        status = {"in_stock": "Při načtení skladem", "out_of_stock": "Při načtení vyprodáno", "preorder": "Při načtení na objednávku"}.get(o["av"], "Dostupnost neuvedena")
        if o["stale"]:
            status = "Zastaralá data"
        weight_g = v["size"]["total"] if v.get("size") and v["size"]["unit"] == "g" else None
        ship = shipping_html(sh, o["p"], weight_g, v["title"])
        u = f'{czk(o["u"])}/{v["ulabel"]}' if o.get("u") and v.get("ulabel") else "–"
        was = f' <s>{czk(o["was"])}</s>' if o.get("was") else ""
        # Expose only eligible prices (integer haléře) for the time-based JSON-LD update.
        amount = f' data-price-h="{o["p"]}"' if o["eligible"] else ""
        rows.append(f'<tr class="{"stale" if o["stale"] else ""}" data-offer-at="{esc(o["at"])}"{amount}><th scope="row"><span class="offer-shop">{shop_logo(sh)}<span>{esc(sh.get("name", o["shop"]))}</span></span></th>'
                    f'<td class="num" data-l="Cena"><b>{czk(o["p"])}</b>{was}</td><td class="num" data-l="Za jednotku">{u}</td><td data-l="Dostupnost">{esc(status)}</td><td data-l="Doprava">{ship}</td>'
                    f'<td data-l="Aktualizováno"><time datetime="{esc(o["at"])}">{local_time(o["at"])}</time></td>'
                    f'<td class="go-c"><a class="btn go" href="{esc(o["go"])}" rel="sponsored nofollow noopener" target="_blank" data-shop="{esc(o["shop"])}" data-placement="product_offer" aria-label="Do obchodu {esc(sh.get("name", o["shop"]))}, otevře se v novém okně">Do obchodu {icon("arrow-right")}</a></td></tr>')
    offers_tbl = (f'<div class="tbl-wrap"><table class="offers"><caption>Seřazeno podle ceny zboží bez dopravy; nedostupné a zastaralé nabídky jsou na konci.</caption>'
                  f'<thead><tr><th scope="col">Obchod</th><th scope="col">Cena</th><th scope="col">Za {esc(v.get("ulabel") or "jednotku")}</th>'
                  f'<th scope="col">Dostupnost</th><th scope="col">Doprava</th><th scope="col">Aktualizováno</th><th scope="col"><span class="sr">Odkaz</span></th></tr></thead>'
                  f'<tbody>{"".join(rows)}</tbody></table></div>')
    intended = T.intended_species(v["title"])
    species_label = ", ".join(T.SPECIES_LABEL[sp] for sp in intended) if len(intended) > 1 else T.SPECIES_LABEL.get(v["species"])
    category_label = (L.category_title(v["species"], v["category"]) if v["species"] in SPECIES_SLUG and v["category"]
                      else T.CATEGORY_LABEL.get(v["category"]))
    facts = [("Druh zvířete", species_label or "neuvedeno"), ("Kategorie", category_label or "neuvedeno")]
    if v["category"] in T.FOOD_CATS:
        facts.append(("Typ krmiva", T.FOOD_TYPE_LABEL.get(v["food_type"]) or "neuvedeno"))
    facts += [("Životní fáze", T.STAGE_LABEL.get(v["life_stage"]) or "neuvedeno")]
    if v["species"] == "pes":
        facts.append(("Velikost psa", T.DOG_SIZE_LABEL.get(v["dog_size"]) or "neuvedeno"))
    src = {"title": "z názvu produktu", "feed:unitPricingMeasure": "z údajů obchodu"}.get(v["size_src"], "")
    facts.append(("Balení", size_txt(v["size"]) + (f' <small>({src})</small>' if src else "")))
    if v.get("u_min"):
        u = unit_txt(v)
        if v.get("alt_u_min"):
            u += f' · {czk(v["alt_u_min"])}/l'
        facts.append(("Nejnižší cena za jednotku", u))
    brand_html = (f'<a href="{esc(brand_path[0])}">{esc(v["brand"])}</a>' if v["brand"] and brand_path else esc(v["brand"])) or "neuvedeno"
    facts.append(("Značka", brand_html))
    # Stored GTIN is normalised to 14 digits. Do not lstrip all zeroes: an EAN or
    # UPC can legitimately begin with zero, and its displayed checksum would break.
    facts.append(("Čárový kód (GTIN)", esc(v["gtin"]) if v.get("gtin") else "neuvedeno"))
    facts_html = "".join(f'<tr><th scope="row">{k}</th><td>{val if k in ("Balení", "Značka", "Čárový kód (GTIN)") else esc(val)}</td></tr>' for k, val in facts)
    notes = []
    if v["vet_diet"]:
        notes.append('<p class="note">Podle názvu jde o veterinární dietu. Takové krmivo se obvykle podává na doporučení veterináře; tady jen srovnáváme ceny, vhodnost pro vaše zvíře neposuzujeme.</p>')
    if v["category"] in T.FOOD_CATS and not v["food_type"]:
        notes.append('<p class="note">Obchod neuvádí, zda jde o kompletní, nebo doplňkové krmivo. Ověřte to na obalu.</p>')
    calc = ""
    if v["category"] in FOOD_G and v["size"] and v["size"]["unit"] == "g" and best:
        calc = (f'<section class="calc js-only" data-calc data-price-at="{esc(best["at"])}" data-price="{best["p"]}" data-pack="{v["size"]["total"]}" data-slug="{esc(v["slug"])}" aria-labelledby="calc-h">'
                f'<h2 id="calc-h">Kolik vás krmení stojí</h2>'
                f'<p class="hint">Počítáme z ceny {czk(best["p"])} za {esc(size_txt(v["size"]))}, zaznamenané {local_time(best["at"])}. Denní dávku zadáváte vy, podle obalu nebo podle toho, kolik zvíře opravdu sní.</p>'
                f'<div class="field calc-field"><label for="calc-g">Denní dávka v gramech</label>'
                f'<div class="calc-input-wrap"><input id="calc-g" type="number" inputmode="decimal" min="1" max="5000" step="1" aria-describedby="calc-help"><span class="calc-unit" aria-hidden="true">g</span></div></div>'
                f'<output class="calc-out" for="calc-g" aria-live="polite"></output>'
                f'<p class="hint" id="calc-help">Výpočet ze zadané spotřeby. Stejné gramy dvou různých krmiv neznamenají stejnou výživu.</p></section>')
    hist = ""
    if features.get("price_history_chart"):
        if len(v["history"]) >= limits["history_min_points"]:
            box = deal_box(deal, v["history"], today) if features.get("deal_box") and deal and today else ""
            hist = '<section class="price-history"><h2>Vývoj ceny</h2>' + history_svg(v["history"]) + box + '</section>'
        else:
            hist = (f'<section><h2>Vývoj ceny</h2><p class="muted">Ceny zaznamenáváme od {cz_date(v["first_seen"])}. Graf ukážeme, až budeme mít aspoň '
                    f'{limits["history_min_points"]} denních záznamů; minulost nedopočítáváme.</p></section>')
    sib = [by_slug[s] for s in v.get("siblings", []) if s in by_slug]
    sib_html = ""
    if sib:
        sib_html = '<section><h2>Jiné velikosti balení</h2><ul class="sib">' + "".join(
            f'<li><a href="/produkt/{esc(x["slug"])}/">{esc(size_txt(x["size"]))}</a> {("od " + czk(x["min_h"])) if x["min_h"] else ""}'
            f' <span class="muted">{unit_txt(x)}</span></li>' for x in sib) + '</ul></section>'
    desc = ""
    if v["desc"]:
        desc = (f'<section class="prose"><h2>Popis</h2><details class="shop-desc"><summary>Popis výrobku od obchodu</summary><p>{esc(v["desc"])}</p></details>'
                '<p class="muted">Složení a dávkování si ověřte na obalu nebo u výrobce; text přebíráme od obchodu.</p></section>')
    n_elig_shops = len({o["shop"] for o in elig})
    better = [x for x in sib if x.get("u_min") and v.get("u_min") and x["u_min"] < v["u_min"] * 0.97]
    better_pack = (size_txt(min(better, key=lambda x: x["u_min"])["size"]), unit_txt(min(better, key=lambda x: x["u_min"])).replace("\u00a0", " ")) if better else None
    summary = SEO.product_summary(v["title"], n_elig_shops, v["min_h"] if elig else None, max(o["p"] for o in elig) if elig else None,
                                  shops.get(best["shop"], {}).get("name", "") if best else "",
                                  unit_txt(v).replace("\u00a0", " ") if v.get("u_min") else "", better_pack,
                                  [size_txt(x["size"]) for x in sib], v.get("history") or (), limits["history_min_points"])
    alternatives = ""
    if features.get("similar_products"):
        candidates = comparable_products(v, by_slug.values())
        if candidates:
            explanation = ('Shoduje se uvedený druh zvířete, kategorie a typ krmiva. Pokud u výchozího produktu známe životní fázi nebo velikost psa, shodují se i tyto údaje. '
                           'Složení, energie a snášenlivost se mohou lišit; nejde o ověření nutriční rovnocennosti.'
                           if v["category"] in T.FOOD_CATS else
                           'Další produkty pro stejný druh zvířete ve stejné kategorii. Pokud známe jednotku balení, vybíráme jen stejnou jednotku. Rozměry a kompatibilitu ověřte u konkrétního výrobku.')
            alternatives = ('<section><h2>Další možnosti k porovnání</h2><p class="hint">'
                            + explanation + ' Řadíme podle ceny za stejnou jednotku, nebo podle ceny balení, pokud jednotka není známá.</p><ul class="grid">'
                            + ''.join(card(x, shops) for x in candidates) + '</ul></section>')
    head = ""
    if elig:
        prices = [o["p"] for o in elig]
        url = f'{SITE}/produkt/{v["slug"]}/'
        ld = {"@context": "https://schema.org", "@type": "Product", "name": v["title"], "url": url,
              "description": SEO.clip_words(summary, 300),
              "offers": {"@type": "AggregateOffer", "priceCurrency": "CZK", "lowPrice": f'{min(prices) / 100:.2f}',
                         "highPrice": f'{max(prices) / 100:.2f}', "offerCount": len(prices),
                         "availability": "https://schema.org/InStock", "itemCondition": "https://schema.org/NewCondition"}}
        if v["img"]:
            ld["image"] = v["img"]
        if v["brand"]:
            ld["brand"] = {"@type": "Brand", "name": v["brand"]}
        ld.update(SEO.gtin_fields(v.get("gtin")))
        if v.get("size"):
            ld["size"] = size_txt(v["size"])
        head = jsonld(ld)
    stale_banner = "" if elig else '<p class="warn">Žádná nabídka teď není aktuální (obchod produkt nemá skladem, nebo jsme ceny dlouho neobnovili). Neuvádíme proto nejnižší cenu.</p>'
    all_offers = f'<a class="purchase-all text-link" href="#nabidky">Všechny nabídky ({len(v["offers"])}) {icon("arrow-right")}</a>'
    purchase_dock = ""
    if best:
        sh = shops.get(best["shop"], {})
        shop_name = sh.get("name", best["shop"])
        price_line = f'<p class="big-price"><b>{czk(best["p"])}</b> <span class="unit">{unit_txt(v)}</span></p>'
        go_attrs = (f'href="{esc(best["go"])}" rel="sponsored nofollow noopener" target="_blank" '
                    f'data-shop="{esc(best["shop"])}" aria-label="Do obchodu {esc(shop_name)}, otevře se v novém okně"')
        purchase = (f'<section class="purchase-panel" data-primary-offer data-price-at="{esc(best["at"])}" aria-label="Nabídka obchodu">'
                    f'<p class="purchase-label">Nejnižší cena produktu</p>'
                    f'<div class="purchase-shop">{shop_logo(sh)}<span>{esc(shop_name)}</span></div>'
                    f'<div class="product-price" data-offer-price>{price_line}</div>'
                    f'<p class="purchase-note" data-offer-status>Cena bez dopravy. Zaznamenáno {local_time(best["at"])}. Aktuální cenu a dostupnost ověříte v obchodě.</p>'
                    f'<div class="purchase-actions"><a class="btn go purchase-primary" {go_attrs} data-placement="product_primary">Do obchodu {esc(shop_name)} {icon("arrow-right")}</a>'
                    f'{all_offers}</div></section>')
        purchase_dock = (f'<aside class="purchase-dock js-only" data-purchase-dock data-primary-offer data-price-at="{esc(best["at"])}" hidden aria-label="Nabídka produktu">'
                         f'<div class="purchase-dock-info"><strong data-offer-price>{czk(best["p"])}</strong><span>{esc(shop_name)} · bez dopravy</span></div>'
                         f'<a class="btn go" {go_attrs} data-placement="product_sticky">Do obchodu {icon("arrow-right")}</a></aside>')
    else:
        purchase = f'<div class="purchase-panel">{stale_banner}{all_offers}</div>'
    sp = v["species"]
    crumbs = [("Úvod", "/")]
    if sp in SPECIES_SLUG and (species_live is None or sp in species_live):
        crumbs.append((T.SPECIES_LABEL[sp], f'/{SPECIES_SLUG[sp]}/'))
        if v["category"] and category_paths is not None and (sp, v["category"]) in category_paths:
            crumbs.append((L.category_title(sp, v["category"]), f'/{SPECIES_SLUG[sp]}/{CAT_SLUG[v["category"]]}/'))
    crumbs.append((v["title"], f'/produkt/{v["slug"]}/'))
    quick_facts = [T.SPECIES_LABEL.get(sp), v.get("brand")]
    if v.get("size"):
        quick_facts.append(size_txt(v["size"]))
    quick_html = ''.join(f'<li>{esc(value)}</li>' for value in quick_facts if value)
    body = (f'<article class="product" data-slug="{esc(v["slug"])}"><div class="p-top"><div class="p-img">{img_tag(v, 480, "pimg-l", eager=True)}</div>'
            f'<div class="p-main" data-price-at="{esc(best["at"] if best else "")}"><p class="eyebrow">Porovnání cen</p><h1>{esc(v["title"])}</h1>'
            f'<ul class="product-tags">{quick_html}</ul><p class="product-summary">{esc(summary)}</p>{purchase}'
            f'<div class="acts js-only"><button type="button" class="btn-s" data-compare="{esc(v["slug"])}">Porovnat</button>'
            f'<button type="button" class="btn-s" data-list="{esc(v["slug"])}">Přidat do seznamu</button></div>'
            f'<details class="product-more js-only"><summary>Další možnosti</summary><div class="acts">'
            f'<button type="button" class="btn-s" data-watch="{esc(v["slug"])}">Hlídat cenu</button>'
            f'<button type="button" class="btn-s" data-note="{esc(v["slug"])}">Moje zkušenost</button></div></details>'
            f'<p class="product-reassurance">{icon("shield")} Řazení podle ceny. Nákup přímo u obchodu.</p>'
            f'<a class="text-link" href="#parametry">Prohlédnout parametry produktu {icon("arrow-right")}</a>{"".join(notes)}</div></div>'
            f'<section id="nabidky" class="product-offers"><div class="section-heading"><div><p class="eyebrow">Vyberte si obchod</p><h2>Kde koupit</h2></div></div>{offers_tbl}<p class="muted small">Doprava je orientační podle veřejného ceníku a známé hmotnosti zboží. Přesnou cenu včetně případných příplatků potvrdí obchod. '
            f'Nabídky starší než {limits["stale_after_hours"]} hodin označujeme jako zastaralé a nepočítáme je do nejnižší ceny.</p></section>'
            f'<section id="parametry" class="product-spec"><h2>Parametry produktu</h2><table class="spec">{facts_html}</table></section>'
            f'{calc}{sib_html}{hist}{alternatives}{desc}</article>{purchase_dock}')
    title = SEO.product_title(v["title"], v["min_h"] if elig else None, n_elig_shops)
    descr = SEO.fit_sentences(summary) if elig else SEO.product_description(v["title"], 0)
    image = {"src": v["img"], "alt": v["title"]} if v.get("img") else None
    # A product only one shop sells has nothing to compare: the page serves visitors and listings, not the index.
    return site.layout(f'/produkt/{v["slug"]}/', title, descr, body, crumbs=crumbs, index=listed and comparable(v), extra_head=head, page_class="pg-product", image=image)


SITEMAP_CHUNK = 5000


def sitemap_files(lastmods, hubs, rank=None):
    """sitemap.xml = index of sitemap-listings / -content / -products-N, so Search Console reports each type separately.
    rank: product path -> sort key, so sitemap-products-1 holds the products compared in the most shops."""
    groups = {"listings": [], "content": [], "products": []}
    rank = rank or {}
    for p in sorted(lastmods, key=lambda p: (rank.get(p, ()), p)):
        kind = "products" if p.startswith("/produkt/") else "listings" if any(p.startswith(h) for h in hubs) else "content"
        groups[kind].append(p)
    files = {}
    for kind, paths in groups.items():
        chunks = [paths[i:i + SITEMAP_CHUNK] for i in range(0, len(paths), SITEMAP_CHUNK)]
        for i, chunk in enumerate(chunks, 1):
            name = f"sitemap-{kind}-{i}.xml" if kind == "products" else f"sitemap-{kind}.xml"
            urls = "".join(f"<url><loc>{SITE}{p}</loc><lastmod>{lastmods[p][1]}</lastmod></url>" for p in chunk)
            files[name] = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'
            files.setdefault("_index", []).append((name, max(lastmods[p][1] for p in chunk)))
    index = "".join(f"<sitemap><loc>{SITE}/{name}</loc><lastmod>{d}</lastmod></sitemap>" for name, d in files.pop("_index", []))
    files["sitemap.xml"] = f'<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{index}</sitemapindex>\n'
    return files


def page_url(path, i):
    return path if i == 1 else f"{path}strana/{i}/"


def pager_items(n, total):
    """Compact pager: first, current +-1, last; gaps become None (rendered as an ellipsis)."""
    keep = sorted({1, total, n - 1, n, n + 1} & set(range(1, total + 1)))
    out = []
    for i in keep:
        if out and i - out[-1] == 2:
            out.append(i - 1)            # a gap of exactly one page shows the page instead of "..."
        elif out and i - out[-1] > 2:
            out.append(None)
        out.append(i)
    return out


def pager_html(path, n, total):
    if total < 2:
        return ""
    li = []
    if n > 1:
        li.append(f'<li class="pg-prev"><a href="{page_url(path, n - 1)}" rel="prev">‹ Předchozí</a></li>')
    for i in pager_items(n, total):
        if i is None:
            li.append('<li class="pg-gap" aria-hidden="true">…</li>')
        elif i == n:
            li.append(f'<li><span aria-current="page">{i}</span></li>')
        else:
            near = " pg-near" if abs(i - n) == 1 and i not in (1, total) else ""
            li.append(f'<li class="pg-num{near}"><a href="{page_url(path, i)}" aria-label="Strana {i}">{i}</a></li>')
    if n < total:
        li.append(f'<li class="pg-next"><a href="{page_url(path, n + 1)}" rel="next">Další ›</a></li>')
    return f'<nav class="pager" aria-label="Stránkování"><ul>{"".join(li)}</ul></nav>'


EXTRA_CHUNK = 2000


def retained_guides(lists, children_by_species):
    """Existing search destinations with standalone editorial value when a full listing is unavailable."""
    guides = {}
    for sp, parent, child, title in (
        ("kocka", "klece", None, "Voliéry pro kočky, výběhy a ohrádky"),
        ("kone", "jezdectvi", "masky-proti-hmyzu", "Masky proti mouchám pro koně"),
    ):
        if sp not in children_by_species:
            continue
        base = f"/{SPECIES_SLUG[sp]}/"
        path = base + parent + "/" + (child + "/" if child else "")
        if child:
            if (sp, parent) not in lists or any(c["path"] == path for c in children_by_species[sp]):
                continue
            spec = next(c for c in L.selections(sp) if c["slug"] == child and c["parent"] == parent)
            items = [v for v in lists[(sp, parent)] if L.matches_selection(v, spec)]
        else:
            if (sp, parent) in lists:
                continue
            items = [v for v in lists[(sp, None)] if v.get("category") == parent]
        current = [v for v in items if v.get("fresh")]
        if len(current) < MIN_LIST:
            guides[path] = (sp, parent, child, title, current)
    return guides


def guide_navigation(guides, sp, parent=None):
    links = [f'<a href="{path}">{esc(title)}: jak vybrat</a>'
             for path, (animal, category, child, title, _) in guides.items()
             if animal == sp and (category if child else None) == parent]
    return ''.join(f'<p class="category-directory-link">{link}</p>' for link in links)


def render_retained_guides(site, out, guides, shops, published_paths):
    for path, (sp, parent, child, title, current) in guides.items():
        guide = guide_for(sp, parent, child)
        base = f"/{SPECIES_SLUG[sp]}/"
        crumbs = [("Úvod", "/"), (L.HUB_H1[sp], base)]
        if child:
            crumbs.append((L.category_title(sp, parent), base + parent + "/"))
        examples = ""
        if current:
            examples = ('<section aria-labelledby="priklady"><h2 id="priklady">Aktuální nabídky</h2>'
                        '<ul class="grid">' + "".join(card(v, shops, i) for i, v in enumerate(current)) + '</ul></section>')
        body = (f'<header class="catalog-header"><p class="eyebrow">Průvodce výběrem</p><h1>{esc(title)}</h1>'
                f'<p class="lead">{esc(guide["lead"])}</p></header>{examples}'
                + render_guide(title, sp, parent, child, published_paths))
        out.page(path, site.layout(path, f"{title}: jak vybrat | Zvířátkům.cz", SEO.fit_sentences(guide["lead"]),
                                   body, crumbs=crumbs + [(title, path)], page_class="pg-list"), index=True)


def listing_pages(site, out, path, h1, intro, items, shops, crumbs, list_key, *, description="", navigation="", help_html="", title=None, products_heading=None, canonical_path=None, extra=()):
    """extra: capped-out products of this list (no page of their own): only in /data/l/<key>-x<N>.json for the filters."""
    items = sorted(items, key=lambda v: (not v["fresh"], -len([o for o in v["offers"] if o["eligible"]]), v["u_min"] or 10**12, v["title"]))
    # Listings include single-shop details as well. Stale offers stay out of the initial grid.
    shown = [v for v in items if v["fresh"]] or items
    pages = [shown[i:i + PER_PAGE] for i in range(0, len(shown), PER_PAGE)] or [[]]
    for n, chunk in enumerate(pages, 1):
        p = path if n == 1 else f'{path}strana/{n}/'
        pager = pager_html(path, n, len(pages))
        page_heading = h1 if n == 1 else f"{h1}: strana {n}"
        guide_link = '<a class="catalog-skip" href="#jak-vybrat">Jak vybírat</a>' if n == 1 and 'id="jak-vybrat"' in help_html else ''
        body = (f'<header class="catalog-header"><p class="eyebrow">Srovnání cen českých obchodů</p><h1>{esc(page_heading)}</h1><p class="lead">{esc(intro if n == 1 else page_lead(n, len(pages)))}</p>'
                f'<div class="catalog-shortcuts"><a class="catalog-skip" href="#produkty">Přejít na produkty ({len(shown)}) {icon("arrow-right")}</a>{guide_link}</div></header>'
                f'{navigation if n == 1 else ""}'
                f'<section aria-labelledby="produkty"><div class="section-heading catalog-products-heading"><h2 id="produkty">{esc(products_heading or "Porovnání cen a nabídek")}</h2><span class="section-hint">{len(shown)} produktů</span></div>'
                f'<div class="filters js-only" data-list-key="{esc(list_key)}" data-total="{len(items)}"'
                + (f' data-extra="{len(extra)}" data-extra-parts="{-(-len(extra) // EXTRA_CHUNK)}"' if extra else "")
                + (' data-last-page="1"' if n == len(pages) else "") + '></div>'
                f'<p class="muted small">Řadíme podle počtu obchodů s aktuální nabídkou a pak podle ceny za jednotku. Provize pořadí neovlivňuje.</p>'
                f'<ul class="grid" id="grid">{"".join(card(v, shops, i) for i, v in enumerate(chunk))}</ul>{pager}</section>'
                f'{L.price_examples(items) if n == 1 else ""}{help_html if n == 1 else ""}')
        page_title = (title or f'{h1}: srovnání cen') + ("" if n == 1 else f", strana {n}")
        if len(page_title) <= SEO.TITLE_MAX - len(' | Zvířátkům.cz'):      # brand only while the phrase and price fit
            page_title += ' | Zvířátkům.cz'
        page_description = (description or f'{h1}: porovnejte ceny a nabídky českých obchodů.') + ("" if n == 1 else f" Strana {n}.")
        item_list = jsonld({"@context": "https://schema.org", "@type": "ItemList", "name": page_heading,
                            "numberOfItems": len(shown), "itemListElement": [
                                {"@type": "ListItem", "position": (n - 1) * PER_PAGE + i + 1, "url": f'{SITE}/produkt/{v["slug"]}/'}
                                for i, v in enumerate(chunk)]}) if chunk else ""
        out.page(p, site.layout(p, page_title, page_description, body,
                                crumbs=crumbs if n == 1 else crumbs + [(f"Strana {n}", p)], index=True, page_class="pg-list", extra_head=item_list,
                                image=next(({"src": v["img"], "alt": v["title"]} for v in chunk if v.get("img")), None),
                                canonical_path=page_url(canonical_path, n) if canonical_path else None), index=not canonical_path)
    out.write(f'/data/l/{list_key}.json', json.dumps([client_row(v, links=False, current_only=True) for v in items], ensure_ascii=False, separators=(",", ":")))
    for n in range(0, len(extra), EXTRA_CHUNK):
        out.write(f'/data/l/{list_key}-x{n // EXTRA_CHUNK + 1}.json',
                  json.dumps([extra_row(v) for v in extra[n:n + EXTRA_CHUNK]], ensure_ascii=False, separators=(",", ":")))


def page_lead(n, total):
    """Pages 2+ do not repeat page 1's lead: a short own sentence keeps them distinct."""
    return f"Strana {n} z {total}: další produkty seřazené podle počtu obchodů s aktuální nabídkou a ceny za jednotku."


def fit_extras(extra_for, budget):
    """Trim every list by the same share (best-ranked rows stay) until the serialised rows fit the byte budget."""
    size = {}
    for rows in extra_for.values():
        for v in rows:
            if v["key"] not in size:
                size[v["key"]] = len(json.dumps(extra_row(v), ensure_ascii=False, separators=(",", ":")).encode()) + 1
    total = sum(size[v["key"]] for rows in extra_for.values() for v in rows)
    if total <= budget:
        return extra_for
    share = budget / total
    out = {}
    for key, rows in extra_for.items():
        keep, used, cap = [], 0, share * sum(size[v["key"]] for v in rows)
        for v in rows:
            if used + size[v["key"]] > cap:
                break
            keep.append(v)
            used += size[v["key"]]
        out[key] = keep
    return out


def extra_row(v):
    """A product without its own page: the cheapest current offer only, with our tracking link (already checked by
    click_ok / cj_click_ok before the catalogue was built). Same shape as client_row, so the filters treat it alike."""
    best = min((o for o in v["offers"] if o["eligible"]), key=lambda o: o["p"])
    return {"x": 1, "t": v["title"], "b": v["brand"], "i": v["img"], "sp": v["species"], "c": v["category"], "ls": v["life_stage"],
            "z": v["size"], "ul": v["ulabel"], "m": v["min_h"], "u": v["u_min"], "n": 1, "f": True,
            "o": [{"s": best["shop"], "p": best["p"], "a": best["av"], "g": best["go"], "e": True, "st": False, "at": best["at"]}]}


def client_row(v, links=True, current_only=False, best_only=False):
    """Slim public product record for the browser (list, compare, guide, filters). No raw feed fields.
    links=False / current_only=True for listing filters: their cards link to the product page, so the shop links and the
    stale offers would only make /data/l/*.json several MB larger."""
    offers = [o for o in v["offers"] if o["eligible"] or not current_only]
    if best_only:                      # offers are sorted: fresh, in stock, cheapest first
        offers = offers[:1]
    return {"s": v["slug"], "t": v["title"], "b": v["brand"], "i": v["img"], "sp": v["species"], "c": v["category"], "ft": v["food_type"],
            "ls": v["life_stage"], "ds": v["dog_size"], "vd": v["vet_diet"], "z": v["size"], "ul": v["ulabel"], "m": v["min_h"], "u": v["u_min"], "gtin": v.get("gtin"),
            "n": len([o for o in v["offers"] if o["eligible"]]), "f": v["fresh"],
            "o": [{"s": o["shop"], "p": o["p"], "a": o["av"], **({"g": o["go"]} if links else {}), "e": o["eligible"], "st": o["stale"], "at": o["at"],
                   **({"sh": o["ship"]} if o.get("ship") is not None else {})} for o in offers]}


def shard_of(slug):
    return f'{int(hashlib.sha1(slug.encode()).hexdigest(), 16) % SHARDS:02x}'


def text_page(site, path, title, desc, inner, crumbs_title, index=True, cls="pg-text"):
    return site.layout(path, title, desc, f'<div class="prose">{inner}</div>', crumbs=[("Úvod", "/"), (crumbs_title, path)], index=index, page_class=cls)


def tool_links(links, published):
    """Comma list of category links that exist in this build (a category below the minimum is not published)."""
    ok = [f'<a href="{href}">{esc(label)}</a>' for href, label in links if href in published]
    return (", ".join(ok[:-1]) + " a " + ok[-1]) if len(ok) > 1 else "".join(ok)


CALC_ABOUT = (
    '<h2>Jak spočítat, kolik stojí krmení psa nebo kočky</h2>'
    '<p>Cena balení sama o sobě mnoho neřekne. Pytel granulí za 1 200 Kč může vyjít levněji než balení za 400 Kč, pokud vystačí třikrát déle. '
    'Proto počítáme cenu za den: <strong>cena za den = cena balení ÷ hmotnost balení v gramech × denní dávka v gramech</strong>. '
    'Z ní pak plyne cena za 30 dní a za rok i to, na kolik dní balení vystačí.</p>'
    '<h2>Kde vzít denní dávku</h2>'
    '<p>Doporučenou dávku uvádí výrobce na obalu v tabulce podle hmotnosti zvířete, u psů často i podle aktivity. Je to výchozí bod: '
    'zvíře, které se hodně hýbe, potřebuje víc, kastrované nebo starší zvíře často méně. Nejpřesnější je zadat, kolik zvíře opravdu sní, '
    'například zvážením misky po několik dní.</p>'
    '<h2>Proč nesrovnávat jen gramy</h2>'
    '<p>Dvě krmiva se stejnou cenou za kilogram nemusí vyjít stejně. Energeticky bohatší krmivo se dávkuje méně, takže denní náklady mohou být nižší, '
    'i když je cena za kilogram vyšší. Porovnávejte proto cenu za den při dávce, kterou pro každé krmivo uvádí výrobce. '
    'U kapsiček a konzerv počítá kalkulačka celou hmotnost multipacku.</p>'
    '<h2>Kde najdete ceny</h2>'
    '<p>Aktuální ceny balení a cenu za kilogram porovnáte v kategoriích {links}. '
    'U každého krmiva s uvedenou hmotností najdete kalkulačku přímo na stránce produktu.</p>')
CALC_LINKS = (("/psi/granule/", "granule pro psy"), ("/kocky/granule/", "granule pro kočky"),
              ("/psi/mokre-krmivo/", "konzervy pro psy"), ("/kocky/mokre-krmivo/", "kapsičky pro kočky"), ("/kategorie/", "všechny kategorie"))

GUIDE_ABOUT = (
    '<h2>Jak průvodce vybírá</h2>'
    '<p>Průvodce zúží nabídku podle druhu zvířete, typu krmiva nebo steliva, životní fáze, velikosti psa a nejvyšší ceny za jednotku. '
    'Vychází jen z údajů, které uvádí výrobce nebo obchod v názvu a parametrech produktu. Když údaj chybí, produkt neoznačíme jako vhodný, '
    'ale napíšeme, co o něm nevíme.</p>'
    '<h2>Podle čeho řadíme</h2>'
    '<p>U krmiv řadíme podle ceny za kilogram, u steliv podle ceny za kilogram nebo litr. Obě jednotky nepřevádíme, protože přepočet závisí na materiálu. '
    'Pořadí neovlivňuje provize obchodu. Krmiva nehodnotíme podle složení a nedáváme jim skóre; u veterinárních diet se řiďte veterinářem.</p>'
    '<h2>Krok za krokem</h2>'
    '<ol><li>Vyberte zvíře a co hledáte: granule, mokré krmivo, nebo stelivo.</li>'
    '<li>Upřesněte životní fázi (štěně, kotě, dospělý, senior) a u psa velikost plemene.</li>'
    '<li>Pokud chcete, zadejte nejvyšší cenu za kilogram, litr nebo kus. Dražší produkty se nezobrazí.</li>'
    '<li>Otevřete produkt a porovnejte nabídky obchodů včetně orientační dopravy.</li></ol>'
    '<h2>Rovnou do kategorií</h2><p>{links}.</p>')
GUIDE_LINKS = (("/psi/granule/pro-stenata/", "Granule pro štěňata"), ("/psi/granule/pro-velka-plemena/", "granule pro velká plemena"),
               ("/kocky/granule/", "granule pro kočky"), ("/kocky/stelivo/", "stelivo pro kočky"), ("/kategorie/", "všechny kategorie"))


def app_page(site, path, title, desc, h1, lead, app, crumbs_title, noscript, extra=""):
    """extra: server-rendered explanation below the tool, so an indexed tool page is not empty without JavaScript."""
    body = (f'<h1>{esc(h1)}</h1><p class="lead">{lead}</p><div id="app" data-app="{esc(app)}"><p class="js-only" role="status">Načítáme nástroj…</p></div>'
            f'<noscript><p class="warn">{noscript}</p></noscript>' + (f'<section class="prose tool-about">{extra}</section>' if extra else ""))
    return site.layout(path, title, desc, body, crumbs=[("Úvod", "/"), ("Nástroje", "/nastroje/"), (crumbs_title, path)], index=app in ("calc", "guide"), page_class=f"pg-app pg-{app}")


def main():
    synthetic = os.environ.get("ZV_SYNTHETIC") == "1"
    env = os.environ.get("ZV_ENV", "local")
    limits, features = S.limits(), S.features()
    shops = approved_shops(S.all_shops(), synthetic=synthetic, env=env)
    raw = {sid: data for sid, data in load_raw(synthetic).items() if sid in shops}
    for sid, data in raw.items():        # second line of defence: only OUR tracking links of THIS shop are published
        shop = shops[sid]
        ok = (lambda o: FD.click_ok(o.get("go") or "", shop)) if shop.get("network") in S.FEED_NETWORKS else \
             (lambda o: synthetic or OF.cj_click_ok(o.get("go") or "", S.EXPECTED_PID))
        data["offers"] = [o for o in data.get("offers") or [] if ok(o)]
    if not raw:
        sys.exit("no offers in data/raw - nothing to build (the last deployed version stays live)")
    prev = {} if synthetic else load_state()
    extras = []
    preserved = frozenset(json.loads((APP / "data/preserved-products.json").read_text()))
    variants, state, report = C.build(raw, prev, limits, shops, extras=extras, preserved=preserved)
    if not synthetic:
        restored = sum(v["slug"] in preserved and v["fresh"] for v in variants)
        print(f'Product continuity: {len(preserved)} reviewed, {report.get("preserved_active", 0)} with a fresh offer, {restored} published')
    extras = extras[:limits["max_extra_products"]]
    report["extra_products"] = len(extras)
    if not any(v["fresh"] for v in variants):
        sys.exit("no product with a fresh offer - refusing to publish a site that would only show stale prices")
    by_slug = {v["slug"]: v for v in variants}
    built = datetime.now(timezone.utc)
    # "Má smysl čekat?" / "Dnes se vyplatí": verdicts from our own daily minimum (visible text only, never JSON-LD)
    today = state.get("built") or built.strftime("%Y-%m-%d")
    deals = {}
    if features.get("deal_box"):
        for v in variants:
            if v["fresh"] and v["min_h"]:
                st = PS.price_stat(today, v["min_h"], v["history"])
                if st:
                    deals[v["slug"]] = st
    built_iso = built.strftime("%Y-%m-%dT%H:%M:%SZ")
    asset_v = hashlib.sha256(b''.join(p.name.encode() + b'\0' + p.read_bytes()
                                    for p in sorted((APP / "static/assets").glob("*")) if p.is_file())).hexdigest()[:12]

    # listings: species hubs + species x category, only with real content
    lists = L.primary_lists(variants, MIN_LIST)
    species_live = [sp for sp, _, _ in T.SPECIES if (sp, None) in lists]
    children_by_species, selection_diagnostics = {}, {}
    for sp in SPECIES_SLUG:
        rows = []
        children = L.child_lists(sp, lists, MIN_LIST, diagnostics=rows)
        selection_diagnostics[sp] = rows
        if sp in species_live:
            children_by_species[sp] = children
    published_paths = {f'/{SPECIES_SLUG[sp]}/' + (f'{category}/' if category else '') for sp, category in lists}
    published_paths.update(child['path'] for children in children_by_species.values() for child in children)
    guides = retained_guides(lists, children_by_species)
    published_paths.update(guides)
    published_paths.update({'/redakce/', '/kategorie/', '/pruvodce/', '/kalkulacka-krmeni/', '/seznam/', '/porovnat/', '/obchody/'})
    for collection, route in (('guides', 'poradna'), ('checklists', 'vybava'), ('breeds', 'plemena')):
        published_paths.add(f'/{route}/')
        published_paths.update(f'/{route}/{item["slug"]}/' for item in load_editorial()[collection])
    # Incomplete guides must not silently turn an otherwise valid page into thin content.
    category_texts = []
    for path, (sp, parent, child, title, _) in guides.items():
        category_texts.append({'path': path, 'canonical': path, 'species': T.SPECIES_LABEL[sp],
                               'level': 'Průvodce', 'title': title, **guide_metrics(guide_for(sp, parent, child))})
    for sp, category in lists:
        guide = guide_for(sp, category)
        if not guide:
            raise ValueError(f'no reviewed buying guide for {sp}/{category}')
        path = f'/{SPECIES_SLUG[sp]}/' + (f'{category}/' if category else '')
        category_texts.append({'path': path, 'canonical': L.canonical_parent(sp, category, lists) or path,
                               'species': T.SPECIES_LABEL[sp], 'level': 'Kategorie' if category else 'Hlavní přehled',
                               'title': L.category_title(sp, category) if category else L.HUB_H1[sp],
                               **guide_metrics(guide)})
    for sp, children in children_by_species.items():
        for child in children:
            guide = guide_for(sp, child['parent'], child['slug'])
            if not guide:
                raise ValueError(f'no reviewed buying guide for {child["path"]}')
            category_texts.append({'path': child['path'], 'canonical': child['path'],
                                   'species': T.SPECIES_LABEL[sp], 'level': 'Podkategorie',
                                   'title': child['label'], **guide_metrics(guide)})
    nav = [(T.SPECIES_LABEL[sp], f'/{SPECIES_SLUG[sp]}/') for sp in species_live]
    nav += [("Všechny kategorie", "/kategorie/"), ("Průvodce výběrem", "/pruvodce/"), ("Blog a rady", "/poradna/"),
            ("Výbava", "/vybava/"), ("Plemena", "/plemena/"), ("Nástroje", "/nastroje/")]
    site = Site(env, os.environ.get("GA4_ID", ""), nav, asset_v, built_iso)

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    shutil.copytree(APP / "static", DIST, dirs_exist_ok=True)
    # Version the entire module graph: app.js imports lib.js relatively. A query
    # string on app.js alone would leave the old lib.js cached for a year.
    asset_files = list((DIST / "assets").iterdir())
    hashed_assets = DIST / "assets" / asset_v
    hashed_assets.mkdir()
    for asset in asset_files:
        asset.rename(hashed_assets / asset.name)
    out = Out()
    out.files = sum(1 for p in DIST.rglob("*") if p.is_file())

    # Most specific reviewed brand page that lists the product (fewest items) -> linked from the product's brand.
    brand_paths = {}
    for children in children_by_species.values():
        for child in children:
            if child.get("brands"):
                for v in child["items"]:
                    if v["slug"] not in brand_paths or len(child["items"]) < brand_paths[v["slug"]][1]:
                        brand_paths[v["slug"]] = (child["path"], len(child["items"]))

    hubs = L.brand_hubs(variants, *L.brand_specs())
    for hub in hubs:
        for v in hub["items"]:
            brand_paths.setdefault(v["slug"], (hub["path"], len(hub["items"])))

    # Preserve the last known date across the signature upgrade on unchanged products.
    previous_mods = prev.get("lastmod", {})
    migrated = {}
    # A comparison needs a discoverable home. Keep unassigned variants usable by
    # search and barcode, without claiming an animal or indexing a disconnected island.
    listed_slugs = {v["slug"] for sp in species_live for v in lists[(sp, None)]}
    listed_slugs.update(brand_paths)
    # product pages
    for v in variants:
        out.rank[f'/produkt/{v["slug"]}/'] = (-len({o["shop"] for o in v["offers"] if o["eligible"]}), not v.get("live"), v["title"])
        path = f'/produkt/{v["slug"]}/'
        brand = brand_paths.get(v["slug"])
        index = comparable(v) and v["slug"] in listed_slugs
        sig = None
        if index:
            offers = sorted((o["shop"], o["p"]) for o in v["offers"] if o["eligible"])
            sig = "p2:" + SEO.signature(v["title"], v["img"], offers, v["brand"], v["gtin"], v["size"], v["desc"],
                                         v["species"], v["category"], v["life_stage"], v["dog_size"], v["vet_diet"],
                                         brand, [(slug, by_slug[slug]["min_h"]) for slug in v["siblings"]])
            old = previous_mods.get(path)
            if old and old[0] == SEO.signature(v["title"], v["img"], offers):
                migrated[path] = [sig, old[1]]
        out.page(path, product_page(site, v, shops, limits, features, by_slug, built_iso, species_live, lists, brand,
                                    listed=v["slug"] in listed_slugs, deal=deals.get(v["slug"]), today=today),
                 index=index, sig=sig)

    # Capped-out products join the category and subcategory filters (not the hubs: they would repeat every row).
    extra_lists = L.primary_lists(extras, 0)
    extra_for = {}
    for sp in species_live:
        for c in L.CATEGORY_ORDER:
            if (sp, c) in lists and not L.canonical_parent(sp, c, lists):
                extra_for[f'{SPECIES_SLUG[sp]}-{c}'] = extra_lists.get((sp, c), [])
        for child in children_by_species[sp]:
            extra_for[f'{SPECIES_SLUG[sp]}-{child["parent"]}-{child["slug"]}'] = \
                [v for v in extra_lists.get((sp, child["parent"]), ()) if L.matches_selection(v, child)]
    extra_for = fit_extras(extra_for, limits["max_extra_bytes"])
    report["extra_bytes"] = sum(len(json.dumps(extra_row(v), ensure_ascii=False, separators=(",", ":")).encode()) + 1
                                for rows in extra_for.values() for v in rows)

    render_retained_guides(site, out, guides, shops, published_paths)
    print("Buying guides in place of low-stock listings:", sorted(guides))
    # Species hubs, stable parent URLs and finite useful subcategories.
    category_report = {}
    for sp in species_live:
        base = f'/{SPECIES_SLUG[sp]}/'
        cats = [(c, lists[(sp, c)]) for c in L.CATEGORY_ORDER if (sp, c) in lists]
        children = children_by_species[sp]
        entries = L.category_entries(sp, lists, children)
        listing_pages(site, out, base, L.HUB_H1[sp], L.hub_intro(sp), lists[(sp, None)], shops,
                      [("Úvod", "/"), (L.HUB_H1[sp], base)], SPECIES_SLUG[sp],
                      description=L.description(sp, f=L.facts(lists[(sp, None)])), title=L.hub_title(sp, L.facts(lists[(sp, None)])),
                      products_heading=f'Srovnání cen potřeb pro {SP_DAT[sp]}',
                      navigation=L.category_navigation(entries, f'Kategorie potřeb pro {SP_DAT[sp]}')
                                 + guide_navigation(guides, sp)
                                 + '<p class="category-directory-link"><a href="/kategorie/">Prohlédnout všechny kategorie</a></p>',
                      help_html=L.hub_help(sp, lists, published_paths))
        category_report[sp] = {"products": len(lists[(sp, None)]), "tiles": len(entries),
                               "categories": {c: len(items) for c, items in cats},
                               "subcategories": {x["path"]: len(x["items"]) for x in children},
                               "guides": 1 + len(cats) + len(children)}
        for c, items in cats:
            path = f'{base}{CAT_SLUG[c]}/'
            h1 = L.category_title(sp, c)
            intro = L.intro(sp, c)
            f = L.facts(items)
            subnav = L.category_navigation(L.category_entries(sp, lists, children, c), f'{h1}: podkategorie', f'sub-{c}-h', max_visible=8)
            listing_pages(site, out, path, h1, intro, items, shops,
                          [("Úvod", "/"), (L.HUB_H1[sp], base), (h1, path)], f'{SPECIES_SLUG[sp]}-{c}',
                          description=L.description(sp, c, f=f), title=L.page_title(L.seo_name(sp, c), f), navigation=subnav + guide_navigation(guides, sp, c),
                          help_html=L.category_help(sp, c, items, children, published_paths) + buying_guide_links(sp, c, None, published_paths), canonical_path=L.canonical_parent(sp, c, lists),
                          extra=extra_for.get(f'{SPECIES_SLUG[sp]}-{c}', ()))
        for child in children:
            parent = child["parent"]
            back = f'<p class="category-back"><a href="{base}{parent}/">Všechny: {esc(L.category_title(sp, parent))}</a></p>'
            child_lead = guide_for(sp, parent, child['slug']).get('lead') or child['intro']
            listing_pages(site, out, child["path"], child["label"], child_lead, child["items"], shops,
                          [("Úvod", "/"), (L.HUB_H1[sp], base), (L.category_title(sp, parent), f'{base}{parent}/'), (child["label"], child["path"])],
                          f'{SPECIES_SLUG[sp]}-{parent}-{child["slug"]}', description=L.description(sp, parent, child["label"], f=L.facts(child["items"])),
                          title=L.page_title(L.child_seo_name(sp, parent, child["slug"], child["label"]), L.facts(child["items"])), navigation=back,
                          help_html=render_guide(child['label'], sp, parent, child['slug'], published_paths) + buying_guide_links(sp, parent, child['slug'], published_paths),
                          extra=extra_for.get(f'{SPECIES_SLUG[sp]}-{parent}-{child["slug"]}', ()))
    # Brand hubs (computed before the product pages, whose brand link falls back to the hub)
    for hub in hubs:
        children = [(c["path"], c["label"]) for kids in children_by_species.values() for c in kids
                    if any(L.brand_matches(b, hub["prefixes"]) for b in c.get("brands") or [])]
        f = L.facts(hub["items"])
        listing_pages(site, out, hub["path"], hub["name"], L.brand_intro(hub["name"], hub["items"]), hub["items"], shops,
                      [("Úvod", "/"), ("Značky", "/znacky/"), (hub["name"], hub["path"])], f'znacky-{hub["slug"]}',
                      description=SEO.fit_sentences(f'{hub["name"]}: {f["fresh"]} produktů {L._shops_word(f["shops"])}'
                                                    + (f' od {L._price_word(f["min_h"])}' if f.get("min_h") else "")
                                                    + '. Porovnejte ceny českých obchodů a vyberte nejvýhodnější nabídku.'),
                      title=L.page_title(hub["name"], f),
                      products_heading=f'Produkty {hub["name"]}: srovnání cen',
                      navigation=L.brand_navigation(hub["name"], hub["items"], children, published_paths))
    if hubs:
        out.page('/znacky/', site.layout('/znacky/', 'Značky krmiv a chovatelských potřeb: srovnání cen | Zvířátkům.cz',
                 'Nejhledanější značky krmiv a chovatelských potřeb: Brit, Royal Canin, Yoggies, Carnilove a další. Všechny produkty značky s cenami českých obchodů.',
                 L.brand_directory(hubs), crumbs=[('Úvod', '/'), ('Značky', '/znacky/')], page_class='pg-category-directory'), index=True)
    directory_path = '/kategorie/'
    out.page(directory_path, site.layout(directory_path, 'Všechny kategorie chovatelských potřeb | Zvířátkům.cz',
             'Přehled kategorií pro psy, kočky, hlodavce, ptáky i další zvířata. Konkrétní typy potřeb, rady k výběru a srovnání cen obchodů.',
             L.category_directory(lists, children_by_species)
             + ('<p><a href="/znacky/">Všechny značky v katalogu</a></p>' if hubs else ''), crumbs=[('Úvod', '/'), ('Všechny kategorie', directory_path)],
             page_class='pg-category-directory'), index=True)
    out.write('/data/categories.json', json.dumps(category_report, ensure_ascii=False, separators=(',', ':')))
    print('category coverage: ' + json.dumps(category_report, ensure_ascii=False, separators=(',', ':')))
    # Operational coverage is kept separate from shopper navigation. Counts refer
    # to this published catalogue, not to all products that a merchant may sell.
    coverage_reasons = {}
    for rows in selection_diagnostics.values():
        for row in rows:
            coverage_reasons[row['reason']] = coverage_reasons.get(row['reason'], 0) + 1
    coverage = {'version': 1, 'built': built_iso, 'scope': 'published_catalogue',
                'minimum_fresh_products': MIN_LIST,
                'defined': sum(map(len, selection_diagnostics.values())),
                'published': sum(map(len, children_by_species.values())),
                'reasons': coverage_reasons, 'species': selection_diagnostics}
    out.write('/data/category-coverage.json', json.dumps(coverage, ensure_ascii=False, separators=(',', ':')))
    # UTF-8 BOM and semicolons make the operational export usable in Czech Excel.
    export = io.StringIO(newline='')
    writer = csv.writer(export, delimiter=';')
    writer.writerow(['Zvíře', 'Kategorie', 'Cílová URL', 'Stav', 'Produkty', 'Aktuální produkty',
                     'Minimum aktuálních produktů', 'Dotaz Ahrefs CZ', 'Odhad měsíční hledanosti',
                     'Datum ověření hledanosti', 'Duplicitní cílová URL'])
    reason_labels = {'published': 'Zveřejněno', 'parent_not_published': 'Nezveřejněný rodič',
                     'no_matches': 'Bez shody v publikovaném katalogu', 'below_minimum': 'Málo aktuálních produktů',
                     'same_as_parent': 'Stejné produkty jako rodič', 'duplicate': 'Stejné produkty jako jiná podkategorie'}
    for sp, rows in selection_diagnostics.items():
        for row in rows:
            demand = row.get('demand') or {}
            writer.writerow([T.SPECIES_LABEL[sp], row['label'], SITE + row['path'], reason_labels[row['reason']],
                             row['matched_count'], row['fresh_count'], row['minimum'], demand.get('keyword', ''),
                             demand.get('volume', ''), demand.get('checked', ''),
                             SITE + row['duplicate_of'] if row.get('duplicate_of') else ''])
    out.write('/data/category-demand.csv', '\ufeff' + export.getvalue())
    text_export = io.StringIO(newline='')
    text_writer = csv.writer(text_export, delimiter=';')
    text_writer.writerow(['Zvíře', 'Úroveň', 'Kategorie', 'URL', 'Kanonická URL', 'Obsahový profil',
                          'Slova průvodce', 'Znaky krátkého úvodu', 'Tematické oddíly', 'Zodpovězené otázky',
                          'Srovnávací tabulky', 'Podkladové zdroje', 'Datum kontroly'])
    for row in sorted(category_texts, key=lambda row: row['path']):
        text_writer.writerow([row['species'], row['level'], row['title'], SITE + row['path'], SITE + row['canonical'],
                              row['profile_id'], row['words'], row['lead_chars'], row['sections'], row['questions'],
                              row['tables'], row['sources'], row['reviewed']])
    out.write('/data/category-texts.csv', '\ufeff' + text_export.getvalue())
    print('category text summary: ' + json.dumps({
        'pages': len(category_texts), 'profiles': len({row['profile_id'] for row in category_texts}),
        'words_min': min((row['words'] for row in category_texts), default=0),
        'words_median': median(row['words'] for row in category_texts) if category_texts else 0,
        'words_max': max((row['words'] for row in category_texts), default=0),
        'pages_with_sections': sum(row['sections'] >= 2 for row in category_texts),
        'pages_with_short_lead': sum(0 < row['lead_chars'] <= 320 for row in category_texts)
    }, separators=(',', ':')))
    print('category publication summary: ' + json.dumps({k: v for k, v in coverage.items() if k != 'species'}, separators=(',', ':')))
    if not synthetic:
        print('unpublished category selections: ' + json.dumps(
            [{key: value for key, value in row.items()
              if key in {'path', 'reason', 'matched_count', 'fresh_count', 'parent_count', 'duplicate_of'}}
             for rows in selection_diagnostics.values() for row in rows if row['reason'] != 'published'],
            ensure_ascii=False, separators=(',', ':')))

    editorial_report = build_editorial_pages(out, site, variants, shops, card_fn=card,
                                             listing_paths=published_paths)
    small_packs = small_food_packs(variants) if features.get("samples_small_packs") else []
    if small_packs:
        small_body = ('<h1>Malá balení krmiva</h1><p class="lead">Kompletní krmiva pro psy a kočky v balení do 500 g. '
                      'Menší balení může pomoci vyzkoušet, zda zvíře nové krmivo přijímá. Nejde o vzorky zdarma ani o záruku snášenlivosti.</p>'
                      '<p>Porovnejte druh zvířete, životní fázi, složení a cenu za kilogram. '
                      'Režim změny krmiva ověřte u výrobce; při zdravotních potížích u veterináře. Multipack počítáme podle celkové hmotnosti.</p>'
                      f'<ul class="grid">{"".join(card(v, shops) for v in small_packs[:72])}</ul>')
        out.page('/mala-baleni/', site.layout('/mala-baleni/', 'Malá balení krmiva do 500 g',
                 'Porovnání malých balení kompletních krmiv pro psy a kočky. Skutečné nabídky, hmotnost a cena za kilogram.',
                 small_body, crumbs=[('Úvod', '/'), ('Malá balení', '/mala-baleni/')]), index=True)

    # client data: product shards, search index, guide data, shops
    shards = {}
    for v in variants:
        shards.setdefault(shard_of(v["slug"]), {})[v["slug"]] = client_row(v)
    for k, rows in shards.items():
        out.write(f'/data/p/{k}.json', json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    out.write("/data/search.json", json.dumps([[v["slug"], v["title"], v["min_h"], v["img"]] for v in variants], ensure_ascii=False, separators=(",", ":")))
    eans = {}
    for v in variants:
        if v.get("gtin"):
            eans.setdefault(v["gtin"], []).append(v["slug"])
    out.write("/data/ean.json", json.dumps(eans, ensure_ascii=False, separators=(",", ":")))
    out.write("/data/guide.json", json.dumps([client_row(v, current_only=True, best_only=True) for v in variants if v["category"] in T.FOOD_CATS | {"stelivo"} and v["fresh"]],
                                            ensure_ascii=False, separators=(",", ":")))
    pub_shops = {sid: {"name": s["name"], "domain": s["domain"], "shipping": s.get("shipping"),
                      **({"logo": s["logo"], "lw": s["lw"], "lh": s["lh"]} if s.get("logo") else {})} for sid, s in shops.items() if s.get("enabled")}
    out.write("/data/shops.json", json.dumps(pub_shops, ensure_ascii=False, separators=(",", ":")))
    out.write("/data/meta.json", json.dumps({"built": built_iso, "stale_after_hours": limits["stale_after_hours"], "shards": SHARDS}))

    # home
    multi = sorted([v for v in variants if len([o for o in v["offers"] if o["eligible"]]) > 1], key=lambda v: -len(v["offers"]))[:10]
    species_icons = {"pes": "dog", "kocka": "cat", "hlodavci": "rabbit", "ptaci": "bird", "ryby": "fish", "teraristika": "reptile", "kone": "horse", "farma": "hen"}
    hubs = "".join(f'<li><a href="/{SPECIES_SLUG[sp]}/"><span class="species-symbol">{icon(species_icons[sp])}</span>'
                   f'<span class="species-name">{esc(T.SPECIES_LABEL[sp])}</span><span class="species-count">{len(lists[(sp, None)])} produktů</span>'
                   f'{icon("arrow-right", "icon species-arrow")}</a></li>' for sp in species_live)
    n_shops = len({o["shop"] for v in variants for o in v["offers"] if o["eligible"]})
    live_shops = [shops[sid] for sid in shops if any(o["shop"] == sid and o["eligible"] for v in variants for o in v["offers"])]
    logo_strip = shop_strip(live_shops)

    latest_articles = home_latest_articles(load_editorial())
    home_products = (f'<section class="home-section"><div class="section-heading"><div><p class="eyebrow">Jeden produkt, více možností</p>'
                     f'<h2>Porovnejte, kde nakoupit</h2><p>Stejná varianta produktu v nabídce několika obchodů.</p></div>'
                     f'<a class="text-link" href="#druhy">Prohlédnout kategorie {icon("arrow-right")}</a></div>'
                     f'<ul class="grid home-product-grid">{"".join(card(v, shops) for v in multi)}</ul></section>') if multi else ''
    deal_home, NBSP = "", "\u00a0"
    if features.get("deal_box"):
        in_stock = [v for v in variants if v["fresh"] and v["img"]]
        good, picks = PS.home_picks([(deals[v["slug"]], v) for v in in_stock if v["slug"] in deals])
        if picks:
            deal_home = (f'<section class="home-section home-deals" aria-labelledby="h-deals"><div class="section-heading"><div><p class="eyebrow">Podle naší historie cen</p>'
                         f'<h2 id="h-deals">Dnes se vyplatí</h2></div></div>'
                         f'<p class="deal-strip">Dnes je levněji než obvykle <b>{len(good)}</b> {"produkty" if len(good) < 5 else "produktů"} '
                         f'z {f"{len(in_stock):,}".replace(",", NBSP)} skladem. '
                         f'U ostatních je cena běžná, nebo vyšší než obvykle. <small>Ceny z {cz_date(today)}.</small></p>'
                         f'<ul class="grid home-product-grid">{"".join(card(v, shops, usual=st["usual"]) for st, v in picks)}</ul></section>')
    home = (
        '<section class="hero"><div class="hero-copy"><p class="eyebrow">Pro ně to pravé. Pro vás přehledně.</p>'
        '<h1>Srovnání cen<br><span>chovatelských potřeb</span></h1>'
        f'<p class="lead">Granule, krmivo, výbava i každodenní péče. Porovnejte ceny {L._shops_word(n_shops)} a vyberte s rozmyslem pro svého parťáka.</p>'
        f'<div class="hero-actions"><a class="btn" href="#druhy">Vybrat podle zvířete {icon("arrow-right")}</a>'
        '<a class="btn alt" href="/pruvodce/">Pomoci s výběrem</a></div>'
        f'<p class="hero-note">{icon("check")} Zdarma a bez registrace <span>·</span> Nákup přímo u obchodu</p></div>'
        '<div class="hero-visual"><img src="/img/brand/hero-pets.webp" width="1448" height="1086" alt="Ilustrace psa a kočky vedle sebe" fetchpriority="high" decoding="async">'
        f'<div class="hero-label">{icon("heart")}<span>Malí i velcí.<strong>Všichni naši.</strong></span></div></div></section>'
        '<section id="druhy" class="home-section"><div class="section-heading"><div><p class="eyebrow">Každý parťák je jiný</p>'
        '<h2>Pro koho dnes vybíráte?</h2></div><span class="section-hint">Začněte svým zvířetem</span></div>'
        f'<ul class="species-grid" data-count="{len(species_live)}">{hubs}</ul></section>'
        '<section class="returning" data-returning hidden aria-label="Vaše uložené věci"></section>'
        '<ul class="benefits" aria-label="Proč vybírat u nás">'
        f'<li>{icon("bag")}<div><b>České obchody na jednom místě</b><span>Zapojené e-shopy: {n_shops}. Ceny s datem načtení.</span></div></li>'
        f'<li>{icon("calculator")}<div><b>Malé balení, nebo velký pytel?</b><span>Porovnejte cenu za kg i náklady na krmení.</span></div></li>'
        f'<li>{icon("shield")}<div><b>Výběr, kterému rozumíte</b><span>Pořadí cenových nabídek neovlivňuje provize.</span></div></li></ul>'
        f'{logo_strip}{deal_home}{home_products}'
        '<section class="home-section"><div class="section-heading"><div><p class="eyebrow">O něco méně starostí</p>'
        '<h2>Co právě potřebujete vyřešit?</h2></div></div><ul class="journey-grid">'
        f'<li><a class="journey-card" href="/vybava/"><span class="journey-icon">{icon("paw")}</span><h3>Doma bude nový mazlíček</h3>'
        f'<p>Připravte si výbavu a odškrtněte, co už máte. Dokupte jen to, co chybí.</p><span class="text-link">Otevřít checklist {icon("arrow-right")}</span></a></li>'
        f'<li><a class="journey-card" href="/kalkulacka-krmeni/"><span class="journey-icon">{icon("calculator")}</span><h3>Kolik nás stojí krmení?</h3>'
        f'<p>Z ceny balení a vaší denní dávky spočítejte náklady na den i měsíc.</p><span class="text-link">Spočítat náklady {icon("arrow-right")}</span></a></li>'
        f'<li><a class="journey-card" href="/seznam/"><span class="journey-icon">{icon("list")}</span><h3>Chci koupit to osvědčené</h3>'
        f'<p>Uložte oblíbené produkty. Při dalším nákupu se k nim snadno vrátíte.</p><span class="text-link">Můj nákupní seznam {icon("arrow-right")}</span></a></li></ul></section>'
        '<section class="care-banner"><div><p class="eyebrow">Váš malý chovatelský pomocník</p><h2>Pamatujte si hezké chvíle.<br>Ostatní si poznamenejte.</h2>'
        '<p>Profily mazlíčků, výdaje, vlastní termíny a zkušenosti s produkty. Vše přehledně a bez účtu.</p>'
        f'<a class="btn" href="/nastroje/">Objevit všechny nástroje {icon("arrow-right")}</a></div>'
        '<ul class="care-links">'
        f'<li><a href="/hlidani/">{icon("bell")}<span><b>Hlídání ceny</b><small>Kontrola při další návštěvě</small></span>{icon("arrow-right")}</a></li>'
        f'<li><a href="/vydaje/">{icon("wallet")}<span><b>Výdaje za mazlíčky</b><small>Vlastní přehled po měsících</small></span>{icon("arrow-right")}</a></li>'
        f'<li><a href="/denik/">{icon("calendar")}<span><b>Deník a připomínky</b><small>Poznámky a export do kalendáře</small></span>{icon("arrow-right")}</a></li></ul></section>'
        f'{latest_articles}'
        '<section class="transparency"><div><p class="eyebrow">Na rovinu</p><h2>Víte, odkud naše ceny pocházejí.</h2></div>'
        f'<div><p>Ceny načítáme z partnerských feedů obchodů. U nabídek uvádíme datum aktualizace; po {limits["stale_after_hours"]} hodinách je označíme jako zastaralé. '
        'Nákup dokončíte ve vybraném e-shopu, kde si ověříte aktuální cenu i dopravu.</p>'
        f'<a class="text-link" href="/jak-to-funguje/">Jak web funguje a z čeho žije {icon("arrow-right")}</a></div></section>')
    org = {"@type": "Organization", "@id": SITE + "/#org", "name": "Zvířátkům", "url": SITE + "/",
           "logo": SITE + "/img/brand/mark.svg", "email": OPERATOR["email"],
           "description": "Srovnávač cen krmiv a chovatelských potřeb z českých e-shopů."}
    home_ld = jsonld({"@context": "https://schema.org", "@graph": [
        org, {"@type": "WebSite", "@id": SITE + "/#web", "name": "Zvířátkům", "alternateName": ["Zvířátkům.cz", "zviratkum.cz"],
              "url": SITE + "/", "inLanguage": "cs", "publisher": {"@id": SITE + "/#org"}}]})
    out.page("/", site.layout("/", f"Chovatelské potřeby a krmivo: srovnání cen {L._shops_word(n_shops)} | Zvířátkům",
                              f"Srovnání cen granulí, krmiv a chovatelských potřeb {L._shops_word(n_shops)}: psi, kočky, hlodavci, ptáci, akvaristika i koně. Cena za kilogram a nákupní seznam.",
                              home, index=True, extra_head=home_ld, page_class="pg-home",
                              image={"src": "/img/brand/hero-pets.webp", "width": 1448, "height": 1086, "alt": "Pes a kočka vedle sebe"}), index=True)

    # tools (client-side; personal data never leaves the browser)
    tools = [
        ('/pruvodce/', 'Průvodce výběrem', 'Užší výběr podle potřeb zvířete a údajů, které o produktu máme.'),
        ('/kalkulacka-krmeni/', 'Kalkulačka krmení', 'Cena za den, měsíc a rok z vaší denní dávky.'),
        ('/seznam/', 'Nákupní seznam', 'Uložené produkty, součet po obchodech a odkazy k nákupu.'),
        ('/moji-mazlicci/', 'Moji mazlíčci', 'Produkty jednotlivých zvířat a odhad, kdy dojde balení.'),
        ('/hlidani/', 'Hlídání ceny a dostupnosti', 'Cílové ceny a kontrola nabídek při další návštěvě.'),
        ('/vydaje/', 'Výdaje za mazlíčky', 'Vlastní nákupy a přehled za měsíc i za jednotlivá zvířata.'),
        ('/denik/', 'Deník a připomínky', 'Vaše poznámky, zvolené termíny a export do kalendáře.'),
        ('/skenovat/', 'Hledání podle čárového kódu', 'Zadejte EAN z obalu, nebo použijte kameru podporovaného prohlížeče.'),
        ('/zkusenosti/', 'Moje zkušenosti', 'Soukromé poznámky k produktům, které se vám osvědčily.'),
        ('/vybava/', 'Seznam výbavy', 'Praktické checklisty pro nového psa nebo kočku.'),
    ]
    if small_packs:
        tools.append(('/mala-baleni/', 'Malá balení krmiva', 'Kompletní krmiva pro psy a kočky do 500 g.'))
    tool_icons = {'/pruvodce/': 'search', '/kalkulacka-krmeni/': 'calculator', '/seznam/': 'list', '/moji-mazlicci/': 'paw',
                  '/hlidani/': 'bell', '/vydaje/': 'wallet', '/denik/': 'calendar', '/skenovat/': 'barcode',
                  '/zkusenosti/': 'heart', '/vybava/': 'bag', '/mala-baleni/': 'bowl'}
    tools_body = ('<div class="tool-directory"><p class="eyebrow">Méně starostí. Více společného času.</p><h1>Nástroje pro život s mazlíčky</h1><p class="lead">Vyberte produkt, spočítejte náklady a mějte své poznámky pohromadě. '
                  'Nástroje jsou zdarma a nevyžadují účet.</p><p class="directory-note">Osobní záznamy se ukládají jen v tomto prohlížeči. '
                  'Pro přenos na jiné zařízení použijte export a import. Po vymazání dat prohlížeče se bez vlastní zálohy neobnoví.</p>'
                  '<ul class="hubs">' + ''.join(f'<li><a href="{path}"><span class="tool-icon">{icon(tool_icons[path])}</span><b>{esc(label)}</b><span>{esc(desc)}</span>'
                  f'{icon("arrow-right")}</a></li>' for path, label, desc in tools) + '</ul></div>')
    out.page('/nastroje/', site.layout('/nastroje/', 'Nástroje pro majitele mazlíčků',
             'Kalkulačka krmení, nákupní seznam, hlídání cen, výdaje, deník a hledání podle EAN. Zdarma a bez registrace.',
             tools_body, crumbs=[('Úvod', '/'), ('Nástroje', '/nastroje/')]), index=True)
    new_apps = [
        ('/vydaje/', 'expenses', 'Výdaje za mazlíčky', 'Zapište si vlastní nákupy a sledujte výdaje po měsících, kategoriích a zvířatech. Částky vyplňujete ručně, nejde o bankovní napojení.'),
        ('/denik/', 'diary', 'Deník a připomínky', 'Poznámky k péči a termíny, které si zvolíte sami. Událost si můžete uložit do svého kalendáře. Web neposílá upozornění na pozadí a neurčuje zdravotní plán.'),
        ('/hlidani/', 'watch', 'Hlídání ceny a dostupnosti', 'Uložte produkt a cílovou cenu. Nabídky zkontrolujeme při otevření této stránky podle posledního načtení katalogu. Hlídání neposílá e-maily ani upozornění na pozadí.'),
        ('/skenovat/', 'scan', 'Najít produkt podle čárového kódu', 'Zadejte EAN nebo UPC z obalu. V podporovaném prohlížeči můžete zapnout kameru. Vyhledáváme jen v našem katalogu, snímky nikam neodesíláme.'),
        ('/zkusenosti/', 'notes', 'Moje zkušenosti s produkty', 'Poznamenejte si, co se vašemu zvířeti osvědčilo a co příště vynechat. Jde o vaše soukromé poznámky, které nikdo další nevidí.'),
    ]
    for path, app, title, lead in new_apps:
        out.page(path, app_page(site, path, title, lead, title, esc(lead), app, title,
                               'Tento nástroj potřebuje JavaScript. Katalog a poradnu můžete procházet i bez něj.'))
    out.page("/kalkulacka-krmeni/", app_page(site, "/kalkulacka-krmeni/", "Kalkulačka krmení – cena za den, měsíc a rok", "Spočítejte, kolik stojí krmení na den, měsíc a rok a na jak dlouho vystačí balení. Výpočet z vámi zadané denní dávky.",
                                             "Kalkulačka krmení", "Cena balení, jeho hmotnost a denní dávka stačí na výpočet ceny za den, 30 dní a rok. Produkt můžete vybrat z našeho srovnání, nebo údaje zadat ručně.",
                                             "calc", "Kalkulačka krmení", "Kalkulačka potřebuje zapnutý JavaScript. Vzorec: cena za den = cena balení ÷ hmotnost balení v gramech × denní dávka v gramech.",
                                             extra=CALC_ABOUT.format(links=tool_links(CALC_LINKS, published_paths))), index=True)
    out.page("/pruvodce/", app_page(site, "/pruvodce/", "Průvodce výběrem krmiva a steliva", "Pár otázek a užší výběr krmiv a steliv podle druhu zvířete, fáze života a rozpočtu. Vysvětlíme, proč produkt odpovídá a co o něm nevíme.",
                                    "Průvodce výběrem", "Vyberte zvíře, krmivo nebo stelivo a svůj rozpočet. Ukážeme odpovídající produkty, ceny za kilogram či litr a nabídky obchodů.",
                                    "guide", "Průvodce výběrem", "Průvodce potřebuje zapnutý JavaScript.", extra=GUIDE_ABOUT.format(links=tool_links(GUIDE_LINKS, published_paths))), index=True)
    out.page("/porovnat/", app_page(site, "/porovnat/", "Porovnání produktů", "Porovnání až čtyř vybraných produktů.", "Porovnání produktů",
                                    "Vedle sebe až čtyři produkty: balení, cena za jednotku, typ krmiva a dlouhodobé náklady při vaší dávce. Výběr se ukládá jen ve vašem prohlížeči.",
                                    "compare", "Porovnání", "Porovnání potřebuje zapnutý JavaScript."))
    out.page("/seznam/", app_page(site, "/seznam/", "Můj nákupní seznam", "Nákupní seznam uložený ve vašem prohlížeči.", "Můj nákupní seznam",
                                  "Seznam se ukládá jen v tomto prohlížeči. Do jiného zařízení ho přenesete exportem.", "list", "Nákupní seznam",
                                  "Nákupní seznam potřebuje zapnutý JavaScript."))
    out.page("/moji-mazlicci/", app_page(site, "/moji-mazlicci/", "Moji mazlíčci", "Profily zvířat uložené ve vašem prohlížeči.", "Moji mazlíčci",
                                         "Profil pomáhá předvyplnit filtry a odhadnout, kdy dojde krmivo. Ukládá se jen v tomto prohlížeči; nikam ho neposíláme.", "pets", "Moji mazlíčci",
                                         "Profily potřebují zapnutý JavaScript."))
    out.page("/hledat/", site.layout("/hledat/", "Hledání", "Hledání v nabídce Zvířátkům.", '<h1>Hledání</h1><div id="app" data-app="search"></div><noscript><p class="warn">Hledání potřebuje JavaScript. Projděte zatím kategorie v menu.</p></noscript>',
                                     crumbs=[("Úvod", "/"), ("Hledání", "/hledat/")], index=False, page_class="pg-app"))

    # info pages
    out.page("/redakce/", editorial_profile(site, limits["stale_after_hours"]), index=True)
    shop_rows = "".join(
        f'<tr><th scope="row"><span class="offer-shop">{shop_logo(s)}<span>{esc(s["name"])}</span></span></th><td>{esc(s["domain"])}</td><td class="num">{sum(1 for v in variants for o in v["offers"] if o["shop"] == sid and o["eligible"])}</td>'
        f'<td>{shipping_html(s)}</td><td>{local_time(raw[sid]["fetched_at"]) if sid in raw else "–"}</td></tr>'
        for sid, s in shops.items() if s.get("enabled"))
    out.page("/obchody/", text_page(site, "/obchody/", "Obchody, které srovnáváme", "Seznam e‑shopů s chovatelskými potřebami, jejichž ceny srovnáváme.",
                                    f'<h1>Obchody, které srovnáváme</h1><p>Srovnáváme jen obchody, se kterými máme schválenou partnerskou spolupráci a které posílají ceny v korunách. '
                                    f'Lékárny zařazujeme jen se sekcí krmiv a pamlsků, léky a přípravky ne.</p>'
                                    f'<div class="tbl-wrap" data-scroll><table class="spec"><thead><tr><th>Obchod</th><th>Web</th><th>Aktuální nabídky</th><th>Doprava</th><th>Poslední načtení</th></tr></thead><tbody>{shop_rows}</tbody></table></div>'
                                    f'<p class="muted small">Loga a názvy obchodů jsou ochranné známky jejich vlastníků. Používáme je jen k označení, ve kterém obchodě nabídka je.</p>',
                                    "Obchody"), index=True)
    out.page("/jak-to-funguje/", text_page(site, "/jak-to-funguje/", "Jak to funguje a z čeho žijeme", "Odkud bereme ceny, jak párujeme produkty, jak počítáme cenu za kilogram a den a jak web vydělává.", f'''
<h1>Jak to funguje a z čeho žijeme</h1>
<p><a href="/redakce/">Kdo připravuje články a jak ověřujeme podklady</a></p>
<h2>Odkud jsou ceny</h2><p>Ceny, dostupnost, obrázky a popisy posílají obchody v produktových feedech, přes partnerské sítě nebo přímo. Načítáme je jednou denně. U každé nabídky vidíte, kdy jsme ji načetli. Nabídku starší než {limits["stale_after_hours"]} hodin označíme jako zastaralou a nepočítáme ji do nejnižší ceny. Platí vždy cena v obchodě.</p>
<h2>Jak poznáme stejný produkt</h2><p>Nabídky různých obchodů spojíme jen podle platného čárového kódu (EAN), nebo podle značky, kódu výrobce a stejné velikosti balení. Jinou příchuť, recepturu, gramáž nebo multipack nikdy nespojujeme jen kvůli podobnému názvu. Když si nejsme jistí, necháme produkty zvlášť.</p>
<h2>Cena za kilogram a za den</h2><p>Velikost balení čteme z názvu produktu, případně z údajů obchodu. U multipacku počítáme počet kusů i obsah jednoho kusu. Litry steliva na kilogramy nepřevádíme. Cenu za den počítá kalkulačka z denní dávky, kterou zadáte vy; plemeno ani hmotnost za vás nehádáme. Stejný počet gramů dvou různých krmiv neznamená stejnou výživu.</p>
<h2>Krmiva a zdraví</h2><p>Neposuzujeme, které krmivo je zdravější, a nedáváme žádné skóre podle procenta masa ani bez obilovin. Filtr podle složení nezaručuje bezpečnost při alergii. U veterinárních diet se řiďte veterinářem.</p>
<h2>Doprava</h2><p>Poštovné zjišťujeme z veřejných ceníků obchodů pro doručení v ČR. Uvádíme nejlevnější doložený použitelný tarif jako cenu „od“, včetně podmínek dopravy zdarma. Pokud známe hmotnost zboží, zohledňujeme zveřejněné hmotnostní limity. Hmotnost obalu, rozměry a případné zvláštní příplatky potvrdí až obchod.</p>
<p>V podmínkách u nabídky najdete zdroj a datum kontroly. Bezplatný osobní odběr, klubové slevy a krátkodobé kupóny do běžného poštovného nezapočítáváme. Pokud si ceníky odporují nebo cenu nezveřejňují, cenu nevymýšlíme. Pořadí produktových nabídek se řídí cenou zboží bez dopravy.</p>
<h2>Jak web vydělává</h2><p>Odkazy do obchodů jsou partnerské. Když přes ně nakoupíte, obchod nám může zaplatit provizi. Cenu pro vás to nemění. Pořadí nabídek provize neovlivňuje: řadíme podle ceny a počtu obchodů s aktuální nabídkou. Placené pozice nemáme; kdyby vznikly, budou zřetelně označené.</p>
<h2>Vaše data</h2><p>Nákupní seznam, porovnání a profily mazlíčků se ukládají jen ve vašem prohlížeči. Nemáme registraci ani účty. Více v <a href="/ochrana-osobnich-udaju/">ochraně osobních údajů</a>.</p>''', "Jak to funguje"), index=True)
    o = OPERATOR
    out.page("/kontakt/", text_page(site, "/kontakt/", "Kontakt a provozovatel", "Kontakt na provozovatele srovnávače Zvířátkům.", f'''
<h1>Kontakt</h1><p>Zvířátkům je srovnávač cen. Nic neprodáváme; objednávky, dopravu i reklamace vyřizuje obchod, u kterého nakoupíte.</p>
<h2>Provozovatel</h2><table class="spec"><tr><th>Jméno</th><td>{esc(o["name"])}</td></tr><tr><th>Sídlo</th><td>{esc(o["address"])}</td></tr><tr><th>IČO</th><td>{esc(o["ico"])}</td></tr>
<tr><th>DPH</th><td>{esc(o["vat"].capitalize())}</td></tr><tr><th>Datová schránka</th><td>{esc(o["ds"])}</td></tr><tr><th>E‑mail</th><td><a href="mailto:{esc(o["email"])}">{esc(o["email"])}</a></td></tr></table>
<p><a href="/redakce/">Redakce, zdroje a opravy obsahu</a></p>
<h2>Co nám napsat</h2><p>Chybnou cenu, velikost balení, zařazení nebo nefunkční odkaz. Pošlete prosím odkaz na stránku.</p>''', "Kontakt"), index=True)
    ga_txt = ('<h2>Měření návštěvnosti</h2><p>Google Tag Manager a Google Analytics 4 (Google Ireland Ltd.) načteme teprve po vašem souhlasu. Po souhlasu měříme zobrazení stránek a použití základních funkcí. Údaje z profilů mazlíčků, obsah seznamu, deníku, výdajů ani poznámek do měření neposíláme. Souhlas můžete odmítnout nebo odvolat tlačítkem „Nastavení cookies“ v patičce.</p>'
              if site.ga4 else '<h2>Měření návštěvnosti</h2><p>Měření návštěvnosti teď nepoužíváme.</p>')
    out.page("/ochrana-osobnich-udaju/", text_page(site, "/ochrana-osobnich-udaju/", "Ochrana osobních údajů", "Jak Zvířátkům zachází s osobními údaji, lokálním úložištěm a cookies.", f'''
<h1>Ochrana osobních údajů a cookies</h1>
<h2>Správce</h2><p>{esc(o["name"])}, {esc(o["address"])}, IČO {esc(o["ico"])}. Kontakt: <a href="mailto:{esc(o["email"])}">{esc(o["email"])}</a>. Dozorovým úřadem je Úřad pro ochranu osobních údajů (uoou.cz).</p>
<h2>Vaše osobní nástroje</h2><p>Seznam, porovnání, mazlíčky, výdaje, deník, hlídané ceny, vlastní zkušenosti a uložené checklisty drží jen váš prohlížeč (localStorage) na tomto zařízení. Na náš server se jejich obsah neposílá, není v odkazech do obchodů ani v měření. Smažete jej tlačítkem „Smazat všechna lokální data“ na stránkách <a href="/seznam/">Seznam</a> a <a href="/moji-mazlicci/">Moji mazlíčci</a>, nebo vymazáním dat webu v prohlížeči. Export uloží kopii do souboru na vašem zařízení. Import soubor zpracuje pouze v prohlížeči. Bez vlastní zálohy nelze smazaná data obnovit.</p>
<h2>Čárové kódy a kamera</h2><p>Kameru spouštíte sami tlačítkem a povolením v prohlížeči. Čárové kódy se rozpoznávají přímo na zařízení. Obraz neukládáme ani neodesíláme. Pokud prohlížeč rozpoznávání nepodporuje nebo kameru nepovolíte, zadejte kód ručně.</p>
{ga_txt}
<h2>Odkazy do obchodů</h2><p>Odkazy vedou přes partnerské sítě CJ a eHub, které si mohou uložit cookie, aby obchod poznal, že jste přišli od nás. Do odkazu nevkládáme žádné údaje o vás ani o vašem zvířeti.</p>''', "Ochrana osobních údajů"))

    nf = site.layout("/404.html", "Stránka nenalezena", "Tuto stránku jsme nenašli.", '<h1>Tuto stránku jsme nenašli</h1><p>Produkt mohl z nabídky zmizet. Zkuste hledání nahoře, nebo začněte na <a href="/">úvodní stránce</a>.</p>', index=False)
    out.write("/404.html", nf)

    # robots, sitemap, headers, manifest
    ik = os.environ.get("INDEXNOW_KEY", "")
    if env == "production" and re.fullmatch(r"[a-f0-9]{16,64}", ik):
        out.write(f"/{ik}.txt", ik)              # public by design: IndexNow verifies the host with this file
    # <lastmod> = the day the page content last changed (fingerprint kept in state), never simply the build date
    today = built.strftime("%Y-%m-%d")
    prev_lm = {**previous_mods, **migrated}
    out.report_links()
    in_sitemap = set(out.sitemap)
    lastmods = {p: [sig, SEO.lastmod(prev_lm, p, sig, today)] for p, sig in out.sigs.items() if p in in_sitemap}
    state["lastmod"] = lastmods
    if env == "production" and not synthetic:      # changed URLs for IndexNow (state only, never published)
        STATE.mkdir(parents=True, exist_ok=True)
        (STATE / "indexnow.json").write_text(json.dumps(sorted(SITE + p for p, (_, d) in lastmods.items() if d == today)))
    if env == "production":
        out.write("/robots.txt", f"User-agent: *\nAllow: /\nDisallow: /data/\n\nSitemap: {SITE}/sitemap.xml\n")
        for name, xml in sitemap_files(lastmods, {f'/{x}/' for x in SPECIES_SLUG.values()} | {'/znacky/'}, out.rank).items():
            out.write(f"/{name}", xml)
    else:
        out.write("/robots.txt", "User-agent: *\nDisallow: /\n")
    img_hosts = sorted({v["img"].split("/")[2] for v in variants if v.get("img")})
    ga_src = " https://www.googletagmanager.com" if site.ga4 else ""
    ga_conn = " https://*.google-analytics.com https://*.analytics.google.com https://www.googletagmanager.com" if site.ga4 else ""
    csp = (f"default-src 'self'; script-src 'self'{ga_src}; style-src 'self'; img-src 'self' data: {' '.join('https://' + h for h in img_hosts)}"
           f"{' https://www.googletagmanager.com https://*.google-analytics.com' if site.ga4 else ''}; font-src 'self'; connect-src 'self'{ga_conn}; "
           "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
    headers = (f"/*\n  Content-Security-Policy: {csp}\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n"
               "  Permissions-Policy: camera=(), microphone=(), geolocation=(), interest-cohort=()\n  X-Frame-Options: DENY\n"
               + ("" if env == "production" else "  X-Robots-Tag: noindex, nofollow\n")
               + "/skenovat/*\n  ! Permissions-Policy\n  Permissions-Policy: camera=(self), microphone=(), geolocation=(), interest-cohort=()\n"
               + "/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n/fonts/*\n  Cache-Control: public, max-age=31536000, immutable\n"
               "/img/*\n  Cache-Control: public, max-age=604800\n/data/*\n  Cache-Control: public, max-age=1800\n"
               '/data/category-demand.csv\n  Content-Type: text/csv; charset=utf-8\n'
               '  Content-Disposition: attachment; filename="zviratkum-kategorie.csv"\n')
    out.write("/_headers", headers)
    # Missing products: redirect only verified identical packs. Keep recent comparisons
    # for returning visitors for the existing retention period, within the free asset budget.
    published = {v["slug"]: R.snapshot(v) for v in variants}
    retired, product_rules, temporary = R.transitions(prev, published, today, limits["drop_after_days"])
    state["published"], state["retired"] = published, retired
    stale = [old for old in (*URLS.MOVES, *URLS.PARENT_MOVES) if (DIST / old.lstrip("/") / "index.html").exists()]
    if stale:  # a moved listing written under its internal path would 200 while canonicals point elsewhere
        raise SystemExit(f"moved listings still written under internal paths: {stale[:5]}")
    # The former horse cage listing only contained turnout rugs. Preserve old bookmarks
    # only while the intended destination exists and there is no real enclosure page.
    redirects = (URLS.public(L.legacy_category_redirects(lists))
                 + L.reclassified_redirects(published_paths)
                 + URLS.redirect_rules(lambda path: (DIST / path.lstrip("/") / "index.html").exists())
                 + product_rules)
    out.write("/_redirects", URLS.order_redirects(redirects), rewrite=False)     # old listing URLs must stay on the left-hand side

    # budgets: refuse to publish an output that breaks the file / size limits
    files = sum(1 for p in DIST.rglob("*") if p.is_file())
    size = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    kept = 0
    for slug, row in sorted(temporary.items(), key=lambda item: -item[1]["shops"]):
        if files >= limits["max_build_files"]:
            break
        html = URLS.public(R.temporary_page(site, slug, row, published_paths))
        length = len(html.encode())
        if size + length > limits["max_build_bytes"]:
            break
        out.write(f"/produkt/{slug}/index.html", html, rewrite=False)
        files += 1
        size += length
        kept += 1
    report.update({"temporary_details": kept, "product_redirects": product_rules.count(" 301"),
                   "files": files, "bytes": size, "listings": len(lists), "env": env, "built": built_iso, "synthetic": synthetic,
                   "indexable_products": sum(path.startswith("/produkt/") for path in out.sitemap),
                   "unlisted_comparisons": sum(comparable(v) and v["slug"] not in listed_slugs for v in variants)})
    print(json.dumps({k: report[k] for k in ("variants", "multi_shop", "indexable_products", "unlisted_comparisons", "temporary_details", "product_redirects", "listings", "files", "bytes", "split_gtin_groups", "variants_capped", "extra_products", "extra_bytes")}))
    if files > limits["max_build_files"] or size > limits["max_build_bytes"]:
        sys.exit(f"build too big: {files} files / {size} bytes (limits {limits['max_build_files']} / {limits['max_build_bytes']}) - not deploying")
    if not synthetic:
        STATE.mkdir(parents=True, exist_ok=True)
        (STATE / "state.json.gz").write_bytes(gzip.compress(json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode()))
        (STATE / "build-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
