# Operations

## Architecture

One deployment path: GitHub Actions on a public repository and a standard `ubuntu-latest` runner restores encrypted state,
verifies CJ, optionally imports offers, builds static HTML/JSON, tests the output and deploys Cloudflare Workers static assets.
There is no Worker script, database, D1, KV, R2, Images, server cron or paid API. `deploy.py` rejects executable Workers and
unapproved bindings. This project's design does not establish a spending limit for other projects in the same account.

Personal lists, pets, expenses, diary entries, notes, watches and opted-in checklists stay in localStorage. Browser data is not
stored in GitHub or Cloudflare. Export/import is manual and local. No login, email alerts or push delivery service is configured.

## Capacity

The build is capped at 19,500 files (Workers static assets Free: 20,000 per version) and 700 MB (our own cap; Cloudflare limits
the file count and 25 MiB per file). One product = one page, so `max_products` (17,000) is the real lever. Products that can be
compared (2+ shops with a current offer) go first, most shops first; at least 15 % of the places are filled round-robin over
(species, category) and, inside each, over shops, so categories that only one shop sells (horses, aquaria) still appear
(`catalog.select`). The CJ importer stays at 6 partners and 400 API calls; feed shops have their own caps (30 shops,
30,000 offers per shop, 1.5 GB per feed, 15 minutes). Every limit in `config/limits.json` is mandatory. The design uses static
assets and standard public GitHub runners; do not enable paid features to fix a capacity error.

Official references, reviewed 6 December 2026:

- [Cloudflare static asset billing](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/)
- [Workers limits](https://developers.cloudflare.com/workers/platform/limits/)
- [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- [Scheduled workflow behaviour](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Triggers and gates

Merges to `main` rebuild and deploy from the saved catalogue; a change to `data/keywords.json` also refreshes the catalogue
within the same bounded import. Daily `37 1 * * *` runs also import fresh offers (02:37 CET,
03:37 CEST). Manual `workflow_dispatch` accepts `fetch`, `quick` and `dry_run`. Quick mode skips import and browser checks;
normal pushes run all gates. Every publishing run attempts live verification of CJ website identity and partner relationships;
the narrowly bounded outage fallback below retains the original verification time.
The website PID must be `101951839`, an active website property in the correct publisher account with the exact website host.
Cached offers of disabled, unjoined or inactive shops are not republished.

One production build runs at a time, with a 45-minute timeout. Public repository status, gitleaks history scan, Python/JS
tests, real build, blocking browser checks and a secret scan must pass before deploy. PR workflows use only synthetic data and
no production credentials. Secrets stay in the `production` environment and are passed only to their consuming steps.
Never use `pull_request_target` to run contributor code with secrets.

GitHub may delay scheduled runs, and public-repository schedules can be disabled after 60 days without activity. Inspect
Actions when catalogue timestamps stop advancing. Reactivate the schedule explicitly; do not generate meaningless commits.

## State and recovery

`scripts/state.sh` stores sanitised feeds, stable slugs and price history in encrypted release assets under the `state` release.
New snapshots use GnuPG symmetric AES256 with an integrity check. `STATE_KEY` is sent over stdin, never an argument or log.
Every archive is bounded and validated before extraction. Absolute paths, traversal, links, special files and duplicate names
are rejected. Network/authentication failures are not treated as an empty first run.

The existing OpenSSL CBC `state.enc` can be read once for migration. That legacy format has no authentication guarantee;
archive validation does not create one. New snapshots are encrypted, decrypted locally for verification, uploaded under unique
names and confirmed before pruning. The two most recent GnuPG snapshots are retained; the legacy file is removed only after
two newer snapshots exist. An upload or integrity failure fails the workflow without replacing the prior good archive.

State save follows a successful deployment step. A subsequent state-save or cleanup error makes the run fail, but cannot undo
the site version already deployed. Check which step failed before choosing a rollback.

## Import failure and freshness

An outage, timeout, empty response or catalogue shrink below 50% keeps the shop's previous sanitised offers. The importer
counts retained offers against the total budget. Data older than 72 hours is excluded from current comparisons; after 14 days
it is dropped. A build with no fresh offers refuses to publish. Interactive tools additionally check timestamps in the browser.
Static HTML reports the timestamp at which its prices were observed; always verify the final price and delivery with the shop.

## Rollback

`python3 scripts/deploy.py rollback` lists available versions; the operator can deploy a chosen previous version using
`npx wrangler versions deploy <version-id>@100% --name zviratkum`. This does not roll back catalogue history automatically.
The prior encrypted state asset is retained for explicit recovery. Never replace a failed restore with a silent reset, and
never commit raw feeds, decrypted state, generated output or credentials.

## Setup

The existing Cloudflare custom domain and production GitHub environment are reused. Environment names are documented in
`.env.example`. CJ token, publisher ID, website PID, scoped Cloudflare token/account ID and the state key belong in secrets.
GA4 and IndexNow are optional. The project creates no new billable service and does not change repository protections.

## CJ partner check when CJ does not answer

`scripts/partners.py` retains its existing budget: 14 API calls, 110 seconds, 25 seconds per request and 2 retries.
It may reuse `data/state/partners.json` restored from the encrypted state only after a timeout/network error, HTTP
408/429/500/502/503/504, an HTTP 403 with a numeric `Retry-After` header, or exhaustion of its bounded verification
budget. A bare HTTP 403, HTTP 400/401/404, malformed responses, GraphQL rejection and other permanent API errors fail
the step. No raw API body, token or publisher ID is logged.

The cached report must be no more than 24 hours old, matching the existing production build gate. It must not be dated
in the future and must retain an explicitly successful verification for PID `101951839`, status `ACTIVE`, type `WEBSITE`
and the exact `zviratkum.cz` or `www.zviratkum.cz` host. New reports also record the publisher ID inside encrypted state;
when present, it must match the configured account. Legacy reports already verified the account live but did not store
its ID; those remain usable only for the remainder of their original 24 hours. An explicitly negative live PID result
immediately invalidates the local report and fails the step without calling advertiser lookup or using an older cache.

Fallback does not rewrite the report or renew `checked`. The current enabled-shop allowlist still applies, and only
advertisers explicitly marked `joined: true` and `active: true` can be published. A newly added shop absent from the
cached report remains unverified. If the report expires during later gates, the production build still refuses to publish.
The encrypted restore/save path, offer freshness limits and all build budgets are unchanged.

## eHub shop feeds

19 shops come from their own XML feeds (Heureka SHOPITEM or Google Merchant), listed in `data/shops.json` with
`network: "ehub"`. `scripts/fetch_feeds.py` downloads them in the nightly build (after the CJ import), keeps only offers whose
product URL is https on the shop's own domain and builds the buy link as our eHub click link
(`https://ehub.cz/system/scripts/click.php?a_aid=052443b7&a_bid=<campaign>&desturl=<product URL>`). `build.py` re-checks every
link (`feeds.ehub_click_ok`) and the browser accepts only CJ links with our PID or eHub links with our publisher id
(`lib.js partnerUrl`).

- Feed URLs carry tokens: they live only in the `FEEDS_JSON` secret of the `production` environment (locally
  `~/ai/credentials/.zviratkum-feeds.json`), are masked in the log and checked by `verify_no_secrets.py`.
- `a_bid` comes from our eHub publisher account (campaign list, `defaultLink`), never guessed. A new shop: get its campaign
  id from eHub, add the feed URL to the credentials file and to `FEEDS_JSON` (`gh secret set FEEDS_JSON --env production`),
  add the shop to `data/shops.json`, then `python3 ~/ai/scripts/portfolio/shop-logos.py zviratkum --apply` for its logo.
- Only offers in stock count (`eligible`); Heureka `DELIVERY_DATE` over 3 days and Google `preorder`/`backorder` do not.
- A failed or shrunken feed keeps the shop's previous file; its offers become stale after 72 hours and are dropped after 14 days.
- Medicines, antiparasitics, veterinary pharmacy, goods for people, subscriptions and merchandise are excluded per shop
  (`exclude`), and from Fionshop (a general vidaXL reseller) only pet categories are imported (`include`).

## AffiliatePort shop feeds

Zoohit.cz (offer 869) and BENU.cz (offer 799) come through AffiliatePort (`network: "affiliateport"`, `offer`, feed key
`ap_<offer>`). The feed URL is the offer creative's `xml_feed_url` from the AffiliatePort partner API (our full key in
`~/ai/credentials/.affiliateport-credentials.env`), stored only in `FEEDS_JSON`. Buy links are
`https://tracking.affiliateport.eu/click?o=<offer>&a=5453&deep_link=<url>`; an existing tracking link in the feed is kept
only with our partner id and this offer (`feeds.ap_link`), the destination must be the shop domain or a listed `dest_hosts`.

- Zoohit's feed links are Awin clicks of AffiliatePort's own account (`dest_hosts: awin1.com`); the offer says conversions
  are recorded by that third party. The feed has no EAN: `ean_feed_keys` adds them from the zooplus CZ Awin product feeds
  (`aw_*` in `FEEDS_JSON`), matched by Awin product id (`pclick.php?p=`). Prices and links stay from AffiliatePort. The Awin
  EAN is often the single unit's, so bundles, "výhodné balení" and titles without a size get no EAN (`fetch_feeds.add_eans`);
  packs with a stated size are split from the single item by `catalog.build`. The Awin feeds belong to publisher 496083, not
  to the account in `.awin-credentials.env`; their links are not used.
- BENU is a pharmacy: only its `Veterinární potřeby | Potřeby pro …` branch, without medicines, supplements, vet
  preparations or drops (`include`, `exclude`, `title_exclude`).
- Check an offer's status before adding it: `GET /api/v2/affiliate/offers/<id>?api-key=…` must return `status: 1`.

## Dognet shop feeds

Všepropejska.cz and CricksyDog (`network: "dognet"`, feed key `dn_<name>`) publish Google Merchant feeds; their URLs are
in `FEEDS_JSON`. Buy links are our channel's deep link `https://go.dognet.com/?chid=FJnvipXS&url=<product URL>`: Dognet picks
the campaign by the destination domain (checked 8. 12. 2026: both redirect to the shop with Dognet's `utm_campaign`). The
feed's own `utm_*` tags are dropped (`feeds.strip_utm`), Dognet adds its own. `feeds.dognet_click_ok` re-checks channel and
domain. Dognet answers bots with 403: test a link with a browser User-Agent and without following the redirect.
`FJnvipXS` belongs to zviratkum.cz; sporteka.cz has its own channel.

## Tradedoubler product feeds

Fera24.cz (program 364981, product feed 110262, `network: "tradedoubler"`, `program`, `fid`, feed key `td_<fid>`). The
`FEEDS_JSON` value is the products API URL `https://api.tradedoubler.com/1.0/products.json;fid=110262?token=<token>`; the token
is shared with sporteka.cz (same Tradedoubler site 3038439). The API answers at most offset + pageSize <= 1000 per query, so
`fetch_feeds.td_items` splits the price range into bands of <= 1000 products (about 60 calls, ~1 min). The whole-feed
`productsUnlimited.xml` endpoint answers 429 "Request Quota exceeded" once the feed was downloaded since its last update,
so it is not used. Click links from the feed must carry our site, this program and feed (`feeds.td_link`); they are rebuilt
with `epi(zviratkum)` so Tradedoubler reports tell zviratkum.cz clicks from sporteka.cz.
