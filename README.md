# flightnoise

Checks which aircraft are about to pass over your home and estimates how loud they'll be.

## How it works
1. Pull live ADS-B traffic around home (adsb.fi (default; adsb.lol and airplanes.live also supported), no API key).
2. Extrapolate each aircraft in a straight line, finding its closest point of approach (CPA).
3. Estimate outdoor dBA at CPA from aircraft class, distance and absorption (heuristic, tunable).
4. Classify as quiet / noticeable / loud, print a table, log events to `flights.jsonl`, and in
   `watch` mode raise a desktop notification.

## Use
```bash
cp config.example.toml config.toml   # put your own lat/lon in; config.toml stays local
python3 -m flightnoise check --demo --lat -23.5 --lon -46.6   # offline synthetic traffic
python3 -m flightnoise check         # one live snapshot
python3 -m flightnoise watch         # poll every 15 s, notify on noticeable/loud
python3 -m unittest discover -s tests -t .
```

## Privacy
Live queries send your coordinates (rounded to 4 decimals) to the chosen ADS-B provider.
Nothing is geocoded, and the address itself is never stored.

### Search engine optimisation (public site)
Set `FLIGHTNOISE_PUBLIC_URL=https://your.domain` on the **public** service to switch on the absolute-URL tags: canonical,
`hreflang` (pt-BR at `/`, English at `/en`), Open Graph / Twitter card with `/og.png`, JSON-LD (WebSite, WebPage, FAQPage),
`/sitemap.xml` and the `Sitemap:` line in `/robots.txt`. The URL only comes from this setting, never from request headers.
The FAQ and glossary are rendered as plain HTML (`glossary.article_html`) so they can be indexed without running scripts.
Images are regenerated with `python3 deploy/make_assets.py` (needs Pillow). The private service stays `noindex`.

### Crawler behaviour
`python3 deploy/visitors_report.py --crawlers [--days 30]` shows, per crawler (Googlebot, Bingbot, AI bots, link previews...):
whether its identity is real (reverse + forward DNS), requests per day, which paths it fetches, status codes, whether it
read `robots.txt` and whether it ignores it. Request logs are kept 24 hours only (since 2026-12-28), so run it daily if you want a record, or read the break-in list on the public site, which is stored apart.

### Google Analytics (optional, public site only)
Set `FLIGHTNOISE_GA_ID=G-XXXXXXXXXX` on the **public** service to enable it. It is off by default and never active on the
private service. A banner asks visitors (PT/EN) and the Google script loads only after "Accept" (choice kept in
localStorage; a "Cookies" button reopens it). IP anonymisation is on and ad/Google-signals personalisation is off. The CSP
is widened for Google hosts on the home page response only, and still has no `unsafe-inline`/`unsafe-eval` for scripts.

## Known limits / next steps
- Straight-line prediction only; no use of runway/approach procedures.
- dBA levels are ballpark. Calibrate with `[levels]` overrides after comparing against what you hear.
- Add: a phone microphone or sound-meter log to fit the model, quiet hours, a daily summary,
  Telegram/ntfy push, and a timeline of historical flight patterns from `flights.jsonl`.

## Docker
```bash
docker build -t flightnoise .
docker run --rm -p 127.0.0.1:8080:8080 -e FLIGHTNOISE_OPEN=1 \
  -v "$PWD/config.toml:/app/config.toml:ro" flightnoise      # http://localhost:8080
```
Add `-e APP_PASSWORD=...` instead of `FLIGHTNOISE_OPEN=1` to require a password (user name `flight`).
Without one, the server refuses to listen on a non-local address. Keep the published port bound to 127.0.0.1.

## Deploy to Google Cloud Run (about $0/month)
Cloud Run scales to zero and has an always-free tier. Reports are saved in Firestore. Install the
[gcloud CLI](https://cloud.google.com/sdk/docs/install), create a project with billing enabled, then:
```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
APP_PASSWORD="a-strong-password" ./deploy/gcp_deploy.sh   # prints the URL; user name is "flight"
# Access is Google sign-in (IAP) limited to your account, then the password. A project with no organization needs a
# one-time console step: the script prints it. PUBLIC=1 skips sign-in (password only).
./deploy/gcp_teardown.sh                                  # removes the service (saved reports are kept)
```
The deployed service holds your coordinates and password as environment variables in your own project.
Set a budget alert (Billing -> Budgets) so a mistake cannot surprise you.

## Deploy to AWS Lambda (alternative)
`./deploy/aws_deploy.sh` and `./deploy/aws_teardown.sh` do the same on AWS (Lambda container + DynamoDB).
Needs Docker and AWS CLI v2 signed in.

## Security
- **Authentication:** HTTP Basic over HTTPS (user `flight`), password of at least 16 characters (stored in Secret Manager on GCP).
  Five failed logins lock an address for 15 minutes (even the correct password is refused while locked); 30 failures
  across all addresses lock everyone for 5 minutes.
- **Untrusted input:** ADS-B data is attacker-controllable, so identifiers are character-restricted and numbers range-checked
  server-side, and everything is HTML-escaped in the browser. A strict nonce-based Content-Security-Policy blocks injected scripts.
- **Headers:** CSP, X-Frame-Options DENY, HSTS, nosniff, no-referrer. CSRF on `/mark` is blocked by a custom header plus `Sec-Fetch-Site`.
- **Logging:** every security event is one JSON log line (`event`: `auth_failed`, `lockout`, `blocked_locked_out`, `scanner_probe`,
  `bad_method`, `csrf_blocked`, `auth_ok`, ...) with `ip`, `path`, `ua`, `xff`. Passwords and Authorization headers are never logged.
  On GCP these become Cloud Logging entries: filter with `jsonPayload.event="auth_failed"`.
- **Alerts (GCP):** `./deploy/gcp_security_alerts.sh` emails you on bursts of attack events and on any lockout.
- **Spending cap (GCP):** `./deploy/gcp_budget_cutoff.sh` unlinks billing at the budget limit.

## Public site + private marking site (GCP)

One image, two Cloud Run services:

| Service | Access | Can do |
|---|---|---|
| `flightnoise-public` | anyone, no login | read-only dashboard (`FLIGHTNOISE_MODE=public`). `/` and `/api` only; every other method is 405. Per-IP rate limit (120 req/min). Runs as `flightnoise-public-sa`, which has **no IAM roles**, so it cannot touch Firestore. |
| `flightnoise` | Google sign-in (IAP) + app password | same view plus "I hear it" / "I can't hear it" buttons. Marks go to Firestore `reports` with `heard: true/false`. |

Deploy the public one with:

    gcloud run deploy flightnoise-public --source . --region us-central1 --allow-unauthenticated --no-iap \
      --service-account flightnoise-public-sa@PROJECT.iam.gserviceaccount.com --max-instances 2 \
      --set-env-vars FLIGHTNOISE_MODE=public,HOME_LAT=...,HOME_LON=...

## Daily stats panel

A side panel ("Today at the hospital") shows, for the current day (Florianópolis time, UTC-3): flights detected within the
radius, flights that were audible (estimated dBA at the hospital >= `audible_dba`), the loudest one, and the time disturbed
(total plus an hour-by-hour strip). It is open on desktop and collapsed on phones.

The server is stateless, so the tally is stored: `stats/` files locally, or one small Cloud Storage object per day
(`STATS_STORE=gcs`, `STATS_BUCKET=...`) in production, updated with compare-and-swap. Only the public service writes
(`flightnoise-public-sa` has `objectUser` on that one bucket); the private service only reads (`objectViewer`).
Cloud Scheduler job `flightnoise-tick` calls `GET /tick` on the public service every minute so the day keeps counting when
nobody has the page open. Time disturbed is sampled once a minute, so it is accurate to about a minute per event.

## Continuous deployment (GitHub Actions)
Pull requests run the tests and a container build. When `main` changes, `.github/workflows/ci-cd.yml`
tests, builds one image, deploys it to both Cloud Run services, smoke-tests them and rolls back
automatically if a check fails. Authentication is keyless (Workload Identity Federation) and limited to
this repository's `main` branch. Set it up once with `deploy/gcp_github_cicd.sh`, then store the four
values it prints as repository secrets (`GCP_PROJECT_ID`, `GCP_PROJECT_NUMBER`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`).

## Glossary and language
Every column and dashboard label is a dotted-underline term: hover (or tap, or focus with the keyboard) to see a
tooltip explaining it (CPA, in_s, dBA, severity, AGL, and so on). The numbers in the explanations (audible, noticeable
and loud levels, radius) come from the running configuration. The **EN / PT-BR** switch at the top changes the whole
page; the choice is remembered in the browser, and Portuguese (PT-BR) is the default. All texts live in
`flightnoise/glossary.py`; `tests/test_glossary.py` fails if a term or label is missing in either language.
The legislation footnote and the private history page are still English only.

## Who is visiting? (scanner tracking)
`python3 deploy/visitors_report.py` reads the Cloud Run request logs and groups every address into: probe (asked for
`.env`, admin pages and similar), known scanner (named internet scanners, or browser-like agents from data-centre hosts),
crawler / link preview, script, deploy check (our own smoke test), browser, you and scheduler. Use `--days`, `--service`
(`flightnoise` for the private site), `--json`, and mark your own addresses with `--mine` or `FLIGHTNOISE_MY_IPS`.
The groups are heuristics. Request logs are kept 24 hours (set by `deploy/gcp_security_alerts.sh`); the app also writes JSON security events
(`not_found`, `bad_method`, `scanner_probe`, `rate_limited`) that the alert policies watch.

## Search engines
The public home page is indexable: it has a Portuguese title and description, Open Graph tags, visible intro text in the
HTML (so crawlers need no JavaScript) and `X-Robots-Tag: index, follow`. Every other response (the JSON feeds, errors,
`robots.txt`, and everything on the private site) carries `X-Robots-Tag: noindex, nofollow`. `/robots.txt` allows `/` and
disallows `/mark`, `/history` and `/tick`; the private site's `robots.txt` disallows everything. To speed up discovery,
add the site in Google Search Console and Bing Webmaster Tools and request indexing of the home page.

## Data page
`/dados` (`/en/data`) shows charts of flights per day and per hour, the most frequent airlines, and whether the noise model agrees with the people
who marked a plane. It is drawn on the server as plain SVG from one small JSON summary (key `datasummary`) that the data platform
(`local_tik_data_platform/gcp`, step `/publish`) writes into the stats bucket every 30 minutes. The public service only reads it and has no
database access. Until the first summary exists the page says so.

## Documentation page
`/documentacao` (`/en/docs`) explains the project, the monitor, the marks, the data, the limits and privacy. Its thresholds and radii come from the same
placeholders as the FAQ, so it follows `config.toml`. Edit the text in `flightnoise/docspage.py` (both languages) when behaviour changes.
`/documentacao/dbt` (`/en/docs/dbt`) is a sub-tab about the dbt modelling (medallion layers and star schema). Its explanations live in `flightnoise/dbtpage.py`; the model list and
the star diagram come from the data platform's published summary (`dbt` block), so adding or changing a dbt model needs no edit here.

## Home page designs
The public home page has three looks (radar, paper, glass) that differ only in CSS (`flightnoise/designs.py`): one is picked at random on every load,
and `/?design=1`, `2` or `3` pins one. Content, script and element ids are identical; the private service keeps the original look.
