# Operations

## Architecture

One deployment path: GitHub Actions on a public repository and a standard `ubuntu-latest` runner restores encrypted state,
verifies CJ, optionally imports offers, builds static HTML/JSON, tests the output and deploys Cloudflare Workers static assets.
There is no Worker script, database, D1, KV, R2, Images, server cron or paid API. `deploy.py` rejects executable Workers and
unapproved bindings. This project's design does not establish a spending limit for other projects in the same account.

Personal lists, pets, expenses, diary entries, notes, watches and opted-in checklists stay in localStorage. Browser data is not
stored in GitHub or Cloudflare. Export/import is manual and local. No login, email alerts or push delivery service is configured.

## Capacity

The build is capped at 12,000 files / 400 MB and the importer at 3,000 variants, 3,000 offers, 6 partners, 400 API calls and
20 minutes. Every limit in `config/limits.json` is mandatory. Individual upload files are checked against the static-asset limit.
The design uses static assets and standard public GitHub runners; do not enable paid features to fix a capacity error.
The variant cap matches the existing offer cap so new equipment does not displace existing products merely because it has
no package weight. API, offer, file, byte and execution-time budgets remain enforced. The 28 discovery queries are sampled
fairly per shop; they are still a bounded catalogue sample, not the complete inventory of every merchant.

Official references, reviewed 6 December 2026:

- [Cloudflare static asset billing](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/)
- [Workers limits](https://developers.cloudflare.com/workers/platform/limits/)
- [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- [Scheduled workflow behaviour](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Triggers and gates

Merges to `main` rebuild and deploy from the saved catalogue; a change to `data/keywords.json` also refreshes the catalogue
within the same bounded import. Daily `37 1 * * *` runs also import fresh offers (02:37 CET,
03:37 CEST). Manual `workflow_dispatch` accepts `fetch`, `quick` and `dry_run`. Quick mode skips import and browser checks;
normal pushes run all gates. CJ website identity and current partner relationships are verified for every publishing run.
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

`scripts/partners.py` has its own budget (about 110 s, 25 s per request, 2 retries). If CJ times out or keeps answering
403, it reuses the last verified `data/state/partners.json` from the encrypted state, but only when it verified the same
PID and is younger than 7 days; otherwise the step fails and nothing is deployed (build #6 on 6 December 2026 hung on
this step for 5 minutes and blocked the deploy).
