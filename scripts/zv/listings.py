"""Curated, crawlable category navigation over actual catalogue products.

Existing primary category URLs stay stable. More specific pages are published only
with six matching products with current offers and a distinct subset of their parent.
No arbitrary filter combinations or claims inferred from product descriptions.
"""
import json
import re
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

from . import taxonomy as T
from .html import czk, esc, icon
from .seo import shops_count

SPECIES_SLUG = {"pes": "psi", "kocka": "kocky", "hlodavci": "hlodavci", "ptaci": "ptaci", "ryby": "akvaristika", "teraristika": "teraristika",
                "kone": "kone", "farma": "drubez-a-hospodarska-zvirata"}
SP_DAT = {"pes": "psy", "kocka": "kočky", "hlodavci": "hlodavce a králíky", "ptaci": "ptáky", "ryby": "akvarijní ryby", "teraristika": "terarijní zvířata",
          "kone": "koně", "farma": "drůbež a hospodářská zvířata"}
HUB_H1 = {sp: f"Chovatelské potřeby pro {name}" for sp, name in SP_DAT.items()}
HUB_H1.update(ryby="Akvaristika a potřeby pro akvarijní ryby", teraristika="Teraristika a potřeby pro plazy",
              kone="Potřeby pro koně a jezdectví", farma="Potřeby pro drůbež a hospodářská zvířata")
CATEGORY_ORDER = ("krmivo", "granule", "mokre-krmivo", "pamlsky", "doplnky", "stelivo", "hracky", "pelisky", "venceni", "misky", "pece", "obleceni",
                  "cestovani", "boudy-kotce", "klece", "akvaria", "jezdectvi", "lihne", "vycvik", "dvirka")
CATEGORY_NAMES = {
    "krmivo": "Krmivo", "granule": "Granule", "mokre-krmivo": "Konzervy a kapsičky", "pamlsky": "Pamlsky",
    "hracky": "Hračky", "pelisky": "Pelíšky a deky", "misky": "Misky, fontány a krmítka",
    "venceni": "Obojky, postroje a vodítka", "pece": "Hygiena a péče", "obleceni": "Oblečky",
    "vycvik": "Výcvikové pomůcky", "cestovani": "Cestování a přeprava", "boudy-kotce": "Boudy a kotce",
    "dvirka": "Dvířka a zábrany", "stelivo": "Steliva a podestýlky", "doplnky": "Vitamíny a doplňky stravy",
    "klece": "Klece, voliéry a výběhy", "akvaria": "Akvária, terária a technika", "jezdectvi": "Jezdecké potřeby", "lihne": "Líhně a odchovny",
}
CATEGORY_ICONS = {
    "krmivo": "food", "granule": "food", "mokre-krmivo": "wet-food", "pamlsky": "treats", "hracky": "toy",
    "pelisky": "bed", "misky": "bowl", "venceni": "collar", "pece": "grooming", "obleceni": "clothing",
    "vycvik": "training", "cestovani": "travel", "boudy-kotce": "habitat", "dvirka": "habitat", "stelivo": "litter",
    "doplnky": "food", "klece": "habitat", "akvaria": "habitat", "jezdectvi": "collar", "lihne": "habitat",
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
    "doplnky": "Vitamíny, minerály a doplňky stravy z obchodů na jednom místě. Porovnejte cenu a velikost balení; dávkování a vhodnost ověřte na obalu, při potížích u veterináře.",
    "klece": "Klece, voliéry, výběhy a ohrádky. Porovnejte ceny stejného modelu a před nákupem ověřte rozměry, rozteč mřížek a materiál.",
    "akvaria": "Akvária, terária, filtry, topítka, osvětlení a dekorace. Porovnejte ceny a zkontrolujte objem, příkon a rozměry, pro které je technika určená.",
    "jezdectvi": "Uzdečky, sedla, deky, ohlávky, chrániče a další výstroj. Porovnejte ceny stejné varianty a velikost ověřte v tabulce výrobce.",
    "lihne": "Líhně, odchovny a jejich příslušenství. Porovnejte kapacitu vajec, způsob obracení a regulaci teploty i vlhkosti.",
}


# Species-specific leads for the busiest pages (fallback: CATEGORY_INTROS). Facts a buyer can check; no health claims.
SPECIES_INTROS = {
    ("pes", "krmivo"): "Suché granule i mokré krmivo pro psy z českých e-shopů na jednom místě. U balení se známou hmotností přepočítáváme cenu na kilogram, takže snadno porovnáte malé i velké pytle.",
    ("pes", "granule"): "Granule pro psy od štěněte po seniora, malá i velká plemena. Porovnejte cenu balení i cenu za kilogram a spočítejte si, kolik vás krmení vyjde za měsíc.",
    ("pes", "mokre-krmivo"): "Konzervy, kapsičky a vaničky pro psy. U multipacků počítáme cenu za kilogram z obsahu všech kusů, takže je poznáte od jednotlivých balení.",
    ("pes", "pamlsky"): "Pamlsky pro psy na odměnu i na žvýkání: sušené maso, dentální tyčinky, sušenky a piškoty. Porovnejte ceny a velikosti balení v obchodech.",
    ("pes", "hracky"): "Hračky pro psy na aportování, přetahování i zabavení doma. Míčky, plyšáci, lana a interaktivní hračky s cenami z více obchodů.",
    ("pes", "pelisky"): "Pelíšky, matrace a deky pro psy všech velikostí. Porovnejte ceny stejné varianty a před nákupem si změřte, kolik místa pes ve spánku zabere.",
    ("pes", "venceni"): "Obojky, postroje a vodítka pro psy. Porovnejte ceny stejné velikosti a barvy v různých obchodech a vyberte podle obvodu krku nebo hrudníku.",
    ("pes", "misky"): "Misky na krmení a vodu, fontány a krmítka pro psy. Nerez, keramika i plast, cestovní i stojanové varianty s cenami obchodů.",
    ("pes", "obleceni"): "Oblečky, pláštěnky a bundy pro psy. Velikost vybírejte podle délky zad a obvodu hrudníku, každý výrobce má vlastní tabulku.",
    ("kocka", "krmivo"): "Granule a mokré krmivo pro kočky z českých e-shopů. U kapsiček a konzerv v multipacku přepočítáváme cenu na kilogram celého balení.",
    ("kocka", "granule"): "Granule pro koťata, dospělé kočky i seniory. Porovnejte cenu balení a cenu za kilogram, u produktu si spočítáte měsíční náklady podle denní dávky.",
    ("kocka", "mokre-krmivo"): "Kapsičky a konzervy pro kočky jednotlivě i v multipacku. Cena za kilogram ukáže, jestli se vyplatí větší balení.",
    ("kocka", "pamlsky"): "Pamlsky pro kočky: tyčinky, polštářky, krémové pochoutky i sušené maso. Porovnejte cenu a hmotnost balení v obchodech.",
    ("kocka", "stelivo"): "Stelivo pro kočky: hrudkující bentonit, silikagel i rostlinná steliva. Litry a kilogramy uvádíme zvlášť, protože jejich přepočet závisí na materiálu.",
    ("kocka", "pelisky"): "Škrabadla, škrabací sloupky a pelíšky pro kočky. Porovnejte ceny a zkontrolujte výšku, stabilitu i rozměry ležení.",
    ("kocka", "hracky"): "Hračky pro kočky: udice, myšky, míčky a interaktivní hračky. Porovnejte ceny stejných výrobků v různých obchodech.",
    ("kocka", "misky"): "Misky, fontány a krmítka pro kočky. Fontána s filtrem, keramická miska nebo automatický dávkovač s cenami obchodů.",
}

def category_title(sp, category):
    name = CATEGORY_NAMES.get(category, T.CATEGORY_LABEL.get(category, "Potřeby"))
    if category == "klece":
        name = {"kocka": "Voliéry, výběhy a ohrádky", "pes": "Klece a ohrádky",
                "farma": "Kurníky, výběhy a hnízda", "kone": "Výběhy a ohrady"}.get(sp, name)
    if category == "pelisky" and sp == "kocka":
        name = "Pelíšky a škrabadla"
    if category == "pelisky" and sp == "hlodavci":
        name = "Pelíšky a domečky"
    if category == "pelisky" and sp in {"ryby", "teraristika"}:
        name = "Úkryty a dekorace"
    if category == "misky":
        name = {"hlodavci": "Misky, napáječky a seníky", "ptaci": "Krmítka a napáječky",
                "ryby": "Krmítka a dávkovače krmiva", "teraristika": "Misky a napáječky",
                "farma": "Krmítka a napáječky"}.get(sp, name)
    if category == "akvaria":
        name = {"ryby": "Akvária a technika", "teraristika": "Terária a technika"}.get(sp, name)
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
    for sp in SPECIES_SLUG:
        foods = [v for v in lists.get((sp, None), []) if v.get("category") in {"granule", "mokre-krmivo", "krmivo"}]
        if foods and (sp not in {"pes", "kocka"} or len({v.get("category") for v in foods}) > 1):
            lists[(sp, "krmivo")] = foods
    return {key: items for key, items in lists.items() if sum(bool(v.get("fresh")) for v in items) >= minimum}


def legacy_category_redirects(lists):
    """Keep a documented previous URL useful while its stock is below minimum.

    Cloudflare applies redirects before assets, so a returning category must
    immediately lose this temporary rule. Never send visitors to a missing hub.
    """
    rules = []
    for species, category in (("teraristika", "cestovani"),):
        if (species, None) in lists and (species, category) not in lists:
            hub = f"/{SPECIES_SLUG[species]}/"
            path = f"{hub}{category}"
            rules.extend((f"{path} {hub} 302", f"{path}/ {hub} 302"))
    return "\n".join(rules) + ("\n" if rules else "")


def reclassified_redirects(published_paths):
    """Preserve old links after correcting wrong merchant categories, only to a published replacement."""
    rules = []
    for old, new in (("/kone/klece/", "/kone/jezdectvi/deky/"),
                     ("/akvaristika/pamlsky/", "/akvaristika/krmivo/"),
                     # below the stock minimum since 12/2026, still has GSC impressions
                     ("/drubez-a-hospodarska-zvirata/misky/napajecky/", "/drubez-a-hospodarska-zvirata/misky/")):
        if old not in published_paths and new in published_paths:
            rules.extend(f"{origin} {new} 302\n" for origin in (old[:-1], old))
    return "".join(rules)


def _selection(parent, slug, label, icon_name, intro, pattern=None, exclude=None, **fields):
    return dict(parent=parent, slug=slug, label=label, icon=icon_name, intro=intro, pattern=pattern, exclude=exclude, fields=fields)


def _base_selections(sp):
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


@lru_cache(maxsize=1)
def _additional_selections():
    """A reviewed finite tree, independent of volatile feed taxonomy and URL filters."""
    rows = {sp: [] for sp in SPECIES_SLUG}
    # Existing URLs win equal-product-set ties even when a newly added file has
    # an earlier alphabetical name. New reviewed files remain deterministic.
    legacy = {"other.json": 0, "pets.json": 1}
    paths = (Path(__file__).resolve().parents[2] / "data/categories").glob("*.json")
    for path in sorted(paths, key=lambda p: (0, legacy[p.name]) if p.name in legacy else (1, p.name)):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") != 1:
            raise ValueError(f"unsupported category rules: {path.name}")
        date.fromisoformat(data["reviewed"])
        for source in data["sources"]:
            url = urlsplit(source["url"])
            if url.scheme != "https" or not url.hostname or url.username or url.password or not source.get("name"):
                raise ValueError(f"invalid category source: {path.name}")
        for spec in data["selections"]:
            if spec["parent"] not in CATEGORY_ORDER or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", spec["slug"]):
                raise ValueError(f"invalid category path: {path.name}")
            if any(not isinstance(spec.get(key), str) or not spec[key].strip() for key in ("label", "intro", "icon")):
                raise ValueError(f"incomplete category: {path.name}")
            if not set(spec.get("fields", {})) <= {"life_stage", "dog_size", "food_type"}:
                raise ValueError(f"unsupported category evidence: {path.name}")
            for key in ("pattern", "exclude"):
                if spec.get(key):
                    _regex(spec[key])
            for key in ("brands", "all_patterns"):
                if key not in spec:
                    continue
                values = spec[key]
                if not isinstance(values, list) or not values or any(not isinstance(value, str) or not value.strip() for value in values):
                    raise ValueError(f"invalid category {key}: {path.name}")
                for value in values:
                    if key == "all_patterns":
                        _regex(value)
                    elif not _brand_key(value):
                        raise ValueError(f"invalid category brand: {path.name}")
            if "demand" in spec:
                demand = spec["demand"]
                if (not isinstance(demand, dict) or not isinstance(demand.get("keyword"), str)
                        or not demand["keyword"].strip() or type(demand.get("volume")) is not int
                        or demand["volume"] < 0 or demand.get("source") != "ahrefs"
                        or not isinstance(demand.get("checked"), str)):
                    raise ValueError(f"invalid category demand evidence: {path.name}")
                date.fromisoformat(demand["checked"])
            if not any(spec.get(key) for key in ("pattern", "fields", "brands", "all_patterns")):
                raise ValueError(f"category has no matching evidence: {path.name}")
            for sp in spec["species"]:
                if sp not in rows:
                    raise ValueError(f"unknown category species: {path.name}")
                rows[sp].append(dict(spec, label=spec["label"].replace("{animal}", SP_DAT[sp]),
                                     intro=spec["intro"].replace("{animal}", SP_DAT[sp]), fields=spec.get("fields", {})))
    return rows


@lru_cache(maxsize=None)
def _regex(pattern):
    return re.compile(pattern, re.I)


@lru_cache(maxsize=2048)
def _brand_key(value):
    """Spelling normalization only: Brit, Brit Care and Brit Premium stay distinct."""
    return "".join(char for char in unicodedata.normalize("NFKC", value).casefold() if char.isalnum())


@lru_cache(maxsize=512)
def _brand_keys(values):
    return frozenset(_brand_key(value) for value in values)


@lru_cache(maxsize=2048)
def _brand_context(key):
    # Allow punctuation/spacing differences without accepting a substring of
    # another brand: Hill's == Hills, RoyalCanin == Royal Canin, Brit != Britax.
    return re.compile(r"(?<!\w)" + r"[\W_]*".join(re.escape(char) for char in key) + r"(?!\w)", re.I)


@lru_cache(maxsize=None)
def selections(sp):
    rows = _base_selections(sp) + _additional_selections().get(sp, [])
    keys = [(row["parent"], row["slug"]) for row in rows]
    if len(set(keys)) != len(keys):
        raise ValueError(f"duplicate category path for {sp}")
    return rows


def matches_selection(product, spec):
    """Match explicit product names or structured evidence, never incidental description text."""
    if any(product.get(field) != value for field, value in spec.get("fields", {}).items()):
        return False
    brand = _brand_key(product.get("brand") or "") if spec.get("brands") else ""
    if spec.get("brands") and brand not in _brand_keys(tuple(spec["brands"])):
        return False
    title = product.get("title", "")
    exclude = _regex(spec["exclude"]) if spec.get("exclude") else None
    if exclude and exclude.search(title):
        return False
    patterns = tuple(_regex(value) for value in spec.get("all_patterns", ()))
    if spec.get("pattern"):
        patterns += (_regex(spec["pattern"]),)
    if not patterns:
        return True
    for index, candidate in enumerate((title, *product.get("category_titles", ()))):
        # A merchant alias may describe a different brand even on a bad shared
        # GTIN. Its extra evidence must keep the canonical product's brand context.
        if index and brand and not _brand_context(brand).search(candidate):
            continue
        if (not exclude or not exclude.search(candidate)) and all(pattern.search(candidate) for pattern in patterns):
            return True
    return False


def child_lists(sp, lists, minimum=6, *, diagnostics=None):
    """Publish distinct, supplied selections and optionally report every decision.

    Diagnostics contain aggregate counts and reviewed metadata only, never raw
    feed titles, offers or credentials. Existing callers retain the same result.
    """
    result, signatures = [], {}
    parent_fresh = {}
    for spec in selections(sp):
        parent = lists.get((sp, spec["parent"]), [])
        selected = [v for v in parent if matches_selection(v, spec)]
        signature = frozenset(v["slug"] for v in selected)
        fresh = sum(bool(v.get("fresh")) for v in selected)
        path = f'/{SPECIES_SLUG[sp]}/{spec["parent"]}/{spec["slug"]}/'
        if not parent:
            reason = "parent_not_published"
        elif not selected:
            reason = "no_matches"
        elif fresh < minimum:
            reason = "below_minimum"
        elif len(signature) >= len(parent):
            reason = "same_as_parent"
        elif signature in signatures:
            reason = "duplicate"
        else:
            reason = "published"
        if diagnostics is not None:
            if spec["parent"] not in parent_fresh:
                parent_fresh[spec["parent"]] = sum(bool(v.get("fresh")) for v in parent)
            row = dict(path=path, parent=spec["parent"], slug=spec["slug"], label=spec["label"], reason=reason,
                       parent_count=len(parent), parent_fresh=parent_fresh[spec["parent"]],
                       matched_count=len(selected), fresh_count=fresh, minimum=minimum)
            if reason == "duplicate":
                row["duplicate_of"] = signatures[signature]
            if spec.get("demand"):
                row["demand"] = dict(spec["demand"])
            diagnostics.append(row)
        if reason != "published":
            continue
        signatures[signature] = path
        result.append(dict(spec, items=selected, path=path))
    return result


def selection_diagnostics(sp, lists, minimum=6):
    """Return the supplied catalogue's publication decisions for all reviewed rules."""
    rows = []
    child_lists(sp, lists, minimum, diagnostics=rows)
    return rows


def canonical_parent(sp, category, lists):
    """Keep old format URLs usable without indexing duplicate non-dog/cat food lists."""
    if sp in {"pes", "kocka"} or category not in {"granule", "mokre-krmivo"}:
        return None
    food, items = lists.get((sp, "krmivo"), []), lists.get((sp, category), [])
    if food and items and {v["slug"] for v in food} == {v["slug"] for v in items}:
        return f'/{SPECIES_SLUG[sp]}/krmivo/'
    return None


def short_name(sp, category):
    """Tile label without the species suffix (the page H1 keeps it): "Granule", "Pelíšky a škrabadla"."""
    return category_title(sp, category).rsplit(" pro ", 1)[0]


def _short_child(sp, label):
    suffix = f" pro {SP_DAT[sp]}"
    return label[:-len(suffix)] if label.endswith(suffix) else label


def category_entries(sp, lists, children, parent=None):
    """Hub: one compact link per main category. Category page: its children."""
    base = f"/{SPECIES_SLUG[sp]}/"
    if parent == "krmivo":
        ids = [category for category in ("granule", "mokre-krmivo") if (sp, category) in lists]
        return ([dict(title=short_name(sp, c), path=f"{base}{c}/", items=lists[(sp, c)], icon=CATEGORY_ICONS[c]) for c in ids]
                + [dict(title=_short_child(sp, x["label"]), path=x["path"], items=x["items"], icon=x["icon"], brand=bool(x.get("brands")),
                     demand=(x.get("demand") or {}).get("volume") or 0)
                   for x in children if x["parent"] == parent])
    if parent:
        return [dict(title=_short_child(sp, x["label"]), path=x["path"], items=x["items"], icon=x["icon"], brand=bool(x.get("brands")),
                     demand=(x.get("demand") or {}).get("volume") or 0)
                for x in children if x["parent"] == parent]
    return [dict(title=short_name(sp, c), path=f"{base}{c}/", items=lists[(sp, c)], icon=CATEGORY_ICONS[c])
            for c in CATEGORY_ORDER if (sp, c) in lists]


def _thumbnail(items):
    """The product most shops currently sell (with a picture) represents a category better than the alphabetically first."""
    best = max((v for v in items if v.get("fresh") and v.get("img")),
               key=lambda v: (sum(1 for o in v.get("offers", []) if o.get("eligible")), v.get("title", "")), default=None)
    return best["img"] if best else ""


def category_navigation(entries, heading, heading_id="categories-h", *, max_visible=None):
    if not entries:
        return ""
    brands = sorted((entry for entry in entries if entry.get("brand")), key=lambda entry: entry["title"].casefold())
    types = [entry for entry in entries if not entry.get("brand")]
    visible = types[:max_visible] if max_visible else types
    more = types[len(visible):]
    cards = []
    for entry in visible:
        thumbnail = _thumbnail(entry["items"])
        art = (f'<img src="{esc(thumbnail)}" alt="" width="48" height="48" loading="lazy" decoding="async" referrerpolicy="no-referrer">' if thumbnail else
               f'<svg viewBox="0 0 32 32" aria-hidden="true"><use href="/img/ui/category-icons.svg#{esc(entry["icon"])}"/></svg>')
        cards.append(f'<li class="category-item"><a class="category-tile" href="{esc(entry["path"])}"><span class="category-art">{art}</span>'
                     f'<span class="category-copy"><span class="category-name">{esc(entry["title"])}</span>'
                     f'<span class="category-count">{len(entry["items"])} produktů</span></span></a></li>')
    def disclosure(rows, label, kind):
        if not rows:
            return ""
        links = ''.join(f'<li><a href="{esc(entry["path"])}"><span>{esc(entry["title"])}</span>'
                        f'<span class="category-count">{len(entry["items"])} produktů</span></a></li>' for entry in rows)
        return (f'<details class="category-more category-more-{kind}"><summary>{esc(label)} ({len(rows)})</summary>'
                f'<ul class="category-link-grid">{links}</ul></details>')

    grid = f'<ul class="category-grid">{"".join(cards)}</ul>' if cards else ''
    # The most searched brands stay visible as plain links (crawlable and one tap away); the rest stays folded.
    top = sorted(brands, key=lambda e: (-e.get("demand", 0), -len(e["items"]), e["title"].casefold()))[:12]
    chips = (f'<div class="brand-chips"><h3>Oblíbené značky</h3><ul>'
             + "".join(f'<li><a href="{esc(e["path"])}">{esc(e["title"])}</a></li>' for e in top) + '</ul></div>') if top else ""
    rest = brands          # the folded list keeps every brand: phones hide the chips to keep the products near the top
    return (f'<nav class="category-browser" aria-labelledby="{esc(heading_id)}"><div class="section-heading"><h2 id="{esc(heading_id)}">{esc(heading)}</h2></div>'
            f'{grid}{disclosure(more, "Další podkategorie", "types")}{chips}'
            f'{disclosure(rest, "Všechny značky a řady", "brands")}</nav>')


def intro(sp, category):
    from .category_content import guide_for
    guide = guide_for(sp, category)
    if guide.get("lead"):
        return guide["lead"]
    if (sp, category) in SPECIES_INTROS:
        return SPECIES_INTROS[(sp, category)]
    return guide.get("intro") or CATEGORY_INTROS[category]


def _price_word(h):
    return czk(h).replace("\u00a0", " ")


SAMPLE = r"\b(?:vzor\w*|sample|tester|zkušební\w*|ochutnáv\w*)\b"


def is_sample(v):
    if re.search(SAMPLE, v.get("title") or "", re.I):
        return True
    size = v.get("size") or {}
    return v.get("category") == "granule" and size.get("unit") == "g" and 0 < (size.get("total") or 0) < 500


def facts(items):
    """Live catalogue facts for the page copy: counts, price range, most frequent brands. All from visible data."""
    fresh = [v for v in items if v.get("fresh") and v.get("min_h")]
    shops = {o.get("shop") for v in fresh for o in v.get("offers", []) if o.get("eligible") and o.get("shop")}
    brands = {}
    for v in fresh:
        if v.get("brand"):
            brands[v["brand"]] = brands.get(v["brand"], 0) + 1
    top = [b for b, _ in sorted(brands.items(), key=lambda x: (-x[1], x[0]))[:5]]
    # "od X Kč" in titles must be a price a buyer of this category recognises: samples and trial packs of dry food
    # (under 500 g) or anything named a sample only count when nothing else is on offer
    regular = [v for v in fresh if not is_sample(v)]
    prices = sorted(v["min_h"] for v in (regular or fresh))
    compared = sum(len({o["shop"] for o in v.get("offers", []) if o.get("eligible") and o.get("shop")}) > 1 for v in fresh)
    return {"count": len(items), "fresh": len(fresh), "shops": len(shops), "compared": compared, "brands": top,
            "min_h": prices[0] if prices else None, "max_h": prices[-1] if prices else None}


def _z(n):
    """Czech "z"/"ze" before a number as it is read: ze dvou, ze čtyř, ze sedmi, z pěti, z dvaceti, ze sta."""
    if n >= 100:
        return "ze"
    if n >= 20:
        return "ze" if n // 10 in (3, 4, 6, 7) else "z"
    return "ze" if n in (2, 3, 4, 6, 7, 13, 14, 16, 17) else "z"


def _shops_word(n):
    return f"{_z(n)} {n} obchod{'u' if n == 1 else 'ů'}"


def facts_sentence(name, f):
    if not f["fresh"]:
        return ""
    text = f"{name}: srovnáváme {f['fresh']} produktů s aktuální nabídkou {_shops_word(f['shops'])}"
    if f["min_h"] is not None and f["max_h"] != f["min_h"]:
        text += f", ceny od {_price_word(f['min_h'])} do {_price_word(f['max_h'])}"
    text += "."
    if len(f["brands"]) >= 2:
        text += " Nejvíce produktů máme od značek " + ", ".join(f["brands"][:-1]) + " a " + f["brands"][-1] + "."
    return text


def page_title(name, f):
    """Title link: the searched phrase first, then a verifiable fact (lowest current price)."""
    return f"{name}: srovnání cen od {_price_word(f['min_h'])}" if f.get("min_h") else f"{name}: srovnání cen"


def hub_title(sp, f):
    return f"{HUB_H1[sp]}: srovnání cen {_shops_word(f['shops'])}" if f.get("shops") else f"{HUB_H1[sp]}: srovnání cen"


# Title-link wording where the searched phrase differs from the H1 (Marketing Miner CZ, 7. 12. 2026:
# "pelíšek pro psa" 4 800 + "pelech pro psa" 4 200, "škrabadlo pro kočky" 14 000, "postroj pro psa" 5 000,
# "fontána pro kočky" 2 500). Only the <title>; the visible H1 and URL stay.
SEO_TITLES = {
    ("pes", "pelisky"): "Pelíšky a pelechy pro psy",
    ("kocka", "pelisky"): "Škrabadla a pelíšky pro kočky",
    ("kocka", "misky"): "Misky a fontány pro kočky",
    ("pes", "venceni"): "Obojky, postroje a vodítka pro psy",
    ("pes", "mokre-krmivo"): "Konzervy a kapsičky pro psy",
    # the H1 names poultry and livestock; the title link is cut by Google at ~60 characters (audit 13. 12. 2026)
    ("farma", "doplnky"): "Vitamíny a doplňky stravy pro drůbež",
    ("farma", "klece"): "Kurníky a výběhy pro drůbež",
    ("kocka", "klece"): "Voliéry pro kočky a skládací ohrádky",
    ("farma", "lihne"): "Líhně a odchovny pro drůbež",
    ("farma", "misky"): "Krmítka a napáječky pro drůbež",
}


# Subcategory title links (Marketing Miner CZ, 8. 12. 2026): "kočičí záchod" 5 100 vs "toaleta pro kočky" 650,
# "kurník" 7 100. Only the <title>; the H1 stays the label.
CHILD_SEO_TITLES = {
    ("kocka", "pece", "toalety"): "Kočičí záchody a toalety",
    ("kone", "jezdectvi", "masky-proti-hmyzu"): "Masky proti mouchám pro koně",
    ("farma", "klece", "kurniky"): "Kurníky pro slepice",
    # Marketing Miner CZ, 13. 12. 2026: "napáječka pro slepice" 2 000, "klec pro morče" 2 700, "hnízdo pro slepice" 380;
    # Search Console shows all three on pages 1-2 already (pos. 10-14, 46)
    ("farma", "misky", "napajecky"): "Napáječky pro slepice a drůbež",
    ("hlodavci", "klece", "pro-morcata"): "Klec pro morče a klece pro morčata",
    ("farma", "klece", "snaskova-hnizda"): "Hnízda pro slepice a snášková hnízda",
}


def child_seo_name(sp, parent, slug, label):
    return CHILD_SEO_TITLES.get((sp, parent, slug)) or label


def seo_name(sp, category):
    return SEO_TITLES.get((sp, category)) or category_title(sp, category)


def description(sp, category=None, title=None, f=None):
    title = title or (category_title(sp, category) if category else HUB_H1[sp])
    lead = f"{title}: {f['fresh']} produktů {_shops_word(f['shops'])}" + (f" od {_price_word(f['min_h'])}" if f.get("min_h") else "") + ". " if f and f.get("fresh") else f"{title}: "
    tail = ("Porovnejte ceny českých obchodů, velikosti balení a cenu za kilogram." if category in {"granule", "mokre-krmivo", "krmivo", "pamlsky"}
            else "Porovnejte ceny a nabídky českých obchodů, ověřte dostupnost u prodejce.")
    if category == "granule" and sp in {"pes", "kocka"}:
        tail = ("Porovnejte cenu za kilogram pro štěňata i dospělé psy a náklady na den." if sp == "pes" else
                "Porovnejte cenu za kilogram pro koťata, dospělé i kastrované kočky.")
    if sp == "kocka" and category == "klece" and title == category_title(sp, category):
        tail = "Porovnejte rozměry, uzavření střechy a způsob připojení k domu."
    if sp == "kone" and category == "jezdectvi" and title.startswith("Masky proti"):
        tail = "Vybírejte podle velikosti, střihu kolem očí a zakrytí uší a nosu."
    brands = (f or {}).get("brands") or []
    if len(brands) >= 2:
        with_brands = lead + "Značky " + ", ".join(brands[:3]) + " a další. " + tail
        if len(with_brands) <= 160:
            return with_brands
    return lead + tail


def dry_price_summary(sp, items):
    """Median of one current unit price per regular pack, with no price weighting by shop count."""
    rows = [v for v in items if v.get("fresh") and v.get("u_min") and v["u_min"] > 0
            and v.get("category") == "granule" and (v.get("size") or {}).get("unit") == "g"
            and (v["size"].get("total") or 0) >= 500 and not is_sample(v)]
    if len(rows) < 3:
        return ""
    unit = round(median(v["u_min"] for v in rows))
    return (f'<section class="category-help" aria-labelledby="dry-price-h"><h2 id="dry-price-h">'
            f'Kolik stojí kilogram granulí pro {esc(SP_DAT[sp])}?</h2>'
            f'<p>Medián v našem srovnání je <strong>{czk(unit)}/kg</strong>. Počet porovnaných variant je {len(rows)}. '
            'U každé počítáme nejnižší aktuální cenu bez dopravy. Zahrnujeme balení od 500 g se známou hmotností, '
            'vzorky vynecháváme. Polovina cen za kilogram je na úrovni mediánu nebo níž.</p>'
            '<p><a href="/kalkulacka-krmeni/">Spočítat měsíční cenu podle vlastní spotřeby</a></p></section>')


def category_help(sp, category, items, children, published_paths=None):
    from .category_content import render_guide
    summary = dry_price_summary(sp, items) if sp in {"pes", "kocka"} and category == "granule" else ""
    return summary + render_guide(category_title(sp, category), sp, category, published_paths=published_paths)


def hub_intro(sp):
    from .category_content import guide_for
    if lead := guide_for(sp, None).get("lead"):
        return lead
    what = {"pes": "Granule, konzervy, pamlsky, hračky, pelíšky, obojky i postroje pro psy",
            "kocka": "Granule, kapsičky, stelivo, škrabadla, hračky i fontány pro kočky",
            "kone": "Uzdečky, sedla, deky, ohlávky, krmiva a péče o koně",
            "farma": "Krmiva, krmítka, napáječky, líhně a vybavení chovu drůbeže a hospodářských zvířat"}.get(sp, f"Krmivo a chovatelské potřeby pro {SP_DAT[sp]}")
    return f"{what} z českých e-shopů na jednom místě. Vyberte kategorii, porovnejte ceny obchodů a nakupte přímo u prodejce."


def hub_help(sp, lists, published_paths=None):
    from .category_content import render_guide
    return render_guide(HUB_H1[sp], sp, None, published_paths=published_paths)


def price_examples(items, limit=3):
    """Compare only offers of the exact variant, never extrema of unrelated products."""
    rows = []
    for product in items:
        if not product.get("fresh"):
            continue
        prices = {}
        for offer in product.get("offers", []):
            shop, price = offer.get("shop"), offer.get("p")
            if offer.get("eligible") and shop and isinstance(price, int) and not isinstance(price, bool) and price > 0:
                prices[shop] = min(price, prices.get(shop, price))
        if len(prices) > 1 and min(prices.values()) != max(prices.values()):
            rows.append((product, prices))
    rows.sort(key=lambda row: (-len(row[1]), row[0]["title"]))
    if not rows:
        return ""
    examples = []
    for product, prices in rows[:limit]:
        url = f'/produkt/{product["slug"]}/#nabidky'
        examples.append(f'<li><div><a class="category-price-product" href="{esc(url)}">{esc(product["title"])}</a>'
                        f'<p>{shops_count(len(prices))} · od <strong>{esc(czk(min(prices.values())))}</strong>'
                        f' do {esc(czk(max(prices.values())))}</p></div>'
                        f'<a class="category-price-link" href="{esc(url)}" aria-label="Srovnat nabídky: {esc(product["title"])}">'
                        f'Srovnat nabídky {icon("arrow-right")}</a></li>')
    return ('<section class="category-price-examples" aria-labelledby="category-price-h">'
            '<h2 id="category-price-h">Jak se liší ceny stejného výrobku</h2>'
            '<p>Aktuální nabídky pro stejnou variantu nebo balení. Uvádíme cenu zboží bez dopravy; '
            'poštovné a čas načtení najdete v detailu produktu. Příklady řadíme podle počtu obchodů.</p>'
            f'<ul>{"".join(examples)}</ul></section>')


def category_directory(lists, children_by_species):
    """Every published leaf is reachable without search, client filters or a crowded menu."""
    sections, jump = [], []
    for sp in SPECIES_SLUG:
        if (sp, None) not in lists:
            continue
        base = f'/{SPECIES_SLUG[sp]}/'
        jump.append(f'<a href="#{SPECIES_SLUG[sp]}">{esc(T.SPECIES_LABEL[sp])}</a>')
        groups = []
        for category in CATEGORY_ORDER:
            if (sp, category) not in lists:
                continue
            children = [c for c in children_by_species.get(sp, []) if c["parent"] == category]
            parent_link = f'<a href="{base}{category}/">{esc(short_name(sp, category))}</a>'
            if children:
                brands = sorted((c for c in children if c.get("brands")), key=lambda c: c["label"].casefold())
                types = [c for c in children if not c.get("brands")]
                links = ''.join(f'<li><a href="{esc(c["path"])}">{esc(_short_child(sp, c["label"]))}</a>'
                                f'<span>{len(c["items"])} produktů</span></li>' for c in types)
                brand_links = ''.join(f'<li><a href="{esc(c["path"])}">{esc(_short_child(sp, c["label"]))}</a>'
                                      f'<span>{len(c["items"])} produktů</span></li>' for c in brands)
                brand_group = (f'<details class="category-directory-brands"><summary>Značky a řady ({len(brands)})</summary>'
                               f'<ul>{brand_links}</ul></details>') if brands else ''
                groups.append(f'<details class="category-directory-group"><summary>{esc(short_name(sp, category))}'
                              f'<span>Podkategorie: {len(children)}</span></summary><ul><li>{parent_link}'
                              f'<span>Všechny produkty</span></li>{links}</ul>{brand_group}</details>')
            else:
                groups.append(f'<div class="category-directory-single">{parent_link}'
                              f'<span>{len(lists[(sp, category)])} produktů</span></div>')
        sections.append(f'<section class="category-directory-species" id="{SPECIES_SLUG[sp]}">'
                        f'<h2><a href="{base}">{esc(T.SPECIES_LABEL[sp])}</a></h2>'
                        f'<div class="category-directory-groups">{"".join(groups)}</div></section>')
    return ('<div class="category-directory"><header class="catalog-header"><p class="eyebrow">Přehled nabídky</p>'
            '<h1>Všechny kategorie chovatelských potřeb</h1>'
            '<p class="lead">Vyberte zvíře a konkrétní typ potřeby. Rozbalením kategorie najdete podrobnější výběry '
            's vlastními radami a cenami obchodů.</p></header>'
            f'<nav class="category-directory-jump" aria-label="Vyberte zvíře">{"".join(jump)}</nav>{"".join(sections)}</div>')


BRAND_HUB_MIN = 12        # current products a brand hub needs; below that the brand x category pages are enough


def brand_specs(path=None):
    """(specs, minimum current products). ZV_BRANDS points tests at their own file."""
    import json
    import os
    from pathlib import Path as _P
    p = _P(path or os.environ.get("ZV_BRANDS") or _P(__file__).resolve().parent.parent.parent / "data/brands.json")
    d = json.loads(p.read_text())
    return d["brands"], d.get("minimum", BRAND_HUB_MIN)


def brand_matches(brand, prefixes):
    key = _brand_key(brand or "")
    return bool(key) and any(key == x[1:] if x.startswith("=") else key.startswith(x) for x in prefixes)


def brand_hubs(variants, specs, minimum=BRAND_HUB_MIN):
    """[{slug, name, path, items, demand}] for brands with enough current products, most searched first."""
    hubs = []
    for spec in specs:
        items = [v for v in variants if brand_matches(v.get("brand"), spec["prefixes"])]
        if sum(bool(v.get("fresh")) for v in items) >= minimum:
            hubs.append(dict(spec, path=f'/znacky/{spec["slug"]}/', items=items))
    return sorted(hubs, key=lambda h: (-(h.get("demand") or {}).get("volume", 0), h["name"]))


def brand_intro(name, items):
    """Lead from catalogue facts only: counts, price range and the animals the products are for."""
    f = facts(items)
    species = []
    for sp in SPECIES_SLUG:
        if any(v.get("species") == sp and v.get("fresh") for v in items):
            species.append(SP_DAT[sp])
    text = f"Produkty značky {name}: srovnáváme {f['fresh']} produktů s aktuální nabídkou {_shops_word(f['shops'])}"
    if f["min_h"] is not None and f["max_h"] != f["min_h"]:
        text += f", ceny od {_price_word(f['min_h'])} do {_price_word(f['max_h'])}"
    text += "."
    if species:
        text += " Pro " + (", ".join(species[:-1]) + " a " + species[-1] if len(species) > 1 else species[0]) + "."
    return text


def brand_navigation(name, items, child_paths, published_paths):
    """Where the brand's products sit: species x category listings (with counts) and the reviewed brand pages."""
    counts = {}
    for v in items:
        if v.get("fresh") and v.get("species") in SPECIES_SLUG and v.get("category"):
            counts[(v["species"], v["category"])] = counts.get((v["species"], v["category"]), 0) + 1
    rows = [(key, n) for key, n in counts.items() if f"/{SPECIES_SLUG[key[0]]}/{key[1]}/" in published_paths]
    rows = sorted(rows, key=lambda x: (-x[1], x[0]))[:16]
    links = "".join(f'<li><a href="/{SPECIES_SLUG[sp]}/{c}/">{esc(category_title(sp, c))}</a> <span class="muted">({n})</span></li>'
                    for (sp, c), n in rows)
    pages = "".join(f'<li><a href="{esc(path)}">{esc(label)}</a></li>' for path, label in [pair for pair in child_paths if pair[0] in published_paths][:12])
    html = ""
    if pages:
        html += f'<section class="brand-pages" aria-labelledby="brand-pages-h"><h2 id="brand-pages-h">{esc(name)} podle kategorie</h2><ul class="chips">{pages}</ul></section>'
    if links:
        html += f'<section class="brand-categories" aria-labelledby="brand-cats-h"><h2 id="brand-cats-h">Kde {esc(name)} najdete</h2><ul class="chips">{links}</ul></section>'
    return html


def brand_directory(hubs):
    items = "".join(f'<li><a href="{esc(h["path"])}">{esc(h["name"])}</a> <span class="muted">({sum(bool(v.get("fresh")) for v in h["items"])} produktů)</span></li>'
                    for h in sorted(hubs, key=lambda h: h["name"].casefold()))
    return (f'<header class="catalog-header"><h1>Značky krmiv a chovatelských potřeb</h1><p class="lead">Nejhledanější značky, které srovnáváme '
            f'v českých obchodech. Na stránce značky najdete všechny její produkty s aktuální cenou a odkazy do kategorií.</p></header>'
            f'<ul class="brand-directory chips">{items}</ul>')

