# Feature status

The implementation adds useful tools while keeping the existing static architecture. Public-facing text must match these
boundaries; a button alone is not a delivered service.

| Feature | Delivered behaviour | Boundary |
|---|---|---|
| Price comparison | Exact variants, offers, unit prices, shipping caveat, CJ links | Only approved Czech CJ partners; no entire-market claim |
| Shopping list | Local quantities, totals per shop, specific product links | No multi-shop checkout; shipping not verified |
| Feeding and stock | User-entered daily amount, cost and estimated depletion | Does not prescribe portions or assess nutrition |
| Profiles | Several pets and their products | Local device data, no account synchronisation |
| Price/availability watch | Local watchlist and target, checked on opening page | No email, push or background monitor |
| Expenses | Manual date/category/pet records and monthly totals | No receipt OCR or bank integration |
| Diary | User-entered notes, dates and calendar export | Calendar notification settings belong to user's calendar; no clinical schedule |
| Own experience | Private notes linked to a product | Not community ratings, verified purchases or public reviews |
| EAN lookup | Validated manual code, camera recognition where browser supports it | Only our catalogue; camera opt-in, no image upload |
| Problem guides | Four sourced articles: toys, scratching posts, litter, harness sizing | No invented testing or veterinarian endorsements |
| Equipment | Two practical editable checklists, optional local saving | Product dimensions and suitability still checked by visitor |
| Breeds | Four sourced introductory profiles | Not a complete breed database or breed-based food prescription |
| Alternatives | Explainable attribute-based comparison candidates | No equivalence, allergy safety or health claim |
| Small packs | Available complete food packs up to 500 g | No free samples; multipack uses total weight |
| Price history | Real daily observations, graph after five points | No backfilled fictional history |

## Deliberately unavailable until prerequisites exist

Public community reviews need durable storage, moderation, abuse controls and a stated publication policy. Recall alerts and
recipe-change detection need identified authoritative data, stable product/batch identifiers and a review process; descriptions
changing in affiliate feeds are not enough. Vet search, insurance, boarding, dog-friendly places and adoption need independent
verified data and relevant partner/organisation arrangements. Public QR pet tags, a bazaar and community profiles need a
privacy model, service endpoints and moderation. These are not silently replaced with mock pages or fake content.

The next strongest improvements are verified delivery terms for real basket totals, broader complete CJ catalogue coverage,
and additional well-sourced articles for actual search intents. Add server-backed services only after their operation and cost
are approved, retaining the zero-paid-service default.
