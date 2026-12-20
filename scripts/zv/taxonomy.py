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
    ("jezdectvi", "Jezdecké potřeby", r"\b(uzdeč\w*|udidl\w*|sedl(?:o|a|em|u|ový|ová)|sedlov\w*|podsedl\w*|čabrak\w*|třmen\w*|podbřišník\w*|ohlávk\w*|chrániče? (?:na |pro )?(?:šlach|kopyt|nohy)\w*|bandáž\w*|kamaš\w*|deky? (?:pro|na) koně|deky pro koně|odpocovací\w*|výběhov\w* de[kc]\w*|krční díl\w*|pad(?:y)? pod sedlo|otěž\w*|lonž\w*|obřišník\w*|obnos(?:ek|k\w*)|bičík\w*|jezdeck\w*|rajtk\w*)\b"),
    ("akvaria", "Akvária, terária a technika", r"\b(akvári(?:um|a|í|ích)|terári(?:um|a|í|ích)|filtr\w*|biofiltr\w*|čerpadl\w*|vzduchovac\w*|kompresor\w*|topítk\w*|ohřívač\w*|výbojk\w*|zářivk\w*|osvětlení|žárovk\w*|termostat\w*|teploměr\w*|vlhkoměr\w*|hygrometr\w*|mlhovač\w*|dešťovač\w*|rosič\w*|topn\w*\s+(?:podložk\w*|kabel\w*|kámen|kamen\w*)|dekorace do (?:akvári|terári)\w*|štěrk\w*|písk\w*|písek|substrát\w*|rašelin\w*|vermikulit\w*|lignocel\w*)\b"),
    ("lihne", "Líhně a odchovny", r"\b(líhe\w*|líhn\w*|odchovn\w*|inkubátor\w*|prosvěcovač\w*)\b"),
    ("klece", "Klece, voliéry a výběhy", r"\b(klec\w*|voliér\w*|výběh\w*|ohrádk\w*|kurník\w*|králíkárn\w*|bidl\w*|bidýlk\w*|bidélk\w*|hnízd\w*|budk\w*)\b"),
    ("stelivo", "Steliva a podestýlky", r"\b(stelivo|steliva|podestýl\w*|kočkolit\w*)\b"),
    ("obleceni", "Oblečky", r"\b(obleč\w*|pláštěnk\w*|svetr\w*|svetř\w*|botičk\w*|kombinéz\w*|bund(?:a|y|u|ou)|mikina|mikiny|mikinou)\b"),
    ("cestovani", "Cestování a přeprava", r"\b(přepravk\w*|kočárk\w*|kočárek|autosedačk\w*|autopotah\w*|ramp(?:a|y|u|ou)|(?:přepravní|transportní|cestovní)\s+(?:tašk\w*|box\w*|batoh\w*|klec\w*)|(?:bezpečnostní|automobilový)\s+pás\w*|potah\w*\s+(?:do auta|na (?:auto)?sedačk\w*))\b"),
    ("boudy-kotce", "Boudy a kotce", r"\b(boud\w*|kotec|kotc\w*)\b"),
    ("dvirka", "Dvířka a zábrany", r"\b(dvíř\w*|zábran\w*|bezpečnostní\s+brank\w*)\b"),
    ("vycvik", "Výcvikové pomůcky", r"\b(klikr\w*|clicker\w*|píšťal\w*|ohradní\w*|agility|pamlskovník\w*)\b"),
    ("hracky", "Hračky", r"\b(hračk\w*|míček|aport\w*|kousací|čmuchac\w*\s+(?:kobereč\w*|koberc\w*|podložk\w*))\b"),
    ("misky", "Misky, fontány a dávkovače", r"\b(misk\w*|fontán\w*|dávkovač\w*|napáječ\w*|pítk\w*|zásobník\w*|krmítk\w*|seník\w*|jeslič\w*|jesle|lízac\w*\s+(?:podložk\w*|misk\w*)|podložk\w* na krmení)\b"),
    ("venceni", "Obojky, postroje a vodítka", r"\b(obojk\w*|obojek|postroj\w*|vodítk\w*|venčení|kšír\w*|náhubk\w*|náhubek)\b"),
    ("pelisky", "Pelíšky a škrabadla", r"\b(pelíš\w*|pelech\w*|matrac\w*|škrab\w*|domeč\w*|domk\w*|úkryt\w*|deka)\b"),
    ("pece", "Péče a hygiena", r"\b(šampon\w*|kartáč\w*|hřeb\w*|péče|hygien\w*|drápk\w*|sáčk\w* na exkrement\w*|toalet\w*)\b"),
    ("doplnky", "Vitamíny a doplňky stravy", r"\b(vitamín\w*|doplň\w* stravy|doplňk\w* výživy|minerál\w*|sépiov\w*\s+kost\w*|liz(?:y|u)?|lizov\w*|kloubní výživ\w*|probiotik\w*)\b"),
    ("pamlsky", "Pamlsky", r"\b(pamls\w*|snack\w*|tyčink\w*|pochout\w*|treats?)\b"),
    ("mokre-krmivo", "Konzervy a kapsičky", r"\b(konzerv\w*|kapsič\w*|kapsa|paštik\w*|vaničk\w*|polévk\w*|mokré krmivo|mokrá strava)\b"),
    ("granule", "Granule", r"\b(granul\w*|suché krmivo)\b"),
    ("krmivo", "Krmiva", r"\b(krmiv\w*|krmn\w* směs\w*|seno|zrní)\b"),
]
CATEGORY_LABEL = {c: l for c, l, _ in CATEGORIES}
FOOD_CATS = {"granule", "mokre-krmivo", "krmivo", "pamlsky"}
WET_TITLE = r"\b(?:kapsič\w*|kapsa|paštik\w*|pate|paté|konzerv\w*|konz\.|vaničk\w*|v omáčce|v želé|v šťávě|gravy|jelly|mousse|ragú|ragout)"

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
_TARGET_MODIFIERS = r"(?:(?:malé|velké|střední|dospělé|mladé|starší|malá|velká|dospělá|všechna|akvarijní|jezírkové|okrasné|vodní|suchozemské|zakrslé|zakrslého)\s+){0,3}"
_TITLE_TARGETS = [
    ("pes", "", rf"\b(?:pro\s+{_TARGET_MODIFIERS}(?:psy|psa|štěňata|štěně)|for\s+(?:dogs?|puppies)|psí(?:ho|m|ch|mi)?)\b"),
    ("kocka", "", rf"\b(?:pro\s+{_TARGET_MODIFIERS}(?:kočky|kočku|koťata|kotě)|for\s+(?:cats?|kittens?)|kočičí(?:ho|m|ch|mi)?)\b"),
    ("hlodavci", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:hlodavce|králíky|králíka|morčata|morče|křečky|křečka|potkany|potkana|činčily|činčilu|osmáky|osmáka|pískomily|pískomila|myši|myš|fretky|fretku)\b"),
    ("ptaci", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:ptáky|ptactvo|papoušky|papouška|andulky|andulku|kanáry|kanára|kanárky|kanárka|korely|korelu|zebřičky|zebřičku)\b"),
    ("ryby", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:ryby|rybky|rybičky|krevetky|krevety)\b"),
    ("teraristika", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:plazy|želvy|želvu|gekon[yak]\w*|agamy|agamu|terarijní\s+zvířata)\b"),
    ("kone", "", rf"\b(?:pro\s+{_TARGET_MODIFIERS}(?:koně|koníky|hříbata|pony)|for\s+horses?|koňsk\w*)\b"),
    ("farma", "", rf"\bpro\s+{_TARGET_MODIFIERS}(?:drůbež|slepice|nosnice|kuřata|kachny|husy|krůty|křepelky|holuby|ovce|kozy|skot|prasata|hospodářská\s+zvířata)\b"),
]
_TITLE_SPECIES = [
    ("pes", "", r"\b(psi|psy|psa|psů|pes|psí|psího|psům|štěn\w*|puppy|dogs?)\b"),
    ("kocka", "", SPECIES[1][2]),
    ("hlodavci", "", r"\b(hlodav\w*|králík|králíci|morče|morčata|křeček|potkan|činčila|osmák|fretka)\b"),
    ("ptaci", "", r"\b(ptáci|ptactv\w*|ptač\w*|papoušek|andulka|kanár|kanárek|korela)\b"),
    ("ryby", "", r"\b(akv[aá]ri\w*|jezírk\w*)\b"),
    ("teraristika", "", r"\b(ter[aá]ri\w*|plazi|želva|gekon|agama)\b"),
    ("kone", "", SPECIES[6][2]),
    ("farma", "", r"\b(?:drůbež|nosnic\w*|hospodářsk\w*\s+zvíř\w*|kurník\w*|líhe\w*|líhn\w*)\b"),
]
_DOG_CAT_PAIR = r"\b(?:psy\s*(?:[,/&]|a|i)\s*kočky|kočky\s*(?:[,/&]|a|i)\s*psy|dogs?\s*(?:[,/&]|and)\s*cats?|cats?\s*(?:[,/&]|and)\s*dogs?)\b"
_FOOD_WORDS = r"\b(?:krmiv\w*|granul\w*|konzerv\w*|kapsič\w*|paštik\w*|snack\w*|pamls\w*|pochout\w*|maso|masem|masov\w*|receptur\w*|příchu\w*|sušen\w*|mražen\w*)\b"
_RECIPE_ADJECTIVES = r"\b(?:králič\w*|koňsk\w*|kachní\w*|krůtí\w*|kuřecí\w*|drůbeží\w*|husí|kozí|ovčí|rybí)\b"


def _without_food_adjectives(text):
    # A turkey/rabbit/horse recipe names an ingredient, not the animal eating it.
    # Explicit targets such as 'pro koně' remain intact and are checked first.
    if re.search(_FOOD_WORDS, text, re.I):
        return re.sub(_RECIPE_ADJECTIVES, "", text, flags=re.I)
    return text


def _path_species(segment):
    segment = re.sub(r"\bdog\s+fantasy\b", "", segment, flags=re.I)
    if re.fullmatch(_RECIPE_ADJECTIVES, segment.strip(), re.I):
        return set()
    segment = _without_food_adjectives(segment)
    found = _matches(SPECIES, segment)
    if "ryby" in found and not re.search(
        r"\b(?:akv[aá]ri\w*|jezírk\w*|pro\s+ryb(?:y|ky|ičky))\b|^\s*ryb(?:y|ky|ičky)\s*$", segment, re.I
    ):
        # A deeper 'Rybí receptury' food branch is not an aquarium category.
        found.remove("ryby")
    if "farma" in found and not re.search(
        r"\b(?:hospodářsk\w*\s+zvíř\w*|kurník\w*|líhe\w*|líhn\w*|pro\s+(?:drůbež|slepice|nosnice|kuřata|kachny|husy|krůty|holuby|ovce|kozy|skot|prasata))\b"
        r"|^\s*(?:drůbež|slepice|nosnice|kuřata|kachny|husy|krůty|holubi|ovce|kozy|skot|prasata)\s*$",
        segment, re.I,
    ):
        # A flavour such as 'Krůtí', 'Kachní' or 'Kozí' cannot override 'Kočky'.
        found.remove("farma")
    if "hlodavci" in found and re.search(r"\bkrálí\w*\b", segment, re.I) and not re.search(
        r"\b(?:hlodav\w*|drobní\s+savci|morč\w*|křeč\w*|potkan\w*|činčil\w*|osmák\w*|myš\w*|fretk\w*|pro\s+králík\w*)\b|^\s*králí(?:k|ci|ky)\s*$",
        segment, re.I,
    ):
        found.remove("hlodavci")
    return found


def intended_species(title):
    """Ordered species explicitly targeted by a title, including shared products.

    This intentionally does not infer a target from a merchant's broad path,
    brand, model name or food ingredient. Order follows the public species list.
    """
    title = _without_food_adjectives(re.sub(r"\bkočičí\s+mát\w*\b", "", title or "", flags=re.I))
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
    title_text = _without_food_adjectives(re.sub(r"\bdog\s+fantasy\b|\bkočičí\s+mát\w*\b", "", title, flags=re.I))
    title_matches = _matches(_TITLE_SPECIES, title_text)
    if re.search(_FOOD_WORDS, title, re.I):
        # Bare prey/meat names in food titles need a documented animal category
        # or an explicit 'pro ...' phrase; a flavour alone is not target evidence.
        title_matches.difference_update(("hlodavci", "ptaci", "kone", "farma"))
    for position in range(len(segs) - 1, -1, -1):
        segment = segs[position]
        path_matches = _path_species(segment)
        if position and re.search(_FOOD_WORDS, " | ".join(segs[:position]), re.I):
            ancestors = set().union(*(_path_species(s) for s in segs[:position]))
            explicit = set(intended_species(segment))
            # 'Teraristika | Mražené krmivo | Myši' and
            # 'Kočky | Konzervy | Králík' describe prey/flavour at the leaf.
            for candidate in path_matches & {"hlodavci", "ptaci", "ryby", "kone", "farma"}:
                if ancestors - {candidate} and candidate not in ancestors and candidate not in explicit:
                    path_matches.discard(candidate)
        if len(path_matches) == 1:
            return next(iter(path_matches))
        if path_matches:
            # A broad 'Psi a kočky' segment needs specific product evidence;
            # walking further up to a generic dog branch would reintroduce the bug.
            return next(iter(title_matches)) if len(title_matches) == 1 else None
    return next(iter(title_matches)) if len(title_matches) == 1 else None


def _specific_equipment_category(species, title):
    """Unambiguous equipment identities outrank broad merchant food branches.

    Scope specialist equipment to its documented animal; a lamp or thermometer
    by itself does not establish a terrarium, and a travel bowl stays a bowl.
    """
    rules = [
        ("cestovani", r"\b(?:(?:přepravní|transportní|cestovní)\s+klec\w*|klec\w*\s+(?:přepravní|transportní|cestovní)|kočárek|kočárk\w*)\b"),
        ("vycvik", r"\bpamlskovník\w*\b"),
        ("misky", r"\b(?:seník\w*|jeslič\w*|jesle|lízac\w*\s+(?:podložk\w*|misk\w*))\b"),
        ("hracky", r"\bčmuchac\w*\s+(?:kobereč\w*|koberc\w*|podložk\w*)\b"),
        ("venceni", r"\b(?:náhubek|náhubk\w*)\b"),
    ]
    shared_pet_use = intended_species(title) == ("pes", "kocka") if species is None else False
    if species in ("pes", "kocka") or shared_pet_use:
        rules += [
            ("cestovani", r"\bklec\w*[^.!?]{0,60}\b(?:do\s+auta|do\s+automobil\w*)\b"),
            ("pelisky", r"\b(?:schody|schůdk\w*|chladic[íi]\s+podložk\w*|chladíc[íi]\s+podložk\w*)\b"),
            ("venceni", r"\b(?:psí\s+známk\w*|identifikační\s+známk\w*|jmenovk\w*|adresář\w*)\b"),
            ("misky", r"\b(?:keramick\w*|skládac\w*|vyvýšen\w*|vyhřívan\w*)\s+misk\w*\b"),
            ("pece", r"\b(?:stříhac[íi]\s+(?:stroj\w*|nůžk\w*)|nůžk\w*\s+(?:na|pro)\s+srst)\b"),
        ]
        if not re.search(r"\b(?:hračk\w*|pamls\w*|snack\w*|pochout\w*|žvýkac\w*)\b", title, re.I):
            rules.append(("pece", r"\bzubní\s+(?:past\w*|kartáč\w*|gel\w*)\b"))
    if species == "pes":
        rules.append(("hracky", r"\bbazén\w*\b"))
    if species == "hlodavci":
        rules += [
            ("pelisky", r"\b(?:hamak\w*|závěsn\w*\s+pelíš\w*)\b"),
            ("hracky", r"\b(?:kolotoč\w*|běhac[íi]\s+(?:kolo|kolečk\w*)|tunel\w*)\b"),
        ]
        if not re.search(r"\b(?:pojezdov\w*|přeprav\w*|transportn\w*)\b", title, re.I):
            rules.append(("hracky", r"\bkolečk\w*[^.!?]{0,20}\bpro\s+(?:křeč\w*|hlodav\w*|myši|pískomil\w*)\b"))
    if species in ("pes", "kocka", "hlodavci"):
        rules.append(("pece", r"\b(?:lopatk\w*|předložk\w*)[^.!?]{0,45}\b(?:steliv\w*|toalet\w*|kočkolit\w*|exkrement\w*)\b|\bpodložk\w*\s+(?:před|pod)\s+(?:kočičí\s+)?toalet\w*\b"))
    if species == "ptaci":
        rules += [
            ("klece", r"\b(?:bidýlk\w*|bidélk\w*|koupeln\w*|koupac\w*\s+(?:misk\w*|dom\w*))\b"),
            ("hracky", r"\b(?:houpačk\w*|žebřík\w*)\b"),
        ]
    if species in ("ryby", "teraristika"):
        rules.append(("pece", r"\b(?:čist[íi]c[íi]\s+(?:kartáč\w*|magnet\w*)|kartáč\w*\s+(?:na\s+)?(?:čištění|filtr\w*)|odkalovač\w*|škrabk\w*|stěrk\w*)\b"))
        rules.append(("akvaria", r"\b(?:topn\w*\s+(?:podložk\w*|kabel\w*|kámen|kamen\w*|žárovk\w*)|mlhovač\w*|dešťovač\w*|rosič\w*|termostat\w*|teploměr\w*|vlhkoměr\w*|hygrometr\w*)\b"))
        if not re.search(r"\b(?:přípravek|přípravk\w*|čistič\w*|bakteri\w*)\b", title, re.I):
            rules.append(("akvaria", r"\b(?:filtr(?:u|y|ů|em|ům|ech)?|čerpadl\w*|vzduchovac\w*)\b"))
        # A decorative rock is not a heater, an air stone, a substrate or food.
        if not re.search(r"\b(?:krmiv\w*|krmn\w*|pamls\w*|sušen\w*|vápn\w*|minerál\w*|substrát\w*|štěrk\w*)\b", title, re.I):
            rules.append(("pelisky", r"\b(?:dekorac(?:e|í|i|emi)|dekorační\s+(?:kámen|kamen\w*|kořen\w*)|kořen\w*\s+(?:do\s+(?:akvári\w*|terári\w*)|mangrov\w*|mopani|red\s+moor))\b"))
    if species == "ryby":
        rules.append(("pece", r"\b(?:odkalovač\w*|škrabk\w*|stěrk\w*|čisticí\s+magnet\w*|čistící\s+magnet\w*)\b"))
        rules.append(("pece", r"\b(?:test\w*\s+(?:vody|na\s+(?:ph|no2|no3|gh|kh)|ph|no2|no3|gh|kh)|kapkov\w*\s+test\w*)\b"))
    if species == "kone":
        rules += [
            ("jezdectvi", r"\b(?:výběhov\w*\s+(?:termo\s+)?dek\w*|dek[ay]\b.{0,55}\bvýběhov\w*|dek[ay]\s+proti\s+hmyzu)\b"),
            ("misky", r"\b(?:síť\w*\s+na\s+seno|krmn\w*\s+síť\w*|žlab\w*)\b"),
            ("pece", r"\b(?:box\w*|kufřík\w*)\s+na\s+čištění\b"),
            ("jezdectvi", r"\b(?:mask\w*\s+proti\s+(?:hmyz\w*|mouch\w*)|zvony)\b"),
        ]
    if species == "farma":
        rules.append(("lihne", r"\b(?:odchovn\w*|topn\w*\s+(?:desk\w*|panel\w*))\b"))
        house = re.search(r"\bkurník(?:y)?\b", title, re.I)
        attachment = re.search(r"\b(?:dvířk\w*|krmítk\w*)\b", title, re.I)
        if house and attachment and house.start() < attachment.start():
            rules.append(("klece", r"\bkurník(?:y)?\b"))
        rules += [
            ("dvirka", r"\bdvířk\w*\b"),
            ("misky", r"\bnášlapn\w*\s+krmítk\w*\b"),
            ("klece", r"\b(?:snáškov\w*\s+hnízd\w*|snášedl\w*|kukaň\w*|hřad\w*)\b"),
        ]
    for category, pattern in rules:
        if re.search(pattern, title, re.I):
            return category
    return None


def enclosure_category(species, category, title):
    """Check both shop offers and the final displayed name after multi-shop voting."""
    if category == "klece" and (species in {"pes", "kocka", "hlodavci"} or intended_species(title) == ("pes", "kocka")):
        # A product sold for a cage is not necessarily a cage. Restrict overrides
        # to explicit product names, not accessories bundled with an enclosure.
        if re.search(r"\bautosedačk\w*\b", title, re.I):
            category = "cestovani"
        elif re.search(r"\b(?:sada\s+hraček|hračka)\b", title, re.I):
            category = "hracky"
        elif re.search(r"\btoalet\w*\b", title, re.I) and not re.search(r"\bklec\s+s\b", title, re.I):
            category = "pece"
        elif re.search(r"\bmiska\b", title, re.I) and not re.search(r"\b(?:klec|voliéra|ohrádka|výběh)\b", title, re.I):
            category = "misky"
    return category


def classify(path, title, desc="", title_first=False):
    """-> dict with species, category, food_type, life_stage, dog_size, vet_diet; each value or None (= unknown).
    Explicit species intended use wins; otherwise the deepest unambiguous path
    decides. Category uses the deepest path first unless title_first is enabled."""
    path, title, desc = path or "", title or "", desc or ""
    # the deepest category segment is the most specific ("Krmivo a pamlsky pro psy | Granule pro psy" = granule),
    # then the title, then the whole path
    segs = [x.strip() for x in re.split(r"\s*[|>]\s*", path) if x.strip()]
    species = _species(segs, title)
    # Rody 3 is a small-animal habitat system, even in a shop's cat-toilet branch.
    if re.search(r"\brody[. ]+3\b", title, re.I) and re.search(r"\b(?:zolux|komponenty)\b", title, re.I):
        species = "hlodavci"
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
    category = _specific_equipment_category(species, title) or category
    category = enclosure_category(species, category, title)
    if species == "ryby" and category == "pamlsky" and re.search(
            r"\b(?:JBL\s+ProNovo\s+(?:(?:Bel|Guppy)\s+Grano|Insect\s+Stick)|sera\s+Cichlids?\s+Sticks?)\b", title, re.I):
        # The trade name or shape "sticks" alone does not mean a treat.
        category = "krmivo"
    if species == "kone" and category == "stelivo" and re.search(r"\bsandez[ií]a\b.*\bdezinf\w*", title, re.I):
        category = "pece"
    if species == "kone" and category in ("pelisky", "obleceni", "venceni", "mokre-krmivo"):
        category = "jezdectvi"         # horse rugs, halters, lead ropes and saddle-pad "kapsy" are tack
    # Feed pasta can sit under a merchant's dry-food/granules branch. Its explicit
    # product name identifies general feed, not granules or nutritional completeness.
    if category in (None, "granule") and re.search(r"\bkrmn\w*\s+těstovin\w*\b", title, re.I):
        category = "krmivo"
    # A shop's "Granule" branch also holds its pouches, pâtés and cans. An explicit wet-food word in the product name
    # wins unless the name is a dry-food bag (granules, or a kilogram pack with a free pouch on top).
    if category == "granule" and re.search(WET_TITLE, title, re.I) and not re.search(
            r"\bgranul\w*|\bsuch\w* krmiv\w*|\b\d+(?:[.,]\d+)?\s*kg\b", title, re.I):
        category = "mokre-krmivo"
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
