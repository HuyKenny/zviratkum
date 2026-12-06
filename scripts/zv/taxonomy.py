"""Species, category, food type and life stage from the shop's own category path + title + description.

Only documented text decides; nothing is inferred from breed or price. Unknown stays None and the site says "neuvedeno".
"""
import re

SPECIES = [  # (id, label, regex) - order matters only for display
    ("pes", "Psi", r"\b(psi|psy|psa|psů|pes|psí|psího|psům|štěn\w*|puppy|dog\w*)\b"),
    ("kocka", "Kočky", r"\b(kočk\w*|kočič\w*|koťat\w*|kotě|kitten|cat|cats)\b"),
    ("hlodavci", "Hlodavci a králíci", r"\b(hlodav\w*|králí\w*|morč\w*|křeč\w*|potkan\w*|činčil\w*|osmák\w*|myš\w*|drobní savci|fretk\w*)\b"),
    ("ptaci", "Ptáci", r"\b(ptáci|ptactv\w*|ptač\w*|papouš\w*|andul\w*|kanár\w*|korel\w*|exot\w*)\b"),
    ("ryby", "Akvaristika", r"\b(akvari\w*|ryb\w*|jezírk\w*)\b"),
    ("teraristika", "Teraristika", r"\b(terari\w*|plaz\w*|želv\w*|gekon\w*|agam\w*)\b"),
]
SPECIES_LABEL = {s: l for s, l, _ in SPECIES}

CATEGORIES = [  # (id, label, regex), first match wins - equipment before food, because "dávkovač krmiva" or
    # "hračka na pamlsky" is equipment, while food titles rarely name equipment
    ("stelivo", "Steliva a podestýlky", r"\b(stelivo|steliva|podestýl\w*|kočkolit\w*)\b"),
    ("hracky", "Hračky", r"\b(hračk\w*|míček|aport\w*|kousací)\b"),
    ("misky", "Misky, fontány a dávkovače", r"\b(misk\w*|fontán\w*|dávkovač\w*|napáječ\w*|zásobník\w*|krmítk\w*|podložk\w* na krmení)\b"),
    ("venceni", "Obojky, postroje a vodítka", r"\b(obojk\w*|obojek|postroj\w*|vodítk\w*|venčení|kšír\w*)\b"),
    ("pelisky", "Pelíšky a škrabadla", r"\b(pelíš\w*|pelech\w*|matrac\w*|škrab\w*|domeček\w*|deka)\b"),
    ("pece", "Péče a hygiena", r"\b(šampon\w*|kartáč\w*|hřeb\w*|péče|hygien\w*|drápk\w*|sáčk\w* na exkrement\w*|toalet\w*)\b"),
    ("pamlsky", "Pamlsky", r"\b(pamls\w*|snack\w*|tyčink\w*|pochout\w*|treats?)\b"),
    ("mokre-krmivo", "Konzervy a kapsičky", r"\b(konzerv\w*|kapsič\w*|kapsa|paštik\w*|vaničk\w*|polévk\w*|mokré krmivo|mokrá strava)\b"),
    ("granule", "Granule", r"\b(granul\w*|suché krmivo)\b"),
    ("krmivo", "Krmiva", r"\b(krmiv\w*|krmn\w* směs\w*|seno|zrní)\b"),
]
CATEGORY_LABEL = {c: l for c, l, _ in CATEGORIES}
FOOD_CATS = {"granule", "mokre-krmivo", "krmivo", "pamlsky"}

FOOD_TYPE_LABEL = {"kompletni": "Kompletní krmivo", "doplnkove": "Doplňkové krmivo", "pamlsek": "Pamlsek"}
VET = r"\b(veterinární diet\w*|veterinary diet|vet diet|renal|urinary|gastrointestinal|hypoallergenic|hepatic|diabetic)\b"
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


def classify(path, title, desc="", title_first=False):
    """-> dict with species, category, food_type, life_stage, dog_size, vet_diet; each value or None (= unknown).
    The shop's category path decides first; the title only when the path says nothing."""
    path, title, desc = path or "", title or "", desc or ""
    species = _first(SPECIES, path) or _first(SPECIES, title)
    # the deepest category segment is the most specific ("Krmivo a pamlsky pro psy | Granule pro psy" = granule),
    # then the title, then the whole path
    segs = [x.strip() for x in re.split(r"\s*[|>]\s*", path) if x.strip()]
    category = None
    order = ([segs[-1]] if segs else []) + [title, path]
    if title_first:            # shops whose category tree is unreliable (data/shops.json "title_first")
        order = [title] + order
    for txt in order:
        category = _first(CATEGORIES, txt)
        if category:
            break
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
