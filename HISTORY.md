# flightnoise: history

Chronological log of what was built, decided and learned, so the project can be picked up later.
Times are local (Florianopolis, UTC-3) unless marked UTC. Commit hashes refer to this repo.
Companion docs: [PROJECT.md](PROJECT.md) (how it works now), README.md (usage).

## Key decisions at a glance

| Date | Decision | Why |
|---|---|---|
| 2026-12-09 | Python standard library only | no dependencies to install, tiny container, nothing to patch |
| 2026-12-09 | adsb.fi as the default ADS-B source | adsb.lol was blocked on the owner's network, airplanes.live unreachable |
| 2026-12-09 | Center the map on Hospital Florianopolis (Canto), not a house | shared public place; no home address in code or site |
| 2026-12-09 | Heuristic noise model (class level at 300 m, distance, absorption) | no sensor data yet; marks are meant to calibrate it |
| 2026-12-19 | Google Cloud Run instead of AWS Lambda | AWS account setup never completed; Cloud Run's free tier fits |
| 2026-12-19 | Hard budget cutoff at R$100/month (billing unlink) | the service is public; protects against a surprise bill |
| 2026-12-30 | Hard cutoff lowered to R$20/month | a second project (the serverless data platform) now shares the budget; R$20 is the user's monthly maximum |
| 2026-12-19 | Two services: public read-only + private marking | public must stay open; marks need real protection |
| 2026-12-19 | Public service gets no database permissions | a break-in there cannot read or write the marks |
| 2026-12-19 | Daily stats in Cloud Storage, filled by a 1-minute scheduler job | the server scales to zero, so memory cannot hold the day |
| 2026-12-21 | Public page listing break-in attempts (IP, DNS, last date) | owner wants attackers visible; only scanner paths, forbidden methods and failed logins count, never ordinary visitors |
| 2026-12-19 | Cloud Run domain mapping, not a load balancer | free; a load balancer is about US$18/month |
| 2026-12-19 | Declined Google's offer to connect to the DNS account | a manual TXT record is a smaller permission than an OAuth grant |

## 2026-12-09 (Wednesday): first version, containers, GitHub

- **16:54** Request: watch aircraft over the owner's home and warn about noise. Built the core:
  `geo.py` (closest point of approach in a local east/north frame), `noise.py` (dBA estimate),
  ADS-B fetch and a CLI with `check` and `watch`.
- **17:11** Opened the live table in the browser. **17:13** Added airline names (ICAO callsign prefix
  map) and a "route" link per flight (globe.adsb.fi).
- **17:15** Sort by closest pass. Rows and a banner **blink red** when the plane is audible
  (estimated outdoor level >= 50 dBA).
- **17:17** adsb.lol did not work from this network, so the default source became adsb.fi.
- **17:21** Photo card for the selected aircraft and its position relative to the viewer.
- **17:24** Real map tiles under the radar. Dark CARTO tiles need an API key, so OpenStreetMap tiles
  with a CSS invert were used; tiles had to live in a persistent layer so the 5-second refresh did not cancel them.
- **17:26** First mark saved (no aircraft nearby). The address had first been geocoded to Sao Paulo by
  mistake and was corrected to Florianopolis.
- **17:27:59** Marked GOL GLO1989 (B738, 4.7 km, estimated 61 dBA) as heard overhead. 17:30 TAM4613,
  18:25 GOL GLO7692, 20:01 another mark with no aircraft nearby. These five are the original history.
- **17:31** Center moved to **Hospital Florianopolis, Canto**.
- **17:32-17:33** Researched Brazilian aircraft-noise rules and put them in a page footnote:
  Codigo Brasileiro de Aeronautica (Lei 7.565/1986), ANAC RBAC 161 (noise zoning plans), RBAC 36
  (aircraft noise limits), the airport operator's noise commission, and ANAC's Fala.BR complaint channel.
- **17:34** Center icon changed from a house to a hospital.
- **17:36** Asked for a cheap AWS deploy; **17:41** asked to containerize and push to GitHub first.
  **17:52** `Dockerfile` written and tested locally.
- **18:02** Decided on a private repo, then **18:22** the repo was created on GitHub and **18:23** the
  owner allowed it to be public as long as no key is exposed.
- **18:03** First commit `d20d8f4` on branch `initial-import` (the merge guard blocks `main`).
- **18:24-18:26** Push failed (the SSH key belonged to a different GitHub account). Fixed with a
  repo-only deploy key and `core.sshCommand` using `-F /dev/null -i <key> -o IdentitiesOnly=yes`.
- **18:47** Installed the AWS CLI and tried to log in; login never completed.
- **22:38** Owner asked to schedule the PC to shut down in 20 minutes (unrelated chore).

## 2026-12-19 (Saturday): Google Cloud, security, public site, stats, domain

### Morning: move to Google Cloud and cost safety
- **08:42-08:43** Owner started AWS account creation, then switched: deploy on Google Cloud instead.
  `deploy/gcp_deploy.sh` created 08:44. **08:52** gcloud CLI installed and signed in.
- **08:55** Budget alert at R$5 (early warning).
- **09:00-09:05** Hard stop at R$100/month: budget -> Pub/Sub -> Cloud Function `budget-cutoff`, which
  removes the billing account from the project. Unit-tested; never triggered for real.
- **09:06** Owner asked for real security and for logging of any hacking attempt. Added input
  sanitization of ADS-B data, HTML escaping, nonce-based CSP, login lockout (5 failures in 10 min,
  global lock on floods), CSRF header check, generic error bodies, JSON security logs
  (events: `auth_failed`, `lockout`, `scanner_probe`, `csrf_blocked`, ...). An attack drill confirmed logging.
- **09:11** "Add sign-in first": Google sign-in (IAP) in front of the app. **09:14** Deploy approved.
- **09:15** First Cloud Run revision (private, `--no-allow-unauthenticated`, max 1 instance, 256 MB).

### Google sign-in setup (09:15-10:19)
Troubles worth remembering, since a project without an organization behaves differently:
- The IAP service agent did not exist: `gcloud services identity create` is beta-only and the error was
  swallowed. Created through the Service Usage REST API instead; `gcp_deploy.sh` was fixed (10:00).
- Concurrent IAM policy changes returned etag conflicts; fixed with a retry loop.
- Google Auth Platform branding wizard finished at 09:41; the page still returned "Empty OAuth
  client ID(s)/secret(s)" because a project outside an organization needs a **custom OAuth client**
  (cannot be created from the command line). Web-application client created in the console at 09:46,
  redirect URI `https://iap.googleapis.com/v1/oauth/clientIds/<CLIENT_ID>:handleRedirect` added.
- OAuth secrets are shown only once. One secret was exposed on screen during the setup and was
  replaced. The first attempt to save the client in the IAP settings was lost because the browser tab
  was reloaded before saving; saved properly at about 10:16.
- **10:19** Login worked end to end. The map showed "Access blocked" because the site sent
  `Referrer-Policy: no-referrer` and OpenStreetMap tiles require a referrer. Changed to
  `strict-origin` and redeployed (revision 00002, 10:19). Tests: 39.
- Security alert policies installed (about 10:20): attack activity (>5 events in 5 min) and brute-force lockout.
- **10:26** Log review: no attacks; the only failed logins were the owner's own.

### Public site and private marking (10:28-10:41)
- **10:28** Request: make the site publicly accessible, while a private area lets the owner mark
  flights they could **not** hear, stored somewhere.
- Built public mode (`FLIGHTNOISE_MODE=public`): GET only, per-IP rate limit (120/min), no marking UI
  in the page, no storage. Private mode gained "I hear it" / "I can't hear it" buttons that mark the
  selected plane (or the nearest), stored in Firestore with `heard: true/false`.
- **10:30** Deployed `flightnoise-public` (anonymous, own service account with no roles, max 2
  instances) and updated the private service. Tests: 43.
- **10:31-10:32** Verified a real save from the private page into Firestore, then deleted the test record.
- **10:34** Commit `981f8e3` pushed on branch `gcp-public-private-split`.
- A flood alert for the public site was added (>50 rate-limited requests in 5 min); scanner probes on
  the public site deliberately do not alert, because bots hit it all day.

### History page and import (10:34-10:41)
- **10:34-10:37** `/history` and `/history.json` on the private site (counts of heard vs could not
  hear with average estimated dBA, to calibrate the model). Marks now carry a timezone offset.
  Commit `7633455`, deployed 10:37. Tests: 48.
- **10:37** The five original local marks were copied into Firestore (ids derived from the timestamp,
  so re-running does not duplicate; Dec 9 stamps read as UTC-3).
- **10:41** Confirmed what is public: the public site answers, `/history` is 404 there, the private site redirects to sign-in.

### Daily stats panel (10:44-10:56)
- **10:44** Request: a mini dashboard on the right (collapsed on phones) with flights detected today,
  the radius, how many disturbed the hospital with the loudest dBA, and hours disturbed.
- Server is stateless, so the day's tally is stored: one Cloud Storage object per day, compare-and-swap
  updates; the public service writes, the private one reads. Bucket created 10:47.
- Cloud Scheduler job `flightnoise-tick` calls `/tick` every minute (created 10:48, first run 10:52).
- Testing on a phone-sized viewport found that the page had **no viewport meta tag**, so phones
  showed it at desktop width and the panel would not have collapsed. Fixed; the table now scrolls sideways.
- Commit `f44152c` (10:51). Tests: 53.
- First real tally: 2 aircraft detected, 1 audible (about 56 dBA).
- **10:56** Cost check: R$0.03 for December so far across the whole billing account, forecast about R$0.06.

### Custom domain (11:06-11:26)
- **11:06** Request: serve the project at a subdomain called `<subdomain>` on the owner's GoDaddy domain.
- Cloud Run domain mapping created through the REST API (the beta gcloud component would have changed
  the local SDK). It first failed with "not authorized to administer the domain".
- **11:07-11:08** Added two DNS records at GoDaddy: a TXT record (Google Search Console domain
  verification, done manually, declining Google's offer to connect to the GoDaddy account) and a CNAME
  `<subdomain>` -> `ghs.googlehosted.com`. Existing records for the main site were not touched.
  Search Console reported the domain as verified.
- **11:11** Mapping recreated (the earlier failure status was cached). **11:19:49** certificate issued.
- **11:20-11:26** HTTPS reset the connection for about 6 minutes while the certificate reached Google's
  servers (both curl and Chrome showed `ERR_CONNECTION_CLOSED`); **11:26** live, all checks passed.

### Housekeeping
- **11:27-11:29** Confirmed everything is on GitHub; found and removed an accidentally committed demo
  stats folder (commit `3e91a7d`, now git-ignored). Scanned all commits for secrets and personal data:
  none found (only the hospital's public coordinates appear, in tests).
- **11:31** Wrote `PROJECT.md`, this file, and a private operations file.

### Continuous deployment (11:35-)
- **11:35** Request: deploy automatically with a GitHub Action whenever `main` changes.
- Chose **keyless** authentication (Workload Identity Federation) over a stored key: nothing to leak or rotate.
  The provider trusts only this repository's `main` branch. Script: `deploy/gcp_github_cicd.sh`.
- New service account `github-deployer` with the minimum roles (run.developer, one Artifact Registry
  repo, act-as on the two runtime accounts). Old images are cleaned up automatically.
- Workflow `.github/workflows/ci-cd.yml`: tests and container build on pull requests; on `main` it also
  builds, pushes, deploys both services, smoke tests (public 200/404/405, private sign-in redirect,
  no mark buttons on the public page) and rolls back on failure. Project ids are masked in public logs.
- Four repository secrets added on GitHub (ids only). A test of the deployer by impersonation failed
  because the owner lacks the token-creator role on it; left to the first real run instead.
- **11:44** PR #1 merged; first automatic deploy from `main` succeeded (tests, deploy of both services, smoke test; rollback not needed).
- Added GitHub ruleset `protect-main` on `main`: pull request required, `test` check must pass, no force push or deletion.
- **14:52** The docs-only deploy was rolled back by mistake: the new public revision answered its first request with a 502 (cold start) and the smoke test had no retry. Services were put back on the latest revision by hand. Fix: warm-up and retries in the smoke test, and `--to-latest` after each deploy so a past rollback cannot leave traffic pinned.
- **12:05** Added the hover glossary (every column and dashboard term explained, numbers taken from the config) and an EN / PT-BR switch remembered in the browser. Legislation footnote and history page stay English for now.
- **12:30** Portuguese (PT-BR) is now the default language. Added `deploy/visitors_report.py` (and `flightnoise/visitors.py`) to see who visits and who scans. First report, covering the first ~2 hours public: about 30 outside addresses, a dozen automated scanners and certificate-watchers (they appeared minutes after the HTTPS certificate was issued), no probing for sensitive files, no failed logins on the private site from anyone but the owner. Only public data was reachable.
- **12:45** Page title changed from "Flights near home" to a statement of purpose: flights disturbing the rest and agonizing the patients of Hospital Florianópolis (both languages; the browser tab title follows).
- **13:20** Owner decided the public page should be found by search engines, as long as it stays safe. Audit of the live public site first: security headers, HSTS, TLS 1.3 only, odd methods (405), traversal, oversized input, spoofed X-Forwarded-For and wrong Host header all handled; no `robots.txt` existed. Added `robots.txt`, Portuguese title/description/Open Graph, server-rendered intro text, `index, follow` only on the public home page and `noindex, nofollow` on every other response (including the whole private site).
- **Analytics:** created a free Google Analytics 4 property and web stream for the public site; added an opt-in consent banner and a CSP-safe loader, enabled via `FLIGHTNOISE_GA_ID` on the public service only.
- **SEO:** added real `/en` and pt-BR pages with `hreflang`, canonical URLs, Open Graph/Twitter image, JSON-LD (FAQ), sitemap, favicon, an `<h1>`, and crawlable FAQ + glossary text. Needs `FLIGHTNOISE_PUBLIC_URL` on the public service.
- **Crawler report:** `visitors_report.py --crawlers` verifies crawler identity by reverse+forward DNS and shows what each one fetches and whether it obeys robots.txt. Hour bars got an instant tooltip. Git history rewritten so every commit is by the owner only.
- **Radius:** detection, list and map stay at 25 km (`source.radius_km`); a flight only counts as disturbing (hearing-now flash, disturbed flights, time disturbed, hour bars) while inside 12.5 km (`alert.disturb_radius_km`). A changed radius starts the day's stats tally afresh; numbers print with a decimal comma in Portuguese.

## Lessons learned
- A Google Cloud project without an organization needs a custom OAuth client for IAP; do that first.
- OpenStreetMap tile servers reject requests without a referrer: keep `strict-origin`, never `no-referrer`.
- Always test on a phone-sized viewport; a missing viewport tag silently breaks all responsive CSS.
- OAuth client secrets are shown once; copy them from the creation pop-up, and never reload the
  settings page before pressing Save.
- After a Cloud Run domain mapping reports ready, allow about 5-15 minutes before HTTPS works.
- Never `pkill -f` a pattern that appears in your own command line; stop servers by port instead.
- Google billing numbers lag by hours; budget alerts and reports can both read zero on the day of use.
