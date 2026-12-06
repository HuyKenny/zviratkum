# Operations

## Architecture

GitHub Actions (public repo, `ubuntu-latest`) → `partners.py` → `fetch.py` (CJ, bounded) → `build.py` (static HTML + small
JSON) → `verify_no_secrets.py` → `deploy.py` (Workers static assets: no script, no bindings) → encrypted state as release
asset `state/state.enc`. One build path only; Cloudflare does not build anything.

Personal data (list, comparison, pets) lives only in the visitor's localStorage. No D1, KV, R2, Images, cron triggers or
paid APIs (`deploy.py` refuses such config).

## Quotas checked 6. 12. 2026 (official docs)

| Service | Limit used for planning |
|---|---|
| Workers Free | 100 000 requests/day and 10 ms CPU apply to Worker *scripts*; static asset requests are free and unlimited ("Requests to static assets are free and unlimited") |
| Workers static assets | 20 000 files per version on Free (100 000 on Paid), 25 MiB per file |
| Workers per account | the account already has 98 Workers; Free allows 100 → this site uses ONE Worker (`zviratkum`), staging only on demand |
| D1 / R2 | not used |
| GitHub Actions | standard runners free for public repos; schedule can be delayed or dropped at load peaks; scheduled workflows are disabled after 60 days without repo activity |

The Cloudflare account is shared; its paid Workers plan is cancelled to 22. 12. 2026. This site adds no billed usage on
either plan, but "zero" for the whole account cannot be promised from here.

## Budgets (`config/limits.json` – every key required)

partners 6 · products 1 500 · offers 3 000 (800 per partner) · API calls 400 per run (GTIN pass ≤ 220) · import 20 min
(5 min per partner) · response 20 MB · 5 retries · build ≤ 12 000 files / 400 MB · stale after 72 h · dropped after 14 days ·
shrink guard 50 % · history 180 days · DB operations 0. Pilot run 6. 12.: 300 calls, 1 695 offers, 1 430 variants, 1 586 files.

Raise products/offers only after checking build files (Workers Free 20 000), run time and the CJ answer times.

## Schedule

Daily 02:37 CET (`37 1 * * *`), manual `workflow_dispatch` with `fetch`, `quick` (CSS/JS/text fix: no import, no browser
check, minutes) and `dry_run`. One run at a time (`concurrency: build`), job timeout 45 min. If GitHub disables the schedule
after 60 days without activity: Actions → build → "Enable workflow" (no artificial commits).

## Failure handling

- CJ outage / 429 / 403 / timeout / empty answer / result shrunk below 50 % → that shop keeps its previous offers
  (`kept_previous:*` in the summary). Offers older than 72 h are shown as "Zastaralá data" and leave the lowest price;
  after 14 days they disappear. A build without any fresh offer refuses to publish.
- Budget reached → import stops, offers fetched so far in complete shops are written, the rest keep their previous data.
- Build over the file/size limits, failed tests, a secret in the output or an unverified PID → no deploy; the live version stays.
- State is saved only after a successful build.

## Rollback

`python3 scripts/deploy.py rollback` lists versions; `npx wrangler versions deploy <id>@100% --name zviratkum` serves an
older one (seconds). Data: only the latest `state.enc` is kept. It holds slugs, first-seen dates, price history and the last valid offers;
if it is lost, the next run re-imports offers and history starts again (URLs of new slugs may differ).

## First setup (operator)

1. `python3 scripts/zviratkum/cf-token.py` – scoped token (Workers Scripts Write + Workers Routes Write on zviratkum.cz).
2. `bash scripts/zviratkum/set-secrets.sh` – environment `production`, secrets, `ZV_ENV=production`.
3. `python3 scripts/zviratkum/zona-setup.py` – AAAA 100:: (proxied), www → apex, WAF as on hrackarium.cz, info@ forwarding, DMARC.
4. Actions → build → Run workflow.
