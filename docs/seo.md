# SEO: technical and on-page rules (7 December 2026)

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
