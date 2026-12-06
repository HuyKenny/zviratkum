# Obsah kategorií a nákupní průvodci

Aktualizace: 7. 12. 2026.

## Problém a rozsah změny

Původních 266 obsahových profilů mělo převážně stručný úvod, tři krátká kritéria a dvě otázky. Medián autorského textu byl přibližně 100 slov. Časté obecné výzvy ke kontrole parametrů nevysvětlovaly dostatečně, jak se varianty liší a proč na rozdílu záleží.

Rozšíření pokrývá všechny původní profily pro osm skupin zvířat a přidává 56 samostatných profilů značek a řad krmiv. Celkem je připraveno 322 profilů s mediánem 323 slov podle níže popsané metriky. Rozsah je 257 až 558 slov podle šíře tématu. Kontrola celého souboru nenašla doslovně shodné tematické odstavce. Nemění se pravidla publikace kategorií, jejich URL ani minimální počet aktuálních produktů.

## Co čtenář uvidí

- Nad produkty je krátký konkrétní úvod, nejvýše 320 znaků. Navigace zůstává kompaktní a statistické bloky se nevracejí.
- Pod produktovým výpisem je úvod do výběru, tři hlavní rozhodovací kritéria, tematické oddíly a zodpovězené otázky.
- Srovnávací tabulka se používá tam, kde pomůže rozlišit varianty nebo způsoby porovnání. Na mobilu se řádky skládají do přehledných bloků se zachovanými popisky.
- Doporučení odlišují účel výrobku, rozměry, materiál, kompatibilitu, údržbu a náklady podle daného tématu. Nejde o zaměňování názvů zvířat v jednom odstavci.
- Odkazy na podklady a datum kontroly jsou uvedené u průvodce. Související interní odkazy se zobrazí jen pro skutečně publikované cíle.

Celý průvodce je součástí HTML první stránky kategorie. Další stránky stránkování jej neopakují. Otázky používají nativní rozbalovací prvky a obsah funguje i bez JavaScriptu. Nevkládáme nepodložené FAQ rich-result schéma.

## Redakční zásady

Texty jsou vlastní nákupní vysvětlení, nikoli převzaté popisy partnerů. Názvy kategorií a přirozené související výrazy se používají v kontextu skutečných rozhodnutí zákazníka. Odstavce se nenatahují opakováním klíčových slov.

Primární podklady zahrnují návody výrobců a materiály FEDIAF, Cats Protection, RSPCA, British Horse Society, OATA a dalších oborových organizací. Konkrétní modelové vlastnosti se nepřenášejí na celou kategorii. Marketingový přívlastek není doklad vhodnosti pro každé zvíře.

Obsah neuvádí smyšlené testování výrobků ani veterinární revizi. Neurčuje univerzální zdravotní diagnózy, léčebné dávky nebo podmínky chovu pro všechny druhy. U krmiv odděluje kompletní a doplňkové použití, složení a skutečné náklady. U techniky vysvětluje jednotlivé veličiny a kontrolu kompatibility.

Délka se řídí tématem. Široký přehled potřebuje jiné vysvětlení než úzká kategorie náhradního dílu. Počet slov používáme k auditu rozsahu, nikoli jako SEO limit. [Google výslovně neuvádí preferovaný počet slov](https://developers.google.com/search/docs/fundamentals/creating-helpful-content). Samotné rozšíření textů nezaručuje předstižení konkurence.

## Formát a ověření

Obsah je v `data/category-content.json` a tematických souborech `data/category-content/`. Verze 2 vyžaduje krátký `lead`, plný `intro`, tři `criteria`, dva až šest tematických `sections` a tři až pět `questions`. Volitelný `comparison` musí mít platné sloupce a stejně široké řádky.

Textová pole se při renderování escapují. Podklady vyžadují HTTPS a interní cesty procházejí validací. Fragmenty nesmějí tiše přepisovat jiné profily nebo mapování. Chybějící profil publikované kategorie zastaví sestavení.

Každý build vytvoří [přehled textů kategorií v CSV](https://zviratkum.cz/data/category-texts.csv). Obsahuje pouze veřejné informace: URL, kanonickou URL, název kategorie, obsahový profil, počet slov průvodce, délku krátkého úvodu, počet oddílů, otázek, tabulek, podkladů a datum kontroly. Počet slov zahrnuje nadpisy oddílů, kritéria, tabulky a otázky s odpověďmi; nezahrnuje opakované rozhraní, produkty a seznam zdrojů.

Výstupní počty odpovídají právě publikovanému katalogu. Některé formátové kategorie krmiv mají kvůli shodě produktů kanonickou adresu rodiče; export tuto odlišnost zachovává. Počet řádků tedy není automaticky počet samostatně indexovatelných záměrů.

Regresní kontroly ověřují pokrytí všech záměrů, druhovou správnost vybraných témat, strukturu rozšířeného obsahu, escapování a včasné odmítnutí neúplných záznamů. Prohlížečový průchod kontroluje krátký úvod, umístění průvodce za produkty, otázky bez JavaScriptu a čitelnost srovnávací tabulky na mobilu.

Sestavení nadále používá existující katalog a původní bezplatnou architekturu. Změna nezvyšuje importní rozpočty, počet vybraných produktů ani limity souborů a velikosti webu.
