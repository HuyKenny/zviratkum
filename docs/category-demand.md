# Kategorie podle české vyhledávací poptávky

## Výchozí stav a zdroje

K 6. 12. 2026 před tímto rozšířením produkční sestavení zveřejňovalo 133 podkategorií, 80 rodičovských kategorií a 8 rozcestníků podle zvířete. Definováno bylo 139 podkategorií. Plošné snížení požadavku na počet produktů by tedy většinu chybějících záměrů nevyřešilo.

Výzkum použil Ahrefs pro Českou republiku: obsahovou mezeru vůči superzoo.cz, zoohit.cz a zvireci-potreby.cz, tematické Matching terms a cílené Keyword overview. U definic v `data/categories/demand-*.json` je uložen přesný naměřený dotaz, jeho odhad měsíční hledanosti a datum ověření. Chybějící hodnota není nula. Hledanosti podobných dotazů ani nadřazených a podřazených kategorií se nesčítají jako unikátní potenciální návštěvnost.

Obsahová mezera v Ahrefs je mezera v pozicích sledovaných domén. Sama o sobě nedokazuje, že na webu chybí URL. Z výběru jsme vyřadili nerelevantní navigační dotazy, duplicitní slovní varianty a informační dotazy, pro které není vhodným výsledkem produktový výpis. Nové stránky mají konečný seznam pravidel, nikoli libovolné kombinace filtrů.

Strukturu nabídky jsme kontrolovali také na stránkách partnerů:

- [Super zoo: potřeby pro psy](https://www.superzoo.cz/psi/)
- [Zoohit: klece pro králíky a související navigace](https://www.zoohit.cz/shop/hlodavci/klece_ohradky/pro_kraliky)
- [Zvířecí potřeby: chladicí podložky pro psy](https://www.zvireci-potreby.cz/chladici-podlozky-pro-psy/)

## Co rozhoduje o zveřejnění

Každý nový záměr musí mít příslušného rodiče, nejméně šest produktů s aktuální nabídkou, odlišnou sadu produktů a připravený nákupní obsah. Původní URL mají při shodě produktových sad přednost před novými definicemi. Kategorie se připojí k rodiči, rozcestníku a sitemapě až po splnění podmínek.

Při zařazování používáme kanonickou značku, doložené strukturované údaje a výslovný název výrobku. Více podmínek musí platit v jednom důvěryhodném názvu, nelze je poskládat z nesouvisejících názvů různých obchodů. Bezobilovost, hypoalergenní označení, materiál ani určení nedovozujeme z neúplného popisu nebo jiné receptury stejné značky.

Obsahové profily v `data/category-content/` obsahují konkrétní kritéria výběru a odpovědi na nákupní otázky. Rozšíření z 7. 12. 2026 doplňuje tematické oddíly a samostatné texty značek a řad krmiv. Každá stránka zároveň uvádí své skutečné produkty, nabídky a ceny. Kopie popisů konkurentů se nepoužívají. Podrobnosti a přehled pokrytí texty popisuje `category-content.md`.

Delší seznam podkategorií zobrazuje osm kompaktních dlaždic a zbytek v rozbalovací skupině. Značky a řady mají samostatnou abecedně řazenou skupinu. Všechny odkazy jsou už v HTML a fungují bez JavaScriptu.

## Průběžný přehled pokrytí

Každé produkční sestavení vytvoří aktuální výstupy:

- [CSV pro tabulkový editor](https://zviratkum.cz/data/category-demand.csv)
- [Podrobný strojový přehled](https://zviratkum.cz/data/category-coverage.json)
- [Publikované kategorie](https://zviratkum.cz/kategorie/)

CSV zahrnuje i dosud nezveřejněné kandidátní URL a jasně rozlišuje jejich stav. Počty popisují katalog vybraný pro toto sestavení. Nulový počet proto není tvrzení, že podobné zboží nemá žádný partner. Důvodem může být zařazení, chybějící doložený parametr, nedostatek aktuálních nabídek nebo výběr katalogu.

| Stav | Význam |
| --- | --- |
| `published` | Kategorie je v tomto sestavení zveřejněna. |
| `parent_not_published` | Nadřazená kategorie nemá dostatek aktuálních nabídek. |
| `no_matches` | V používaném katalogu není doložená shoda s pravidlem. |
| `below_minimum` | Shody existují, ale aktuálních produktů je méně než šest. |
| `same_as_parent` | Samostatná URL by opakovala celou nabídku rodiče. |
| `duplicate` | Stejnou sadu už zastupuje jiná podkategorie uvedená v přehledu. |

## Technické hranice

Původní adresa `/teraristika/cestovani/` při nedostatečném počtu aktuálních produktů dočasně přesměruje stavem 302 na živý teraristický rozcestník. Jakmile kategorie znovu splní minimum, sestavení přesměrování odstraní a obnoví její stránku. Pravidlo nesnižuje publikační minimum a nevytváří prázdnou kategorii.

Limity zůstávají 17 000 produktů, 19 500 výstupních souborů a 700 000 000 bajtů. Změna nepřidává placenou službu ani nový backend. Výběr katalogu používá stávající rezervu pro pokrytí menších kategorií. Publikaci nadále blokují kontroly úniků tajných údajů, affiliate odkazů, rozpočtu sestavení a prohlížečové testy.

Větší počet užitečných kategorií rozšiřuje pokrytí nákupních záměrů. Sám o sobě není příslibem konkrétních pozic, návštěvnosti nebo affiliate tržeb.
