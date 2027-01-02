# Data quality

## Levels

- **Product line** – brand + title without sizes. Used only to link "other pack sizes"; never to compare prices.
- **Exact variant** (one page) – key: valid GTIN (check digit verified), else brand + MPN + pack size, else one shop's own item.
- **Offer** – one shop's price for the variant: price (haléře), currency CZK, availability, CJ click link, shop, fetch time,
  feed update time, stated shipping (raw feed value, unverified). Displayed indicative postage instead uses the separately
  sourced shop tariff registry described below; a raw feed value is not a verified final shipping quote.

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
| Deal verdict ("Má smysl čekat?", homepage "Dnes se vyplatí") | on, needs 30 days of our own history | `scripts/zv/pricestats.py`: usual = median of the last 90 days, days under half the 180-day median dropped; homepage only `kup` with a saving of 10 %+, in stock, with an image, max 2 per category, at least 4 or nothing. Visible text only, never structured data |
| Similar products | on, only where category and attributes allow | same species/category; food also needs the same declared complete/complementary type, units, and known life stage/dog size. No nutritional equivalence claim |
| Compatible accessories | off | needs exact model data from manufacturers |
| Small packs | on, page appears only with real eligible offers | total pack weight at most 500 g, complete dog/cat food; ordinary paid packs, no claim of free samples or shipping included |
| Split basket (2 shops) | off | needs reliable whole-basket shipping, including packing, parcel count and surcharges; indicative shop tariffs are insufficient |

## Shipping

`data/shops.json` now stores separately sourced shipping conditions for all 26 shops, checked on `2026-12-06`.
There are 22 shops with numeric public base prices, including Fionshop's explicit free delivery. Svět chovatelů has only
a verified free-shipping threshold; its paid base price is `null`. ROSSMANN and Magnum have no verified retail tariff.
Vaše-krmivo.cz is `conflicting`, with no automatic price because its official pages disagree. See the complete table,
official sources and unresolved conditions in [shipping-sources.md](shipping-sources.md).

A shipping record contains `verified`, `sourceUrl`, optional `sourceUrls`, a public explanation and a `methods` array.
Each method can specify `priceH`, `freeFromH`, `freeAbove`, `minGoodsH`, `maxGoodsH`, `minWeightG`, `maxWeightG`,
its label and conditions. Monetary values are integer haléře; weights are grams. Goods-value bands are inclusive.
`freeAbove: true` means strictly above the threshold; otherwise the threshold includes equality. `minOrderH` represents
a merchant's known minimum order, such as Zoohit's 299 Kč. Documented special-goods exclusions and weight surcharges
must be considered before selecting a tariff. No unknown value is converted into zero.

Product weight is net content, whereas published carrier limits cover the parcel and its packaging. The quote excludes
a known lower weight band at its upper boundary and uses a documented larger-band alternative if available. A missing
maximum is unknown, not unlimited. A 15 kg food bag therefore cannot automatically use a service capped at 15 kg.
Unknown size, box availability, frozen or fragile goods, separate parcels and basket-specific conditions can invalidate
the displayed lower bound. Free-shipping promotions, memberships, own-store collection and local-only delivery are not
treated as generally available postage. Prices assume prepaid delivery and exclude cash-on-delivery fees.

Python (`scripts/zv/shipping.py`) and browser (`static/assets/lib.js`) return an indicative `fromH`, never a guaranteed
delivered total from these tariffs. Product and shop pages expose the source, review date and conditions. The shopping
list shows goods totals separately from an indicative sum including postage (`totalFromH`). That estimate does not
establish a cheapest final purchase or enable split-basket optimisation.
When no applicable tariff is documented, the visitor is directed to verify the price with the merchant.

Editorial guides, breed profiles and equipment checklists are now core content. The registry `data/editorial.json` records
primary sources and review dates. Build-time linking includes only existing category URLs and actual matching products.
Editorial product cards are examples for comparison, never fabricated tests or a guarantee of suitability.

Browser tools re-evaluate offer timestamps. EAN lookup validates the check digit and shows all exact catalogue matches,
including ambiguous conflicting variants; it does not guess. Private notes are not public reviews and never generate ratings
or `AggregateRating` structured data.
