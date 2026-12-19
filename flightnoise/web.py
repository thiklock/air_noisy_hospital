"""Shared web layer: routes, password auth, report persistence.

Used by `python -m flightnoise serve` (local, Docker, Cloud Run) and the AWS Lambda handler.
Stdlib only: Firestore and DynamoDB are reached without client libraries (Firestore via REST).
"""
from __future__ import annotations

import base64
import hmac
import ipaddress
import json
import os
import re
import secrets
import time
import urllib.request
from pathlib import Path

from . import cli

USER = "flight"
MIN_PASSWORD = 16

# Paths that only scanners and attackers ask for on an app like this.
SCANNER = re.compile(
    r"(\.env|\.git|\.aws|\.ssh|wp-|wordpress|xmlrpc|phpmyadmin|phpinfo|\.php|\.asp|cgi-bin|/admin|/manager|"
    r"/actuator|/console|/vendor|/etc/passwd|\.\./|%2e%2e|/shell|/boaform|/solr|/jenkins|\.bak|\.sql)", re.I)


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
    def __init__(self, cfg, demo=False, password=None, saver=None, throttle=None, clock=time.time, public=False):
        self.cfg, self.demo, self.password, self.saver = cfg, demo, password, saver
        self.public, self.rate = public, RateLimit()
        self.throttle, self.clock = throttle or Throttle(), clock
        self.t0 = clock()
        self._cache = (0.0, None)
        self._seen_ok: dict[str, float] = {}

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
            self._cache = (now, cli.rows_json(cli.analyse(cli.fetch(self.cfg, self.demo, self.t0), self.cfg)))
        return self._cache[1]

    @staticmethod
    def _r(status, body, ctype="application/json", extra=None, nonce=None):
        csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; "
               "img-src 'self' data: https://tile.openstreetmap.org https://t.plnspttrs.net; "
               "connect-src 'self' https://api.planespotters.net; style-src-attr 'unsafe-inline'")
        if nonce:
            csp += f"; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'"
        h = {"Content-Type": ctype, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
             "X-Frame-Options": "DENY", "Referrer-Policy": "strict-origin", "Content-Security-Policy": csp,
             "Strict-Transport-Security": "max-age=31536000", "Cross-Origin-Opener-Policy": "same-origin",
             "Cross-Origin-Resource-Policy": "same-origin",
             "Permissions-Policy": "geolocation=(), camera=(), microphone=(), payment=()"}
        h.update(extra or {})
        return status, h, body.encode() if isinstance(body, str) else body

    def respond(self, method: str, path: str, headers: dict, peer: str | None = None) -> tuple[int, dict, bytes]:
        """headers must have lower-case keys. peer is the TCP peer address."""
        now, path = self.clock(), path.split("?")[0]
        ip = client_ip(headers, peer)
        ctx = dict(ip=ip, method=method, path=path, ua=headers.get("user-agent", ""),
                   xff=headers.get("x-forwarded-for", ""))
        if SCANNER.search(path):
            log("WARNING", "scanner_probe", **ctx)
        allowed = "GET" if self.public else "GET, POST"
        if method not in allowed.split(", "):
            log("WARNING", "bad_method", **ctx)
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
        if method == "GET" and path == "/":
            nonce = secrets.token_urlsafe(16)
            home = {**self.cfg["home"], "map": self.cfg["ui"]["map"], "readonly": self.public}
            page = cli.PAGE.replace("__HOME__", json.dumps(home)).replace("<style>", f'<style nonce="{nonce}">') \
                .replace("<script>", f'<script nonce="{nonce}">')
            if self.public:   # the public page carries no marking UI at all
                page = re.sub(r"<div id=marks>.*?</div>\s*</div>", "", page, flags=re.S)
            return self._r(200, page, "text/html; charset=utf-8", nonce=nonce)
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


def make_saver(demo: bool):
    store = os.environ.get("REPORTS_STORE", "file")
    if store == "firestore":
        return firestore_saver()
    if store == "dynamodb":
        return dynamodb_saver(os.environ["REPORTS_TABLE"])
    return file_saver(demo)
