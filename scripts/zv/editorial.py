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
from .html import SITE, OPERATOR, czk, esc, jsonld
from .listings import SP_DAT, category_title, selections


APP = Path(__file__).resolve().parents[2]
DATA = APP / "data/editorial.json"
GUIDE_DATA = APP / "data/editorial"
CARD_IMAGE_SIZES = "(max-width: 760px) calc(100vw - 32px), (max-width: 1100px) 45vw, 380px"
from .listings import SPECIES_SLUG  # noqa: E402  one source of truth for species URLs
COLLECTIONS = {
    "guides": ("poradna", "Blog a poradna"),
    "checklists": ("vybava", "Výbava pro nového mazlíčka"),
    "breeds": ("plemena", "Plemena psů a koček"),
}
# Editorial copy may carry a few in-text links written as [anchor](target): our own editorial pages
# (/poradna/..., /vybava/..., /plemena/...) or a page on an allow-listed sister site. They render
# as plain followed links; anything else stops the build, everything around them stays escaped.
INLINE_LINK = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")
INLINE_LINK_HOSTS = {"kuponmat.cz", "pranicky.cz", "zlevnilo.cz"}


def inline_targets(text):
    return [m.group(2) for m in INLINE_LINK.finditer(text)]


def inline_html(text):
    """Escape editorial text and turn [anchor](target) into a link (targets are validated in load_editorial)."""
    out, pos = [], 0
    for m in INLINE_LINK.finditer(text):
        out.append(esc(text[pos:m.start()]))
        out.append(f'<a href="{esc(m.group(2))}">{esc(m.group(1))}</a>')
        pos = m.end()
    out.append(esc(text[pos:]))
    return "".join(out)


def plain_text(text):
    return INLINE_LINK.sub(r"\1", text)


GUIDE_HUBS = {
    "pes": {
        "slug": "psi", "label": "Psi a štěňata", "title": "Rady pro psy a štěňata",
        "summary": "Praktické postupy pro první dny se štěnětem, výchovu, krmení, péči a cestování se psem. Vyberte si téma, které právě řešíte.",
        "featured": ("jak-naucit-stene-curat-venku", "jak-naucit-psa-byt-sam", "jak-casto-krmit-stene",
                     "jak-zabavit-psa-doma", "cestovani-se-psem-v-aute", "jak-naucit-psa-na-voditku"),
    },
    "kocka": {
        "slug": "kocky", "label": "Kočky a koťata", "title": "Rady pro kočky a koťata",
        "summary": "Srozumitelné rady pro první dny s kotětem, krmení, kočičí toaletu, společné soužití a cestování. Postupy, podle kterých se můžete doma zařídit.",
        "featured": ("prvni-dny-kotete-doma", "jak-naucit-kocku-na-zachod", "jak-seznamit-kocky",
                     "jak-krmit-kote", "jak-zabavit-kocku", "cestovani-s-kockou"),
    },
    # Every other species shares one hub until it has enough articles of its own.
    "dalsi": {
        "slug": "dalsi-zvirata", "label": "Hlodavci, drůbež a ryby", "title": "Rady pro chov hlodavců, drůbeže a ryb",
        "summary": "Kolik místa potřebuje králík, morče nebo křeček, jak velký kurník pro slepice a jak začít s akváriem. Rozměry podle organizací na ochranu zvířat.",
        "featured": ("jak-velka-klec-pro-kralika", "klec-pro-morce", "jak-velka-klec-pro-krecka",
                     "kurnik-pro-slepice-kolik-mista", "prvni-akvarium"),
    },
}


def hub_of(species):
    """Guide hub key of a species: dogs and cats have their own, the rest share "dalsi"."""
    return species if species in GUIDE_HUBS else "dalsi"
BREED_NOTE = (
    "Plemeno není předpis krmiva. Z této stránky neodvozujeme denní dávku, "
    "vhodnou recepturu ani zdravotní potřeby psa. Při výběru vybavení rozhodují "
    "skutečné rozměry a použití. Náklady na již zvolenou stravu můžete přepočítat "
    "v kalkulačce ze své denní dávky."
)
CAT_BREED_NOTE = (
    "Plemeno není předpis krmiva. Z této stránky neodvozujeme denní dávku, "
    "vhodnou recepturu ani zdravotní potřeby kočky. Při výběru vybavení rozhodují "
    "skutečné rozměry a návyky vaší kočky. Náklady na již zvolenou stravu můžete "
    "přepočítat v kalkulačce ze své denní dávky."
)
CAT_BREED_SELECTION_NOTE = (
    "Níže jsou příklady vybavení pro kočky s aktuální nabídkou. Nevybíráme je podle "
    "plemenného jména ani nepotvrzujeme správnou velikost pro vaši kočku. "
    "V rámci dostupných kategorií řadíme od nejnižší ceny; provize pořadí neovlivňuje."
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
    # Explicit fixture paths are self-contained. Production adds reviewed batches
    # without rewriting the existing guides, checklists or publication dates.
    if path is None:
        for batch_path in sorted(GUIDE_DATA.glob("*.json")):
            batch = json.loads(batch_path.read_text(encoding="utf-8"))
            if batch.get("version") != 1 or not batch.get("guides") or not isinstance(batch.get("sources"), dict):
                raise ValueError("invalid editorial batch")
            if set(data["sources"]) & set(batch["sources"]):
                raise ValueError("duplicate editorial source id")
            data["sources"].update(batch["sources"])
            data["guides"].extend(batch["guides"])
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
        seen = {hub["slug"] for hub in GUIDE_HUBS.values()} if key == "guides" else set()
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
            for field in ("published", "updated", "reviewed"):
                if item.get(field):
                    date.fromisoformat(item[field])
            if item.get("published") and item.get("updated", item["published"]) < item["published"]:
                raise ValueError("editorial update predates publication")
            if key == "guides" and path is None and not item.get("image"):
                raise ValueError("published guide needs a featured image")
            if item.get("image"):
                image = item["image"]
                assets = [image.get("src", "")]
                if image.get("thumbnail"):
                    assets.append(image["thumbnail"])
                if not all(re.fullmatch(r"/img/editorial/[a-z0-9-]+\.(?:webp|jpg|png)", asset) for asset in assets) or not image.get("alt"):
                    raise ValueError("editorial image needs a local asset and descriptive alt text")
                if any(not (APP / "static" / asset.lstrip("/")).is_file() for asset in assets):
                    raise ValueError("editorial image asset is missing")
                if any(type(image.get(field, default)) is not int or image.get(field, default) <= 0
                       for field, default in (("width", 1200), ("height", 800))):
                    raise ValueError("editorial image needs positive dimensions")
            if item.get("species") not in SPECIES_SLUG:
                raise ValueError("unknown editorial species")
            if any(category not in T.CATEGORY_LABEL for category in item["categories"]):
                raise ValueError("unknown editorial category")
            species_base = f'/{SPECIES_SLUG[item["species"]]}/'
            category_choices = {f'{species_base}{row["parent"]}/{row["slug"]}/' for row in selections(item["species"])
                                if row["parent"] in item["categories"]}
            if any(path not in category_choices for path in item.get("category_paths", [])):
                raise ValueError("unknown editorial category destination")
            for section in item.get("sections", []):
                for block in (section, *section.get("subsections", [])):
                    if not block.get("heading") or not (block.get("paragraphs") or block.get("bullets")):
                        raise ValueError("empty editorial section")
                    table = block.get("table")
                    if table and (not 2 <= len(table.get("headers", [])) <= 4 or not table.get("rows")
                                  or any(len(row) != len(table["headers"]) for row in table["rows"])):
                        raise ValueError("invalid editorial table")
            if any(not row.get("question") or not row.get("answer") for row in item.get("faq", [])):
                raise ValueError("empty editorial answer")
            for source_id in used_sources(item):
                if source_id not in sources:
                    raise ValueError("unknown editorial source")
            ids = [row["id"] for row in item.get("items", [])]
            if len(set(ids)) != len(ids) or any(not re.fullmatch(r"[a-z0-9-]+", i) for i in ids):
                raise ValueError("invalid checklist item id")
    # Only editorial pages: a category listing can disappear with its offers, an article cannot.
    internal = {f"/{path}/" for path in known_paths} | {f"/poradna/{hub['slug']}/" for hub in GUIDE_HUBS.values()}
    for key in COLLECTIONS:
        for item in data[key]:
            if any(path not in known_paths for path in item.get("related", [])):
                raise ValueError("unknown editorial crosslink")
            for target in inline_link_targets(item):
                if target.startswith("/"):
                    if target not in internal:
                        raise ValueError("unknown editorial in-text link")
                    continue
                parsed = urlsplit(target)
                if (parsed.scheme != "https" or parsed.hostname not in INLINE_LINK_HOSTS or parsed.username
                        or parsed.password or parsed.port):
                    raise ValueError("editorial in-text link must point to an allow-listed HTTPS site")
    return data


def inline_link_targets(item):
    other = [item.get("title", ""), item.get("summary", ""), item.get("intro", ""), *item.get("takeaway", []),
             *(text for row in item.get("faq", []) for text in (row.get("question", ""), row.get("answer", "")))]
    if any(INLINE_LINK.search(str(text)) for text in other):
        raise ValueError("in-text links belong only in section paragraphs and bullets")
    texts = []
    for section in item.get("sections", []):
        for block in (section, *section.get("subsections", [])):
            texts.extend(block.get("paragraphs", []))
            texts.extend(block.get("bullets", []))
    return [target for text in texts for target in inline_targets(text)]


def used_sources(item):
    result = list(item.get("sources", []))
    for section in item.get("sections", []):
        result.extend(section.get("sources", []))
        for subsection in section.get("subsections", []):
            result.extend(subsection.get("sources", []))
    for row in item.get("faq", []):
        result.extend(row.get("sources", []))
    return list(dict.fromkeys(result))


def word_count(item):
    """Count the actual editorial copy, excluding repeated UI and product cards."""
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
    return len(re.findall(r"\S+", plain_text(" ".join(str(text) for text in texts))))


def reading_minutes(item):
    """Approximate reading time from the actual editorial text, not catalogue cards."""
    return max(1, (word_count(item) + 199) // 200)


def feature_image(item, eager=False, class_name="blog-image",
                  sizes="(max-width: 1100px) calc(100vw - 32px), 1040px"):
    image = item.get("image")
    if not image:
        return ""
    loading = 'fetchpriority="high"' if eager else 'loading="lazy"'
    responsive = (f' srcset="{esc(image["thumbnail"])} 600w, {esc(image["src"])} {image.get("width", 1200)}w"'
                  f' sizes="{esc(sizes)}"') if image.get("thumbnail") else ""
    return (f'<img class="{esc(class_name)}" src="{esc(image["src"])}" alt="{esc(image["alt"])}" '
            f'width="{image.get("width", 1200)}" height="{image.get("height", 800)}"{responsive} {loading} decoding="async">')


def latest_guides(guides, limit=3):
    """Use publication dates, with a stable tie break; edits never make an old article new."""
    return sorted(guides, key=lambda item: (-date.fromisoformat(item.get("published") or "0001-01-01").toordinal(),
                                            item["slug"]))[:limit]


def topic_label(item):
    return item.get("category_label") or GUIDE_HUBS[hub_of(item["species"])]["label"]


def home_latest_articles(data):
    cards = []
    for item in latest_guides(data["guides"]):
        published = item.get("published")
        meta = (f'<span>Publikováno <time datetime="{esc(published)}">{format_date(published)}</time></span>'
                if published else "")
        cards.append(
            f'<li><a class="advice-card advice-card-image" href="/poradna/{esc(item["slug"])}/">'
            + feature_image(item, class_name="advice-cover", sizes=CARD_IMAGE_SIZES)
            + f'<div class="advice-card-content"><span class="eyebrow">{esc(T.SPECIES_LABEL.get(item["species"]) or topic_label(item))}</span>'
            + f'<h3>{esc(item["title"])}</h3><p>{esc(item["summary"])}</p>'
            + f'<div class="advice-meta">{meta}<span>{reading_minutes(item)} min čtení</span></div>'
            + '<span class="text-link">Přečíst článek</span></div></a></li>')
    return ('<section id="nejnovejsi-clanky" class="home-section" aria-labelledby="latest-articles-title">'
            '<div class="section-heading"><div><p class="eyebrow">Z poradny Zvířátkům</p>'
            '<h2 id="latest-articles-title">Nejnovější články</h2></div>'
            '<a class="text-link" href="/poradna/">Všechny články</a></div>'
            '<ul class="advice-grid">' + "".join(cards) + '</ul></section>')


def article_meta(item, reviewed, author=True):
    updated = item.get("updated", reviewed)
    byline = '<a class="blog-byline" rel="author" href="/redakce/">Redakce Zvířátkům</a>' if author else ""
    label = "Publikováno" if item.get("published") == updated else "Aktualizováno"
    return (f'<div class="blog-meta">{byline}<span>{label} '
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
    excluded = [term.casefold() for term in item.get("product_exclude_terms", [])]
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
        if any(term in variant.get("title", "").casefold() for term in excluded):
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
        paragraphs = "".join(f"<p>{inline_html(text)}</p>" for text in block.get("paragraphs", []))
        bullets = ""
        if block.get("bullets"):
            bullets = "<ul>" + "".join(f"<li>{inline_html(text)}</li>" for text in block["bullets"]) + "</ul>"
        refs = ('<p class="hint article-references">Podklad: ' + source_links(block["sources"], sources) + ".</p>") if block.get("sources") else ""
        return paragraphs + bullets + refs

    parts = []
    for i, section in enumerate(item.get("sections", []), 1):
        table_html = ""
        table = section.get("table")
        if table:
            headers = "".join(f'<th scope="col" role="columnheader">{esc(text)}</th>' for text in table["headers"])
            rows = "".join('<tr role="row">' + "".join(
                f'<td role="cell" data-label="{esc(table["headers"][i])}">{esc(text)}</td>'
                for i, text in enumerate(row)) + "</tr>" for row in table["rows"])
            table_html = (f'<div class="tbl-wrap article-table" role="region" '
                          f'aria-label="{esc(section["heading"])}"><table role="table"><thead role="rowgroup"><tr role="row">{headers}</tr></thead>'
                          f'<tbody role="rowgroup">{rows}</tbody></table></div>')
        subsections = "".join(f'<h3>{esc(subsection["heading"])}</h3>{content(subsection)}'
                              for subsection in section.get("subsections", []))
        parts.append(f'<section class="prose" aria-labelledby="section-{i}"><h2 id="section-{i}">{esc(section["heading"])}</h2>'
                     f'{content(section)}{table_html}{subsections}</section>')
    return "".join(parts)


def render_faq(item, sources=None):
    questions = item.get("faq", [])
    if not questions:
        return ""
    rows = []
    for row in questions:
        refs = ('<p class="hint article-references">Podklad: ' + source_links(row["sources"], sources) + ".</p>") if sources and row.get("sources") else ""
        rows.append(f'<div class="article-faq-item"><h3>{esc(row["question"])}</h3><p>{esc(row["answer"])}</p>{refs}</div>')
    return f'<section class="prose article-faq" aria-labelledby="caste-otazky"><h2 id="caste-otazky">Časté otázky</h2>{"".join(rows)}</section>'


def table_of_contents(item):
    links = "".join(f'<li><a href="#section-{i}">{esc(section["heading"])}</a></li>'
                    for i, section in enumerate(item.get("sections", []), 1))
    if item.get("faq"):
        links += '<li><a href="#caste-otazky">Časté otázky</a></li>'
    links += '<li><a href="#examples-title">Související výbava</a></li>'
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
    reviewed = item.get("reviewed", reviewed)
    ids = used_sources(item)
    rows = "".join(
        f'<li><a href="{esc(sources[s]["url"])}" rel="noopener">{esc(sources[s]["name"])}</a>'
        f'<p class="hint">{esc(sources[s]["supports"])}</p></li>' for s in ids
    )
    return (f'<section class="prose editorial-sources" aria-labelledby="zdroje"><h2 id="zdroje">Zdroje a redakční poznámka</h2><ul>{rows}</ul>'
            f'<p class="hint">Podklady zkontrolovány <time datetime="{esc(reviewed)}">{format_date(reviewed)}</time>. '
            'Obsah připravila <a href="/redakce/">Redakce Zvířátkům</a> z uvedených podkladů. Výrobky jsme fyzicky netestovali. Veterinární revize není doložena. '
            '<a href="/jak-to-funguje/">Jak porovnáváme nabídky a financujeme web</a>.</p></section>')


def format_date(value):
    d = date.fromisoformat(value)
    return f"{d.day}. {d.month}. {d.year}"


def category_links(item, listing_paths):
    links = []
    base = f'/{SPECIES_SLUG[item["species"]]}/'
    choices = {f'{base}{row["parent"]}/{row["slug"]}/': row["label"] for row in selections(item["species"])}
    for category in item["categories"]:
        path = base + category + "/"
        preferred = [target for target in item.get("category_paths", [])
                     if target.startswith(path) and target in listing_paths and target in choices]
        if preferred:
            if category == "granule" and path in listing_paths:
                links.append(f'<li><a href="{path}">{esc(category_title(item["species"], category))}</a></li>')
            links.extend(f'<li><a href="{target}">{esc(choices[target])}</a></li>' for target in preferred)
        elif path in listing_paths:
            links.append(f'<li><a href="{path}">{esc(category_title(item["species"], category))}</a></li>')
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
    note = ((CAT_BREED_SELECTION_NOTE if item["species"] == "kocka" else BREED_SELECTION_NOTE)
            if breed else item["selection_note"])
    links = category_links(item, listing_paths)
    if not products and links and set(item["categories"]).issubset(T.FOOD_CATS):
        return ('<section class="editorial-products editorial-products-empty" aria-labelledby="examples-title">'
                '<div><p class="eyebrow">Až budete vědět, co hledáte</p><h2 id="examples-title">Porovnejte nabídky krmiv</h2>'
                f'<p class="hint">{esc(note)}</p></div>{links}</section>')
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


def editorial_team():
    return {"@type": "Organization", "@id": SITE + "/redakce/#tym", "name": "Redakce Zvířátkům",
            "url": SITE + "/redakce/", "parentOrganization": {"@id": SITE + "/#org"}}


def editorial_profile(site, stale_hours):
    path = "/redakce/"
    body = f'''<article class="prose"><h1>Redakce Zvířátkům</h1>
<p class="lead">Pomáháme chovatelům vybrat výbavu a spočítat, kolik bude stát její používání. Web provozuje {esc(OPERATOR["name"])}. <a href="/kontakt/">Kontaktní údaje provozovatele</a></p>
<h2>Odkud bereme informace</h2>
<p>U článků v <a href="/poradna/">poradně</a> najdete odkazy na podklady a vysvětlení, které údaje z nich vycházejí. Pro informace o péči používáme mimo jiné materiály veterinárních organizací a organizací na ochranu zvířat. U plemen vycházíme ze zveřejněných standardů. Údaje z obalu a pokyny výrobce patří ke konkrétnímu výrobku.</p>
<h2>Kdo posuzuje zdravotní doporučení</h2>
<p>Podpis redakce označuje společné autorství webu. Datum kontroly podkladů říká, kdy jsme pracovali se zdroji. Samostatnou veterinární revizi uvádíme jen tehdy, když ji můžeme doložit jménem odborníka a datem. Zdravotní potíže, dávkování léků i výběr veterinární diety řešte se svým veterinářem.</p>
<h2>Jak vznikají ceny a příklady</h2>
<p>Ceny posílají <a href="/obchody/">zapojené obchody</a>. Do aktuálního srovnání bereme dostupné nabídky staré nejvýše {stale_hours} hodin. Pro výpočet ceny za kilogram dělíme cenu balení jeho hmotností v kilogramech. Do mediánu započítáme každou zahrnutou variantu jednou, i když ji nabízí více obchodů.</p>
<p>U rozpočtů v článcích uvádíme datum cen a modelovou spotřebu. Vlastní náklady získáte dosazením svých údajů do <a href="/kalkulacka-krmeni/">kalkulačky krmení</a>. Příklady z katalogu nejsou výsledkem fyzických testů ani doporučením ke koupi.</p>
<h2>Provize a opravy</h2>
<p>Za nákup přes partnerský odkaz můžeme získat provizi. Výše provize nemění pořadí nabídek. Podrobnosti najdete v <a href="/jak-to-funguje/">metodice porovnávání cen</a>.</p>
<p>Pokud objevíte nesprávnou cenu, chybné přiřazení produktu nebo zastaralou radu, napište na <a href="mailto:{esc(OPERATOR["email"])}">{esc(OPERATOR["email"])}</a>. Připojte odkaz na stránku a zdroj, podle kterého můžeme údaj ověřit.</p></article>'''
    return site.layout(path, "Redakce Zvířátkům a metodika tvorby článků",
                       "Jak vybíráme zdroje, počítáme náklady a oddělujeme odborné podklady od příkladů z katalogu. Kontakt pro opravy.",
                       body, crumbs=[("Úvod", "/"), ("Redakce", path)], page_class="pg-text",
                       extra_head=jsonld({"@context": "https://schema.org", **editorial_team()}))


def article_schema(path, item, sources, reviewed):
    schema = {
        "@context": "https://schema.org", "@type": "Article",
        "headline": item["title"], "description": item["summary"],
        "url": SITE + path, "mainEntityOfPage": SITE + path,
        "inLanguage": "cs", "dateModified": item.get("updated", reviewed),
        "author": editorial_team(),
        "publisher": {"@type": "Organization", "@id": SITE + "/#org", "name": "Zvířátkům", "url": SITE + "/"},
        "citation": [sources[s]["url"] for s in used_sources(item)],
    }
    if item.get("image"):
        schema["image"] = {"@type": "ImageObject", "url": SITE + item["image"]["src"], "caption": item["image"]["alt"],
                           "width": item["image"].get("width", 1200), "height": item["image"].get("height", 800)}
    if item.get("published"):
        schema["datePublished"] = item["published"]
    return jsonld(schema)


def blog_card(item, reviewed, featured=False, heading_level=2):
    path = f'/poradna/{item["slug"]}/'
    tag = topic_label(item)
    class_name = "blog-feature" if featured else "blog-card"
    picture = f'<div class="blog-story-image">{feature_image(item, eager=featured, sizes=CARD_IMAGE_SIZES)}</div>' if item.get("image") else ""
    if not picture:
        class_name += " blog-card-text"
    return (f'<article class="{class_name}"><a class="blog-story-link" href="{path}">'
            f'{picture}<div class="blog-story-body">'
            f'<span class="blog-category">{esc(tag)}</span><h{heading_level}>{esc(item["title"])}</h{heading_level}>'
            f'<p>{esc(item["summary"])}</p>{article_meta(item, reviewed, author=False)}'
            '<span class="blog-read-more">Číst článek</span></div></a></article>')


def guide_navigation(guides, active=None):
    links = [('/poradna/', "Všechna témata", active is None)]
    for species, hub in GUIDE_HUBS.items():
        count = sum(hub_of(item["species"]) == species for item in guides)
        if count:
            links.append((f'/poradna/{hub["slug"]}/', f'{hub["label"]} ({count})', active == species))
    return ('<nav class="blog-topic-nav" aria-label="Články podle mazlíčka"><ul>'
            + "".join(f'<li><a href="{path}"' + (' aria-current="page"' if current else '') + f'>{esc(label)}</a></li>'
                      for path, label, current in links) + '</ul></nav>')


def ordered_guides(guides, species):
    """Keep practical entry points first without changing existing article data."""
    preferred = GUIDE_HUBS[species]["featured"]
    return sorted((item for item in guides if hub_of(item["species"]) == species),
                  key=lambda item: (preferred.index(item["slug"]) if item["slug"] in preferred else len(preferred),
                                    item["title"].casefold()))


def blog_index(guides, reviewed, species=None):
    title = GUIDE_HUBS[species]["title"] if species else "Rady pro vaše mazlíčky"
    lead = GUIDE_HUBS[species]["summary"] if species else (
        "Jak zvládnout první dny, každodenní péči a společné soužití. Články o psech, kočkách, drobných savcích a dalších zvířatech "
        "s konkrétními postupy, odpověďmi na časté otázky a uvedenými zdroji.")
    sections = []
    for sp, hub in GUIDE_HUBS.items():
        if species and species != sp:
            continue
        items = ordered_guides(guides, sp)
        if not items:
            continue
        shown = items if species else items[:6]
        cards = "".join(f'<li>{blog_card(item, reviewed, heading_level=3)}</li>' for item in shown)
        more = (f'<a class="text-link" href="/poradna/{hub["slug"]}/">Všechny články: {hub["label"].lower()}</a>') if not species else ""
        heading = "Všechna témata" if species else hub["label"]
        sections.append(f'<section class="blog-latest" aria-labelledby="clanky-{hub["slug"]}">'
                        f'<div class="section-heading"><h2 id="clanky-{hub["slug"]}">{esc(heading)}</h2>{more}</div>'
                        f'<ul class="blog-card-grid">{cards}</ul></section>')
    return ('<div class="blog-index"><header class="blog-intro"><p class="eyebrow">Blog a poradna Zvířátkům</p>'
            f'<h1>{esc(title)}</h1><p class="lead">{esc(lead)}</p></header>'
            + guide_navigation(guides, species) + "".join(sections)
            + '<aside class="blog-help"><div><h2>Chystáte se na nového člena domácnosti?</h2>'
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
    tag = topic_label(item)
    image = item.get("image", {})
    caption = f'<figcaption>{esc(image["credit"])}</figcaption>' if image.get("credit") else ""
    cover = (f'<figure class="blog-article-cover">{feature_image(item, eager=True)}{caption}</figure>') if image else ""
    return (f'<article class="article blog-article"><header class="blog-article-header"><p class="eyebrow">{esc(tag)}</p>'
            f'<h1>{esc(item["title"])}</h1><p class="lead">{esc(item["summary"])}</p>{article_meta(item, reviewed)}</header>'
            + cover + '<div class="blog-reading-layout">' + table_of_contents(item)
            + '<div class="blog-prose">' + render_takeaway(item) + render_sections(item, sources) + render_faq(item, sources)
            + render_sources(item, sources, reviewed) + '</div></div>'
            + product_examples(item, variants, shops, card_fn, listing_paths, article=True)
            + related_articles(item, data["guides"], page_map, reviewed) + '</article>')


def build_editorial_pages(out, site, variants, shops, card_fn=None, listing_paths=None, min_listing_count=6):
    """Write the sourced library and crawlable indexes; return paths and counts.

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
        "guides": ("Blog a poradna pro chovatele", "Rady pro chovatele psů, koček, hlodavců, drůbeže i ryb. Krmení, vybavení, péče a cestování s odkazy na odborné zdroje.",
                   "Každý průvodce uvádí zdroje, otázky před nákupem a údaje, které zbývá ověřit. Články nepředstírají osobní testy výrobků ani individuální veterinární radu."),
        "checklists": ("Výbava pro nového mazlíčka", "Připravte domácnost pro psa nebo kočku. Začněte tím, co už máte, upravte poznámky a vyberte si konkrétní produkty až podle potřeb svého zvířete.",
                       "Checklist je praktická příprava, ne povinný nákupní balíček. Nabídky pod seznamem pocházejí ze skutečného katalogu; nic se automaticky neobjednává."),
        "breeds": ("Plemena psů a koček: velikost, srst a výbava", "Profily psích plemen podle standardů FCI a kočičích podle standardů FIFe. U každého oddělujeme popis plemene od údajů potřebných pro nákup konkrétního výrobku.",
                   "Plemeno není předpis krmiva. Z profilů neodvozujeme denní dávku, recepturu ani zdravotní potřeby zvířete. "
                   "Při výběru vybavení rozhodují skutečné rozměry a návyky vašeho psa nebo kočky."),
    }
    for key, (base, collection_label) in COLLECTIONS.items():
        title, lead, intro = indexes[key]
        if key == "guides":
            body = blog_index(data[key], reviewed)
            blog_schema = jsonld({"@context": "https://schema.org", "@type": "Blog", "name": title,
                                  "url": SITE + "/poradna/", "inLanguage": "cs",
                                  "blogPost": [{"@type": "Article", "headline": item["title"], "url": SITE + f'/poradna/{item["slug"]}/'} for item in data[key]]})
            publish(f"/{base}/", title, lead, body, [("Úvod", "/"), (collection_label, f"/{base}/")],
                    extra_head=blog_schema)
            for species, hub in GUIDE_HUBS.items():
                articles = ordered_guides(data[key], species)
                if not articles:
                    continue
                hub_path = f'/poradna/{hub["slug"]}/'
                hub_schema = jsonld({"@context": "https://schema.org", "@type": "CollectionPage",
                                     "name": hub["title"], "url": SITE + hub_path, "inLanguage": "cs",
                                     "mainEntity": {"@type": "ItemList", "numberOfItems": len(articles),
                                                    "itemListElement": [{"@type": "ListItem", "position": i,
                                                                         "url": SITE + f'/poradna/{item["slug"]}/'}
                                                                        for i, item in enumerate(articles, 1)]}})
                publish(hub_path, hub["title"], hub["summary"], blog_index(data[key], reviewed, species),
                        [("Úvod", "/"), (collection_label, f"/{base}/"), (hub["label"], hub_path)], extra_head=hub_schema)
        else:
            def cards_for(items, level):
                return "".join(f'<li class="card editorial-card"><a class="card-a" href="/{base}/{item["slug"]}/">'
                               f'<h{level}>{esc(item["title"])}</h{level}></a><p>{esc(item["summary"])}</p></li>' for item in items)
            groups = [(label, [item for item in data[key] if item["species"] == species])
                      for species, label in (("pes", "Psi"), ("kocka", "Kočky"))]
            if key == "breeds" and all(items for _, items in groups):
                cards = "".join(f'<h2>{label}</h2><ul class="grid editorial-grid">{cards_for(items, 3)}</ul>' for label, items in groups)
            else:
                cards = f'<ul class="grid editorial-grid">{cards_for(data[key], 2)}</ul>'
            body = (f'<h1>{esc(title)}</h1><p class="lead">{esc(lead)}</p><p class="prose">{esc(intro)}</p>'
                    f'{cards}<p class="hint">Podklady zkontrolovány {format_date(reviewed)}. '
                    'Přesné odkazy a jejich význam jsou uvedeny u jednotlivých stránek.</p>')
            publish(f"/{base}/", title, lead, body, [("Úvod", "/"), (collection_label, f"/{base}/")])
        for item in data[key]:
            path = f'/{base}/{item["slug"]}/'
            if key == "guides":
                body = blog_article(item, data, variants, shops, card_fn, listing_paths, page_map)
                hub = GUIDE_HUBS[hub_of(item["species"])]
                parent = [(hub["label"], f'/poradna/{hub["slug"]}/')] if hub else []
                publish(path, item["title"], item.get("meta_description", item["summary"]), body,
                        [("Úvod", "/"), (collection_label, f"/{base}/"), *parent, (item["title"], path)],
                        article_schema(path, item, sources, reviewed), image=item.get("image"), og_type="article")
                continue
            intro = ""
            if key == "checklists":
                intro = f'<p class="prose">{esc(item["intro"])}</p>' + render_checklist(item, listing_paths)
            elif key == "breeds":
                facts = "".join(f'<tr><th scope="row">{esc(name)}</th><td>{esc(value)}</td></tr>' for name, value in item["facts"])
                note = CAT_BREED_NOTE if item["species"] == "kocka" else BREED_NOTE
                intro = (f'<div class="prose"><table class="spec"><caption>Základ podle standardu {esc(item.get("standard_body", "FCI"))}</caption>{facts}</table>'
                         f'<p class="hint">Zdroj: {source_links(item["sources"], sources)}.</p>'
                         f'<p class="note">{esc(note)} <a href="/kalkulacka-krmeni/">Spočítat náklady na krmení</a>.</p></div>')
            item_reviewed = item.get("reviewed", reviewed)
            body = (f'<article class="article"><header><h1>{esc(item["title"])}</h1><p class="lead">{esc(item["summary"])}</p>'
                    f'<p class="hint">Podklady zkontrolovány <time datetime="{item_reviewed}">{format_date(item_reviewed)}</time>.</p></header>'
                    + intro + render_sections(item, sources)
                    + product_examples(item, variants, shops, card_fn, listing_paths, breed=key == "breeds")
                    + related_links(item, page_map) + render_sources(item, sources, item_reviewed) + '</article>')
            publish(path, item.get("seo_title", item["title"]), item["summary"], body,
                    [("Úvod", "/"), (collection_label, f"/{base}/"), (item["title"], path)],
                    article_schema(path, item, sources, reviewed), og_type="article")
    counts = [word_count(item) for item in data["guides"]]
    return {"pages": paths, "guides": len(data["guides"]), "checklists": len(data["checklists"]), "breeds": len(data["breeds"]),
            "guide_words": sum(counts), "guide_words_min": min(counts), "guide_words_max": max(counts)}
