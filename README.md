# zviratkum.cz

Static price comparison of pet supplies from approved Czech CJ partners: unit prices (Kč/kg, Kč/l, Kč/ks), a feeding-cost
calculator, a 4-product comparison, a reusable shopping list with merchant links, local pet profiles with a stock estimate,
visit-time price and availability watches, expenses, a diary with calendar export, private product notes, barcode lookup,
editorial guides, equipment checklists and breed profiles. No server code, no database: Python (stdlib only) builds HTML into `dist/`, deployed as Cloudflare Workers
static assets.

## Run

```bash
python3 scripts/fetch.py --dry-run          # import plan + budget, no network
python3 scripts/partners.py                 # read-only: is CJ_PID our website, are the partners joined + active?
python3 scripts/fetch.py                    # bounded import into data/raw/ (sanitised offers only, gitignored)
python3 scripts/build.py                    # dist/ (ZV_ENV=local|staging|production; local/staging = noindex)
ZV_SYNTHETIC=1 python3 scripts/build.py     # build from tests/fixtures (no credentials needed)
node scripts/serve.mjs 8765                 # serve dist/ with the real _headers
```

Local credentials: `~/ai/credentials/.zviratkum-credentials.env` (names in `.env.example`). In CI: GitHub environment
`production` secrets.

## Test

```bash
python3 -m unittest discover -s tests       # units, matching, freshness, CJ client (fake), fetch safety, synthetic build
node --test tests/js/*.test.mjs             # calculator, list, local tools, .ics, schema migration, GTIN, safe links
python3 scripts/verify_no_secrets.py        # repo + dist/ against secret values and patterns
```

## Docs

- [docs/cj-integration.md](docs/cj-integration.md) – IDs, partners, link checks
- [docs/operations.md](docs/operations.md) – architecture, quotas, budgets, schedule, failure handling, rollback
- [docs/data-quality.md](docs/data-quality.md) – variants, matching, units, provenance, feature switches
- [docs/feature-status.md](docs/feature-status.md) - delivered features and honest data/service boundaries
- [docs/article-library.md](docs/article-library.md) - sourced dog and cat articles, search topics and publishing checks

Fonts: Gabarito and Onest, SIL OFL 1.1 (`static/fonts/OFL.txt`). Product data, images and texts belong to the shops and are
not part of this repository.
