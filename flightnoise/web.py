"""Shared web layer: routes, password auth, report persistence.

Used by `python -m flightnoise serve` (local, Docker, Cloud Run) and the AWS Lambda handler.
Stdlib only: Firestore and DynamoDB are reached without client libraries (Firestore via REST).
"""
from __future__ import annotations

import base64
import hmac
import html
import ipaddress
import json
import os
import re
import secrets
import time
import urllib.request
from pathlib import Path

from . import attackers as attmod, cli, datapage, dbtpage, designs, docspage, glossary, seo, stats as statsmod

USER = "flight"
MIN_PASSWORD = 16

# Paths that only scanners and attackers ask for on an app like this.
SCANNER = re.compile(
    r"(\.env|\.git|\.aws|\.ssh|wp-|wordpress|xmlrpc|phpmyadmin|phpinfo|\.php|\.asp|cgi-bin|/admin|/manager|"
    r"/actuator|/console|/vendor|/etc/passwd|\.\./|%2e%2e|/shell|/boaform|/solr|/jenkins|\.bak|\.sql)", re.I)


STATIC_DIR = Path(__file__).parent / "static"
STATIC_FILES = {"/og.png": ("og.png", "image/png"), "/favicon.ico": ("favicon.ico", "image/x-icon"),
                "/icon-192.png": ("icon-192.png", "image/png")}
GA_ID = re.compile(r"^G-[A-Z0-9]{4,14}$")   # Google Analytics 4 measurement id


def _t(v, n=200):
    return str(v)[:n]


def log(severity: str, event: str, **fields) -> None:
    """One JSON line on stdout. Cloud Run / Cloud Logging turns it into a structured, filterable entry."""
    rec = {"severity": severity, "message": f"security: {event}", "event": event}
    rec.update({k: _t(v) for k, v in fields.items()})
    print(json.dumps(rec, ensure_ascii=True), flush=True)


def _public(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_unspecified or a.is_reserved)


def client_ip(headers: dict, peer: str | None = None) -> str:
    """Real client address. Behind Cloud Run the TCP peer is Google's proxy, so use X-Forwarded-For,
    reading from the right: entries on the left can be forged by the client, the right ones are added by Google."""
    if peer and _public(peer):
        return peer
    for ip in reversed([p.strip() for p in headers.get("x-forwarded-for", "").split(",") if p.strip()]):
        if _public(ip):
            return ip
    return peer or "unknown"


class Throttle:
    """Lock an address after repeated failed logins, and lock everyone if the whole service is under attack."""

    def __init__(self, per_ip=5, window=600, ip_lock=900, global_max=30, global_lock=300):
        self.per_ip, self.window, self.ip_lock = per_ip, window, ip_lock
        self.global_max, self.global_lock = global_max, global_lock
        self.fails: dict[str, list[float]] = {}
        self.lock_until: dict[str, float] = {}
        self.all_fails: list[float] = []
        self.global_until = 0.0

    def remaining(self, ip: str, now: float) -> int:
        return int(max(self.lock_until.get(ip, 0), self.global_until) - now) + 1 if \
            max(self.lock_until.get(ip, 0), self.global_until) > now else 0

    def fail(self, ip: str, now: float) -> str | None:
        """Record a failed login. Returns 'ip' / 'global' if that failure caused a new lockout."""
        recent = [t for t in self.fails.get(ip, []) if now - t < self.window] + [now]
        self.fails[ip] = recent
        self.all_fails = [t for t in self.all_fails if now - t < self.window] + [now]
        if len(self.fails) > 5000:  # bound memory under a flood of spoofed addresses
            self.fails = {k: v for k, v in self.fails.items() if k in self.lock_until or k == ip}
        if len(self.all_fails) >= self.global_max and self.global_until <= now:
            self.global_until = now + self.global_lock
            return "global"
        if len(recent) >= self.per_ip and self.lock_until.get(ip, 0) <= now:
            self.lock_until[ip] = now + self.ip_lock
            return "ip"
        return None

    def success(self, ip: str) -> None:
        self.fails.pop(ip, None)


HISTORY_PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Flight noise: history</title>
<style>body{font:15px system-ui,sans-serif;margin:1rem;max-width:1000px}table{border-collapse:collapse;width:100%}
td,th{padding:.3rem .5rem;border-bottom:1px solid #ddd;text-align:left}.h{color:#b00020;font-weight:600}.n{color:#2e7d32;font-weight:600}
.box{display:inline-block;margin:.3rem 1rem .6rem 0;padding:.5rem .8rem;background:#f4f4f4;border-radius:6px}small{color:#666}</style>
<h2>Marks history</h2><p><a href="/">&larr; back to live view</a></p><div id=sum></div><table id=tb></table>
<p><small>Times are shown in your browser's timezone. "Est. dBA" is what the model predicted at the moment you marked.</small></p>
<script>
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const avg=a=>a.length?(a.reduce((x,y)=>x+y,0)/a.length).toFixed(1):'-';
fetch('/history.json').then(r=>r.json()).then(L=>{
 if(!Array.isArray(L)){tb.innerHTML='<tr><td>Could not load history.</td></tr>';return}
 const dba=r=>r.aircraft&&r.aircraft.est_now_dba!=null?+r.aircraft.est_now_dba:null;
 const heard=L.filter(r=>r.heard!==false),quiet=L.filter(r=>r.heard===false);
 const a=heard.map(dba).filter(x=>x!==null),b=quiet.map(dba).filter(x=>x!==null);
 sum.innerHTML='<span class=box>Heard: <b>'+heard.length+'</b> (avg est. '+avg(a)+' dBA)</span>'+
  '<span class=box>Could not hear: <b>'+quiet.length+'</b> (avg est. '+avg(b)+' dBA)</span>'+
  '<br><small>If "could not hear" marks have estimates near or above the "heard" ones, the model is too pessimistic for your home.</small>';
 tb.innerHTML='<tr><th>When</th><th>Result</th><th>Flight</th><th>Airline</th><th>Type</th><th>Distance</th><th>Est. dBA now</th><th>Est. dBA closest</th></tr>'+
  L.map(r=>{const x=r.aircraft||{},h=r.heard!==false,d=new Date(r.ts);
   return '<tr><td>'+esc(isNaN(d)?r.ts:d.toLocaleString())+'</td><td class='+(h?'h':'n')+'>'+(h?'Heard':'Could not hear')+'</td><td>'+esc(x.flight||'-')+'</td><td>'+esc(x.airline||'')+'</td><td>'+esc(x.type||'')+'</td><td>'+(x.dist_now_m!=null?esc((x.dist_now_m/1000).toFixed(1))+' km':'-')+'</td><td>'+esc(x.est_now_dba!=null?x.est_now_dba:'-')+'</td><td>'+esc(x.est_cpa_dba!=null?x.est_cpa_dba:'-')+'</td></tr>'}).join('')+(L.length?'':'<tr><td colspan=8>No marks yet.</td></tr>');
}).catch(()=>{tb.innerHTML='<tr><td>Could not load history.</td></tr>'});
</script>"""


class RateLimit:
    """Per-address request cap for the public site (fixed window), bounded in memory."""

    def __init__(self, max_requests=120, window=60):
        self.max, self.window = max_requests, window
        self.hits: dict[str, tuple[float, int]] = {}

    def allow(self, ip: str, now: float) -> bool:
        start, n = self.hits.get(ip, (now, 0))
        if now - start >= self.window:
            start, n = now, 0
        self.hits[ip] = (start, n + 1)
        if len(self.hits) > 5000:
            self.hits = {k: v for k, v in self.hits.items() if now - v[0] < self.window}
        return n + 1 <= self.max


ICAO = re.compile(r"^[0-9a-z]{6}$")


class App:
    def __init__(self, cfg, demo=False, password=None, saver=None, throttle=None, clock=time.time, public=False, loader=None,
                 stats=None, stats_write=False, ga_id=None):
        self.cfg, self.demo, self.password, self.saver = cfg, demo, password, saver
        ga = ga_id if ga_id is not None else os.environ.get("FLIGHTNOISE_GA_ID", "")
        self.ga_id = ga if public and GA_ID.match(ga or "") else None   # analytics only ever on the public page
        self.base = seo.clean_base(os.environ.get("FLIGHTNOISE_PUBLIC_URL")) if public else None   # absolute URLs for SEO tags
        self.public, self.rate, self.loader = public, RateLimit(), loader
        self.stats, self.stats_write, self._last_rec, self._stats_cache = stats, stats_write, 0.0, (0.0, None)
        self.throttle, self.clock = throttle or Throttle(), clock
        self.ledger = attmod.Ledger(stats, clock) if stats and stats_write else None   # who tried to break in
        self.data_on = bool(public and stats)                 # the data page only needs the public stats store (read-only)
        self._data_cache = (0.0, None)
        self.t0 = clock()
        self._cache = (0.0, None)
        self._seen_ok: dict[str, float] = {}

    def _data_summary(self, now):
        """The data platform's published summary, cached for 5 minutes; a failure just shows the empty state."""
        if now - self._data_cache[0] > 300:
            try:
                self._data_cache = (now, self.stats.read("datasummary"))
            except Exception as e:      # noqa: BLE001  the page must never break a request
                log("WARNING", "data_summary_failed", error=type(e).__name__)
                self._data_cache = (now, None)
        return self._data_cache[1]

    @property
    def _menu_on(self):
        return self.public                      # the public site always has the documentation entry

    def _menu_show(self):
        """Optional menu entries this instance really serves (a link must never lead to a 404)."""
        return tuple(k for k, on in (("docs", self.public), ("data", self.data_on), ("attackers", bool(self.ledger))) if on)

    def note_attack(self, ip, kind):
        if self.ledger:
            try:
                self.ledger.note(ip, kind)
            except Exception as e:      # the list must never break a request
                log("ERROR", "attackers_failed", error=e)

    def authed(self, headers) -> bool:
        if not self.password:
            return True
        auth = headers.get("authorization", "")
        if not auth.startswith("Basic "):
            return False
        try:
            given = base64.b64decode(auth[6:], validate=True).decode()
        except Exception:
            return False
        return hmac.compare_digest(given.encode(), f"{USER}:{self.password}".encode())

    def rows(self):
        """Cache upstream ADS-B fetches for 4 s so several open tabs don't hammer the free API."""
        now = self.clock()
        if self._cache[1] is None or now - self._cache[0] > 4:
            an = cli.analyse(cli.fetch(self.cfg, self.demo, self.t0), self.cfg)
            self._cache = (now, cli.rows_json(an))
            self._record(an, now)
        return self._cache[1]

    def _record(self, an, now):
        """Fold this sample into the day's stats (at most once a minute per instance; never breaks the page)."""
        if not (self.stats and self.stats_write) or now - self._last_rec < 50:
            return
        self._last_rec = now
        a, r = self.cfg["alert"], self.cfg["source"]["radius_km"]
        day = statsmod.day_and_hour(now)[0]
        try:
            # a changed radius starts the day's tally afresh, so one tally never mixes two radii
            d = a["disturb_radius_km"]
            self.stats.update(day, lambda st: statsmod.record(
                st if st and st.get("radius_km") == r and st.get("disturb_km") == d else statsmod.empty(day, r, a["audible_dba"], d), an, now))
        except Exception as e:
            log("ERROR", "stats_failed", error=e)

    def stats_summary(self):
        now = self.clock()
        if self._stats_cache[1] is None or now - self._stats_cache[0] > 20:
            a, r = self.cfg["alert"], self.cfg["source"]["radius_km"]
            day = statsmod.day_and_hour(now)[0]
            st = self.stats.read(day) if self.stats else None
            self._stats_cache = (now, statsmod.summary(st, day, r, a["audible_dba"]))
        return self._stats_cache[1]

    @staticmethod
    def _r(status, body, ctype="application/json", extra=None, nonce=None, ga=False):
        csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; "
               "img-src 'self' data: https://tile.openstreetmap.org https://t.plnspttrs.net; "
               "connect-src 'self' https://api.planespotters.net; style-src-attr 'unsafe-inline'")
        if nonce:
            csp += f"; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'"
        if ga:   # Google Analytics, only when configured and only on the public home page (loaded after consent)
            csp = (csp.replace("img-src 'self' data:", "img-src 'self' data: https://*.google-analytics.com https://*.googletagmanager.com")
                   .replace("connect-src 'self'", "connect-src 'self' https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com")
                   .replace(f"script-src 'nonce-{nonce}'", f"script-src 'nonce-{nonce}' https://www.googletagmanager.com"))
        h = {"Content-Type": ctype, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
             "X-Frame-Options": "DENY", "Referrer-Policy": "strict-origin", "Content-Security-Policy": csp,
             "Strict-Transport-Security": "max-age=31536000", "Cross-Origin-Opener-Policy": "same-origin",
             "Cross-Origin-Resource-Policy": "same-origin",
             "Permissions-Policy": "geolocation=(), camera=(), microphone=(), payment=()",
             "X-Robots-Tag": "noindex, nofollow"}   # default: never index; only the public home page opts in
        h.update(extra or {})
        return status, h, body.encode() if isinstance(body, str) else body

    def respond(self, method: str, path: str, headers: dict, peer: str | None = None) -> tuple[int, dict, bytes]:
        """headers must have lower-case keys. peer is the TCP peer address."""
        now, query, path = self.clock(), path.partition("?")[2], path.split("?")[0]
        ip = client_ip(headers, peer)
        ctx = dict(ip=ip, method=method, path=path, ua=headers.get("user-agent", ""),
                   xff=headers.get("x-forwarded-for", ""))
        if SCANNER.search(path):
            log("WARNING", "scanner_probe", **ctx)
            self.note_attack(ip, "probe")
        allowed = "GET" if self.public else "GET, POST"
        if method not in allowed.split(", "):
            log("WARNING", "bad_method", **ctx)
            self.note_attack(ip, "method")
            return self._r(405, json.dumps({"error": "method not allowed"}), extra={"Allow": allowed})
        if self.public and not self.rate.allow(ip, now):
            log("WARNING", "rate_limited", **ctx)
            return self._r(429, "Too many requests", "text/plain", {"Retry-After": "60"})
        wait = self.throttle.remaining(ip, now)
        if wait:  # even correct credentials are refused while locked, so a guess cannot be confirmed
            log("ERROR", "blocked_locked_out", retry_after=wait, **ctx)
            return self._r(429, "Too many failed attempts", "text/plain", {"Retry-After": str(wait)})
        if self.password and not self.authed(headers):
            if headers.get("authorization"):
                try:
                    user = base64.b64decode(headers["authorization"][6:]).decode().split(":", 1)[0]
                except Exception:
                    user = "<unparseable>"
                log("WARNING", "auth_failed", user=user, **ctx)
                self.note_attack(ip, "login")
                lock = self.throttle.fail(ip, now)
                if lock:
                    log("ERROR", "lockout", scope=lock, **ctx)
            else:
                log("INFO", "auth_required", **ctx)
            return self._r(401, "Authentication required", "text/plain", {"WWW-Authenticate": 'Basic realm="flightnoise"'})
        if self.password:
            self.throttle.success(ip)
            if now - self._seen_ok.get(ip, 0) > 1800:
                self._seen_ok[ip] = now
                log("NOTICE", "auth_ok", **ctx)
        if method == "GET" and path in ("/", "/en"):
            nonce = secrets.token_urlsafe(16)
            lang = "en" if path == "/en" else "pt"
            home = {**self.cfg["home"], "map": self.cfg["ui"]["map"], "readonly": self.public, "ga": self.ga_id, "lang": lang}
            texts = glossary.seo(self.cfg, lang)
            d = designs.pick(query) if self.public else 0           # random look on each load of the public page
            page = cli.PAGE.replace("__D__", str(d)).replace("__DESIGN__", designs.css(d)).replace("__SWITCH__", designs.switcher(d)) \
                .replace("__HEAD__", seo.head(self.cfg, lang, self.base, self.public, seo.today_utc(now))) \
                .replace("__ARTICLE__", glossary.article_html(self.cfg, lang) if self.public else "") \
                .replace("__LANG__", "pt-BR" if lang == "pt" else "en") \
                .replace("__MENU_CSS__", attmod.MENU_CSS if self._menu_on else "") \
                .replace("__MENU__", attmod.menu_html(lang, "home", self._menu_show()) if self._menu_on else "") \
                .replace("__ATTACKERS__", attmod.link_html(lang) if self.public and self.ledger else "") \
                .replace("__TITLE__", html.escape(texts["title"], quote=True)) \
                .replace("__DESC__", html.escape(texts["intro"], quote=True)).replace("__HOME__", json.dumps(home)).replace("__I18N__", glossary.bundle(self.cfg)).replace("<style>", f'<style nonce="{nonce}">') \
                .replace("<script>", f'<script nonce="{nonce}">')
            if self.public:   # the public page carries no marking UI at all
                page = re.sub(r"<div id=marks>.*?</div>\s*</div>", "", page, flags=re.S)
            return self._r(200, page, "text/html; charset=utf-8", nonce=nonce, ga=bool(self.ga_id),
                           extra={"X-Robots-Tag": "index, follow, max-image-preview:large"} if self.public else None)
        if method == "GET" and self.data_on and path in datapage.PATH.values():
            nonce = secrets.token_urlsafe(16)
            lang = "en" if path == datapage.PATH["en"] else "pt"
            menu = attmod.menu_html(lang, "data", self._menu_show())
            return self._r(200, datapage.page(self._data_summary(now), lang, nonce, attmod.MENU_CSS, menu), "text/html; charset=utf-8", nonce=nonce)
        if method == "GET" and self.public and path in dbtpage.PATH.values():
            nonce = secrets.token_urlsafe(16)
            lang = "en" if path == dbtpage.PATH["en"] else "pt"
            menu = attmod.menu_html(lang, "docs", self._menu_show())
            summary = self._data_summary(now) if self.data_on else None
            return self._r(200, dbtpage.page(summary, lang, nonce, attmod.MENU_CSS, menu, docspage.subnav(lang, "dbt"), docspage.PATH[lang]),
                           "text/html; charset=utf-8", nonce=nonce)
        if method == "GET" and self.public and path in docspage.PATH.values():
            nonce = secrets.token_urlsafe(16)
            lang = "en" if path == docspage.PATH["en"] else "pt"
            links = {"home": attmod.HOME_PATH[lang], **({"data": datapage.PATH[lang]} if self.data_on else {}),
                     **({"attackers": attmod.PATH[lang]} if self.ledger else {})}
            menu = attmod.menu_html(lang, "docs", self._menu_show())
            return self._r(200, docspage.page(self.cfg, lang, nonce, attmod.MENU_CSS, menu, links), "text/html; charset=utf-8", nonce=nonce)
        if method == "GET" and self.public and self.ledger and path in (attmod.PATH["pt"], attmod.PATH["en"]):
            nonce = secrets.token_urlsafe(16)
            lang = "en" if path == attmod.PATH["en"] else "pt"
            return self._r(200, attmod.page(self.ledger.listing(), lang, nonce, tuple(k for k in self._menu_show() if k != "attackers")), "text/html; charset=utf-8", nonce=nonce)
        if method == "GET" and path == "/robots.txt":
            body = ("User-agent: *\nAllow: /\nDisallow: /mark\nDisallow: /history\nDisallow: /tick\n" if self.public
                    else "User-agent: *\nDisallow: /\n")
            if self.base:
                body += f"\nSitemap: {self.base}/sitemap.xml\n"
            return self._r(200, body, "text/plain; charset=utf-8")
        if method == "GET" and path == "/sitemap.xml" and self.base:
            return self._r(200, seo.sitemap(self.base, seo.today_utc(now)), "application/xml; charset=utf-8",
                           {"X-Robots-Tag": "noindex", "Cache-Control": "public, max-age=3600"})
        if method == "GET" and path in STATIC_FILES and self.public:
            name, ctype = STATIC_FILES[path]
            try:
                data = (STATIC_DIR / name).read_bytes()
            except OSError:
                return self._r(404, json.dumps({"error": "not found"}))
            return self._r(200, data, ctype, {"Cache-Control": "public, max-age=86400", "Cross-Origin-Resource-Policy": "cross-origin"})
        if method == "GET" and path == "/history" and not self.public:
            nonce = secrets.token_urlsafe(16)
            page = HISTORY_PAGE.replace("<style>", f'<style nonce="{nonce}">').replace("<script>", f'<script nonce="{nonce}">')
            return self._r(200, page, "text/html; charset=utf-8", nonce=nonce)
        if method == "GET" and path == "/history.json" and not self.public:
            try:
                return self._r(200, json.dumps(self.loader() if self.loader else []))
            except Exception as e:
                log("ERROR", "history_failed", error=e, **ctx)
                return self._r(500, json.dumps({"error": "could not load"}))
        if method == "GET" and path == "/tick":   # lets a scheduler keep the day's tally going when nobody is watching
            try:
                self.rows()
            except Exception as e:
                log("ERROR", "upstream_error", error=e, **ctx)
            return self._r(204, "")
        if method == "GET" and path == "/stats.json":
            try:
                return self._r(200, json.dumps(self.stats_summary()))
            except Exception as e:
                log("ERROR", "stats_failed", error=e, **ctx)
                return self._r(500, json.dumps({"error": "could not load"}))
        if method == "GET" and path == "/api":
            try:
                return self._r(200, json.dumps(self.rows()))
            except Exception as e:
                log("ERROR", "upstream_error", error=e, **ctx)
                return self._r(502, json.dumps({"error": "upstream unavailable"}))
        if method == "POST" and path == "/mark":
            if headers.get("x-mark") != "1" or headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                log("WARNING", "csrf_blocked", site=headers.get("sec-fetch-site", ""), **ctx)
                return self._r(403, json.dumps({"error": "forbidden"}))
            heard = headers.get("x-heard", "1") != "0"
            icao = headers.get("x-icao", "").strip().lower() or None
            if icao and not ICAO.match(icao):
                return self._r(400, json.dumps({"error": "bad request"}))
            try:
                rec = cli.build_report(self.cfg, self.demo, self.t0, heard=heard, icao=icao)
                if self.saver:
                    self.saver(rec)
            except Exception as e:
                log("ERROR", "save_failed", error=e, **ctx)
                return self._r(500, json.dumps({"error": "could not save"}))
            return self._r(200, json.dumps(rec))
        log("WARNING", "not_found", **ctx)
        return self._r(404, json.dumps({"error": "not found"}))


# ---- report storage -------------------------------------------------------

def file_saver(demo: bool):
    path = Path("reports.demo.jsonl" if demo else "reports.jsonl")

    def save(rec):
        with path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
    return save


def dynamodb_saver(table: str):
    def save(rec):
        import boto3  # available in the Lambda runtime
        boto3.client("dynamodb").put_item(TableName=table, Item={
            "pk": {"S": "report"}, "ts": {"S": rec["ts"]}, "data": {"S": json.dumps(rec)}})
    return save


def _metadata(path: str) -> str:
    req = urllib.request.Request("http://metadata.google.internal/computeMetadata/v1/" + path,
                                 headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.read().decode()


def firestore_saver():
    """Write reports to Firestore (default database) using the Cloud Run service account."""
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")

    def save(rec):
        nonlocal project
        token = json.loads(_metadata("instance/service-accounts/default/token"))["access_token"]
        project = project or _metadata("project/project-id")
        url = f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/reports"
        body = {"fields": {"ts": {"stringValue": rec["ts"]}, "data": {"stringValue": json.dumps(rec)}}}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
    return save


def file_loader(demo: bool, limit=300):
    path = Path("reports.demo.jsonl" if demo else "reports.jsonl")

    def load():
        if not path.exists():
            return []
        out = []
        for line in path.read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return sorted(out, key=lambda r: str(r.get("ts", "")), reverse=True)[:limit]
    return load


def firestore_loader(limit=300):
    """Newest reports first, via a Firestore structured query (REST) as the Cloud Run service account."""
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")

    def load():
        nonlocal project
        token = json.loads(_metadata("instance/service-accounts/default/token"))["access_token"]
        project = project or _metadata("project/project-id")
        url = f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents:runQuery"
        q = {"structuredQuery": {"from": [{"collectionId": "reports"}], "limit": limit,
                                 "orderBy": [{"field": {"fieldPath": "ts"}, "direction": "DESCENDING"}]}}
        req = urllib.request.Request(url, data=json.dumps(q).encode(), method="POST", headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        out = []
        for row in json.load(urllib.request.urlopen(req, timeout=10)):
            doc = row.get("document")
            if doc:
                try:
                    out.append(json.loads(doc["fields"]["data"]["stringValue"]))
                except (KeyError, ValueError):
                    continue
        return out
    return load


def dynamodb_loader(table: str, limit=300):
    def load():
        import boto3
        r = boto3.client("dynamodb").query(TableName=table, KeyConditionExpression="pk = :p",
                                           ExpressionAttributeValues={":p": {"S": "report"}},
                                           ScanIndexForward=False, Limit=limit)
        return [json.loads(i["data"]["S"]) for i in r.get("Items", [])]
    return load


def make_loader(demo: bool):
    store = os.environ.get("REPORTS_STORE", "file")
    if store == "firestore":
        return firestore_loader()
    if store == "dynamodb":
        return dynamodb_loader(os.environ["REPORTS_TABLE"])
    return file_loader(demo)


def make_saver(demo: bool):
    store = os.environ.get("REPORTS_STORE", "file")
    if store == "firestore":
        return firestore_saver()
    if store == "dynamodb":
        return dynamodb_saver(os.environ["REPORTS_TABLE"])
    return file_saver(demo)
