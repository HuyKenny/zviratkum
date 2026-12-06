"""Curated, crawlable category navigation over actual catalogue products.

Existing primary category URLs stay stable. More specific pages are published only
with six matching products, a current offer and a distinct subset of their parent.
No arbitrary filter combinations or claims inferred from product descriptions.
"""
import re

from . import taxonomy as T
from .html import esc, icon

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

# "How to choose" copy shown below the products on page 1 of each main category.
CATEGORY_GUIDE = {
    "doplnky": ["Doplňky stravy nejsou léky a nenahrazují vyvážené krmivo. Vybírejte přípravky určené pro dané zvíře a dávkujte podle obalu.",
                "Porovnávejte cenu za balení i počet dávek. Při zdravotních potížích se poraďte s veterinářem; léčiva a antiparazitika na webu nesrovnáváme."],
    "klece": ["Klec vybírejte podle dospělé velikosti zvířete: má se v ní pohodlně pohybovat, ne jen otočit. Rozměry najdete v parametrech u obchodu.",
              "Rozteč mřížek musí odpovídat velikosti zvířete. U venkovních výběhů a kurníků zkontrolujte materiál, střechu a zabezpečení proti predátorům."],
    "akvaria": ["Technika se dimenzuje podle objemu nádrže: filtr, topítko i osvětlení mají uvedený rozsah litrů. Zkontrolujte ho u každého výrobku.",
                "U terárií ověřte typ větrání, rozměry a to, zda se hodí pro pouštní, nebo tropické druhy podle pokynů výrobce."],
    "jezdectvi": ["Velikost uzdeček, ohlávek a dek uvádějí výrobci po svém (pony, cob, full nebo v centimetrech). Před nákupem porovnejte tabulku výrobce s mírami koně.",
                  "Stejný model se prodává v řadě velikostí a barev. Každou variantu vedeme zvlášť, aby se ceny nemíchaly."],
    "lihne": ["Líhně se liší kapacitou, způsobem obracení vajec (ruční, automatické) a regulací vlhkosti. Vybírejte podle druhu drůbeže a počtu vajec.",
              "Ověřte dostupnost náhradních dílů a příslušenství, jako jsou proložky pro různé velikosti vajec."],
    "krmivo": ["Nejdřív si ujasněte, jestli hledáte kompletní krmivo, tedy hlavní jídlo, nebo doplňkové krmivo k němu. Údaj je na obalu a v popisu produktu; když ho obchod neuvádí, píšeme „neuvedeno“.",
               "Ceny porovnávejte na kilogram, ne za balení. Větší pytel bývá levnější na kilogram, ale vyplatí se jen tehdy, když ho stihnete spotřebovat, než otevřené krmivo ztratí kvalitu.",
               "Při změně krmiva přecházejte postupně a dávkujte podle tabulky výrobce. Při zdravotních potížích se poraďte s veterinářem; veterinární diety na webu jen označujeme."],
    "granule": ["Granule vybírejte podle životní fáze (štěně, kotě, dospělý, senior) a u psů podle velikosti plemene. Tyto údaje přebíráme jen z názvu nebo kategorie obchodu, nic nedomýšlíme.",
                "Cena za kilogram srovná pytle různé velikosti. V kalkulačce krmení zadáte denní dávku z obalu a uvidíte náklady za den, měsíc i rok a jak dlouho balení vydrží.",
                "Stejná receptura se často prodává ve více gramážích. Každou gramáž vedeme jako samostatnou variantu, aby se ceny nemíchaly."],
    "mokre-krmivo": ["Kapsičky a konzervy se liší velikostí kusu i počtem kusů v balení. U multipacků proto přepočítáváme cenu na kilogram z obsahu všech kusů.",
                     "Zkontrolujte, jestli jde o kompletní, nebo doplňkové krmivo. Doplňkové krmivo samo nestačí jako jediná strava.",
                     "Otevřenou konzervu skladujte v lednici podle pokynů výrobce. Menší balení se hodí, když zvíře sní porci najednou."],
    "pamlsky": ["Pamlsky jsou doplněk, ne hlavní jídlo. Doporučené množství najdete na obalu; započítejte ho do denní dávky.",
                "Porovnávejte cenu i hmotnost balení. Sušené maso, dentální pamlsky a měkké pochoutky mají velmi rozdílnou cenu za kilogram.",
                "U žvýkacích pamlsků vybírejte velikost odpovídající zvířeti a krmení mějte pod dohledem."],
    "stelivo": ["Hrudkující steliva usnadňují odebírání použitých částí, silikagelová dobře pohlcují vlhkost a rostlinná se často dají kompostovat nebo spláchnout podle pokynů výrobce.",
                "Steliva se prodávají v litrech i kilogramech. Přepočet mezi nimi závisí na materiálu, proto ceny uvádíme v jednotce, kterou uvádí obchod.",
                "Kočky si na změnu steliva zvykají postupně; nové stelivo přimíchávejte ke starému."],
    "hracky": ["Velikost hračky vybírejte podle zvířete: příliš malou hračku může spolknout, příliš velkou nebude nosit.",
               "Materiál a odolnost se liší výrobce od výrobce. Poškozené hračky průběžně vyřazujte.",
               "Interaktivní hračky a hlavolamy zabaví zvíře i ve chvílích, kdy nejste doma; vybírejte podle obtížnosti uvedené výrobcem."],
    "pelisky": ["Změřte zvíře ve spánku od čenichu po kořen ocasu a přidejte rezervu. Rozměry pelíšku najdete v parametrech u obchodu.",
                "Snímatelný a pratelný potah ušetří čas. Ortopedické matrace mají pevnější výplň; zkontrolujte výšku a materiál.",
                "U škrabadel rozhoduje stabilita a výška: kočka se potřebuje protáhnout do celé délky, aniž by se škrabadlo kývalo."],
    "venceni": ["Obojek změřte podle obvodu krku, postroj podle obvodu hrudníku za předními tlapami. Mezi popruh a tělo by měly projít dva prsty.",
                "Vodítka se liší délkou, šířkou a typem karabiny. Pro město se hodí kratší vodítko, pro výcvik a přírodu delší nebo přepínací.",
                "Stejný model se prodává v několika velikostech a barvách. Každou variantu porovnáváme zvlášť."],
    "misky": ["Nerezové a keramické misky se snadno čistí, plastové jsou lehké na cesty. Gumová podložka zabrání posouvání.",
              "Fontány motivují k pití tekoucí vodou. Zkontrolujte objem nádržky, hlučnost, napájení a cenu náhradních filtrů.",
              "Automatická krmítka umožňují dávkovat porce v nastaveném čase; ověřte velikost granulí, kterou zvládnou."],
    "pece": ["Kosmetiku vybírejte přímo určenou pro dané zvíře; šampony pro lidi mají jiné pH.",
             "Kartáče a hřebeny se liší podle typu srsti: krátká, dlouhá, s podsadou. Výrobce typ srsti obvykle uvádí.",
             "Návod k použití a frekvenci koupání ověřte na obalu konkrétního výrobku."],
    "obleceni": ["Velikost vybírejte podle tabulky výrobce: délka zad od kohoutku ke kořeni ocasu a obvod hrudníku.",
                 "Pláštěnky chrání před deštěm, zimní bundy před chladem. Reflexní prvky zvýší viditelnost při večerních procházkách."],
    "cestovani": ["Přepravka musí zvířeti umožnit postavit se a otočit. Zkontrolujte rozměry, nosnost a způsob zavírání.",
                  "Do auta se hodí bezpečnostní pásy, deky na sedačky nebo přepravní boxy upevněné podle návodu výrobce."],
    "boudy-kotce": ["Boudu vybírejte podle velikosti psa: vchod zhruba v úrovni kohoutku, vnitřek tak velký, aby se pes otočil a lehl si.",
                    "Zkontrolujte materiál, izolaci a podmínky doručení rozměrného zboží u obchodu."],
    "vycvik": ["Klikry, píšťalky a pamlskovníky usnadní výcvik pozitivní motivací. Ověřte obsah balení a způsob použití.",
               "Elektronické výcvikové obojky na webu nevyhledáváme ani nedoporučujeme."],
    "dvirka": ["Změřte zvíře v nejširším místě a vyberte dvířka s dostatečným otvorem. Zkontrolujte tloušťku dveří a způsob montáže.",
               "Zábrany a ohrádky vybírejte podle šířky průchodu a výšky, kterou zvíře nepřeskočí."],
}


def category_title(sp, category):
    name = CATEGORY_NAMES.get(category, T.CATEGORY_LABEL.get(category, "Potřeby"))
    if category == "pelisky" and sp == "kocka":
        name = "Pelíšky a škrabadla"
    if category == "pelisky" and sp == "hlodavci":
        name = "Pelíšky a domečky"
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


def short_name(sp, category):
    """Tile label without the species suffix (the page H1 keeps it): "Granule", "Pelíšky a škrabadla"."""
    return category_title(sp, category).rsplit(" pro ", 1)[0]


def _short_child(sp, label):
    suffix = f" pro {SP_DAT[sp]}"
    return label[:-len(suffix)] if label.endswith(suffix) else label


def category_entries(sp, lists, children, parent=None):
    """Hub: main categories only, each with up to three crawlable sub-links (largest first). Category page: its children."""
    base = f"/{SPECIES_SLUG[sp]}/"
    if parent == "krmivo":
        ids = [category for category in ("granule", "mokre-krmivo") if (sp, category) in lists]
        return [dict(title=short_name(sp, c), path=f"{base}{c}/", items=lists[(sp, c)], icon=CATEGORY_ICONS[c], subs=[]) for c in ids]
    if parent:
        return [dict(title=_short_child(sp, x["label"]), path=x["path"], items=x["items"], icon=x["icon"], subs=[])
                for x in children if x["parent"] == parent]
    entries = []
    for c in (category for category in CATEGORY_ORDER if (sp, category) in lists):
        if c == "krmivo":
            subs = [(short_name(sp, k), f"{base}{k}/") for k in ("granule", "mokre-krmivo") if (sp, k) in lists]
        else:
            subs = [(_sub_label(sp, c, x["label"]), x["path"]) for x in sorted(children, key=lambda x: -len(x["items"])) if x["parent"] == c]
        entries.append(dict(title=short_name(sp, c), path=f"{base}{c}/", items=lists[(sp, c)], icon=CATEGORY_ICONS[c], subs=subs[:3]))
    return entries


def _sub_label(sp, parent, label):
    """Inside the parent tile the parent noun is implied: "Granule pro štěňata" -> "Pro štěňata"."""
    label = _short_child(sp, label)
    head = short_name(sp, parent).split(",")[0].split(" a ")[0]
    if label.lower().startswith(head.lower() + " ") and len(label) > len(head) + 1:
        rest = label[len(head) + 1:]
        return rest[0].upper() + rest[1:]
    return label


def _thumbnail(items):
    """The product most shops currently sell (with a picture) represents a category better than the alphabetically first."""
    best = max((v for v in items if v.get("fresh") and v.get("img")),
               key=lambda v: (sum(1 for o in v.get("offers", []) if o.get("eligible")), v.get("title", "")), default=None)
    return best["img"] if best else ""


def category_navigation(entries, heading, heading_id="categories-h"):
    if not entries:
        return ""
    cards = []
    for entry in entries:
        thumbnail = _thumbnail(entry["items"])
        art = (f'<img src="{esc(thumbnail)}" alt="" width="48" height="48" loading="lazy" decoding="async" referrerpolicy="no-referrer">' if thumbnail else
               f'<svg viewBox="0 0 32 32" aria-hidden="true"><use href="/img/ui/category-icons.svg#{esc(entry["icon"])}"/></svg>')
        subs = entry.get("subs") or []
        sub_html = ('<span class="category-subs">' + "".join(f'<a href="{esc(url)}">{esc(label)}</a>' for label, url in subs) + '</span>') if subs else ""
        cards.append(f'<li class="category-item"><a class="category-tile" href="{esc(entry["path"])}"><span class="category-art">{art}</span>'
                     f'<span class="category-copy"><span class="category-name">{esc(entry["title"])}</span>'
                     f'<span class="category-count">{len(entry["items"])} produktů</span></span></a>{sub_html}</li>')
    return (f'<nav class="category-browser" aria-labelledby="{esc(heading_id)}"><div class="section-heading"><h2 id="{esc(heading_id)}">{esc(heading)}</h2></div>'
            f'<ul class="category-grid">{"".join(cards)}</ul></nav>')


def intro(sp, category):
    return SPECIES_INTROS.get((sp, category)) or CATEGORY_INTROS[category]


def _price_word(h):
    return f"{h // 100:,}".replace(",", " ") + " Kč"


def facts(items):
    """Live catalogue facts for the page copy: counts, price range, most frequent brands. All from visible data."""
    fresh = [v for v in items if v.get("fresh") and v.get("min_h")]
    shops = {o.get("shop") for v in fresh for o in v.get("offers", []) if o.get("eligible") and o.get("shop")}
    brands = {}
    for v in fresh:
        if v.get("brand"):
            brands[v["brand"]] = brands.get(v["brand"], 0) + 1
    top = [b for b, _ in sorted(brands.items(), key=lambda x: (-x[1], x[0]))[:5]]
    prices = sorted(v["min_h"] for v in fresh)
    return {"count": len(items), "fresh": len(fresh), "shops": len(shops), "brands": top,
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
    return f"Potřeby pro {SP_DAT[sp]}: srovnání cen {_shops_word(f['shops'])}" if f.get("shops") else f"Potřeby pro {SP_DAT[sp]}: srovnání cen"


def description(sp, category=None, title=None, f=None):
    title = title or (category_title(sp, category) if category else HUB_H1[sp])
    lead = f"{title}: {f['fresh']} produktů {_shops_word(f['shops'])}" + (f" od {_price_word(f['min_h'])}" if f.get("min_h") else "") + ". " if f and f.get("fresh") else f"{title}: "
    if category in {"granule", "mokre-krmivo", "krmivo", "pamlsky"}:
        return lead + "Porovnejte ceny českých obchodů, velikosti balení a cenu za kilogram."
    return lead + "Porovnejte ceny a nabídky českých obchodů, ověřte dostupnost u prodejce."


def category_help(sp, category, items, children):
    """Page-1 copy below the products: live facts, how to choose, links to the sub-pages."""
    paragraphs = CATEGORY_GUIDE.get(category)
    if not paragraphs:
        return ""
    name = category_title(sp, category)
    animal = {"pes": "psa", "kocka": "kočku"}.get(sp, SP_DAT[sp])
    sub = [(x["label"], x["path"]) for x in children if x["parent"] == category]
    if category == "krmivo":
        sub = [(category_title(sp, k), f"/{SPECIES_SLUG[sp]}/{k}/") for k in ("granule", "mokre-krmivo")]
    if category in {"granule", "mokre-krmivo", "krmivo"}:
        sub.append(("Kalkulačka nákladů na krmení", "/kalkulacka-krmeni/"))
    fact = facts_sentence(name, facts(items))
    heading = f"Jak vybrat: {name[0].lower() + name[1:]}" if sp not in ("pes", "kocka") else f"Jak vybrat {short_name(sp, category).lower()} pro {animal}"
    return (f'<section class="category-help"><h2>{esc(heading)}</h2>'
            + (f'<p><strong>{esc(fact)}</strong></p>' if fact else "")
            + "".join(f"<p>{esc(t)}</p>" for t in paragraphs)
            + ('<ul>' + "".join(f'<li><a href="{esc(u)}">{esc(l)}</a></li>' for l, u in sub) + '</ul>' if sub else "")
            + '<p class="muted small">Pořadí produktů neovlivňuje provize. Ceny a dostupnost se mohou změnit, ověřte je v obchodě.</p></section>')


def hub_intro(sp):
    what = {"pes": "Granule, konzervy, pamlsky, hračky, pelíšky, obojky i postroje pro psy",
            "kocka": "Granule, kapsičky, stelivo, škrabadla, hračky i fontány pro kočky",
            "kone": "Uzdečky, sedla, deky, ohlávky, krmiva a péče o koně",
            "farma": "Krmiva, krmítka, napáječky, líhně a vybavení chovu drůbeže a hospodářských zvířat"}.get(sp, f"Krmivo a chovatelské potřeby pro {SP_DAT[sp]}")
    return f"{what} z českých e-shopů na jednom místě. Vyberte kategorii, porovnejte ceny obchodů a nakupte přímo u prodejce."


def hub_help(sp, lists):
    items = lists.get((sp, None), [])
    fact = facts_sentence(HUB_H1[sp], facts(items))
    base = f"/{SPECIES_SLUG[sp]}/"
    links = [(category_title(sp, c), f"{base}{c}/", len(lists[(sp, c)])) for c in CATEGORY_ORDER if (sp, c) in lists]
    if sp in {"pes", "kocka"}:
        animal = "psa" if sp == "pes" else "kočku"
        heading = f"Jak vybrat potřeby pro {animal}"
        body = ('<p>Začněte tím, co právě potřebujete: krmivo pro pravidelný nákup, hračku nebo vybavení na každý den. '
                'U krmiva porovnávejte stejnou recepturu a cenu za kilogram. U výbavy ověřte hlavně rozměry, materiál a konkrétní variantu.</p>'
                '<p>Nejnižší cena balení nemusí znamenat nejnižší cenu celého nákupu. Zkontrolujte dopravu, dostupnost a datum načtení nabídky. '
                'Oblíbené produkty si můžete uložit do nákupního seznamu pro příští návštěvu.</p>')
    else:
        heading = f"Potřeby pro {SP_DAT[sp]} podle kategorií"
        body = '<p>Nabídka pro tato zvířata je zatím menší. Zobrazujeme jen kategorie, ve kterých máme alespoň šest produktů s nabídkou obchodu.</p>'
    links_html = "".join(f'<li><a href="{esc(url)}">{esc(label)}</a> <span class="muted">({n})</span></li>' for label, url, n in links)
    extra = '<li><a href="/vybava/">Výbava pro nového mazlíčka</a></li><li><a href="/kalkulacka-krmeni/">Kalkulačka nákladů na krmení</a></li>' if sp in {"pes", "kocka"} else ""
    return (f'<section class="category-help"><h2>{esc(heading)}</h2>' + (f'<p><strong>{esc(fact)}</strong></p>' if fact else "")
            + body + f'<ul class="category-help-links">{links_html}{extra}</ul></section>')
