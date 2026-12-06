"""Species, category, food type and life stage from the shop's own category path + title + description.

Only documented text decides; nothing is inferred from breed or price. Unknown stays None and the site says "neuvedeno".
"""
import re

SPECIES = [  # (id, label, regex) - order matters only for display
    ("pes", "Psi", r"\b(psi|psy|psa|psů|pes|psí|psího|psům|štěn\w*|puppy|dogs?)\b"),
    ("kocka", "Kočky", r"\b(kočk\w*|kočič\w*|koťat\w*|kotě|kitten|cat|cats)\b"),
    ("hlodavci", "Hlodavci a králíci", r"\b(hlodav\w*|králí\w*|morč\w*|křeč\w*|potkan\w*|činčil\w*|osmák\w*|myš\w*|drobní savci|fretk\w*)\b"),
    ("ptaci", "Ptáci", r"\b(ptáci|ptactv\w*|ptač\w*|papouš\w*|andul\w*|kanár\w*|korel\w*|exot\w*)\b"),
    ("ryby", "Akvaristika", r"\b(akv[aá]ri\w*|ryb\w*|jezírk\w*)\b"),
    ("teraristika", "Teraristika", r"\b(ter[aá]ri\w*|plaz\w*|želv\w*|gekon\w*|agam\w*)\b"),
    ("kone", "Koně", r"\b(kůň|koně|koní|koním|koňsk\w*|hřebc\w*|hříbě\w*|jezdec\w*|jezdeck\w*|jezdectv\w*|equine|horses?)\b"),
    ("farma", "Drůbež a hospodářská zvířata", r"\b(drůbe\w*|slepi\w*|kuřat\w*|nosnic\w*|kachn\w*|hus(?:y|a|í)|krůt\w*|holub\w*|ovc\w*|koz(?:y|a|í)|skot\w*|prasa\w*|prasat\w*|hospodářsk\w*|kurník\w*|líhe\w*|líhn\w*)\b"),
]
SPECIES_LABEL = {s: l for s, l, _ in SPECIES}

CATEGORIES = [  # (id, label, regex), first match wins - equipment before food, because "dávkovač krmiva" or
    # "hračka na pamlsky" is equipment, while food titles rarely name equipment
    # riding and horse tack first: "deka pro koně" is tack, not a pet bed
    ("jezdectvi", "Jezdecké potřeby", r"\b(uzdeč\w*|udidl\w*|sedl(?:o|a|em|u|ový|ová)|sedlov\w*|podsedl\w*|čabrak\w*|třmen\w*|podbřišník\w*|ohlávk\w*|chrániče? (?:na |pro )?(?:šlach|kopyt|nohy)\w*|bandáž\w*|deky? (?:pro|na) koně|deky pro koně|odpocovací\w*|výběhov\w* de[kc]\w*|krční díl\w*|pad(?:y)? pod sedlo|otěž\w*|lonž\w*|bičík\w*|jezdeck\w*)\b"),
    ("akvaria", "Akvária, terária a technika", r"\b(akvári(?:um|a|í|ích)|terári(?:um|a|í|ích)|filtr\w*|čerpadl\w*|vzduchovac\w*|topítk\w*|ohřívač\w*|výbojk\w*|zářivk\w*|osvětlení|dekorace do (?:akvári|terári)\w*|štěrk\w*|substrát\w*)\b"),
    ("lihne", "Líhně a odchovny", r"\b(líhe\w*|líhn\w*|odchovn\w*|inkubátor\w*|prosvěcovač\w*)\b"),
    ("klece", "Klece, voliéry a výběhy", r"\b(klec\w*|voliér\w*|výběh\w*|ohrádk\w*|kurník\w*|králíkárn\w*|bidl\w*|hnízd\w*|budk\w*)\b"),
    ("stelivo", "Steliva a podestýlky", r"\b(stelivo|steliva|podestýl\w*|kočkolit\w*)\b"),
    ("obleceni", "Oblečky", r"\b(obleč\w*|pláštěnk\w*|svetr\w*|svetř\w*|botičk\w*|kombinéz\w*|bund(?:a|y|u|ou)|mikina|mikiny|mikinou)\b"),
    ("cestovani", "Cestování a přeprava", r"\b(přepravk\w*|autosedačk\w*|autopotah\w*|ramp(?:a|y|u|ou)|(?:přepravní|transportní|cestovní)\s+(?:tašk\w*|box\w*|batoh\w*)|(?:bezpečnostní|automobilový)\s+pás\w*|potah\w*\s+(?:do auta|na (?:auto)?sedačk\w*))\b"),
    ("boudy-kotce", "Boudy a kotce", r"\b(boud\w*|kotec|kotc\w*)\b"),
    ("dvirka", "Dvířka a zábrany", r"\b(dvíř\w*|zábran\w*|bezpečnostní\s+brank\w*)\b"),
    ("vycvik", "Výcvikové pomůcky", r"\b(klikr\w*|clicker\w*|píšťal\w*|ohradní\w*|agility)\b"),
    ("hracky", "Hračky", r"\b(hračk\w*|míček|aport\w*|kousací)\b"),
    ("misky", "Misky, fontány a dávkovače", r"\b(misk\w*|fontán\w*|dávkovač\w*|napáječ\w*|zásobník\w*|krmítk\w*|podložk\w* na krmení)\b"),
    ("venceni", "Obojky, postroje a vodítka", r"\b(obojk\w*|obojek|postroj\w*|vodítk\w*|venčení|kšír\w*)\b"),
    ("pelisky", "Pelíšky a škrabadla", r"\b(pelíš\w*|pelech\w*|matrac\w*|škrab\w*|domeček\w*|deka)\b"),
    ("pece", "Péče a hygiena", r"\b(šampon\w*|kartáč\w*|hřeb\w*|péče|hygien\w*|drápk\w*|sáčk\w* na exkrement\w*|toalet\w*)\b"),
    ("doplnky", "Vitamíny a doplňky stravy", r"\b(vitamín\w*|doplň\w* stravy|doplňk\w* výživy|minerál\w*|liz(?:y|u)?|lizov\w*|kloubní výživ\w*|probiotik\w*)\b"),
    ("pamlsky", "Pamlsky", r"\b(pamls\w*|snack\w*|tyčink\w*|pochout\w*|treats?)\b"),
    ("mokre-krmivo", "Konzervy a kapsičky", r"\b(konzerv\w*|kapsič\w*|kapsa|paštik\w*|vaničk\w*|polévk\w*|mokré krmivo|mokrá strava)\b"),
    ("granule", "Granule", r"\b(granul\w*|suché krmivo)\b"),
    ("krmivo", "Krmiva", r"\b(krmiv\w*|krmn\w* směs\w*|seno|zrní)\b"),
]
CATEGORY_LABEL = {c: l for c, l, _ in CATEGORIES}
FOOD_CATS = {"granule", "mokre-krmivo", "krmivo", "pamlsky"}

FOOD_TYPE_LABEL = {"kompletni": "Kompletní krmivo", "doplnkove": "Doplňkové krmivo", "pamlsek": "Pamlsek"}
VET = r"\b(veterinárn\w*\s+(?:diet\w*|krmiv\w*)|veterinary(?:\s+diet\w*)?|vet\s+diet\w*|prescription\s+diet\w*)\b"
STAGE = [("mlady", "Mládě", r"\b(štěn\w*|koťat\w*|kotě|puppy|kitten|junior)\b"),
         ("senior", "Senior", r"\b(senior\w*|mature|7\+|11\+)\b"),
         ("dospely", "Dospělý", r"\b(adult|dospěl\w*)\b")]
STAGE_LABEL = {s: l for s, l, _ in STAGE}
DOG_SIZE = [("male", "Malá plemena", r"\b(mini|small|malá plemena|malé plemeno|toy)\b"),
            ("velke", "Velká plemena", r"\b(maxi|large|giant|velká plemena|velké plemeno)\b"),
            ("stredni", "Střední plemena", r"\b(medium|střední plemena|střední plemeno)\b")]
DOG_SIZE_LABEL = {s: l for s, l, _ in DOG_SIZE}


def _first(rules, text):
    for rid, _, rx in rules:
        if re.search(rx, text, re.I):
            return rid
    return None


def _matches(rules, text):
    """All documented species, so a shared dog/cat path cannot default to dogs."""
    return {rid for rid, _, rx in rules if re.search(rx, text, re.I)}


# Intended-use phrases are stronger than a shop's broad or erroneous category.
# In particular, a fish ingredient or the brand Dog Fantasy is not intended use.
_TARGET_MODIFIERS = r"(?:(?:malé|velké|střední|dospělé|mladé|starší|malá|velká|dospělá|všechna|akvarijní|jezírkové)\s+){0,3}"
_TITLE_TARGETS = [
    ("pes", "", rf"\b(?:pro\s+{_TARGET_MODIFIERS}(?:psy|psa|štěňata|štěně)|for\s+(?:dogs?|puppies)|psí(?:ho|m|ch|mi)?)\b"),
    ("kocka", "", rf"\b(?:pro\s+{_TARGET_MODIFIERS}(?:kočky|kočku|koťata|kotě)|for\s+(?:cats?|kittens?)|kočičí(?:ho|m|ch|mi)?)\b"),
    ("hlodavci", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:hlodavce|králíky|králíka|morčata|morče|křečky|křečka|potkany|činčily|osmáky|myši|fretky)\b"),
    ("ptaci", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:ptáky|ptactvo|papoušky|papouška|andulky|kanáry|kanárky|korely)\b"),
    ("ryby", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:ryby|rybky)\b"),
    ("teraristika", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:plazy|želvy|gekon[yak]\w*|agamy|terarijní\s+zvířata)\b"),
    ("kone", "", rf"\b(?:pro\s+{_TARGET_MODIFIERS}(?:koně|koníky|hříbata|pony)|for\s+horses?|koňsk\w*)\b"),
    ("farma", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:drůbež|slepice|nosnice|kuřata|kachny|husy|krůty|holuby|ovce|kozy|skot|prasata|hospodářská\s+zvířata)\b"),
]
_TITLE_SPECIES = [
    ("pes", "", r"\b(psi|psy|psa|psů|pes|psí|psího|psům|štěn\w*|puppy|dogs?)\b"),
    ("kocka", "", SPECIES[1][2]),
    ("hlodavci", "", r"\b(hlodav\w*|králík|králíci|morče|morčata|křeček|potkan|činčila|osmák|fretka)\b"),
    ("ptaci", "", r"\b(ptáci|ptactv\w*|ptač\w*|papoušek|andulka|kanár|kanárek|korela)\b"),
    ("ryby", "", r"\b(akv[aá]ri\w*|jezírk\w*)\b"),
    ("teraristika", "", r"\b(ter[aá]ri\w*|plazi|želva|gekon|agama)\b"),
    ("kone", "", SPECIES[6][2]),
    ("farma", "", SPECIES[7][2]),
]
_DOG_CAT_PAIR = r"\b(?:psy\s*(?:[,/&]|a|i)\s*kočky|kočky\s*(?:[,/&]|a|i)\s*psy|dogs?\s*(?:[,/&]|and)\s*cats?|cats?\s*(?:[,/&]|and)\s*dogs?)\b"


def _path_species(segment):
    segment = re.sub(r"\bdog\s+fantasy\b", "", segment, flags=re.I)
    found = _matches(SPECIES, segment)
    if "ryby" in found and not re.search(
        r"\b(?:akv[aá]ri\w*|jezírk\w*|pro\s+ryb(?:y|ky|ičky))\b|^\s*ryb(?:y|ky|ičky)\s*$", segment, re.I
    ):
        # A deeper 'Rybí receptury' food branch is not an aquarium category.
        found.remove("ryby")
    return found


def intended_species(title):
    """Ordered species explicitly targeted by a title, including shared products.

    This intentionally does not infer a target from a merchant's broad path,
    brand, model name or food ingredient. Order follows the public species list.
    """
    title = re.sub(r"\bkočičí\s+mát\w*\b", "", title or "", flags=re.I)
    intended = _matches(_TITLE_TARGETS, title)
    if re.search(_DOG_CAT_PAIR, title, re.I):
        intended.update(("pes", "kocka"))
    return tuple(species for species, _, _ in SPECIES if species in intended)


def _species(segs, title):
    intended = intended_species(title)
    if intended:
        # The current product model supports one species. A genuinely shared
        # product stays unknown instead of being assigned to whichever rule is first.
        return intended[0] if len(intended) == 1 else None
    title_text = re.sub(r"\bdog\s+fantasy\b|\bkočičí\s+mát\w*\b", "", title, flags=re.I)
    title_matches = _matches(_TITLE_SPECIES, title_text)
    for segment in reversed(segs):
        path_matches = _path_species(segment)
        if len(path_matches) == 1:
            return next(iter(path_matches))
        if path_matches:
            # A broad 'Psi a kočky' segment needs specific product evidence;
            # walking further up to a generic dog branch would reintroduce the bug.
            return next(iter(title_matches)) if len(title_matches) == 1 else None
    return next(iter(title_matches)) if len(title_matches) == 1 else None


def classify(path, title, desc="", title_first=False):
    """-> dict with species, category, food_type, life_stage, dog_size, vet_diet; each value or None (= unknown).
    Explicit species intended use wins; otherwise the deepest unambiguous path
    decides. Category uses the deepest path first unless title_first is enabled."""
    path, title, desc = path or "", title or "", desc or ""
    # the deepest category segment is the most specific ("Krmivo a pamlsky pro psy | Granule pro psy" = granule),
    # then the title, then the whole path
    segs = [x.strip() for x in re.split(r"\s*[|>]\s*", path) if x.strip()]
    species = _species(segs, title)
    category = None
    order = ([segs[-1]] if segs else []) + [title, path]
    if title_first:            # shops whose category tree is unreliable (data/shops.json "title_first")
        order = [title] + order
    # tack and aquarium technology only exist for their animals: a dog head-halter is walking gear, a fountain filter a bowl
    rules = [r for r in CATEGORIES if not (r[0] == "jezdectvi" and species != "kone") and not (r[0] == "akvaria" and species not in ("ryby", "teraristika"))]
    for txt in order:
        category = _first(rules, txt)
        if category:
            break
    if species == "kone" and category in ("pelisky", "obleceni", "venceni", "mokre-krmivo"):
        category = "jezdectvi"         # horse rugs, halters, lead ropes and saddle-pad "kapsy" are tack
    # Feed pasta can sit under a merchant's dry-food/granules branch. Its explicit
    # product name identifies general feed, not granules or nutritional completeness.
    if category in (None, "granule") and re.search(r"\bkrmn\w*\s+těstovin\w*\b", title, re.I):
        category = "krmivo"
    food_type = None
    if category in FOOD_CATS:
        txt = " ".join((title, desc, path))
        if re.search(r"\bdoplňkov\w* krmiv\w*", txt, re.I):
            food_type = "doplnkove"
        elif re.search(r"\b(kompletní|plnohodnotn\w*) krmiv\w*", txt, re.I):
            food_type = "kompletni"
        elif category == "pamlsky":
            food_type = "pamlsek"
    return {
        "species": species,
        "category": category,
        "food_type": food_type,
        "life_stage": _first(STAGE, title + " | " + path),
        "dog_size": _first(DOG_SIZE, title) if species == "pes" else None,
        "vet_diet": bool(re.search(VET, title + " | " + path, re.I)),
    }
