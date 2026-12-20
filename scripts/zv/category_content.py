"""Reviewed buying guides for category intents, separate from product classification."""
import copy
import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from .html import esc

DATA = Path(__file__).resolve().parents[2] / "data/category-content.json"
FRAGMENTS = DATA.parent / "category-content"


def _https(url):
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and bool(parts.hostname) and not parts.username and not parts.password
    except (ValueError, TypeError):
        return False


def _path(value):
    return isinstance(value, str) and bool(re.fullmatch(r"/(?:[a-z0-9]+(?:-[a-z0-9]+)*/)*", value))


def load_content(path=None):
    """Merge reviewed intent files, then validate the complete content registry.

    Explicit paths load a single document, which also makes audits reproducible.
    Fragments may reference existing profiles and sources but cannot replace them.
    """
    paths = [Path(path or DATA)]
    if path is None:
        paths.extend(sorted(FRAGMENTS.glob("*.json")))
    groups = ("sources", "profiles", "categories", "children", "hubs")
    data = {"version": 1, **{group: {} for group in groups}}
    reviewed, versions = [], []
    profile_dates = {}
    profile_versions = {}
    for source_path in paths:
        document = json.loads(source_path.read_text(encoding="utf-8"))
        if document.get("version") not in (1, 2):
            raise ValueError(f"unsupported category content version: {source_path.name}")
        versions.append(document["version"])
        checked = date.fromisoformat(document["reviewed"]).isoformat()
        reviewed.append(checked)
        for group in groups:
            values = document.get(group, {})
            if not isinstance(values, dict):
                raise ValueError(f"invalid category content group: {group}")
            overlap = data[group].keys() & values.keys()
            if overlap:
                raise ValueError(f"duplicate category content {group}: {sorted(overlap)}")
            data[group].update(values)
        profile_dates.update({key: document.get("profile_dates", {}).get(key, checked)
                              for key in document.get("profiles", {})})
        profile_versions.update({key: document["version"] for key in document.get("profiles", {})})
    data["version"] = max(versions)
    data["reviewed"] = max(reviewed)
    data["profile_dates"] = profile_dates
    for checked in profile_dates.values():
        date.fromisoformat(checked)
    for source in data["sources"].values():
        if not source.get("name") or not _https(source.get("url")):
            raise ValueError("invalid category guide source")
    for key, profile in data["profiles"].items():
        if not isinstance(profile.get("intro"), str) or not profile["intro"].strip():
            raise ValueError(f"missing introduction: {key}")
        if len(profile.get("criteria", [])) != 3 or not 2 <= len(profile.get("questions", [])) <= 5:
            raise ValueError(f"incomplete buying criteria or questions: {key}")
        if profile_versions[key] >= 2 and (not profile.get("lead") or not profile.get("sections") or len(profile["questions"]) < 3):
            raise ValueError(f"incomplete editorial guidance: {key}")
        if "lead" in profile and (not isinstance(profile["lead"], str) or not profile["lead"].strip() or len(profile["lead"]) > 320):
            raise ValueError(f"invalid short category lead: {key}")
        if "sections" in profile:
            if not isinstance(profile["sections"], list) or not 2 <= len(profile["sections"]) <= 6:
                raise ValueError(f"invalid editorial sections: {key}")
            for section in profile["sections"]:
                paragraphs = section.get("paragraphs")
                if (not isinstance(section.get("heading"), str) or not section["heading"].strip()
                        or not isinstance(paragraphs, list) or not 1 <= len(paragraphs) <= 4
                        or any(not isinstance(p, str) or not p.strip() for p in paragraphs)):
                    raise ValueError(f"incomplete editorial section: {key}")
        if "comparison" in profile:
            table = profile["comparison"]
            if (not isinstance(table, dict) or not isinstance(table.get("title"), str) or not table["title"].strip()
                    or not isinstance(table.get("columns"), list) or not 2 <= len(table["columns"]) <= 4
                    or any(not isinstance(c, str) or not c.strip() for c in table["columns"])
                    or not isinstance(table.get("rows"), list) or not 2 <= len(table["rows"]) <= 8):
                raise ValueError(f"invalid category comparison: {key}")
            for row in table["rows"]:
                if not isinstance(row, list) or len(row) != len(table["columns"]) or any(not isinstance(c, str) or not c.strip() for c in row):
                    raise ValueError(f"incomplete category comparison row: {key}")
        for criterion in profile["criteria"]:
            if any(not isinstance(criterion.get(field), str) or not criterion[field].strip() for field in ("label", "why", "check")):
                raise ValueError(f"incomplete criterion: {key}")
        for question in profile["questions"]:
            if any(not isinstance(question.get(field), str) or not question[field].strip() for field in ("question", "answer")):
                raise ValueError(f"incomplete question: {key}")
        if any(source not in data["sources"] for source in profile.get("sources", [])):
            raise ValueError(f"missing guide source: {key}")
        for link in profile.get("links", []):
            if not _path(link.get("path")) or not link.get("label"):
                raise ValueError(f"invalid internal guide link: {key}")
    for group in ("categories", "children", "hubs"):
        if any(profile not in data["profiles"] for profile in data[group].values()):
            raise ValueError(f"unknown content profile in {group}")
    return data


@lru_cache(maxsize=1)
def _content():
    return load_content()


def guide_for(sp, category, child_slug=None):
    """Return a copy of the exact intent's guide; unknown children get no generic filler."""
    data = _content()
    if category is None:
        profile_id = data["hubs"].get(sp)
    elif child_slug:
        profile_id = (data["children"].get(f"{sp}/{category}/{child_slug}")
                      or data["children"].get(f"*/{category}/{child_slug}"))
    else:
        profile_id = data["categories"].get(f"{sp}/{category}") or data["categories"].get(f"*/{category}")
    if not profile_id:
        return {}
    profile = copy.deepcopy(data["profiles"][profile_id])
    profile.update(profile_id=profile_id, reviewed=data["profile_dates"][profile_id])
    profile["source_records"] = [copy.deepcopy(data["sources"][key]) for key in profile.get("sources", [])]
    return profile


def guide_metrics(guide):
    """Audit authored guide copy, excluding repeated UI, products and source labels.

    Word counts describe coverage; they are not a ranking target or publishing gate.
    """
    text = [guide["intro"]]
    for row in guide["criteria"]:
        text.extend(row[field] for field in ("label", "why", "check"))
    for section in guide.get("sections", []):
        text.extend([section["heading"], *section["paragraphs"]])
    for row in guide["questions"]:
        text.extend([row["question"], row["answer"]])
    if table := guide.get("comparison"):
        text.extend([table["title"], *table["columns"]])
        text.extend(cell for row in table["rows"] for cell in row)
    return {"profile_id": guide.get("profile_id", ""),
            "words": len(" ".join(text).split()), "lead_chars": len(guide.get("lead", "")),
            "sections": len(guide.get("sections", [])), "questions": len(guide["questions"]),
            "tables": int(bool(guide.get("comparison"))), "sources": len(guide.get("sources", [])),
            "reviewed": guide.get("reviewed", "")}


def render_guide(name, sp, category, child_slug=None, published_paths=None):
    """Render crawlable, escaped guidance; internal links require a published destination."""
    guide = guide_for(sp, category, child_slug)
    if not guide:
        return ""
    criteria = "".join(
        f'<article class="category-criterion"><h3>{esc(row["label"])}</h3>'
        f'<p>{esc(row["why"])}</p><p><strong>Ověřte:</strong> {esc(row["check"])}</p></article>'
        for row in guide["criteria"]
    )
    questions = "".join(
        f'<details class="category-question"><summary>{esc(row["question"])}</summary><p>{esc(row["answer"])}</p></details>'
        for row in guide["questions"]
    )
    sections = ''.join(
        f'<section class="category-editorial-section" aria-labelledby="category-topic-{i}">'
        f'<h3 id="category-topic-{i}">{esc(section["heading"])}</h3>'
        + ''.join(f'<p>{esc(paragraph)}</p>' for paragraph in section['paragraphs']) + '</section>'
        for i, section in enumerate(guide.get('sections', []), 1)
    )
    comparison = ''
    if table := guide.get('comparison'):
        headings = ''.join(f'<th scope="col" role="columnheader">{esc(column)}</th>' for column in table['columns'])
        rows = []
        for row in table['rows']:
            cells = f'<th scope="row" role="rowheader">{esc(row[0])}</th>'
            cells += ''.join(f'<td role="cell" data-label="{esc(column)}">{esc(cell)}</td>'
                             for column, cell in zip(table['columns'][1:], row[1:]))
            rows.append(f'<tr role="row">{cells}</tr>')
        comparison = (f'<section class="category-comparison" aria-labelledby="category-comparison-h">'
                      f'<h3 id="category-comparison-h">{esc(table["title"])}</h3>'
                      f'<table role="table" aria-labelledby="category-comparison-h"><thead role="rowgroup"><tr role="row">{headings}</tr></thead>'
                      f'<tbody role="rowgroup">{"".join(rows)}</tbody></table></section>')
    published = set(published_paths or ())
    # Shared profiles may list alternative destinations for several animals.
    # Restrict catalogue links to the current animal even when both targets exist.
    from .listings import SPECIES_SLUG
    other_animals = set(SPECIES_SLUG.values()) - {SPECIES_SLUG[sp]}
    links = [link for link in guide.get("links", []) if link["path"] in published
             and link["path"].split("/")[1] not in other_animals]
    more = ('<nav class="category-related" aria-label="Související rady a nástroje"><h3>Pokračujte ve výběru</h3><ul>'
            + "".join(f'<li><a href="{esc(link["path"])}">{esc(link["label"])}</a></li>' for link in links)
            + '</ul></nav>') if links else ""
    sources = "".join(
        f'<li><a href="{esc(source["url"])}" target="_blank" rel="noopener">{esc(source["name"])}</a></li>'
        for source in guide["source_records"]
    )
    reviewed = date.fromisoformat(guide["reviewed"])
    source_note = ('Zdroje vysvětlují zásady výběru nebo parametry výrobců. ' if sources else '')
    source_title = 'Podklady a aktualizace' if sources else 'Aktualizace obsahu'
    provenance = (f'<details class="category-sources"><summary>{source_title}</summary>'
                  f'<p>Obsah zkontrolován {reviewed.day}. {reviewed.month}. {reviewed.year}. '
                  f'{source_note}Přesné údaje vybraného modelu a obsah balení ověřte v nabídce obchodu a návodu výrobce.</p>'
                  + (f'<ul>{sources}</ul>' if sources else '')
                  + ('<p><a href="/redakce/">Redakce a práce se zdroji</a></p>' if "/redakce/" in published else '')
                  + '</details>')
    return (f'<section class="category-help category-buying-guide" id="jak-vybrat" aria-labelledby="category-guide-h">'
            f'<h2 id="category-guide-h">{esc(name)}: jak vybírat</h2><p>{esc(guide["intro"])}</p>'
            f'<div class="category-criteria">{criteria}</div>{comparison}<div class="category-editorial">{sections}</div>'
            f'<div class="category-questions"><h3>Časté otázky při výběru</h3>'
            f'{questions}</div>{more}{provenance}</section>')


# Buying guides (poradna) that answer the question a listing's visitor has; shown under the listing's own guide text.
# Key: (species, category, child slug or None) as in guide_for; every anchor differs (13. 12. 2026).
BUYING_GUIDES = {
    ("pes", "granule", None): [("jak-vybrat-granule-pro-psa", "Jak vybrat granule pro psa"),
                               ("kolik-granuli-denne-pro-psa", "Kolik granulí denně dát psovi")],
    ("kocka", "granule", None): [("jak-vybrat-granule-pro-kocku", "Jak poznat dobré granule pro kočku")],
    ("kocka", "pece", "toalety"): [("jak-vybrat-kocici-zachod", "Jaký kočičí záchod vybrat")],
    ("pes", "pamlsky", None): [("co-muze-pes-jist-ovoce-zelenina", "Co může pes jíst z ovoce a zeleniny")],
    ("pes", "venceni", "postroje"): [("jak-vybrat-postroj-pro-psa", "Jak vybrat postroj pro psa"),
                                     ("jak-zmerit-psa-na-postroj", "Jak změřit psa na postroj")],
    ("hlodavci", "klece", "pro-kraliky"): [("jak-velka-klec-pro-kralika", "Jak velká má být klec pro králíka"),
                                           ("jak-dlouho-zije-morce-kralik-krecek", "Jak dlouho žije králík")],
    ("hlodavci", "klece", "pro-krecky"): [("jak-velka-klec-pro-krecka", "Jak velká má být klec pro křečka"),
                                          ("kolik-stoji-krecek-a-morce", "Kolik stojí křeček a výbava")],
    ("hlodavci", "klece", "pro-morcata"): [("klec-pro-morce", "Klec pro morče: rozměry a vybavení"),
                                           ("kolik-stoji-krecek-a-morce", "Kolik stojí morčata a výbava"),
                                           ("jak-dlouho-zije-morce-kralik-krecek", "Jak dlouho žije morče")],
    ("farma", "klece", "kurniky"): [("kurnik-pro-slepice-kolik-mista", "Kolik místa potřebují slepice v kurníku")],
    ("ryby", "akvaria", None): [("prvni-akvarium", "První akvárium: velikost a vybavení")],
}


@lru_cache(maxsize=1)
def _article_links():
    """Reverse explicit article links. A broad subject alone does not justify a link from every child."""
    from .editorial import load_editorial
    from .listings import SPECIES_SLUG
    links = {}
    for item in load_editorial()["guides"]:
        base = f'/{SPECIES_SLUG[item["species"]]}/'
        for path in item.get("category_paths", []):
            parent, child = path[len(base):].strip("/").split("/")
            links.setdefault((item["species"], parent, child), []).append((item["slug"], item["title"]))
        for parent in item["categories"]:
            links.setdefault((item["species"], parent, None), []).append((item["slug"], item["title"]))
    return links


def buying_guide_links(sp, category, child_slug=None, published_paths=None):
    """Crawlable links to the matching poradna articles; only to published pages."""
    published = set(published_paths or ())
    key = (sp, category, child_slug)
    choices = dict(BUYING_GUIDES.get(key, ()))
    for slug, label in _article_links().get(key, ()):
        choices.setdefault(slug, label)
    if category == "granule" and child_slug and not choices:
        choices.update(BUYING_GUIDES.get((sp, category, None), ()))
    existing = {link["path"] for link in guide_for(*key).get("links", [])}
    available = published - existing
    rows = [(slug, label) for slug, label in choices.items() if f"/poradna/{slug}/" in available][:3]
    if not rows:
        return ""
    return ('<nav class="category-related" aria-label="Poradna k tomuto výběru"><h2>Poradna k tomuto výběru</h2><ul>'
            + "".join(f'<li><a href="/poradna/{esc(slug)}/">{esc(label)}</a></li>' for slug, label in rows) + '</ul></nav>')
