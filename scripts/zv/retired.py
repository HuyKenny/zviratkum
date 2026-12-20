"""Handle missing product URLs without redirecting visitors to unrelated listings."""
import re
from datetime import date

from . import catalog, listings, seo
from .html import czk, esc

MAX_RETIRED = 1900  # leave room for listing redirects within the 2,000 static rules
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def snapshot(v):
    """Only public identity and the last observed comparison, never a click URL."""
    best = [o for o in v["offers"] if o["eligible"]]
    return {"title": v["title"], "species": v["species"], "category": v["category"],
            "brand": v["brand"], "gtin": v["gtin"], "pack": catalog.size_tag(v["size"]),
            "shops": len(best), "price": v["min_h"], "at": best[0]["at"][:10] if best else None}


def identity(row):
    # A GTIN can be reused incorrectly for several pack sizes by a merchant.
    if not row.get("gtin") or not row.get("pack") or row["pack"] == "?" or not row.get("brand"):
        return None
    return row["gtin"], row["pack"], catalog.norm_words(row["brand"]), row["species"], row["category"]


def transitions(prev, published, today, grace_days, limit=MAX_RETIRED):
    """Re-evaluate targets every build. Old state with only a category is not evidence of equivalence."""
    missing = {s: pair for s, pair in prev.get("retired", {}).items()
               if s not in published and isinstance(pair[0], dict) and SLUG.fullmatch(s)}
    for slug, row in prev.get("published", {}).items():
        if slug not in published and isinstance(row, dict) and SLUG.fullmatch(slug):
            missing[slug] = [row, today]

    matches = {}
    for slug, row in published.items():
        key = identity(row)
        if key and row["shops"] and SLUG.fullmatch(slug):
            matches[key] = slug if key not in matches else None

    retired, rules, temporary = {}, [], {}
    for slug, (row, dropped) in sorted(missing.items(), key=lambda x: (x[1][1], x[0]), reverse=True):
        target = matches.get(identity(row))
        if target and len(rules) < limit:
            rules.append(f"/produkt/{slug}/ /produkt/{target}/ 301\n")
        elif (row.get("shops", 0) >= 2 and row.get("price") and row.get("at")
              and 0 <= (date.fromisoformat(today) - date.fromisoformat(dropped)).days < grace_days
              and len(temporary) < limit):
            temporary[slug] = row
        else:
            continue  # no asset or redirect: the site's normal 404
        retired[slug] = [row, dropped]
    return retired, "".join(rules), temporary


def temporary_page(site, slug, row, paths):
    """A dated price reference for returning visitors, with no live offer, schema or buy link."""
    title = row["title"]
    path = f"/produkt/{slug}/"
    sp, category = row["species"], row["category"]
    link = ""
    if sp in listings.SPECIES_SLUG and category in listings.CATEGORY_NAMES:
        dest = f"/{listings.SPECIES_SLUG[sp]}/{category}/"
        if dest in paths:
            link = f'<p><a href="{dest}">{esc(listings.category_title(sp, category))}</a></p>'
    gtin = f'<p>GTIN {esc(row["gtin"])}</p>' if row.get("gtin") else ""
    desc = "Pro tuto variantu momentálně nemáme aktuální srovnání. Uvádíme poslední zaznamenanou cenu bez dopravy."
    body = (f'<article class="prose"><h1>{esc(title)}</h1><p>{desc}</p>{gtin}'
            f'<h2>Poslední srovnání cen</h2><p>Dne {seo.cz_day(row["at"])} byla nejnižší cena '
            f'{czk(row["price"])}. Počet obchodů ve srovnání byl {row["shops"]}.</p>'
            f'<h2>Další nabídky</h2>{link}<p><a href="/kategorie/">Všechny kategorie</a></p></article>')
    return site.layout(path, seo.clip_words(title, 50) + " | Zvířátkům", desc, body,
                       crumbs=[("Úvod", "/"), (title, path)], index=False, page_class="pg-text")
