# Data quality

## Levels

- **Product line** – brand + title without sizes. Used only to link "other pack sizes"; never to compare prices.
- **Exact variant** (one page) – key: valid GTIN (check digit verified), else brand + MPN + pack size, else one shop's own item.
- **Offer** – one shop's price for the variant: price (haléře), currency CZK, availability, CJ click link, shop, fetch time,
  feed update time, stated shipping (feed value, unverified).

Never merged: a GTIN group whose offers state different sizes (split by size), different flavour/recipe/size/multipack
without GTIN, offers of different shops that only look alike.

## Units

`scripts/zv/units.py` (Python) and `static/assets/lib.js` (browser) share the formulas.

- g/kg → g, ml/l → ml, ks. `12 × 85 g` keeps count 12 and content 85 g (total 1 020 g).
- "10 l / 4,2 kg" keeps both as declared; litres are never converted to kilograms.
- Two different sizes in one title ("2 kg + 400 g zdarma") → unknown.
- Money is integer haléře, rounding half up. Unknown is `null` and shown as "neuvedeno", never 0.
- Size provenance is shown: "z názvu produktu" or "z údajů obchodu" (`unitPricingMeasure`).

## Feeding calculator

day = price ÷ pack grams × daily grams; 30 days = day × 30; year = day × 365; lasts = pack grams ÷ daily grams; plus whole
packs actually bought. The daily amount always comes from the user. Equal grams of different foods are not equal nutrition.

## Classification

Species, category, life stage and dog size come from the shop's category path (deepest segment first) and the title.
Food type (complete / complementary / treat) only when the text says so. Explicit veterinary diet wording is flagged,
excluded from the guide and gets a short note. Marketing terms such as "hypoallergenic" alone do not prove a veterinary diet.
This classifier is not a diagnosis or a complete safety filter. No health score of any kind.

## Freshness

An offer is "fresh" for 72 h after its fetch. Only fresh, in-stock offers count for "od … Kč", unit prices, list totals and
structured data (`AggregateOffer`). Pages whose offers are all stale stay reachable but are `noindex` and say so.

## Feature switches (`config/features.json`)

| Feature | State | Condition |
|---|---|---|
| Price history chart | on, shows a chart from 5 daily observations (empty state before) | real observations only, 180 days kept in the encrypted state |
| Similar products | on, only where category and attributes allow | same species/category; food also needs the same declared complete/complementary type, units, and known life stage/dog size. No nutritional equivalence claim |
| Compatible accessories | off | needs exact model data from manufacturers |
| Small packs | on, page appears only with real eligible offers | total pack weight at most 500 g, complete dog/cat food; ordinary paid packs, no claim of free samples or shipping included |
| Split basket (2 shops) | off | needs verified shipping per shop |

Shipping per shop is `null` in `data/shops.json` until verified (`{"priceH", "freeFromH", "maxWeightG", "verified"}`);
until then the list shows goods totals and "dopravu ověřte v obchodě" and never names a cheapest final purchase.

Editorial guides, breed profiles and equipment checklists are now core content. The registry `data/editorial.json` records
primary sources and review dates. Build-time linking includes only existing category URLs and actual matching products.
Editorial product cards are examples for comparison, never fabricated tests or a guarantee of suitability.

Browser tools re-evaluate offer timestamps. EAN lookup validates the check digit and shows all exact catalogue matches,
including ambiguous conflicting variants; it does not guess. Private notes are not public reviews and never generate ratings
or `AggregateRating` structured data.
