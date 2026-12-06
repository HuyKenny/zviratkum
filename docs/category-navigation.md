# Category navigation and SEO

Species hubs use descriptive H1 headings, distinct titles and relevant descriptions. Equipment descriptions do not promise
feeding costs. Existing primary URLs such as `/psi/granule/`, `/psi/misky/` and `/psi/venceni/` remain in use. A food hub
combines dry and wet food only when there is more than one actual food category.

`scripts/zv/listings.py` defines a finite set of useful subcategories. A child requires at least six real matching product
variants, at least one current offer and a strict subset of its parent. Identical child selections are not published twice.
Age and dog-size selections use existing documented structured fields; product-type selections use explicit title nouns.
No breed suitability, nutritional equivalence, allergy safety or health benefit is inferred.

The category cards are ordinary server-rendered links. Each published page has a self-referencing canonical URL, product
links, breadcrumbs and a sitemap entry. Pagination retains its own URL and canonical; category navigation and longer help
copy appear on the first page. User-selected filters continue to use fragment state, not new indexable URL combinations.

Category thumbnails use an actual current product image from that category. When unavailable, original local SVG icons
from `static/img/ui/category-icons.svg` are used. No competitor artwork or category descriptions are copied.

Species matching gives explicit intended use precedence over an erroneous broad shop category, otherwise it examines the
deepest specific category segment. Shared titles such as "pro psy a kočky" appear in both relevant category trees without
pretending that the primary single-species field is certain. Ingredient names and the Dog Fantasy brand alone do not
identify a species. Unknown model names stay unknown.

The bounded CJ discovery plan now covers 28 queries. Round-robin sampling ensures later equipment queries get a share of
the unchanged 800-offer-per-shop limit. All query errors still retain the previous complete shop snapshot. A discovery
configuration change refreshes data on the next main-branch deployment; routine code edits continue to use cached data.
Global offer/API/time budgets remain unchanged. The product cap matches the existing 3,000-offer cap, preventing the old
1,500-product cap from discarding new equipment solely because it lacks package weight. File and byte gates still block
deployment above the existing static-hosting budgets.

The public `/data/categories.json` report contains only category names/paths and counts. Browser CI checks the actual
root-to-parent-to-child journey, including mobile layout, canonical URLs, real product subsets and working filters.

Since 7 December 2026: species hubs show main categories as compact tiles (48 px product thumbnail, name, count),
with one link per tile. More specific categories are available after opening their parent or in `/kategorie/`.
Listings proceed directly from category navigation to products, without a separate statistics strip.
The thumbnail is the product with the most current offers. Main categories get a species-specific lead and a "how to choose"
block on page 1. Descriptions retain current product and merchant counts. Titles carry the
lowest current price (categories) or the number of shops (hubs). Pagination is compact (first, current +-1, last, prev/next,
48 products per page); page 1 is always linked by its root URL, pages 2+ keep self-canonicals but are not in the sitemap.
Shop logos are local WebP files in `static/img/shops/` (from the kuponmat library via `scripts/portfolio/shop-logos.py`
in the workspace) and appear in the offers table, cards, shopping list, home page and `/obchody/`.
The Dr. Max logo was replaced on 6 December 2026 with the owner's supplied 1280 x 437 WebP, preserving its original bytes
and transparency. Its content-versioned filename prevents reuse of the earlier image from browser caches.

## Header navigation

The header keeps dogs, cats, rodents/rabbits, birds and aquatics directly visible when those catalogues are published.
Other published animal catalogues are grouped under `Další zvířata`; guides, the blog, equipment, breeds and tools sit
under `Rady a nástroje`. The navigation wraps instead of scrolling horizontally. Both groups use native disclosures,
retain ordinary crawlable links and work without JavaScript. The existing mobile menu still applies at 900 px and below.
With JavaScript, only one group stays open; Escape, outside clicks and keyboard focus leaving the navigation close it.
Switching groups keeps the pressed summary in place until its click completes, including mobile layouts with panels in flow.
The browser regression includes all eight animal categories, even when the synthetic product fixture contains fewer.

References reviewed 6 December 2026:

- https://developers.google.com/search/docs/specialty/ecommerce/help-google-understand-your-ecommerce-site-structure
- https://developers.google.com/search/docs/appearance/title-link
- https://www.alza.cz/pet/potreby-pro-psy/18869014.htm (assortment inspiration only)
