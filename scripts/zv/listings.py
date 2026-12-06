"""Curated, crawlable category navigation over actual catalogue products.

Existing primary category URLs stay stable. More specific pages are published only
with six matching products, a current offer and a distinct subset of their parent.
No arbitrary filter combinations or claims inferred from product descriptions.
"""
import re

from . import taxonomy as T
from .html import esc, icon

SPECIES_SLUG = {"pes": "psi", "kocka": "kocky", "hlodavci": "hlodavci", "ptaci": "ptaci", "ryby": "akvaristika", "teraristika": "teraristika"}
SP_DAT = {"pes": "psy", "kocka": "kočky", "hlodavci": "hlodavce a králíky", "ptaci": "ptáky", "ryby": "akvarijní ryby", "teraristika": "terarijní zvířata"}
HUB_H1 = {sp: f"Chovatelské potřeby pro {name}" for sp, name in SP_DAT.items()}
HUB_H1.update(ryby="Akvaristika a potřeby pro akvarijní ryby", teraristika="Teraristika a potřeby pro plazy")
CATEGORY_ORDER = ("krmivo", "granule", "mokre-krmivo", "pamlsky", "hracky", "pelisky", "misky", "venceni", "pece", "obleceni", "vycvik", "cestovani", "boudy-kotce", "dvirka", "stelivo")
CATEGORY_NAMES = {
    "krmivo": "Krmivo", "granule": "Granule", "mokre-krmivo": "Konzervy a kapsičky", "pamlsky": "Pamlsky",
    "hracky": "Hračky", "pelisky": "Pelíšky a deky", "misky": "Misky, fontány a krmítka",
    "venceni": "Obojky, postroje a vodítka", "pece": "Hygiena a péče", "obleceni": "Oblečky",
    "vycvik": "Výcvikové pomůcky", "cestovani": "Cestování a přeprava", "boudy-kotce": "Boudy a kotce",
    "dvirka": "Dvířka a zábrany", "stelivo": "Steliva a podestýlky",
}
CATEGORY_ICONS = {
    "krmivo": "food", "granule": "food", "mokre-krmivo": "wet-food", "pamlsky": "treats", "hracky": "toy",
    "pelisky": "bed", "misky": "bowl", "venceni": "collar", "pece": "grooming", "obleceni": "clothing",
    "vycvik": "training", "cestovani": "travel", "boudy-kotce": "habitat", "dvirka": "habitat", "stelivo": "litter",
}
CATEGORY_INTROS = {
    "krmivo": "Porovnejte suché a mokré krmivo podle typu, velikosti balení a ceny. U známé hmotnosti uvádíme také cenu za kilogram.",
    "granule": "Porovnejte granule podle ceny balení i ceny za kilogram. Vyberte životní fázi uvedenou výrobcem; u produktu si můžete spočítat náklady podle vlastní denní dávky.",
    "mokre-krmivo": "Vyberte konzervy, kapsičky nebo vaničky a porovnejte ceny obchodů. U multipacků počítáme cenu za kilogram z obsahu všech kusů.",
    "pamlsky": "Porovnejte ceny pamlsků a velikosti balení. Určení produktu a doporučené množství si ověřte na obalu.",
    "hracky": "Vyberte hračku podle velikosti, materiálu a způsobu hry. Porovnejte nabídky obchodů pro stejnou variantu výrobku.",
    "pelisky": "Porovnejte pelíšky, matrace a deky podle ceny. Před nákupem zkontrolujte rozměry, materiál a možnosti praní u vybraného obchodu.",
    "misky": "Vyberte misku na krmivo, fontánu na vodu nebo krmítko. Porovnejte cenu a ověřte objem, materiál i způsob čištění.",
    "venceni": "Vyberte obojek, postroj nebo vodítko. Porovnejte ceny stejné varianty a před nákupem ověřte velikost, délku i způsob zapínání.",
    "pece": "Potřeby pro běžnou hygienu a péči o srst na jednom místě. Porovnejte ceny a zkontrolujte určení i návod konkrétního výrobku.",
    "obleceni": "Porovnejte oblečky a pláštěnky podle ceny. Velikost vybírejte podle naměřené délky zad a obvodu hrudníku v tabulce výrobce.",
    "vycvik": "Porovnejte klikry, píšťalky a další výcvikové pomůcky. U každého výrobku ověřte způsob použití a obsah balení.",
    "cestovani": "Porovnejte přepravky, přepravní tašky a výbavu do auta. Zkontrolujte rozměry, nosnost a způsob upevnění výrobku.",
    "boudy-kotce": "Porovnejte boudy a kotce podle ceny a rozměrů. Ověřte materiál, velikost vstupu a podmínky doručení u obchodu.",
    "dvirka": "Porovnejte dvířka, průchody a zábrany. Před nákupem zkontrolujte rozměry otvoru, způsob montáže a kompatibilitu příslušenství.",
    "stelivo": "Porovnejte ceny steliv a podestýlek. Litry a kilogramy uvádíme zvlášť, protože jejich přepočet závisí na materiálu.",
}


def category_title(sp, category):
    name = CATEGORY_NAMES.get(category, T.CATEGORY_LABEL.get(category, "Potřeby"))
    if category == "pelisky" and sp == "kocka":
        name = "Pelíšky a škrabadla"
    if category == "pelisky" and sp == "hlodavci":
        name = "Pelíšky a domečky"
    return f"{name} pro {SP_DAT[sp]}"


def primary_lists(variants, minimum=6):
    lists = {}
    for product in variants:
        sp, category = product.get("species"), product.get("category")
        intended = T.intended_species(product.get("title", ""))
        species = intended if len(intended) > 1 else ((sp,) if sp in SPECIES_SLUG else ())
        for target in species:
            lists.setdefault((target, None), []).append(product)
            if category:
                lists.setdefault((target, category), []).append(product)
    # A food hub connects the actual dry/wet subcategories; classification stays unchanged.
    for sp in ("pes", "kocka"):
        foods = [v for v in lists.get((sp, None), []) if v.get("category") in {"granule", "mokre-krmivo", "krmivo"}]
        if foods and len({v.get("category") for v in foods}) > 1:
            lists[(sp, "krmivo")] = foods
    return {key: items for key, items in lists.items() if len(items) >= minimum and any(v.get("fresh") for v in items)}


def _selection(parent, slug, label, icon_name, intro, pattern=None, exclude=None, **fields):
    return dict(parent=parent, slug=slug, label=label, icon=icon_name, intro=intro, pattern=pattern, exclude=exclude, fields=fields)


def selections(sp):
    """Finite useful landing pages; never generate Cartesian products of filters."""
    if sp not in {"pes", "kocka"}:
        return []
    animal = SP_DAT[sp]
    rows = [
        _selection("mokre-krmivo", "konzervy", f"Konzervy pro {animal}", "wet-food", "Porovnejte konzervy a jejich velikosti balení. Cena za kilogram pomáhá porovnat i rozdílně velká balení.", r"\bkonzerv\w*"),
        _selection("mokre-krmivo", "kapsicky", f"Kapsičky pro {animal}", "wet-food", "Porovnejte jednotlivé kapsičky i multipacky. U více kusů počítáme cenu za kilogram z celého balení.", r"\b(kapsič\w*|kapsa)\b"),
        _selection("pamlsky", "susene-maso", f"Sušené maso pro {animal}", "treats", "Pamlsky, u kterých je sušené maso výslovně uvedeno v názvu. Porovnejte cenu, hmotnost a složení konkrétního výrobku.", r"(?:sušen\w*\s+(?:maso|masové|kuřecí|hovězí|kachní)|mrazem\s+sušen|freeze.?dried|jerky)"),
        _selection("pamlsky", "dentalni", f"Dentální pamlsky pro {animal}", "treats", "Pamlsky označené výrobcem v názvu jako dentální. Porovnejte cenu a velikost balení; účel a použití ověřte na obalu.", r"\b(dent[aá]l\w*|denta\w*)"),
        _selection("misky", "na-krmivo-a-vodu", f"Misky pro {animal}", "bowl", "Porovnejte klasické i cestovní misky podle ceny. U obchodu ověřte objem, materiál a rozměry.", r"\bmisk\w*", r"\b(fontán\w*|dávkovač\w*|krmítk\w*)"),
        _selection("misky", "fontany", f"Fontány pro {animal}", "fountain", "Porovnejte fontány na vodu. Zkontrolujte objem nádržky, napájení a dostupnost náhradních filtrů.", r"\bfontán\w*", r"\b(?:filtr(?:y|ů)?|filtrační\s+vložk\w*|čerpadlo|adaptér|miska)\s+(?:do|pro)\s+fontán|\bnáhradní\s+(?:filtr\w*|čerpadl\w*|misk\w*)"),
        _selection("misky", "krmitka-a-davkovace", f"Krmítka a dávkovače pro {animal}", "feeder", "Porovnejte krmítka a dávkovače krmiva. U automatických modelů ověřte napájení a možnosti nastavení porcí.", r"\b(krmítk\w*|dávkovač\w*\s+krmiva|automatick\w*\s+miska)"),
        _selection("hracky", "micky", f"Míčky pro {animal}", "toy", "Porovnejte míčky podle ceny a velikosti. Vždy zkontrolujte materiál a určení výrobku.", r"\b(míč\w*|ball\b)"),
        _selection("hracky", "plysove", f"Plyšové hračky pro {animal}", "toy", "Plyšové hračky s uvedenou velikostí a nabídkami obchodů. Porovnejte stejnou variantu výrobku.", r"\b(plyš\w*|plush\w*)"),
        _selection("hracky", "interaktivni", f"Interaktivní hračky pro {animal}", "toy", "Porovnejte interaktivní hračky a hlavolamy označené v názvu produktu. Ověřte velikost a způsob použití.", r"\b(interaktiv\w*|hlavolam\w*)"),
        _selection("pece", "sampony", f"Šampony pro {animal}", "grooming", "Porovnejte šampony podle ceny a objemu balení. Určení pro konkrétní zvíře a návod ověřte na obalu.", r"\bšamp[oó]n\w*"),
        _selection("pece", "kartace-a-hrebeny", f"Kartáče a hřebeny pro {animal}", "grooming", "Porovnejte pomůcky pro péči o srst. Vybírejte podle typu srsti a rozměrů kartáče nebo hřebenu.", r"\b(kartáč\w*|hřeben\w*|hřebeny|hřeben|hřebenů|hrablo\w*)"),
    ]
    if sp == "pes":
        rows += [
            _selection("granule", "pro-stenata", "Granule pro štěňata", "food", "Granule označené pro štěňata nebo juniory. Porovnejte ceny balení i kilogramu a určení ověřte u výrobce.", life_stage="mlady"),
            _selection("granule", "pro-dospele-psy", "Granule pro dospělé psy", "food", "Granule označené pro dospělé psy. Porovnejte velikost balení, cenu a údaj o denní dávce na obalu.", life_stage="dospely"),
            _selection("granule", "pro-seniory", "Granule pro psí seniory", "food", "Granule označené výrobcem jako senior. Porovnejte ceny a zkontrolujte určení i dávkování konkrétní receptury.", life_stage="senior"),
            _selection("granule", "pro-mala-plemena", "Granule pro malá plemena psů", "food", "Granule s uvedeným určením pro malá plemena. Porovnejte cenu za kilogram a velikost balení.", dog_size="male"),
            _selection("granule", "pro-velka-plemena", "Granule pro velká plemena psů", "food", "Granule s uvedeným určením pro velká plemena. Porovnejte ceny stejné receptury a ověřte věkové určení.", dog_size="velke"),
            _selection("venceni", "obojky", "Obojky pro psy", "collar", "Porovnejte běžné obojky pro psy. Zkontrolujte nastavitelný obvod, šířku, materiál a způsob zapínání.", r"\b(obojek|obojk\w*)", r"\b(elektronick\w*|výcvik\w*|proti\s*štěk\w*|antiparazit\w*)"),
            _selection("venceni", "postroje", "Postroje pro psy", "harness", "Porovnejte postroje a kšíry. Před nákupem změřte psa podle tabulky výrobce a ověřte možnosti nastavení.", r"\b(postroj\w*|kšír\w*)"),
            _selection("venceni", "voditka", "Vodítka pro psy", "leash", "Porovnejte vodítka i sady s vodítkem podle ceny. Ověřte délku, nosnost a typ karabiny.", r"\bvodítk\w*"),
            _selection("pelisky", "matrace", "Matrace pro psy", "bed", "Porovnejte matrace podle ceny, rozměrů a materiálu. U obchodu ověřte možnost sejmutí a praní potahu.", r"\bmatrac\w*"),
            _selection("pelisky", "deky", "Deky pro psy", "bed", "Porovnejte deky pro psy podle ceny a rozměrů. Zkontrolujte materiál a pokyny pro praní.", r"\b(deka|deky|dekou)\b"),
            _selection("hracky", "pretahovadla", "Přetahovadla pro psy", "toy", "Porovnejte přetahovadla a lanové hračky. Vybírejte odpovídající velikost a průběžně kontrolujte stav hračky.", r"\b(přetah\w*|lanov\w*|uzel|uzly)"),
        ]
    else:
        rows += [
            _selection("granule", "pro-kotata", "Granule pro koťata", "food", "Granule označené pro koťata nebo juniory. Porovnejte ceny balení a ověřte věkové určení na obalu.", life_stage="mlady"),
            _selection("pelisky", "skrabadla", "Škrabadla pro kočky", "habitat", "Porovnejte škrabadla podle ceny a rozměrů. Při výběru ověřte stabilitu, materiál a prostor pro protažení kočky.", r"\bškrabad\w*"),
            _selection("pelisky", "pelisky", "Pelíšky pro kočky", "bed", "Porovnejte pelíšky pro kočky podle ceny a velikosti. Zkontrolujte materiál a možnosti čištění.", r"\b(pelíš\w*|pelech\w*)", r"\bškrabad\w*"),
        ]
    return rows


def child_lists(sp, lists, minimum=6):
    result, signatures = [], set()
    for spec in selections(sp):
        parent = lists.get((sp, spec["parent"]), [])
        selected = [v for v in parent
                    if all(v.get(field) == value for field, value in spec["fields"].items())
                    and (not spec["pattern"] or re.search(spec["pattern"], v["title"], re.I))
                    and (not spec["exclude"] or not re.search(spec["exclude"], v["title"], re.I))]
        signature = frozenset(v["slug"] for v in selected)
        if len(signature) < minimum or len(signature) >= len(parent) or not any(v.get("fresh") for v in selected) or signature in signatures:
            continue
        signatures.add(signature)
        result.append(dict(spec, items=selected, path=f'/{SPECIES_SLUG[sp]}/{spec["parent"]}/{spec["slug"]}/'))
    return result


def category_entries(sp, lists, children, parent=None):
    base = f"/{SPECIES_SLUG[sp]}/"
    if parent == "krmivo":
        ids = [category for category in ("granule", "mokre-krmivo") if (sp, category) in lists]
    elif parent:
        return [dict(title=x["label"], path=x["path"], items=x["items"], icon=x["icon"]) for x in children if x["parent"] == parent]
    else:
        ids = [category for category in CATEGORY_ORDER if (sp, category) in lists]
    entries = [dict(title=category_title(sp, c), path=f"{base}{c}/", items=lists[(sp, c)], icon=CATEGORY_ICONS[c]) for c in ids]
    # Offer direct paths to frequently sought product types on the species hub.
    if parent is None:
        entries += [dict(title=x["label"], path=x["path"], items=x["items"], icon=x["icon"])
                    for x in children if x["parent"] in {"venceni", "misky"}]
    return entries


def category_navigation(entries, heading, heading_id="categories-h"):
    if not entries:
        return ""
    cards = []
    for entry in entries:
        products = sorted(entry["items"], key=lambda v: (not v.get("fresh"), v["title"]))
        thumbnail = next((v.get("img") for v in products if v.get("fresh") and v.get("img")), "")
        art = (f'<img src="{esc(thumbnail)}" alt="" width="96" height="96" loading="lazy" referrerpolicy="no-referrer">' if thumbnail else
               f'<svg viewBox="0 0 32 32" aria-hidden="true"><use href="/img/ui/category-icons.svg#{esc(entry["icon"])}"/></svg>')
        cards.append(f'<li><a class="category-tile" href="{esc(entry["path"])}"><span class="category-art">{art}</span>'
                     f'<span class="category-copy"><span class="category-name">{esc(entry["title"])}</span>'
                     f'<span class="category-count">{len(entry["items"])} produktů</span></span>{icon("arrow-right", "icon category-arrow")}</a></li>')
    return (f'<nav class="category-browser" aria-labelledby="{esc(heading_id)}"><div class="section-heading"><h2 id="{esc(heading_id)}">{esc(heading)}</h2></div>'
            f'<ul class="category-grid">{"".join(cards)}</ul></nav>')


def description(sp, category=None, title=None):
    title = title or (category_title(sp, category) if category else HUB_H1[sp])
    if category in {"granule", "mokre-krmivo", "krmivo", "pamlsky"}:
        return f"{title}: porovnejte ceny českých obchodů, velikosti balení a cenu za kilogram. Přehled nabídek s datem aktualizace."
    return f"{title}: porovnejte ceny a nabídky českých obchodů. Vyberte podle typu produktu a ověřte dostupnost i cenu u prodejce."


def hub_intro(sp):
    return (f"Porovnejte ceny krmiva a chovatelských potřeb pro {SP_DAT[sp]} z českých obchodů. "
            "Vyberte kategorii, prohlédněte nabídky a nakupte přímo u vybraného prodejce.")


def hub_help(sp, lists):
    if sp not in {"pes", "kocka"}:
        return ""
    animal = "psa" if sp == "pes" else "kočku"
    base = f"/{SPECIES_SLUG[sp]}/"
    links = [(category_title(sp, c), f"{base}{c}/") for c in ("krmivo", "granule", "hracky", "pelisky", "venceni") if (sp, c) in lists]
    links += [("Výbava pro nového mazlíčka", "/vybava/"), ("Kalkulačka nákladů na krmení", "/kalkulacka-krmeni/")]
    return (f'<section class="category-help"><h2>Jak vybrat potřeby pro {animal}</h2>'
            '<p>Začněte tím, co právě potřebujete: krmivo pro pravidelný nákup, hračku nebo vybavení na každý den. '
            'U krmiva porovnávejte stejnou recepturu a cenu za kilogram. U výbavy ověřte hlavně rozměry, materiál a konkrétní variantu.</p>'
            '<p>Nejnižší cena balení nemusí znamenat nejnižší cenu celého nákupu. Zkontrolujte dopravu, dostupnost a datum načtení nabídky. '
            'Oblíbené produkty si můžete uložit do nákupního seznamu pro příští návštěvu.</p>'
            '<ul>' + "".join(f'<li><a href="{esc(url)}">{esc(label)}</a></li>' for label, url in links) + '</ul></section>')
