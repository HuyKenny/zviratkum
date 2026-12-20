# SEO: technical and on-page rules (7–8 December 2026)

## Sitemaps and lastmod
- `sitemap.xml` is a sitemap index: `sitemap-listings.xml` (species hubs, categories, subcategories, brand pages),
  `sitemap-content.xml` (guides, tools, info pages) and `sitemap-products-N.xml` (5,000 products each).
  Search Console then reports indexing per type.
- Canonical pagination pages are included. Duplicate public routes, noncanonical sitemap entries or a
  noindex sitemap page on production stop publication. The build reports missing and unlinked HTML paths.
- `<lastmod>` tracks material changes. Listings and content include rendered links, numbers and copy.
  Fetch times and asset versions are ignored. Product fingerprints include current offers, names, brand,
  GTIN, size, category, description and related packs. Unchanged legacy fingerprints retain their date.
- `scripts/indexnow.py` submits only URLs whose lastmod is today (`data/state/indexnow.json`, never published),
  listings first, at most 10,000 per run.

## Stable product URLs
- The 17,000-product cap prefers products that were published in the previous build (`live` in `catalog._rank`,
  right after the number of shops), so the indexed set does not churn daily.
- `data/preserved-products.json` lists public product slugs worth retaining when a
  catalogue limit would otherwise hide the detail. Only known variant keys with
  current in-stock offers qualify, after the multi-shop allocation and category
  minimums, within the same cap. This does not bypass the two-shop indexing rule.
- Only an unambiguous exact GTIN, pack, brand, species and category match to a live product can
  receive a permanent redirect. No generic redirect is inferred from old category-only records.
  From the first build with snapshots, previously compared products can retain a dated reference
  for up to `drop_after_days` (14 days), subject to spare file/byte capacity. No active offer,
  purchase link or sitemap entry is generated on these temporary pages. Other missing URLs use
  the existing Cloudflare 404 page. Returning URLs always take precedence over redirects.
  See `scripts/zv/retired.py`. The encrypted state keeps no click links in these snapshots.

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
  crawlable with noindex). No FAQPage (Google shows it only for government/health sites).

## Crawl and links
- Listing HTML links products with a current offer, including single-shop products; client filters still use the full JSON list.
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

## Search and editorial QA (20 December 2026)

- Indexable pages allow large image previews. Private tools and single-shop details remain noindex.
- Dog and cat dry food have separate guides, internal links and price medians for current packs of
  at least 500 g. Guides can link back from the categories specified in each article.
- The byline and Article author URL point to `/redakce/`. A dated source check does not imply
  veterinary review. The rodent article separates model purchases from equipment and veterinary care.
- For Google, inspect `/sitemap.xml` and sample a listing, its pagination, an article and a multi-shop
  product in Search Console. IndexNow and local HTML checks do not confirm Google indexing.
- Product JSON-LD follows the eligible offers in the visible price table. When a tab stays open
  across the freshness limit, expired rows leave the aggregate. Expiry of the last row removes
  the Product node, while the independent BreadcrumbList remains.
