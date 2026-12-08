# Zdroje a podmínky poštovného

Datum kontroly: **6. 12. 2026** (`2026-12-06`). Tento dokument zachycuje veřejné podmínky obchodů použité pro
`shipping` v [data/shops.json](../data/shops.json). Ceny se mohou změnit; datum kontroly není zárukou budoucí platnosti.
Odkazy v tabulce vedou přímo na oficiální zdroje, ze kterých lze kontrolu zopakovat.

## Rozsah ověření

- **22 obchodů má číselnou veřejnou sazbu**, včetně výslovně bezplatného doručení Fionshopu. Uvedené minimum může mít
  podmínku hmotnosti, hodnoty objednávky, dopravce nebo dostupnosti služby; nejde o stejný tarif pro všechny výrobky.
- **Svět chovatelů má doloženou jen podmínku dopravy zdarma.** Placená základní sazba zůstává neznámá.
- **ROSSMANN a Magnum Dog Food nemají doloženou maloobchodní sazbu.** Chybějící cena není nula.
- **Vaše-krmivo.cz má rozporné oficiální ceníky.** Do automatického výpočtu se žádná z konfliktních cen nepřebírá.

## Jak číst cenu „od“

Jde o orientační poštovné za běžnou zásilku do České republiky při platbě předem. Srovnáváme veřejně dostupnou přepravu
na adresu, do boxu nebo do výdejního místa. Bezplatný odběr na vlastní prodejně, pouze místní rozvoz, velkoobchodní tarify,
členské a aplikační výhody ani krátkodobé kupony nesnižují toto veřejné minimum. Příplatek za dobírku není započítán.

Čistá hmotnost výrobku není hmotnost balíku. Limit 15 kg zahrnuje i obal, proto výrobek o 15 kg nemůže automaticky dostat
sazbu určenou pro balík do 15 kg. Výpočet na známé horní hranici vyřadí nižší pásmo a použije další doloženou možnost;
pokud taková možnost chybí, zobrazí ověření v obchodě. U neznámé hmotnosti může zobrazit pouze cenu „od“ s podmínkami.
Chybějící hmotnostní limit znamená **nezjištěný limit, nikoliv neomezenou přepravu**. Rozměry, celková hmotnost obalu,
počet balíků a dostupnost konkrétního boxu mohou cenu změnit.

„Od 999 Kč zdarma“ a „nad 999 Kč zdarma“ mají odlišný význam. První podmínka zahrnuje přesně 999 Kč, druhá ne.
V datech odpovídají `freeFromH` a volitelnému `freeAbove: true`. Peněžní hodnoty jsou celé haléře a `minGoodsH` /
`maxGoodsH` vymezují včetně obou hranic použití konkrétní sazby. Množství a hodnotová pásma se nemají nahrazovat jediným
nejnižším číslem za obchod.

Poštovné nemá bez znalosti skutečného košíku měnit pořadí podle konečné zaplacené ceny. Orientační sazba se nepřičítá
k ceně zboží jako potvrzený celkový náklad a není podkladem pro označení „nejlevnější nákup včetně dopravy“.

## Přehled všech 29 obchodů

Částky jsou v Kč. „Nezjištěno“ u limitu neznamená neomezenou hmotnost. Uvedené hranice zdarma platí jen pro uvedené
služby a jejich další podmínky. Cenu pro zvláštní nebo rozdělenou zásilku vždy určuje obchod.

| Obchod a oficiální zdroj | Běžné poštovné od | Služba a doložený limit balíku | Doprava zdarma a podstatné podmínky |
|---|---:|---|---|
| [SUPERZOO](https://www.superzoo.cz/doprava-a-platba/) | 69 | Zásilkovna výdejní místo / Z-Box; limit nezjištěn. | Nad 1 500. Akvária a terária mají jiný ceník. Samostatné objednávky se posuzují jednotlivě. |
| [Reedog](https://www.reedog.cz/Stranky/Doprava-a-platba) | 49 | GLS výdejní místo nebo box do 20 kg. | Banner zmiňuje 5 000, ale dopravce a výjimky nejsou doložené, proto se obecná hranice zdarma neuplatňuje. |
| [ROSSMANN](https://www.rossmann.cz/obsah/soukromi-a-podminky/vseobecne-obchodni-podminky-e-shop) | Neověřeno | Cena podle objednávkového formuláře. | Ve veřejně dohledaných oficiálních podkladech není konkrétní sazba ani hranice zdarma. |
| [Lidl](https://www.lidl.cz/c/doprava/s10004552) | 49 | PPL Parcelbox; hmotnostní limit nezjištěn. | Nad 1 300. Parcelshop 69, adresa 99. Těžké a rozměrné zboží může mít příplatek. Podklad je indexovaná oficiální stránka. |
| [Dr.Max](https://www.drmax.cz/zasilkovna) | 59 | Konkrétní standardní sazba Zásilkovny do 15 kg včetně obalu. | Veřejně od 1 500 podle obecného ceníku. Členských 499 se nepoužívá. Rozpětí cen jiných služeb není doložený konkrétní tarif. |
| [Zvířecí-potřeby.cz](https://www.zvireci-potreby.cz/doprava-a-platba/) | 59 | GLS výdejní místa / boxy do 20 kg. | Od 1 899 jen vybrané služby. Balíkovna na adresu zdarma do 30 kg; těžší nákup do 49 kg nad 1 899 za 99, ne zdarma. |
| [Dobroty do misky](https://www.dobrotydomisky.cz/cms/4457-doprava-a-platba) | 65 | GLS výdejní místo do 10 kg; Balíkovna 70 do 15 kg. | Výdej od 1 449 zdarma. Balíkovna na adresu do 20 kg za 115, zdarma od 2 099. Poštovné se může účtovat za každý balík. |
| [Vaše-krmivo.cz](https://www.vase-krmivo.cz/cena-dopravy) | Rozpor | Hlavní ceník má Balíkovnu 65, dílčí ceník 59. | Rozpor je i u Zásilkovny a jejích hranic zdarma. Automatická cena zůstává neznámá. |
| [Dobrá-miska.cz](https://www.dobra-miska.cz/dodaci-podminky) | 75 | Balíkovna do 13 kg nebo Zásilkovna do 5 kg. | Výdej zdarma nad 1 490. Pro 15kg výrobek je doložené DPD výdejní místo 85 do 17 kg. Adresa má jinou hranici zdarma. |
| [Jofi krmiva](https://www.jofikrmiva.cz/doprava-a-platba) | 59 | WE:DO výdej, limit nezjištěn; Zásilkovna do 5 kg. | Použity konkrétní tarify: nad 1 200, DPD kurýr nad 1 500. Obecný nadpis 850 je s nimi v rozporu. |
| [Svět chovatelů](https://www.svetchovatelu.cz/doprava-a-platba) | Základ neověřen | PPL, doložená bezplatná přeprava do 30 kg. | Nad 1 299 zdarma pro běžné zboží. Výjimky pro křehké a nadrozměrné zboží; pod hranicí se placená částka neodhaduje. |
| [Krmeni.cz](https://krmeni.cz/doprava-a-platby) | 79 | DPD nebo PPL; číselné limity nezjištěny. | Od 999 zdarma. Dobírka má samostatný příplatek. |
| [Baron.cz](https://www.baron.cz/doprava-a-platba/) | 69 | PPL výdejní místo / box; limit nezjištěn. | Výdej zdarma od 1 500. Adresa nad tímto limitem pouze zlevňuje, není zdarma; nad 20 kg má příplatky. Mražené zboží má vlastní dopravu. |
| [Akinu](https://www.akinu.cz/o-nakupu/moznosti-platby-a-dopravy/) | 69 | PPL výdejní místo / Alzabox do 10 kg. | Nad 999 zdarma jen do 30 kg celkové hmotnosti. Vyšší hmotnosti mají vlastní sazby; 15kg výrobek potřebuje vyšší pásmo než limit 15 kg. |
| [Líhně.cz](https://www.lihne.cz/jak-nakupovat/) | 69 | Zásilkovna do 5 kg; PPL výdej 70 do 30 kg. | Obecná hodnotová hranice zdarma nedoložena. Zvýhodnění líhní a místní rozvoz se nepřenášejí na běžné krmivo. Pytle 20/25 kg se posílají jednotlivě. |
| [Bezednámiska.cz](https://www.bezednamiska.cz/dopravy-a-platby/) | 49 | GLS výdej do 20 kg nebo Zásilkovna do 15 kg. | Nad 990 zdarma. Přesná částka 990 není v textu jednoznačná, použitá je ostrá hranice. Při dělení je zdarma jen první balík. |
| [Brit](https://brit.pet/cz/pages/moznosti-doruceni) | 39 | GLS na adresu do 31 kg nebo výdejní služby s vlastními limity. | Nad 999 zdarma podle detailu ceníku. Hlavička říká „od“; konzervativně se používá „nad“. Při dělení je zdarma jen první balík. |
| [Yoggies](https://yoggies.cz/policies/shipping-policy) | 75 | PPL výdejní místo do 30 kg pro běžné nemražené zboží. | Nad 1 500 zdarma. Mražené výrobky mají zvláštní obal a další poplatky; běžný tarif se na ně automaticky nepoužije. |
| [Magnum Dog Food](https://www.magnumdogfood.cz/obchodni-podminky/) | Neověřeno | Maloobchodní sazba není doložená. | Veřejné velkoobchodní podmínky Tenesco nejsou důkazem ceny pro běžného zákazníka. |
| [Granule Bardog](https://www.granulebardog.cz/doprava-a-platba) | 48 | GLS výdej / box do 9 kg; PPL výdej 69 do 14 kg. | Nad 3 000 zdarma. Pro 15kg výrobek zbývá doložená adresa GLS od 98, její hmotnostní limit ale nebyl zveřejněn. |
| [RufRuf](https://www.rufruf.cz/s/doprava-a-platba) | 59 | DPD Pickup do 5 kg; nad 5 kg do 18 kg za 89. | Nad 2 000 zdarma. Zásilkovna i doprava na adresu mají vlastní tarify; adresní hmotnostní limity nezjištěny. |
| [RawBark](https://rawbark.cz/) | 49 | Dolní mez rozpětí 49 až 155 pro PPL/DPD výdejní místo podle hmotnosti. | Od 2 500 zdarma. Přesná hmotnostní pásma nejsou zveřejněná, proto 49 není pevná cena konkrétního výrobku. |
| [Cleverhorse](https://www.cleverhorse.cz/Dopravne-od-0-Kc-a8_0.htm) | 79 | Zásilkovna do 13 kg, součet stran nejvýše 120 cm. | Nad 2 490 zdarma při platbě předem pro Zásilkovnu do 13 kg nebo PPL na adresu do 27 kg. PPL výdej 89 do 20 kg nemá doloženou bezplatnou hranici. |
| [Fionshop](https://www.fionshop.cz/policies/shipping-policy) | 0 | Doručení na adresu v ČR, dopravce vybírá obchod. | Výslovně zdarma na veškeré zboží při platbě předem. Dobírka není dostupná; číselný hmotnostní limit není uveden. |
| [Zoohit.cz](https://www.zoohit.cz/info/about/shippingcosts) | 49; 39 od nákupu 599 | Balíkovna výdej / box do 15 kg. Minimální objednávka 299. | Od 799 zdarma podle obchodních podmínek u vybraných služeb. Výslovná volba PPL na adresu zůstává placená. Další balíky mohou mít příplatek. |
| [BENU.cz](https://www.benu.cz/doprava-a-platba) | 49 | Zásilkovna výdejní místo; limit nezjištěn. | Zásilkovna výdej a Balíkovna na adresu nad 999 zdarma; Balíkovna má limit 5 kg. Limit se posuzuje po slevách, ostatní služby zůstávají placené. |
| [Všepropejska.cz](https://www.vsepropejska.cz/doprava-a-platba/) | 75 | Zásilkovna výdejní místo; limit nezjištěn. Balíkovna výdej 89, adresa 109–119. Ověřeno 8. 12. 2026. | Hranice zdarma není zveřejněná (obchod ji nemá zapnutou). Dobírka +49. |
| [CricksyDog](https://cricksydog.cz/platebni-a-dodaci-podminky/) | 99 | Výdejní místa, boxy i adresa za stejnou cenu (GLS, DPD, Zásilkovna); limit nezjištěn. Ověřeno 8. 12. 2026. | Zdarma 1 100: stránka dopravy píše „od“, patička „nad“ → použita přísnější „nad“. |
| [Fera24.cz](https://fera24.cz/cena-dopravy.html) | 65 až 105 podle hodnoty | Kurýr One by Allegro na adresu; do 298 Kč 105, 299–598 Kč 89, 599–848 Kč 65. Ověřeno 8. 12. 2026. | Nad 849 zdarma do 31 kg; těžší nákup ve více balících s příplatkem. Dobírka +40. |

## Rozpory a rozhodnutí o použití zdroje

**Dr.Max.** [Obecný ceník účinný od 1. 9. 2026](https://www.drmax.cz/obecne/doprava-a-platba) uvádí u běžných
dopravců rozpětí 19 až 99 Kč a u vlastních boxů 0 až 19 Kč. Neurčuje, pro jaký konkrétní veřejný tarif je spodní částka
dostupná. Proto se používá ověřená konkrétní sazba 59 Kč ze stránky Zásilkovny, nikoliv domnělé univerzální minimum 19 Kč.
Veřejná bezplatná hranice od 1 500 Kč pochází z obecného ceníku; výhoda od 499 Kč vyžaduje přihlášené členství.

**Vaše-krmivo.cz.** [Hlavní ceník](https://www.vase-krmivo.cz/cena-dopravy) uvádí Balíkovnu 65 Kč,
[poštovní podstránka](https://www.vase-krmivo.cz/doruceni-postou) 59 Kč.
[Podstránka Zásilkovny](https://www.vase-krmivo.cz/zasilkovna-vydejni-mista) uvádí 62/99 Kč oproti 65/89 Kč v hlavním
ceníku. U dopravy zdarma jsou navíc údaje 899 a 1 099 Kč. Stav `conflicting` a prázdné pole metod předcházejí výběru
libovolné příznivější hodnoty bez podkladu.

**Zoohit.** Tabulka dopravy používá slovní hranici „nad 799“, zatímco
[obchodní podmínky](https://www.zoohit.cz/legal/terms) stanovují zdarma od 799 Kč a předchozí pásmo do 798 Kč.
Použitá cenová pásma jsou 299 až 598,99 Kč, 599 až 798,99 Kč a od 799 Kč. U AlzaBoxu nad 15 kg a PPL výdeje je
31 kg jen obecný strop balíku z podmínek; konkrétní místo může mít nižší limit. Dělení zásilky může přidat 79 Kč
za další balík. Nejde proto o záruku bezplatného doručení libovolně těžkého nákupu.

**BENU, Brit a Bezednámiska.** U přesných hraničních částek 999, 999 a 990 Kč se formulace liší nebo chybí jednoznačné
zařazení rovnosti. Používá se konzervativní „nad“. BENU má další tvrzení na stránce
[Doprava zdarma](https://www.benu.cz/doprava-zdarma); Brit odděluje [platby a dobírku](https://brit.pet/cz/pages/moznosti-platby).
Sazbu doručení nelze zaměnit s příplatkem za způsob platby.

**Jofi a Cleverhorse.** Jofi má rozpor úvodních 850 Kč oproti tarifům konkrétních dopravců 1 200/1 500 Kč;
použity jsou konkrétní tarify. U Cleverhorse se hlavní nadpis, banner a informace u košíku shodují na 2 490 Kč,
ale jiná místa stále zmiňují 1 990 nebo 2 900 Kč. Používá se hlavní aktuální podmínka nad 2 490 Kč s platbou předem
a výslovnými hmotnostními omezeními. Nejednoznačné mezery mezi hmotnostními pásmy se nevyplňují odhadem.

**Lidl a čerstvost načtení.** Ceny 49/69/99 Kč pocházejí z oficiální stránky dostupné ve vyhledávacím indexu s načtením
přibližně dva měsíce před kontrolou. Přímé otevření ceníku při výzkumu selhalo. V poznámce je proto uveden tento slabší
způsob ověření. U Reedogu, Baronu a Zvířecích-potřeb měly starší vyhledávací úryvky jiné ceny než čerstvě otevřené stránky;
přednost dostaly čerstvě otevřené oficiální ceníky.

**Magnum a ROSSMANN.** Samotný produktový odkaz na
[možnosti doručení Magnum](https://www.magnumdogfood.cz/magnum-duck-bone-wrap:moznosti-dopravy/) neposkytl čitelný
maloobchodní ceník. ROSSMANN v podmínkách odkazuje na konkrétní objednávku. Ceny z cizích srovnávačů ani velkoobchodní
sazby nebyly náhradou za chybějící veřejnou spotřebitelskou cenu.

**RawBark a zvláštní zboží.** RawBark uvádí rozpětí i v informacích
[Jak to funguje](https://rawbark.cz/jak-to-funguje/); nelze z něj odvodit přesnou hmotnostní tabulku. U Baronu a Yoggies
se mražené nebo BARF výrobky neoceňují běžným tarifem. Například
[produktová stránka mraženého Yoggies](https://yoggies.cz/products/1kg-b-a-r-f-kureci-zaludky-syrove-maso-pro-psy-a-kocky?variant=51435740954964)
popisuje zvláštní požadavky na balení. U akvárií, terárií a dalšího křehkého nebo nadrozměrného zboží má přednost
konkrétní přepravní podmínka obchodu.

## Aktualizace dat

Při další kontrole znovu otevřít konkrétní oficiální ceník, zapsat datum a zachovat odlišení ceny zboží, dopravy,
platby a případných příplatků. Ověřit i cenu přesně na hranici zdarma a skutečný limit zvoleného dopravce.
Pokud si zdroje odporují nebo není známé použití tarifu, zaznamenat rozpor či chybějící údaj a neslibovat pevnou částku.
Nově doloženou cenu přenést do `data/shops.json` společně s podmínkami a aktualizovat tento přehled.

Neověřené minimum, členství, osobní odběr či chybějící hodnotu nikdy nenahrazovat nulou. Výjimkou je výslovná nabídka
bezplatné veřejné přepravy, doložená například [dopravními podmínkami Fionshopu](https://www.fionshop.cz/policies/shipping-policy)
a [jeho obchodními podmínkami](https://www.fionshop.cz/policies/terms-of-service).
