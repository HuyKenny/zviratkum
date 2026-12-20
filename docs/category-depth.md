# Category coverage and buying guides

Reviewed: 2026-12-06. Scope: the existing Zvířátkům.cz catalogue and Czech partner shops.

## Observed gap

The production build at main `6ebb1917230d0e8099a359836adc4e22ab43d8d4` published eight animal hubs, 78 parent categories and 34 specific child categories. Dogs had 21 children and cats 13. Rodents, birds, aquariums, terrariums, horses and farm animals had no children even though their hubs contained hundreds of products.

Parent pages shared broad buying paragraphs; child pages had no buying guide. Some broad product classification also mistook meat flavours for the intended animal. Those are different problems: adding navigation without correcting classification would expose misleading pages.

## Reviewed category inputs

`data/categories/pets.json` and `data/categories/other.json` contain finite, explicit category rules, introductions, review dates and primary source URLs. They add 93 specifications, corresponding to 101 possible species-specific paths before catalogue validation. The existing dog and cat URLs are retained. The final published count comes from `/data/categories.json`, not from the number of rules.

Representative partner evidence:

* [Super zoo: venčení psů](https://www.superzoo.cz/psi/venceni-psu/)
* [Super zoo: cestování se psem](https://www.superzoo.cz/psi/cestovani-se-psem/)
* [Super zoo: hračky pro kočky](https://www.superzoo.cz/kocky/hracky/)
* [Zvířecí-potřeby: toalety a steliva](https://www.zvireci-potreby.cz/toalety-steliva-pro-kocky/)
* [Zoohit: potřeby pro psy](https://www.zoohit.cz/shop/psi)
* [Zoohit: potřeby pro kočky](https://www.zoohit.cz/shop/kocky)

The taxonomy is adapted to our actual products and comparison use case. Partner descriptions are not copied. The source lists in the two data files record the full set of reviewed category references.

## Publication rules

* A hub, parent or child needs at least six products with current eligible offers. Six historical products plus one current offer are not enough.
* A child must be a strict subset of its parent and must not duplicate another published child product set for that animal.
* Matching uses explicit product names, corroborating names for the same variant and documented structured fields. Product descriptions are not searched for incidental mentions.
* A canonical product name matching an exclusion cannot be rescued by a different merchant's alias. Excluded aliases cannot establish a match either.
* Food parent groups combine food, dry food and wet food for every animal. This includes rabbit pellets in rabbit-food selections without changing the product's actual category.
* Non-dog/cat food parents also exist when only one food format is available, so animal-specific children remain discoverable. If a format URL contains exactly the same products as that food parent, it remains usable but canonicals, including pagination, consolidate to the food parent and the duplicate is omitted from the sitemap.
* Empty or undersupplied intentions are not linked, indexed or included in the sitemap. Existing URLs retain their structure; new pages are generated only for curated intentions.

## Useful content and navigation

`data/category-content.json` supplies reviewed buying profiles. Every published hub, parent and child must have a matching profile or the build stops. Each guide contains concrete buying criteria, checks to perform, answered questions, sources and a review date. The exact child profile is required; unknown children cannot silently reuse the parent text.

Guides are rendered on the first listing page. Page titles, descriptions, canonicals, breadcrumbs and ordinary HTML links are built on the server. Links to related advice are emitted only when their destination is known to be published. `/kategorie/` exposes the full tree with native expandable groups that also work without JavaScript.

The opening copy stays short and category statistics are not inserted above products. The longer buying guide follows the product grid. The price example block compares current eligible offers for the exact same product variant, with a direct route to its offers. It never turns the cheapest and most expensive unrelated items in a category into a claimed saving. Prices in this block exclude delivery; delivery conditions and quote dates remain available in the product detail. The expanded editorial structure and audit export are documented in `category-content.md`.

## Catalogue and hosting constraints

The product cap and file/byte limits remain unchanged. The primary allocation still favours products with multiple current shops. Within the existing 15% reserve, feasible parent and child groups get round-robin opportunities to reach six products, followed by the existing shop/category fairness. One product can satisfy several relevant group deficits. The reserve may include a missing comparable product when it fills such a deficit.

Alternative merchant product titles used as classification evidence are internal only. `client_row` does not publish them. No raw feed, credentials, API tokens or additional paid service is introduced by this change.

## Verification

Regression coverage checks ingredient-versus-animal classification, equipment identities, child false positives, fresh-product thresholds, complete internal links, price comparison boundaries, catalogue limits and internal-field exclusion. Browser smoke covers the directory, native disclosure, child guide, product detail and parent navigation without JavaScript at mobile widths. Existing tests still check the wider site and affiliate journeys.

Search guidance informing the structure:

* [Google: ecommerce site structure](https://developers.google.com/search/docs/specialty/ecommerce/help-google-understand-your-ecommerce-site-structure)
* [Google: ecommerce URL structure](https://developers.google.com/search/docs/specialty/ecommerce/designing-a-url-structure-for-ecommerce-sites)
* [Google: helpful, reliable content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)

More categories and longer text do not establish better rankings. This change addresses identifiable gaps in product discovery, intent coverage and buying information. Search performance and qualified outbound clicks need to be measured after indexing.

## Existing search destinations with a seasonal supply

The cat enclosure and horse fly mask URLs each carry a dedicated buying guide. When supply falls below six fresh matches, render that guide on the same URL with only the matching current examples. Link it from the animal or riding category. Show the regular listing again as soon as its normal supply and differentiation checks pass. No price claim is made in a guide-only title. The original catalogue cap still applies.

Check category placement against actual product names. Sources for product distinctions include the [Zolux Rody catalogue](https://en.zolux.com/uploads/files/Catalogue_Zolux/Catalogue_2024/Export/Catalogue_ZOLUX_2024_Small_Animals.pdf#page=88), [JBL fish nutrition](https://www.jbl.de/en/theme-world-aquarium-fish-nutrition/section/88/fish-nutrition?country=gb) and [sera Cichlid Sticks](https://www.sera.de/en/product/freshwater-aquarium/sera-cichlid-sticks/).

The static site keeps products without a species or a published brand listing available via search and barcode with noindex. Check each published HTML destination and traverse from the home page to every sitemap entry before deployment, including all paginated listings.
