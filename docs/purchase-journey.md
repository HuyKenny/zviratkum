# Purchase journey

## Purpose

Help visitors find the correct product and reach a partner's offer with its price,
merchant and limitations visible. More clicks alone do not prove more revenue.
Prices remain ordered by the product price, not by commission.

## Changes from the 6 December 2026 UX review

| Area | Behaviour |
| --- | --- |
| Home | Animal categories immediately follow the hero. Product comparisons appear before personal tools. |
| Product | The primary action opens the lowest-priced eligible partner offer. All offers remain available beside it. |
| Mobile product | A purchase bar appears after the main offer panel scrolls out of view. It hides near the footer, while editing a form, during consent and after offer expiry. |
| Product actions | Compare and save remain visible. Price watch and personal notes sit under further options. |
| Forms | Labels sit above fields with a consistent gap. The product feeding field includes its unit. |
| Comparison | The first comparison row includes current merchant offers and links to all offers. |
| Feeding calculator | Selecting a product exposes its merchant offer and a return to the product. Changing the search clears the prior selection. |
| Guide | Results include an explicit offer action and a route back to the catalogue. |
| Filters | Results are revealed in batches of 24 without the previous 120-item ceiling. The hash retains filter and revealed-page state. |
| Navigation | Product breadcrumbs include a published category; tools include their directory. Empty editorial offer blocks link to a published animal catalogue when available. |

Direct purchase actions require eligible, fresh offers and the existing valid CJ
link for PID `101951839`. They display a product price excluding shipping. This
does not establish the cheapest final basket or shipping price. No merchant
request is made automatically to simulate a click.

The audit covers shared templates and representative shopping paths, rather than
an independent editorial review of every product in partner feeds. One observed
misclassification, explicitly named feed pasta under granules, is corrected with
a narrow taxonomy rule.

## Catalogue updates

The final live check exposed a cached-data mismatch: a newly built product page
already showed the corrected category while a returning visitor's guide reused
older JSON. Catalogue requests now include the HTML build timestamp as their
cache version. New HTML therefore does not reuse an earlier build's browser
cache; repeat requests within the same build still use the normal 30-minute
cache. This covers guide, search, product shards, listings, shops, metadata and
the barcode index. The version is a public build timestamp, not user data. It
does not create archived catalogue snapshots for indefinitely open old tabs.

## Measurement

`click_shop` carries only the public `shop` identifier and a fixed `placement`
value. Supported placements are `product_primary`, `product_offer`,
`product_sticky`, `compare`, `calculator`, `shopping_list` and `watch`.
Names of pets, notes, daily doses, lists and other personal tool data are not
included. Guide results lead to product offers, so the subsequent merchant click
is attributed to the product offer action.

The event is sent only after the visitor agrees to analytics and an existing
`GA4_ID` repository variable is configured. The live site had no analytics ID
during this review. A prepared event is not evidence that measurements are
already being collected. Setting this public measurement ID does not require
putting a secret in the repository.

Use the click rate and distribution of placements to assess the purchase path.
Use CJ's approved commissions to assess business revenue. An outbound click is
not a completed order; the website cannot observe a partner's checkout directly.
These events alone do not attribute CJ orders to individual button placements.
Compare equivalent traffic sources, devices and periods before claiming an
uplift. Consent-based analytics covers consenting visitors, not all visitors.

## Verification

The existing Python, JavaScript, synthetic build and production browser gates
remain required. Browser tests use local interception of purchase links, never
real partner clicks. The added purchase scenario checks the CJ destination,
keyboard and pointer activation, form spacing and the mobile purchase bar.
Existing layout checks run across representative pages at four viewport widths.
