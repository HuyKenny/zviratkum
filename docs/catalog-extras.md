# Products without a page of their own ("extras")

Partners send about 100 000 distinct products; one page per product and the Workers static-assets limit
(20 000 files per version, `max_build_files` 19 500) allow `max_products` (17 000) product pages.
`catalog.select()` keeps the comparable ones (2+ shops) and category/shop breadth; the rest used to vanish.

Since 7. 12. 2026 the capped-out products that still have a current offer are shown as **listing cards only**:

- `catalog.build(..., extras=[])` fills the list, best first (`_rank`); `max_extra_products` caps it.
- `build.py` assigns them to category and subcategory listings with the same rules as page products
  (`L.primary_lists`, `L.matches_selection`). Species hubs and duplicate canonical food lists get none:
  they would repeat every row.
- `fit_extras()` trims every list by the same share until the JSON fits `max_extra_bytes` (45 MB), so the build
  keeps a margin under `max_build_bytes`.
- Files: `/data/l/<list>-x<N>.json`, `EXTRA_CHUNK` (2 000) rows each; the listing's filter box announces them
  with `data-extra` / `data-extra-parts`.
- Row (`extra_row`): `"x": 1`, no slug, only the cheapest current offer with our tracking link (already checked by
  `click_ok` / `cj_click_ok`).
- Browser (`app.js` `initFilters`): the checkbox "I produkty z jediného obchodu (N)" (`#x=1`) loads the parts once;
  `extraCardHTML` links straight to the shop (`rel="sponsored nofollow noopener"`, placement `listing_extra`), never to
  `/produkt/`.

SEO: crawlable HTML, sitemaps and JSON-LD contain only products with a page; extras are client-side only.
Tests: `tests/test_catalog_extras.py`, browser scenario "single-shop products join filter results…".
