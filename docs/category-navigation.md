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

References reviewed 6 December 2026:

- https://developers.google.com/search/docs/specialty/ecommerce/help-google-understand-your-ecommerce-site-structure
- https://developers.google.com/search/docs/appearance/title-link
- https://www.alza.cz/pet/potreby-pro-psy/18869014.htm (assortment inspiration only)
