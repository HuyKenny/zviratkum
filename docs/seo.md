# SEO: technical and on-page rules (7–8 December 2026)

## Sitemaps and lastmod
- `sitemap.xml` is a sitemap index: `sitemap-listings.xml` (species hubs, categories, subcategories, brand pages),
  `sitemap-content.xml` (guides, tools, info pages) and `sitemap-products-N.xml` (5,000 products each).
  Search Console then reports indexing per type.
- `<lastmod>` is the day the page *content* last changed, not the build date. Fingerprints live in the encrypted
  state (`lastmod: {path: [fingerprint, date]}`): products = title, image and current offer prices; listings = heading,
  lead and the products on the page; other pages = HTML without build time, asset version and digits.
- `scripts/indexnow.py` submits only URLs whose lastmod is today (`data/state/indexnow.json`, never published),
  listings first, at most 10,000 per run.

## Stable product URLs
- The 17,000-product cap prefers products that were published in the previous build (`live` in `catalog._rank`,
  right after the number of shops), so the indexed set does not churn daily.
- A product that leaves the catalogue gets `301` to its category (or hub / home if that is gone) through `_redirects`;
  the newest 1,900 are kept (Workers static assets allow 2,000 static redirects in total). State: `published`, `retired`.

## Titles, descriptions, headings
- Product title: `{name}: cena od X Kč` + `(N obchodů)` or `| Zvířátkům` only while ≤ 65 chars; the name is cut at a
  word boundary, never the price. Description ≤ 155 chars of whole sentences (`zv/seo.py`).
- Category titles use the searched phrase where it differs from the H1 (`listings.SEO_TITLES`, Marketing Miner CZ
  volumes in the comment). Hub titles = the hub H1. Listing descriptions add the top brands when they fit.
- Home: title "Chovatelské potřeby a krmivo: srovnání cen …", H1 "Srovnání cen chovatelských potřeb".

## Structured data
- Product + AggregateOffer (low/high price, count, InStock, NewCondition), description without markup, gtin8/12/13/14
  by real length, brand, size, image. Per-offer `Offer` lists were dropped (≈ 3–5 kB per page, no extra rich result).
- Listings: BreadcrumbList + ItemList of the page's products. Home: Organization + WebSite (no SearchAction: /hledat/ is
  noindex and blocked in robots.txt). No FAQPage (Google shows it only for government/health sites).

## Crawl and links
- Listing HTML links only indexable products (with a current offer); client filters still use the full JSON list.
- Product brand links to the most specific reviewed brand page; category pages show the 12 most searched brands as
  visible links on desktop (folded on phones, all brands in "Všechny značky a řady").
- First listing row loads eagerly (first card `fetchpriority=high`) for LCP; `/img/*` cached for a week.
- `/pruvodce/` and `/kalkulacka-krmeni/` carry server-rendered explanations, so they are not empty without JavaScript.
- Trailing slash: static assets answer 307 for URLs without it; every internal link ends with `/` (tested).

## Round 2 (8 December 2026)
- **Public URLs** (`zv/urls.py`): listings whose internal path did not read like the search phrase are published under
  a new URL (`/kocky/skrabadla/`, `/kocky/toalety/`, `/akvaristika/dekorace-do-akvaria/`, `/teraristika/teraria/` …).
  Internal keys, content profiles and state keep the internal path; `Out.write` rewrites every output file, the old URLs
  answer 301 (`_redirects`: exact rules first, then `strana/*` and moved-parent splats; a rule only when its target exists).
- **Dry food stays dry**: a pouch, pâté or can in a shop's "Granule" branch is wet food (`taxonomy.WET_TITLE`) unless the
  name is a dry bag. "od X Kč" in titles and descriptions ignores samples and dry-food packs under 500 g
  (`listings.is_sample`) while anything else is on offer.
- **Product pages**: an own lead from measured data (`seo.product_summary`: shops, price range, cheapest shop, unit price,
  a better-value pack, recorded low) is the visible summary, the meta description (whole sentences) and the JSON-LD
  description. The shop's text sits folded under "Popis". A product with a current offer in only one shop is
  `noindex,follow` and out of the sitemap (`build.comparable`); listings still show it. Product sitemaps are ordered by
  the number of shops, so `sitemap-products-1.xml` carries the most compared products.
- **Brand hubs** `/znacky/<slug>/` (`data/brands.json`, Marketing Miner volumes): every product of the brand, links to the
  brand x category pages and the categories it appears in; text from catalogue facts only; at least 12 current products.
  A product's brand link falls back to the hub. `/znacky/` lists them; both are in `sitemap-listings.xml`.
- Subcategory title links can differ from the H1 (`listings.CHILD_SEO_TITLES`: "Kočičí záchody a toalety", "Kurníky
  pro slepice"). Pages 2+ get their own short lead; listings carry `og:image` of their first product.
- Page files move with their URL (`urls.public_file`); the build stops if a moved listing is still written under its
  internal path (first deploy of round 2 had that bug for ~1 h: old URL 200, canonical to a 404).
- **Breeds wave 1**: 23 dog breeds (FCI standard: origin, group, height, weight, coat, working trial) and 6 cat breeds
  (FIFe: category, size in words, coat) in `data/editorial.json`; facts only from the standard PDFs, no health or
  feeding advice, links to harness, bed and grooming categories only (never food). `/plemena/` groups dogs and cats.
- **Buying guides** `data/editorial/buying.json`: ten guides for the phrases with buying intent (dry food for dogs and
  cats, daily amount, rabbit/hamster/guinea pig cages, litter tray, heat and cooling mats, coop size, first aquarium),
  every number from WSAVA, FEDIAF, iCatCare, Cats Protection, PDSA, RSPCA, Wood Green, BHWT or OATA. Rodents, poultry
  and fish share the `/poradna/dalsi-zvirata/` hub (`editorial.hub_of`).
- Measurement: `scripts/zviratkum/index-vzorek.py` in the workspace (URL Inspection sample, report in
  `reports/zviratkum/`). Checks around 21 December and 4 January.

## Alza.cz (19 December 2026)
- Pet supplies from the Alza affiliate feed (`network: alza`, feed key `alza_32754`). The feed's own idp is dropped; every
  link is the alza.cz product URL + `?idp=9648&banner_id=145719` (zviratkum.cz banner), checked in `feeds.click_ok`,
  `lib.js alzaUrl` and `check_pages.mjs`. Products match by EAN; shipping is unverified (alza.cz blocks our IP).
