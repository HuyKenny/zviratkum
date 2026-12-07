# Poradna pro majitele psů a koček

Aktualizace 7. 12. 2026 přidává 24 původních článků k dosavadním čtyřem. Témata vycházejí z českých dat Ahrefs ověřených 7. 12. 2026 a následné rešerše primárních odborných podkladů. Články mají odlišný informační účel od produktových kategorií. Objem hledání nepředstavuje očekávanou návštěvnost.

## Obsah a zdroje

Nové dávky obsahu jsou v `data/editorial/*.json`. Původní `data/editorial.json` dál obsahuje čtyři dosavadní články, checklisty a profily plemen. Načítá je společně `scripts/zv/editorial.py`; duplicitní URL, identifikátory zdrojů, neznámé odkazy nebo neúplné tabulky zastaví build.

Každý nový článek obsahuje přímou odpověď, konkrétní postup, důležité rozdíly či běžné chyby, odpovědi na časté otázky a zdroje při příslušných oddílech. Rozsah odpovídá tématu. Autorství je uvedeno jako Redakce Zvířátkům. Žádné tvrzení o osobním testu, veterinárním schválení nebo zaručeném výsledku nebylo vytvořeno.

Výživa je popsaná jako obecná péče. Denní dávku, léčebnou dietu ani potřebu doplňků neurčujeme pro konkrétní zvíře. U chování jsou preferované postupné humánní postupy a rozlišení situací vyžadujících odbornou pomoc. U cestování nenahrazujeme návod konkrétního výrobce ani aktuální požadavky cílové země.

Data Ahrefs ani přístupové údaje nejsou součástí publikovaných článků. Uživatelé mají veřejné odborné odkazy a datum kontroly. Datum publikace nových textů je 7. 12. 2026, starším článkům se nevytváří zpětně smyšlená publikační historie.

## Přehled článků

| Hlavní dotaz | URL |
| --- | --- |
| jak naučit štěně čůrat venku | /poradna/jak-naucit-stene-curat-venku/ |
| jak naučit psa být sám | /poradna/jak-naucit-psa-byt-sam/ |
| štěně kouše | /poradna/stene-kouse/ |
| jak naučit psa chodit na vodítku | /poradna/jak-naucit-psa-na-voditku/ |
| jak naučit psa přivolání | /poradna/jak-naucit-psa-privolani/ |
| socializace štěněte | /poradna/socializace-stenete/ |
| jak zabavit psa doma | /poradna/jak-zabavit-psa-doma/ |
| jak často koupat psa | /poradna/jak-casto-koupat-psa/ |
| jak čistit psovi zuby | /poradna/jak-cistit-psovi-zuby/ |
| jak často krmit štěně | /poradna/jak-casto-krmit-stene/ |
| jak vybrat pelíšek pro psa | /poradna/jak-vybrat-pelisek-pro-psa/ |
| cestování se psem v autě | /poradna/cestovani-se-psem-v-aute/ |
| první dny kotěte doma | /poradna/prvni-dny-kotete-doma/ |
| jak naučit kočku na záchod | /poradna/jak-naucit-kocku-na-zachod/ |
| jak zabavit kočku | /poradna/jak-zabavit-kocku/ |
| jak seznámit kočky | /poradna/jak-seznamit-kocky/ |
| jak seznámit kočku se psem | /poradna/jak-seznamit-kocku-se-psem/ |
| kočka sama doma | /poradna/kocka-sama-doma/ |
| cestování s kočkou | /poradna/cestovani-s-kockou/ |
| fontána pro kočky | /poradna/fontana-pro-kocky/ |
| proč kočka mňouká v noci | /poradna/proc-kocka-mnouka-v-noci/ |
| jak krmit kotě | /poradna/jak-krmit-kote/ |
| jak často krmit kočku | /poradna/jak-casto-krmit-kocku/ |
| jak česat kočku | /poradna/jak-cesat-kocku/ |

## Objevitelnost a nákupní návaznost

Hlavní `/poradna/` ukazuje šest vstupních témat pro psy a šest pro kočky. Samostatné přehledy `/poradna/psi/` a `/poradna/kocky/` odkazují na všech 14 článků pro příslušný druh. Drobečková navigace a související čtení propojují celý obsah. Články i přehledy se publikují do sitemap s vlastními kanonickými URL a fungují bez JavaScriptu.

Každý článek má samostatný meta description, viditelný nadpis H1, obsah s kotvami a strukturovaná data Article. Srovnávací tabulky se na mobilu skládají do označených bloků bez horizontálního posouvání. Nedeklarujeme FAQ rich results ani hodnocení, která na stránce nejsou.

## Úvodní obrázky a nejnovější články

Všech 28 článků má vlastní tematický obrázek v `static/img/editorial/`. Nových 24 obrázků vzniklo vestavěným nástrojem Imagegen; jsou označené jako ilustrace vytvořené s pomocí AI. Původní čtyři obrázky zůstávají zachované. Prompty a parametry nových souborů jsou v `docs/article-covers.json`.

Každý obrázek má hlavní variantu WebP 1200 × 800 a menší 600 × 400 pro náhledy. HTML používá `srcset`, `sizes`, skutečné rozměry a popisný alternativní text. Úvodní obrázek článku má vysokou prioritu načtení, karty používají odložené načítání. Stejný obrázek je na detailu, v přehledech, souvisejícím čtení a metadatech pro sdílení. Chybějící obrázek nebo soubor zastaví sestavení.

Homepage zobrazuje tři nejnovější články ze sloučeného obsahu. Rozhoduje skutečné `published` sestupně, při shodě data stabilně URL článku. Datum úpravy nemění pořadí novinek. Starší texty bez doloženého data publikace jsou za datovanými články; nevytváří se jim smyšlené datum. Další publikovaný článek se do výběru dostane při běžném sestavení bez ruční úpravy homepage.

Odkazy do katalogu preferují skutečně zveřejněnou podkategorii, jinak použijí dostupnou nadřazenou kategorii. Ukázky produktů mají nejvýše tři položky a vybírají se pouze z aktuálních nabídek pro správný druh zvířete. Automatický výběr krmiv a veterinárních diet zůstává vypnutý. U fontán se odlišuje samotný výrobek od náhradních filtrů a čerpadel. Provize neovlivňuje pořadí příkladů.

## Provoz a kontrola

Přibyly pouze statické stránky a přehledy. Importy produktů, rozpočty API, limity Cloudflare, databáze a placené služby se nemění. Obsah nevyžaduje novou službu ani balíček.

Kontroly pokrývají slučování souborů, skutečné zdroje a křížové odkazy, zveřejněné cíle kategorií, relevanci produktů, publikační data a strukturovaná data. Prohlížečový gate načítá seznam článků stejným loaderem jako produkce a prověřuje všechny stránky ve čtyřech šířkách. Navíc prochází přehledy a článek pro každý druh bez JavaScriptu, včetně mobilní tabulky. Před nasazením dál běží kontrola tajných údajů.
