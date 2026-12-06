# CJ integration

## Identifiers (verified 6. 12. 2026, read-only APIs)

| Name in config | Meaning | Value / where |
|---|---|---|
| `CJ_PID` (= website PID) | Promotional property **"Zviratkum.cz"**, status ACTIVE, type WEBSITE, in our publisher account. The number the owner called the "campaign ID", `101951839`, is this PID. | `101951839` – public (it is part of every CJ link); checked against `settings.EXPECTED_PID` |
| `CJ_CID` | Our publisher company ID (`requestor-cid`, `companyId`) – shared with the operator's other sites | GitHub secret (not secret by nature, kept out of the repo anyway) |
| `CJ_API_KEY` | Personal access token | GitHub secret, import steps only |
| advertiser ID | One partner (e.g. SUPERZOO.cz = 4758296) | `data/shops.json` |
| AID | Link / ad id inside a click URL (`click-<PID>-<AID>`) | never written by us – comes in `linkCode(pid).clickUrl` |

`scripts/partners.py` re-verifies the PID (Promotional Properties API, `accounts.api.cj.com/graphql`) and every allowlisted
advertiser (Advertiser Lookup, `advertiser-ids=<allowlist>`, `relationship-status=joined`, `account-status=Active`) before
each publishing run, including a rebuild without import. Website identity is checked against the exact website URL host,
property type, active status, publisher ID and expected PID, with bounded pagination. A shop that is no longer joined + active
is skipped, including its previously cached offers; an unverified PID stops the run.

Official query schema: [CJ Promotional Properties](https://docs.cj.com/docs/pub-promotionalproperties-api).

## Partners (allowlist `data/shops.json`)

Found from what CJ returns for joined partners in CZK (`shoppingProducts(partnerStatus: JOINED, currency: "CZK")` on pet
keywords and on GTINs), not guessed from brands. Joining programmes is never automated.

| Shop | Advertiser | Scope |
|---|---|---|
| SUPERZOO.cz | 4758296 | pet specialist, whole catalogue minus vet/medicine paths |
| Reedog | 5306925 | pet specialist |
| Rossmann.cz | 7786972 | only `Domácí mazlíčci` |
| lidl-shop.cz | 5954793 | only `Chovatelské potřeby`; category tree unreliable → title decides |
| Dr.Max | 4883722 | only `Pro zvířata > Psi/Kočky > Krmiva/Pamlsky`, never medicines |

Seen but **not** used: Allegro / Aukro (marketplaces), OBI (no category path in the feed), Lékárna Lemon (pharmacy, no
category path), PetCenter and Petissimo (not joined), OnBuy (no proof of CZK catalogue / CZ delivery).

## Links

- Only `linkCode(pid: CJ_PID).clickUrl` from the Product API is used. `offers.cj_click_ok()` accepts it only on a CJ click
  host, over https, with `/click-<our PID>-…`; anything else drops the offer (test: `Offers.test_verified_pid_only`).
- No SID is added. If one is ever needed it must pass `offers.sid_ok()` – a short constant label, never personal data.
- Links carry `rel="sponsored nofollow noopener"` and `target="_blank"`; no prefetch, no automatic clicks; tests never click.

## Import queries

Pilot scope (deliberate, not the whole catalogue): 16 keyword queries per shop (`data/keywords.json`, 50 rows each) plus a
bounded GTIN pass (`max_gtin_queries`) that asks for the same GTIN at the other allowlisted partners, so that one product
can actually be compared across shops. CJ answers 403 to bursts – requests are sequential with backoff; 429 honours
`Retry-After`. Offset paging over 10 000 does not work in CJ; the pilot never pages.
