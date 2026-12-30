# flightnoise: project reference

Live reference for how the project is built and run. For the story of how it got here, see
[HISTORY.md](HISTORY.md). For install and usage basics, see [README.md](README.md).
Exact IDs, URLs and DNS records are deliberately **not** in this public repo; they live in
`docs/OPERATIONS.private.md` (git-ignored, on the owner's machine).

## What it is
A small web app that watches live ADS-B aircraft traffic around **Hospital Florianopolis (Canto)**
and estimates how loud each pass is on the ground, so people can see when planes are audible and
complain to the right authorities with evidence. Python 3.12, standard library only (no pip
dependencies in the app). Runs locally, in Docker, on Google Cloud Run, or on AWS Lambda.

## Status (2026-12-19)
- Public read-only site and private marking site both live on Google Cloud Run.
- Public site also served from a custom subdomain with a Google-managed HTTPS certificate.
- Budget hard cutoff at R$20/month (was R$100 until 2026-12-30), early warning at R$5, security alert emails active.
- Code is on GitHub; pushes to `main` deploy automatically through GitHub Actions.

## Architecture

```
                    ADS-B provider (adsb.fi, no key)
                                 |
                        fetch + parse (sources.py)
                                 |
        geo.py (closest point of approach)  ->  noise.py (dBA estimate)
                                 |
                         cli.analyse(): rows
                                 |
              web.App  (routes, auth, security headers, logging)
              /                                          \
   PUBLIC service (read-only)                  PRIVATE service (IAP + password)
   anyone, rate limited                        only the owner
   - dashboard, /api, /stats.json              - same view + mark buttons
   - /tick (scheduler pings it)                - POST /mark, /history, /history.json
   - writes daily stats                        - reads daily stats
          |                                              |
   Cloud Storage object per day  <---- read ----+        |
   (stats: counts, loudest, minutes disturbed)           |
                                                  Firestore `reports`
                                                  (heard / could not hear marks)
```

One container image, two Cloud Run services. The mode is chosen by the environment variable
`FLIGHTNOISE_MODE=public`. The public service runs as a service account with **no project-level
roles** (only write access to one stats bucket), so a break-in there cannot read or write the marks.

## Components

| Piece | What | Notes |
|---|---|---|
| Cloud Run `flightnoise-public` | Read-only dashboard, anonymous | max 2 instances, 120 req/min per IP |
| Cloud Run `flightnoise` | Private site, Google sign-in (IAP) + app password | max 1 instance |
| Firestore (default db) | `reports` collection: one doc per mark | `ts` + `data` (JSON string) |
| Cloud Storage bucket | one JSON object per day: `flightnoise/stats-YYYY-MM-DD.json` | compare-and-swap writes |
| Cloud Scheduler `flightnoise-tick` | `GET /tick` on the public service every minute | keeps the day's tally going when nobody watches |
| Secret Manager | `flightnoise-password` (app password) | read by the private service |
| Budget + Pub/Sub + function `budget-cutoff` | unlinks billing at R$20/month | unlink path untested for real |
| Log-based metrics + alert policies | attacks, lockouts, public flood | emails the owner |
| Domain mapping | custom subdomain -> public service | free Cloud Run domain mapping, managed cert |

## Repo layout
```
flightnoise/
  geo.py        Aircraft model, local ENU frame, closest point of approach (no extrapolation underground)
  noise.py      Aircraft class, dBA at 300 m by class, distance + absorption model, severity
  airlines.py   ICAO 3-letter callsign prefix -> airline name
  sources.py    ADS-B fetchers (adsbfi default, adsblol, airplaneslive), hardened parser, demo traffic
  cli.py        Config, analysis, text table, HTML page (PAGE), serve(), commands check/watch/serve/mark
  web.py        App.respond(): routes, auth, throttle, rate limit, CSP, JSON security logging, savers/loaders
  stats.py      Daily tally (record/summary), FileStore and GcsStore
deploy/
  gcp_deploy.sh            Firestore, service account, secret, private Cloud Run service, IAP
  gcp_budget_cutoff.sh     Budget alerts and the hard-cutoff function (+ budget_cutoff/main.py)
  gcp_security_alerts.sh   Log metrics and alert policies (private attacks, lockouts, public flood)
  gcp_teardown.sh          Remove the private service and related resources (Firestore is kept)
  aws_deploy.sh, aws_teardown.sh, lambda_function.py, Dockerfile.lambda   AWS alternative (not in use)
tests/          unittest suite (53 tests): core, web, security, budget cutoff
Dockerfile      python:3.12-slim, non-root, listens on $PORT
```

## Routes

| Route | Public service | Private service |
|---|---|---|
| `GET /` | dashboard (no mark buttons); one of 3 visual designs picked at random per load, `?design=1\|2\|3` pins one | dashboard + "I hear it" / "I can't hear it" (always the original look) |
| `GET /api` | live aircraft rows | same |
| `GET /stats.json` | today's tally | same (read-only) |
| `GET /documentacao`, `/en/docs` | documentation: the project, the monitor, the marks, the data, limits, privacy; numbers filled from the config; noindex | 404 |
| `GET /documentacao/dbt`, `/en/docs/dbt` | sub-tab of the documentation: medallion layers + star schema; the model list, grains, lineage, foreign keys and test counts are read from the data summary's `dbt` block (dbt's own manifest), so they cannot drift | 404 |
| `GET /agressores`, `/en/attackers` | list of break-in attempts (IP, DNS name, last attempt, count, kind); noindex | 404 |
| `GET /dados`, `/en/data` | charts and tables drawn on the server as SVG from the data platform's published summary (stats key `datasummary`, aggregates only, cached 5 min); noindex; no script, no iframe | 404 |
| `GET /tick` | refreshes data and tally, 204 | same, but does not write the tally |
| `POST /mark` | 405 | saves a mark (needs `X-Mark: 1`; optional `X-Heard: 0`, `X-Icao`) |
| `GET /history`, `/history.json` | 404 | marks table and summary |
| anything else | 404 / 405 | 404 / 405 |

## Noise model (heuristic, tunable)
- Class base level at 300 m (jet, heavy, turboprop, helicopter, light ...), minus `20*log10(distance/300)`,
  minus 2 dB per km for air absorption.
- Thresholds: **audible 50 dBA** ("hearing now" = red blinking), noticeable 55, loud 70.
- Calibration idea: compare the estimated dBA of "heard" vs "could not hear" marks on the history page.

## Daily stats panel
Per local day (UTC-3): flights detected within the radius (25 km), flights that disturbed only while inside 12.5 km, flights that were audible
(estimated dBA >= 50), the loudest of those, minutes disturbed (trapezoid over one-minute samples,
gaps over 150 s are capped) and an hour-by-hour strip. Open on desktop, collapsed on phones.

## Data stored
- **Mark** (Firestore): `ts` (ISO with offset), `heard`/`noisy` (bool), `source`, `note`, `aircraft`
  {icao, flight, airline, type, dist_now_m, alt_m, est_now_dba, est_cpa_dba} or null.
- **Day tally** (Cloud Storage): `aircraft` map by icao, `disturbed_s`, `hours_s[24]`, `last_ts`.
- **Attackers list** (Cloud Storage `stats-attackers.json`, public service only): per address that probed a scanner path, used a
  forbidden method or failed a login: first/last time, count, kinds, reverse-DNS name (+ whether the forward lookup confirms it).
  Newest 300 kept; written at most once a minute per instance. Ordinary visitors are never listed.
- No visitor data is stored beyond that. The page only knows the hospital's coordinates.

## Configuration
`config.toml` (git-ignored; see `config.example.toml`) or environment variables:

| Variable | Meaning |
|---|---|
| `HOME_LAT`, `HOME_LON` | center point (overrides config) |
| `FLIGHTNOISE_MODE=public` | read-only anonymous mode |
| `APP_PASSWORD` | enables the password layer (min 16 chars); user name is `flight` |
| `REPORTS_STORE` | `file` (default), `firestore`, `dynamodb` |
| `STATS_STORE`, `STATS_BUCKET` | `gcs` + bucket name in production; files under `stats/` locally |
| `STATS_WRITE=1` | let a non-public instance write the tally |
| `FLIGHTNOISE_OPEN=1` | allow an open server on a private network (local only) |

## Security model (summary)
- Private site: Google sign-in (IAP) **and** Basic password, lockout after 5 failures in 10 min.
- Public site: read-only methods only, per-IP rate limit, no storage credentials.
- ADS-B input is untrusted: ids regex-checked, callsigns stripped, numbers range-clamped.
- Strict CSP with nonces, `Referrer-Policy: strict-origin` (OpenStreetMap tiles need a referrer),
  HSTS, no sniffing, no framing, generic error bodies.
- JSON security logs (scanner probes, failed logins, lockouts, CSRF blocks, rate limits) go to
  Cloud Logging; alert policies email the owner.
- Log retention: `_Default` bucket is 1 day (set 2026-12-28, by choice, to keep nothing longer than a day). Alerts still fire
  on live events; the crawler/visitor reports only see the last 24 h. The break-in list is in Cloud Storage, not in logs.
- Real client IP is the rightmost public entry of `X-Forwarded-For` (verified against Cloud Run logs).

## Run and test
```bash
python3 -m unittest discover -s tests            # 53 tests
python3 -m flightnoise serve --demo --port 8771  # local demo, synthetic traffic
python3 -m flightnoise serve --port 8772         # local, live traffic (needs config.toml or HOME_LAT/LON)
```
Run from the project folder (`flight_noise/`), not from its parent.

## Deploy (summary; details in README and in the private operations file)
1. `deploy/gcp_deploy.sh` creates the private service with IAP.
2. The public service, stats bucket, scheduler job and custom domain were created by hand with
   `gcloud` and the Cloud Run domain-mapping API; they are **not scripted yet** (see backlog).
3. **Automatic deploys:** every push to `main` runs `.github/workflows/ci-cd.yml` (see below).
4. Manual redeploy of either service: `gcloud run deploy <service> --source .` (settings are kept).

- Glossary tooltips and EN / PT-BR switch: texts in `flightnoise/glossary.py`, behaviour in the `PAGE` script in `flightnoise/cli.py`.

## CI/CD (GitHub Actions)
- `pull_request`: unit tests + container build. `push` to `main`: tests, build and push one image to
  Artifact Registry, deploy **both** services with that image, smoke test, automatic rollback on failure.
- **Keyless:** GitHub's OIDC token is exchanged through Workload Identity Federation for a short-lived
  token of the `github-deployer` service account. No key file exists. The provider only accepts
  tokens from this repository's `main` branch, so forks, pull requests and other branches cannot deploy.
- `github-deployer` has `roles/run.developer` (project), `artifactregistry.writer` (one repo) and
  `serviceAccountUser` on the two runtime accounts. It cannot change who may invoke a service.
- The workflow reads four repository secrets (ids, not credentials): `GCP_PROJECT_ID`,
  `GCP_PROJECT_NUMBER`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`. They are masked in the public logs.
- One-time Google-side setup: `deploy/gcp_github_cicd.sh` (idempotent). Old images are cleaned up
  (keep 5 newest, delete older than 7 days).
- Rollback by hand: `gcloud run services update-traffic <service> --to-revisions <REVISION>=100`.

## Definition of done: keep the words in step with the behaviour
Whenever you change a setting, a threshold or a rule, the visible text must change in the same PR. Before saying it is done:
1. `grep -rn` the old value and the concept name across `flightnoise/glossary.py` (UI strings, GLOSSARY, FAQ, META_DESC),
   `PAGE` in `cli.py`, `README.md` and this file. Update every place, in both languages (pt-BR numbers use a decimal comma).
2. Numbers in texts come from config placeholders (`{aud} {lo} {hi} {radius} {dradius}`), never typed by hand. A new setting
   that users can see gets a placeholder in `glossary._lim` and `glossary.bundle`.
3. A new visible element on the home page must look right in all three designs (`flightnoise/designs.py`; compare with `/?design=1`, `2`, `3`). Check the six places users read: page intro, meta description (<= 160 chars), glossary tooltips, FAQ, dashboard labels, and the documentation page (`docspage.py`).
4. `tests/test_texts.py` fails if a configured number is not mentioned in the texts or a placeholder is left unfilled; add the
   new setting there.
5. Look at the page in the browser (`/` and `/en`) before opening the PR.

## Git conventions
- A merge guard blocks pushes to `main`; work goes on feature branches and a pull request.
- Push uses a repo-only deploy key via `core.sshCommand` in this repo's git config.
- Merging to `main` **deploys to production**; the pull request is the gate, so review before merging.
- Commit author is the GitHub no-reply identity. Commits end with the Claude co-author line.

## Known limits and backlog
- Budget cutoff logic is unit-tested; a real unlink of billing has never been triggered.
- Google sign-in app is in "Testing" mode (token refresh about every 7 days); consent screen name is "test".
- IAP audit logs are off, so stranger attempts blocked at Google's edge are not visible.
- Time disturbed is sampled once a minute (about a minute of error per event).
- Straight-line flight prediction only; dBA values are ballpark until calibrated with marks.
- Deploy scripts do not yet cover the public service, bucket, scheduler job or domain mapping
  (the CI/CD identity is scripted in `deploy/gcp_github_cicd.sh`).
- AWS Lambda wrapper has not been updated for the history page, public mode or stats.
- Custom domain is on the public site only; IAP on a custom domain needs a load balancer (~US$18/month).
- `main` is protected by the GitHub ruleset `protect-main`: pull request required (0 approvals), the `test` check must pass, no force pushes, no deletion.
