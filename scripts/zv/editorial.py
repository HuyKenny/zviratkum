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
    "guides": ("poradna", "Blog a poradna"),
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
            for field in ("published", "updated"):
                if item.get(field):
                    date.fromisoformat(item[field])
            if item.get("image"):
                image = item["image"]
                if not re.fullmatch(r"/img/editorial/[a-z0-9-]+\.(?:webp|jpg|png)", image.get("src", "")) or not image.get("alt"):
                    raise ValueError("editorial image needs a local asset and descriptive alt text")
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
        for subsection in section.get("subsections", []):
            result.extend(subsection.get("sources", []))
    return list(dict.fromkeys(result))


def reading_minutes(item):
    """Approximate reading time from the actual editorial text, not catalogue cards."""
    texts = [item["title"], item["summary"], item.get("intro", "")]
    texts.extend(item.get("takeaway", []))
    for section in item.get("sections", []):
        for block in (section, *section.get("subsections", [])):
            texts.append(block.get("heading", ""))
            texts.extend(block.get("paragraphs", []))
            texts.extend(block.get("bullets", []))
        table = section.get("table", {})
        texts.extend(table.get("headers", []))
        texts.extend(cell for row in table.get("rows", []) for cell in row)
    for faq in item.get("faq", []):
        texts.extend((faq["question"], faq["answer"]))
    words = len(re.findall(r"\S+", " ".join(str(text) for text in texts)))
    return max(1, (words + 199) // 200)


def feature_image(item, eager=False, class_name="blog-image"):
    image = item.get("image")
    if not image:
        return ""
    loading = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return (f'<img class="{esc(class_name)}" src="{esc(image["src"])}" alt="{esc(image["alt"])}" '
            f'width="1200" height="800" {loading} decoding="async">')


def article_meta(item, reviewed, author=True):
    updated = item.get("updated", reviewed)
    byline = '<span class="blog-byline">Redakce Zvířátkům</span>' if author else ""
    return (f'<div class="blog-meta">{byline}<span>Aktualizováno '
            f'<time datetime="{esc(updated)}">{format_date(updated)}</time></span>'
            f'<span>{reading_minutes(item)} min čtení</span></div>')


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
    def content(block):
        paragraphs = "".join(f"<p>{esc(text)}</p>" for text in block.get("paragraphs", []))
        bullets = ""
        if block.get("bullets"):
            bullets = "<ul>" + "".join(f"<li>{esc(text)}</li>" for text in block["bullets"]) + "</ul>"
        refs = ('<p class="hint article-references">Podklad: ' + source_links(block["sources"], sources) + ".</p>") if block.get("sources") else ""
        return paragraphs + bullets + refs

    parts = []
    for i, section in enumerate(item.get("sections", []), 1):
        table_html = ""
        table = section.get("table")
        if table:
            headers = "".join(f'<th scope="col">{esc(text)}</th>' for text in table["headers"])
            rows = "".join("<tr>" + "".join(f'<td>{esc(text)}</td>' for text in row) + "</tr>" for row in table["rows"])
            table_html = (f'<div class="tbl-wrap article-table" tabindex="0" role="region" '
                          f'aria-label="{esc(section["heading"])}"><table><thead><tr>{headers}</tr></thead>'
                          f'<tbody>{rows}</tbody></table></div>')
        subsections = "".join(f'<h3>{esc(subsection["heading"])}</h3>{content(subsection)}'
                              for subsection in section.get("subsections", []))
        parts.append(f'<section class="prose" aria-labelledby="section-{i}"><h2 id="section-{i}">{esc(section["heading"])}</h2>'
                     f'{content(section)}{table_html}{subsections}</section>')
    return "".join(parts)


def render_faq(item):
    questions = item.get("faq", [])
    if not questions:
        return ""
    rows = "".join(f'<div class="article-faq-item"><h3>{esc(row["question"])}</h3><p>{esc(row["answer"])}</p></div>' for row in questions)
    return f'<section class="prose article-faq" aria-labelledby="caste-otazky"><h2 id="caste-otazky">Časté otázky</h2>{rows}</section>'


def table_of_contents(item):
    links = "".join(f'<li><a href="#section-{i}">{esc(section["heading"])}</a></li>'
                    for i, section in enumerate(item.get("sections", []), 1))
    if item.get("faq"):
        links += '<li><a href="#caste-otazky">Časté otázky</a></li>'
    links += '<li><a href="#zdroje">Zdroje a redakční poznámka</a></li>'
    return (f'<aside class="blog-sidebar"><nav class="article-toc" aria-labelledby="obsah-clanku">'
            f'<h2 id="obsah-clanku">V tomto článku</h2><ol>{links}</ol></nav></aside>')


def render_takeaway(item):
    points = item.get("takeaway", [])
    if not points:
        return ""
    return ('<section class="article-takeaway" aria-labelledby="hlavni-rady"><h2 id="hlavni-rady">Co si z článku odnést</h2><ul>'
            + "".join(f'<li>{esc(point)}</li>' for point in points) + '</ul></section>')


def render_sources(item, sources, reviewed):
    ids = used_sources(item)
    rows = "".join(
        f'<li><a href="{esc(sources[s]["url"])}" rel="noopener">{esc(sources[s]["name"])}</a>'
        f'<p class="hint">{esc(sources[s]["supports"])}</p></li>' for s in ids
    )
    return (f'<section class="prose editorial-sources" aria-labelledby="zdroje"><h2 id="zdroje">Zdroje a redakční poznámka</h2><ul>{rows}</ul>'
            f'<p class="hint">Podklady zkontrolovány <time datetime="{esc(reviewed)}">{format_date(reviewed)}</time>. '
            'Článek připravila Redakce Zvířátkům z uvedených podkladů. Výrobky jsme fyzicky netestovali. '
            '<a href="/jak-to-funguje/">Jak porovnáváme nabídky a financujeme web</a>.</p></section>')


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


def product_examples(item, variants, shops, card_fn, listing_paths, breed=False, article=False):
    candidates = variants
    if item["slug"] == "odolne-hracky-pro-psa":
        # A category or the word "toy" is not evidence of durability. Only include
        # an explicit manufacturer/shop designation, and do not claim a physical test.
        durability = ("odoln", "extreme", "power chew", "powerchew", "tough", "nezničiteln")
        candidates = [variant for variant in variants
                      if any(term in variant.get("title", "").casefold() for term in durability)]
    products = select_products(item, candidates, limit=3 if article else 6)
    note = BREED_SELECTION_NOTE if breed else item["selection_note"]
    links = category_links(item, listing_paths)
    if not products:
        # A published species hub is a useful exit when no thematic category exists.
        # The paths supplied by the builder contain only actual live listings.
        base = f'/{SPECIES_SLUG[item["species"]]}/'
        if not links and base in listing_paths:
            links = f'<p><a class="btn alt" href="{base}">Prohlédnout nabídky pro {esc(SP_DAT[item["species"]])}</a></p>'
        return ('<section class="editorial-products editorial-products-empty" aria-labelledby="examples-title">'
                '<div><p class="eyebrow">Až budete vědět, co hledáte</p><h2 id="examples-title">Porovnejte nabídky obchodů</h2>'
                '<p class="hint">Pro toto téma teď nemáme vhodné aktuální nabídky. '
                'Při výběru v kategorii využijte rozměry a doporučení z článku.</p></div>' + links + '</section>')
    cards = "".join(card_fn(variant, shops) for variant in products)
    return (f'<section class="editorial-products" data-count="{len(products)}" aria-labelledby="examples-title">'
            '<p class="eyebrow">Od čtení k výběru</p><h2 id="examples-title">Nabídky k vlastnímu porovnání</h2>'
            f'<p class="hint">{esc(note)}</p><ul class="grid editorial-product-grid">{cards}</ul>{links}</section>')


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
    schema = {
        "@context": "https://schema.org", "@type": "Article",
        "headline": item["title"], "description": item["summary"],
        "url": SITE + path, "mainEntityOfPage": SITE + path,
        "inLanguage": "cs", "dateModified": item.get("updated", reviewed),
        "author": {"@type": "Organization", "name": "Redakce Zvířátkům", "url": SITE + "/kontakt/"},
        "publisher": {"@type": "Organization", "name": "Zvířátkům", "url": SITE + "/"},
        "citation": [sources[s]["url"] for s in used_sources(item)],
    }
    if item.get("image"):
        schema["image"] = {"@type": "ImageObject", "url": SITE + item["image"]["src"], "caption": item["image"]["alt"]}
    if item.get("published"):
        schema["datePublished"] = item["published"]
    return jsonld(schema)


def blog_card(item, reviewed, featured=False, heading_level=2):
    path = f'/poradna/{item["slug"]}/'
    tag = item.get("category_label") or ("Pro psy" if item["species"] == "pes" else "Pro kočky")
    class_name = "blog-feature" if featured else "blog-card"
    return (f'<article class="{class_name}"><a class="blog-story-link" href="{path}">'
            f'<div class="blog-story-image">{feature_image(item, eager=featured)}</div><div class="blog-story-body">'
            f'<span class="blog-category">{esc(tag)}</span><h{heading_level}>{esc(item["title"])}</h{heading_level}>'
            f'<p>{esc(item["summary"])}</p>{article_meta(item, reviewed, author=False)}'
            '<span class="blog-read-more">Číst článek</span></div></a></article>')


def blog_index(guides, reviewed):
    cards = "".join(f'<li>{blog_card(item, reviewed)}</li>' for item in guides[1:])
    return ('<div class="blog-index"><header class="blog-intro"><p class="eyebrow">Blog a poradna Zvířátkům</p>'
            '<h1>Rady pro vaše mazlíčky</h1><p class="lead">Jak vybrat správnou výbavu a usnadnit si společný život. '
            'Praktické články pro pejskaře a kočičí domácnosti, s konkrétními radami a uvedenými zdroji.</p></header>'
            + blog_card(guides[0], reviewed, featured=True)
            + '<section class="blog-latest" aria-labelledby="dalsi-clanky"><div class="section-heading">'
            '<h2 id="dalsi-clanky">Další články</h2><p>Od prvního měření po každodenní péči</p></div>'
            f'<ul class="blog-card-grid">{cards}</ul></section>'
            '<aside class="blog-help"><div><h2>Chystáte se na nového člena domácnosti?</h2>'
            '<p>Seznam výbavy vám pomůže připravit vše potřebné a na nic nezapomenout.</p></div>'
            '<a class="btn alt" href="/vybava/">Seznamy základní výbavy</a></aside></div>')


def related_articles(item, guides, page_map, reviewed):
    related = [guide for guide in guides if guide["slug"] != item["slug"]]
    related.sort(key=lambda guide: (f'poradna/{guide["slug"]}' not in item.get("related", []), guide["species"] != item["species"]))
    cards = "".join(f'<li>{blog_card(guide, reviewed, heading_level=3)}</li>' for guide in related[:3])
    practical = [f'<a href="/{path}/">{esc(page_map[path]["title"])}</a>'
                 for path in item.get("related", []) if not path.startswith("poradna/") and path in page_map]
    next_links = ('<p class="blog-practical-links">Ještě se může hodit: ' + " · ".join(practical) + '</p>') if practical else ""
    return ('<section class="blog-related" aria-labelledby="souvisejici-clanky"><div class="section-heading">'
            '<h2 id="souvisejici-clanky">Mohlo by vás zajímat</h2><a class="text-link" href="/poradna/">Všechny články</a></div>'
            f'<ul class="blog-card-grid">{cards}</ul>{next_links}</section>')


def blog_article(item, data, variants, shops, card_fn, listing_paths, page_map):
    sources, reviewed = data["sources"], data["reviewed"]
    tag = item.get("category_label") or ("Pro psy" if item["species"] == "pes" else "Pro kočky")
    image = item.get("image", {})
    caption = f'<figcaption>{esc(image["credit"])}</figcaption>' if image.get("credit") else ""
    cover = (f'<figure class="blog-article-cover">{feature_image(item, eager=True)}{caption}</figure>') if image else ""
    return (f'<article class="article blog-article"><header class="blog-article-header"><p class="eyebrow">{esc(tag)}</p>'
            f'<h1>{esc(item["title"])}</h1><p class="lead">{esc(item["summary"])}</p>{article_meta(item, reviewed)}</header>'
            + cover + '<div class="blog-reading-layout">' + table_of_contents(item)
            + '<div class="blog-prose">' + render_takeaway(item) + render_sections(item, sources) + render_faq(item)
            + render_sources(item, sources, reviewed) + '</div></div>'
            + product_examples(item, variants, shops, card_fn, listing_paths, article=True)
            + related_articles(item, data["guides"], page_map, reviewed) + '</article>')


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
    def publish(path, title, summary, body, crumbs, extra_head="", image=None, og_type="website"):
        html = site.layout(path, title + " | Zvířátkům", summary, body, crumbs=crumbs, index=True,
                           extra_head=extra_head, page_class="pg-editorial", image=image, og_type=og_type)
        out.page(path, html, index=True)
        paths.append(path)

    indexes = {
        "guides": ("Blog a poradna pro chovatele", "Praktické články o výběru hraček, postrojů, škrabadel a steliva. Rady pro psy a kočky, uvedené zdroje a aktuální nabídky obchodů.",
                   "Každý průvodce uvádí zdroje, otázky před nákupem a údaje, které zbývá ověřit. Články nepředstírají osobní testy výrobků ani individuální veterinární radu."),
        "checklists": ("Výbava pro nového mazlíčka", "Připravte domácnost pro psa nebo kočku. Začněte tím, co už máte, upravte poznámky a vyberte si konkrétní produkty až podle potřeb svého zvířete.",
                       "Checklist je praktická příprava, ne povinný nákupní balíček. Nabídky pod seznamem pocházejí ze skutečného katalogu; nic se automaticky neobjednává."),
        "breeds": ("Plemena psů a praktický výběr výbavy", "Čtyři základní profily podle oficiálních standardů FCI. U každého oddělujeme popis plemene od údajů potřebných pro nákup konkrétního výrobku.",
                   BREED_NOTE),
    }
    for key, (base, collection_label) in COLLECTIONS.items():
        title, lead, intro = indexes[key]
        if key == "guides":
            body = blog_index(data[key], reviewed)
            blog_schema = jsonld({"@context": "https://schema.org", "@type": "Blog", "name": title,
                                  "url": SITE + "/poradna/", "inLanguage": "cs",
                                  "blogPost": [{"@type": "Article", "headline": item["title"], "url": SITE + f'/poradna/{item["slug"]}/'} for item in data[key]]})
            publish(f"/{base}/", title, lead, body, [("Úvod", "/"), (collection_label, f"/{base}/")],
                    extra_head=blog_schema, image=data[key][0].get("image"))
        else:
            cards = "".join(f'<li class="card editorial-card"><a class="card-a" href="/{base}/{item["slug"]}/">'
                            f'<h2>{esc(item["title"])}</h2></a><p>{esc(item["summary"])}</p></li>' for item in data[key])
            body = (f'<h1>{esc(title)}</h1><p class="lead">{esc(lead)}</p><p class="prose">{esc(intro)}</p>'
                    f'<ul class="grid editorial-grid">{cards}</ul><p class="hint">Podklady zkontrolovány {format_date(reviewed)}. '
                    'Přesné odkazy a jejich význam jsou uvedeny u jednotlivých stránek.</p>')
            publish(f"/{base}/", title, lead, body, [("Úvod", "/"), (collection_label, f"/{base}/")])
        for item in data[key]:
            path = f'/{base}/{item["slug"]}/'
            if key == "guides":
                body = blog_article(item, data, variants, shops, card_fn, listing_paths, page_map)
                publish(path, item["title"], item["summary"], body,
                        [("Úvod", "/"), (collection_label, f"/{base}/"), (item["title"], path)],
                        article_schema(path, item, sources, reviewed), image=item.get("image"), og_type="article")
                continue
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
                    article_schema(path, item, sources, reviewed), og_type="article")
    return {"pages": paths, "guides": len(data["guides"]), "checklists": len(data["checklists"]), "breeds": len(data["breeds"])}
