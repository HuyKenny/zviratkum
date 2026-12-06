"""Small, sourced editorial library rendered at build time.

No network access or model-generated product claims are used by the renderer.
Only real catalogue variants and already-published category URLs are linked.
"""
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from . import taxonomy as T
from .html import SITE, czk, esc, jsonld
from .listings import SP_DAT


APP = Path(__file__).resolve().parents[2]
DATA = APP / "data/editorial.json"
SPECIES_SLUG = {"pes": "psi", "kocka": "kocky", "hlodavci": "hlodavci", "ptaci": "ptaci", "ryby": "akvaristika", "teraristika": "teraristika"}
COLLECTIONS = {
    "guides": ("poradna", "Poradna při výběru"),
    "checklists": ("vybava", "Výbava pro nového mazlíčka"),
    "breeds": ("plemena", "Plemena psů"),
}
BREED_NOTE = (
    "Plemeno není předpis krmiva. Z této stránky neodvozujeme denní dávku, "
    "vhodnou recepturu ani zdravotní potřeby psa. Při výběru vybavení rozhodují "
    "skutečné rozměry a použití. Náklady na již zvolenou stravu můžete přepočítat "
    "v kalkulačce ze své denní dávky."
)
BREED_SELECTION_NOTE = (
    "Níže jsou příklady vybavení pro psy s aktuální nabídkou. Nevybíráme je podle "
    "plemenného jména ani nepotvrzujeme správnou velikost pro vašeho psa. "
    "V rámci dostupných kategorií řadíme od nejnižší ceny; provize pořadí neovlivňuje."
)


def load_editorial(path=None):
    """Reject unsafe slugs, missing source references and broken crosslinks at build time."""
    data = json.loads(Path(path or DATA).read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError("unsupported editorial data version")
    date.fromisoformat(data["reviewed"])
    sources = data["sources"]
    for source in sources.values():
        parsed = urlsplit(source["url"])
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("editorial sources must have public HTTPS URLs")
        if not source.get("name") or not source.get("supports"):
            raise ValueError("editorial source needs a name and a scope")
    known_paths = set()
    for key, (base, _) in COLLECTIONS.items():
        seen = set()
        if not data.get(key):
            raise ValueError("editorial collections cannot be empty")
        for item in data[key]:
            slug = item["slug"]
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in seen:
                raise ValueError("invalid or duplicate editorial slug")
            seen.add(slug)
            known_paths.add(f"{base}/{slug}")
            if not item.get("title") or not item.get("summary"):
                raise ValueError("editorial page needs title and summary")
            if item.get("species") not in SPECIES_SLUG:
                raise ValueError("unknown editorial species")
            if any(category not in T.CATEGORY_LABEL for category in item["categories"]):
                raise ValueError("unknown editorial category")
            for source_id in used_sources(item):
                if source_id not in sources:
                    raise ValueError("unknown editorial source")
            ids = [row["id"] for row in item.get("items", [])]
            if len(set(ids)) != len(ids) or any(not re.fullmatch(r"[a-z0-9-]+", i) for i in ids):
                raise ValueError("invalid checklist item id")
    for key in COLLECTIONS:
        for item in data[key]:
            if any(path not in known_paths for path in item.get("related", [])):
                raise ValueError("unknown editorial crosslink")
    return data


def used_sources(item):
    result = list(item.get("sources", []))
    for section in item.get("sections", []):
        result.extend(section.get("sources", []))
    return list(dict.fromkeys(result))


def listing_paths_for(variants, min_listing_count=6):
    """Fallback follows build.py's listing rule; an explicit set is preferred."""
    counts = Counter()
    for variant in variants:
        species, category = variant.get("species"), variant.get("category")
        if species not in SPECIES_SLUG:
            continue
        counts[(species, None)] += 1
        if category in T.CATEGORY_LABEL:
            counts[(species, category)] += 1
    return {
        f"/{SPECIES_SLUG[species]}/" + (f"{category}/" if category else "")
        for (species, category), count in counts.items() if count >= min_listing_count
    }


def select_products(item, variants, limit=6):
    """Fresh, same-species examples, round-robin across requested categories.

    The match proves only category/title relevance, never fit, durability or health.
    No fallbacks to other species or food are allowed when data is missing.
    """
    terms = [term.casefold() for term in item.get("product_terms", [])]
    buckets = {category: [] for category in item["categories"] if category not in T.FOOD_CATS}
    for variant in variants:
        if variant.get("species") != item["species"] or variant.get("category") not in buckets:
            continue
        if variant.get("vet_diet") or not variant.get("fresh") or not variant.get("min_h"):
            continue
        if not any(offer.get("eligible") for offer in variant.get("offers", [])):
            continue
        if terms and not any(term in variant.get("title", "").casefold() for term in terms):
            continue
        buckets[variant["category"]].append(variant)
    for bucket in buckets.values():
        bucket.sort(key=lambda variant: (variant["min_h"], variant["title"], variant["slug"]))
    result, seen, offset = [], set(), 0
    while len(result) < limit:
        added = False
        for bucket in buckets.values():
            if offset < len(bucket):
                variant = bucket[offset]
                if variant["slug"] not in seen:
                    result.append(variant)
                    seen.add(variant["slug"])
                    added = True
                    if len(result) == limit:
                        break
        if not added:
            break
        offset += 1
    return result


def source_links(source_ids, sources):
    return "; ".join(
        f'<a href="{esc(sources[source_id]["url"])}" rel="noopener">{esc(sources[source_id]["name"])}</a>'
        for source_id in dict.fromkeys(source_ids)
    )


def render_sections(item, sources):
    parts = []
    for i, section in enumerate(item.get("sections", []), 1):
        paragraphs = "".join(f"<p>{esc(text)}</p>" for text in section.get("paragraphs", []))
        bullets = ""
        if section.get("bullets"):
            bullets = "<ul>" + "".join(f"<li>{esc(text)}</li>" for text in section["bullets"]) + "</ul>"
        refs = ('<p class="hint">Podklad: ' + source_links(section["sources"], sources) + ".</p>") if section.get("sources") else ""
        parts.append(f'<section class="prose" aria-labelledby="section-{i}"><h2 id="section-{i}">{esc(section["heading"])}</h2>{paragraphs}{bullets}{refs}</section>')
    return "".join(parts)


def render_sources(item, sources, reviewed):
    ids = used_sources(item)
    rows = "".join(
        f'<li><a href="{esc(sources[s]["url"])}" rel="noopener">{esc(sources[s]["name"])}</a>'
        f'<p class="hint">{esc(sources[s]["supports"])}</p></li>' for s in ids
    )
    return (f'<section class="prose editorial-sources"><h2>Podklady a omezení</h2><ul>{rows}</ul>'
            f'<p class="hint">Podklady zkontrolovány <time datetime="{esc(reviewed)}">{format_date(reviewed)}</time>. '
            'Výběrové otázky a nákupní postup jsou redakční pomůcka. Nejde o individuální veterinární doporučení ani fyzický test výrobků.</p></section>')


def format_date(value):
    d = date.fromisoformat(value)
    return f"{d.day}. {d.month}. {d.year}"


def category_links(item, listing_paths):
    links = []
    base = f'/{SPECIES_SLUG[item["species"]]}/'
    for category in item["categories"]:
        path = base + category + "/"
        if path in listing_paths:
            links.append(f'<li><a href="{path}">{esc(T.CATEGORY_LABEL[category])}</a></li>')
    return ('<nav aria-label="Související kategorie"><ul class="chips">' + "".join(links) + "</ul></nav>") if links else ""


def fallback_card(variant, shops):
    """A minimal accessible card if the site's normal card renderer was not supplied."""
    slug = esc(variant["slug"])
    return (f'<li class="card"><a class="card-a" href="/produkt/{slug}/"><span class="ttl">{esc(variant["title"])}</span></a>'
            f'<span class="price">od {czk(variant["min_h"])}</span>'
            f'<span class="acts js-only"><button type="button" class="btn-s" data-list="{slug}">Do seznamu</button></span></li>')


def product_examples(item, variants, shops, card_fn, listing_paths, breed=False):
    products = select_products(item, variants)
    note = BREED_SELECTION_NOTE if breed else item["selection_note"]
    links = category_links(item, listing_paths)
    if not products:
        # A published species hub is a useful exit when no thematic category exists.
        # The paths supplied by the builder contain only actual live listings.
        base = f'/{SPECIES_SLUG[item["species"]]}/'
        if not links and base in listing_paths:
            links = f'<p><a class="btn alt" href="{base}">Prohlédnout nabídky pro {esc(SP_DAT[item["species"]])}</a></p>'
        return ('<section><h2>Navazující nabídky</h2><p class="empty">Pro toto téma teď nemáme vhodné aktuální nabídky. '
                'Průvodce můžete použít samostatně při kontrole rozměrů a údajů výrobce.</p>' + links + '</section>')
    cards = "".join(card_fn(variant, shops) for variant in products)
    return (f'<section aria-labelledby="examples-title"><h2 id="examples-title">Nabídky k vlastnímu porovnání</h2>'
            f'<p class="hint">{esc(note)}</p><ul class="grid">{cards}</ul>{links}</section>')


def render_checklist(item, listing_paths):
    rows = []
    for row in item["items"]:
        item_id = f'ck-{item["slug"]}-{row["id"]}'
        category = row.get("category")
        path = f'/{SPECIES_SLUG[item["species"]]}/{category}/' if category else ""
        link = f'<a href="{path}">Porovnat nabídky</a>' if path and path in listing_paths else ""
        rows.append(
            f'<li class="editorial-check-item"><label class="editorial-check-label" for="{esc(item_id)}">'
            f'<input id="{esc(item_id)}" type="checkbox" data-checklist-item="{esc(row["id"])}">'
            f'<span>{esc(row["label"])}</span></label><p class="hint">{esc(row["note"])} {link}</p>'
            f'<label class="sr" for="{esc(item_id)}-note">Moje poznámka: {esc(row["label"])}</label>'
            f'<input id="{esc(item_id)}-note" type="text" maxlength="240" data-checklist-note="{esc(row["id"])}" '
            'placeholder="Moje poznámka nebo rozměry" autocomplete="off"></li>'
        )
    return (f'<section class="panel editorial-checklist" data-checklist="{esc(item["slug"])}" aria-labelledby="checklist-title">'
            '<h2 id="checklist-title">Co už mám připravené</h2><p>Zaškrtněte hotové body a doplňte si vlastní poznámky. '
            'Žádná položka není předem vybraná. Konkrétní produkty můžete přidávat do nákupního seznamu pod článkem.</p>'
            '<p class="hint">Bez zapamatování zůstává stav jen na této otevřené stránce. Poznámky se nikam neodesílají.</p>'
            f'<ul class="editorial-check-items">{"".join(rows)}</ul>'
            '<div class="js-only editorial-check-controls"><label class="radio"><input type="checkbox" data-checklist-persist>'
            'Zapamatovat zaškrtnutí a poznámky na tomto zařízení</label>'
            '<button type="button" class="btn-s" data-checklist-clear>Vymazat uložené zaškrtnutí a poznámky</button></div>'
            '<p class="hint" data-checklist-status aria-live="polite"></p>'
            '<noscript><p class="hint">Zaškrtávání a poznámky fungují do obnovení stránky. Uložení na tomto zařízení vyžaduje JavaScript.</p></noscript>'
            '</section>')


def related_links(item, page_map):
    links = [f'<li><a href="/{path}/">{esc(page_map[path]["title"])}</a></li>' for path in item.get("related", []) if path in page_map]
    return ('<section class="prose"><h2>Pokračovat prakticky</h2><ul>' + "".join(links) + "</ul></section>") if links else ""


def article_schema(path, item, sources, reviewed):
    return jsonld({
        "@context": "https://schema.org", "@type": "Article",
        "headline": item["title"], "description": item["summary"],
        "url": SITE + path, "inLanguage": "cs", "dateModified": reviewed,
        "publisher": {"@type": "Organization", "name": "Zvířátkům", "url": SITE + "/"},
        "citation": [sources[s]["url"] for s in used_sources(item)],
    })


def build_editorial_pages(out, site, variants, shops, card_fn=None, listing_paths=None, min_listing_count=6):
    """Write 13 useful static pages and return their paths and counts.

    out supplies page(path, html, index=True); site is zv.html.Site.
    card_fn(variant, shops) can be the existing build.card implementation.
    listing_paths should be the set of actual category pages already emitted by build.
    """
    data = load_editorial()
    sources, reviewed = data["sources"], data["reviewed"]
    card_fn = card_fn or fallback_card
    listing_paths = set(listing_paths) if listing_paths is not None else listing_paths_for(variants, min_listing_count)
    page_map = {f"{COLLECTIONS[key][0]}/{item['slug']}": item for key in COLLECTIONS for item in data[key]}
    paths = []
    def publish(path, title, summary, body, crumbs, extra_head=""):
        html = site.layout(path, title + " | Zvířátkům", summary, body, crumbs=crumbs, index=True,
                           extra_head=extra_head, page_class="pg-editorial")
        out.page(path, html, index=True)
        paths.append(path)

    indexes = {
        "guides": ("Poradna: vybírejte podle konkrétního problému", "Postroj podle rozměrů, škrabadlo podle způsobu používání, stelivo podle zkušenosti a hračky podle hry. Praktické průvodce propojujeme s aktuálními nabídkami.",
                   "Každý průvodce uvádí zdroje, otázky před nákupem a údaje, které zbývá ověřit. Články nepředstírají osobní testy výrobků ani individuální veterinární radu."),
        "checklists": ("Výbava pro nového mazlíčka", "Připravte domácnost pro psa nebo kočku. Začněte tím, co už máte, upravte poznámky a vyberte si konkrétní produkty až podle potřeb svého zvířete.",
                       "Checklist je praktická příprava, ne povinný nákupní balíček. Nabídky pod seznamem pocházejí ze skutečného katalogu; nic se automaticky neobjednává."),
        "breeds": ("Plemena psů a praktický výběr výbavy", "Čtyři základní profily podle oficiálních standardů FCI. U každého oddělujeme popis plemene od údajů potřebných pro nákup konkrétního výrobku.",
                   BREED_NOTE),
    }
    for key, (base, collection_label) in COLLECTIONS.items():
        title, lead, intro = indexes[key]
        cards = "".join(f'<li class="card editorial-card"><a class="card-a" href="/{base}/{item["slug"]}/">'
                        f'<h2>{esc(item["title"])}</h2></a><p>{esc(item["summary"])}</p></li>' for item in data[key])
        body = (f'<h1>{esc(title)}</h1><p class="lead">{esc(lead)}</p><p class="prose">{esc(intro)}</p>'
                f'<ul class="grid editorial-grid">{cards}</ul><p class="hint">Podklady zkontrolovány {format_date(reviewed)}. '
                'Přesné odkazy a jejich význam jsou uvedeny u jednotlivých stránek.</p>')
        publish(f"/{base}/", title, lead, body, [("Úvod", "/"), (collection_label, f"/{base}/")])
        for item in data[key]:
            path = f'/{base}/{item["slug"]}/'
            intro = ""
            if key == "checklists":
                intro = f'<p class="prose">{esc(item["intro"])}</p>' + render_checklist(item, listing_paths)
            elif key == "breeds":
                facts = "".join(f'<tr><th scope="row">{esc(name)}</th><td>{esc(value)}</td></tr>' for name, value in item["facts"])
                intro = (f'<div class="prose"><table class="spec"><caption>Základ podle standardu FCI</caption>{facts}</table>'
                         f'<p class="hint">Zdroj: {source_links(item["sources"], sources)}.</p>'
                         f'<p class="note">{esc(BREED_NOTE)} <a href="/kalkulacka-krmeni/">Spočítat náklady na krmení</a>.</p></div>')
            body = (f'<article class="article"><header><h1>{esc(item["title"])}</h1><p class="lead">{esc(item["summary"])}</p>'
                    f'<p class="hint">Podklady zkontrolovány <time datetime="{reviewed}">{format_date(reviewed)}</time>.</p></header>'
                    + intro + render_sections(item, sources)
                    + product_examples(item, variants, shops, card_fn, listing_paths, breed=key == "breeds")
                    + related_links(item, page_map) + render_sources(item, sources, reviewed) + '</article>')
            publish(path, item["title"], item["summary"], body,
                    [("Úvod", "/"), (collection_label, f"/{base}/"), (item["title"], path)],
                    article_schema(path, item, sources, reviewed))
    return {"pages": paths, "guides": len(data["guides"]), "checklists": len(data["checklists"]), "breeds": len(data["breeds"])}
