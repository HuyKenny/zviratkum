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


def _https(url):
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and bool(parts.hostname) and not parts.username and not parts.password
    except (ValueError, TypeError):
        return False


def _path(value):
    return isinstance(value, str) and bool(re.fullmatch(r"/(?:[a-z0-9]+(?:-[a-z0-9]+)*/)*", value))


def load_content(path=None):
    """Reject unsupported profile shapes, missing source references and unsafe links."""
    data = json.loads(Path(path or DATA).read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError("unsupported category content version")
    date.fromisoformat(data["reviewed"])
    for source in data["sources"].values():
        if not source.get("name") or not _https(source.get("url")):
            raise ValueError("invalid category guide source")
    for key, profile in data["profiles"].items():
        if not isinstance(profile.get("intro"), str) or not profile["intro"].strip():
            raise ValueError(f"missing introduction: {key}")
        if len(profile.get("criteria", [])) != 3 or len(profile.get("questions", [])) != 2:
            raise ValueError(f"incomplete buying criteria or questions: {key}")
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
    profile.update(profile_id=profile_id, reviewed=data["reviewed"])
    profile["source_records"] = [copy.deepcopy(data["sources"][key]) for key in profile.get("sources", [])]
    return profile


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
    published = set(published_paths or ())
    links = [link for link in guide.get("links", []) if link["path"] in published]
    more = ('<nav class="category-related" aria-label="Související rady a nástroje"><h3>Pokračujte ve výběru</h3><ul>'
            + "".join(f'<li><a href="{esc(link["path"])}">{esc(link["label"])}</a></li>' for link in links)
            + '</ul></nav>') if links else ""
    sources = "".join(
        f'<li><a href="{esc(source["url"])}" target="_blank" rel="nofollow noopener">{esc(source["name"])}</a></li>'
        for source in guide["source_records"]
    )
    reviewed = date.fromisoformat(guide["reviewed"])
    source_note = ('Zdroje vysvětlují zásady výběru nebo parametry výrobců. ' if sources else '')
    source_title = 'Podklady a aktualizace' if sources else 'Aktualizace obsahu'
    provenance = (f'<details class="category-sources"><summary>{source_title}</summary>'
                  f'<p>Obsah zkontrolován {reviewed.day}. {reviewed.month}. {reviewed.year}. '
                  f'{source_note}Přesné údaje vybraného modelu a obsah balení ověřte v nabídce obchodu a návodu výrobce.</p>'
                  + (f'<ul>{sources}</ul>' if sources else '') + '</details>')
    return (f'<section class="category-help category-buying-guide" id="jak-vybrat" aria-labelledby="category-guide-h">'
            f'<h2 id="category-guide-h">{esc(name)}: jak vybírat</h2><p>{esc(guide["intro"])}</p>'
            f'<div class="category-criteria">{criteria}</div><div class="category-questions"><h3>Časté otázky při výběru</h3>'
            f'{questions}</div>{more}{provenance}</section>')
