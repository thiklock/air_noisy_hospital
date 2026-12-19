"""Sort the people and programs that touch the site into groups, from Cloud Run request logs.

Pure functions, no network: `deploy/visitors_report.py` fetches the logs and prints the report.
Heuristics, not proof: an address that looks like a scanner might be a person, and the other way round.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

PROBE_PATHS = re.compile(
    r"(\.env|\.git|\.aws|\.ssh|wp-|wordpress|xmlrpc|phpmyadmin|phpinfo|admin|login|config|actuator|cgi-bin|"
    r"vendor/|\.php|\.asp|backup|\.sql|\.zip|\.bak|server-status|solr|jenkins|console|shell|/etc/|passwd|"
    r"\.\./|%2e%2e)", re.I)
KNOWN_SCANNERS = re.compile(
    r"(modat|onyphe|censys|shodan|shadowserver|zgrab|masscan|nmap|forestengine|rust_sniffer|ct-watcher|"
    r"scam-hunter|binaryedge|internet-?census|netcraft|paloalto|leakix|criminalip|fofa|quake|netlas|"
    r"securitytrails|projectdiscovery|nuclei|expanse|stretchoid|internetmeasurement|probe)", re.I)
CRAWLERS = re.compile(r"(bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|telegram|discord|"
                      r"embedly|linkedin|slack|skype|urlscan|google-read-aloud)", re.I)
SCRIPTS = re.compile(r"^(curl|wget|python|go-http|java|okhttp|libwww|aiohttp|axios|node-fetch|httpx|postman)", re.I)

ORDER = ["probe", "known scanner", "crawler / link preview", "script", "deploy check", "browser", "you", "scheduler"]


def path_of(url: str) -> str:
    rest = url.split("://", 1)[-1]
    return "/" + rest.split("/", 1)[1].split("?")[0] if "/" in rest else "/"


def classify(reqs: list[dict], rdns: str = "", mine: bool = False) -> tuple[str, list[str]]:
    """One address, all its requests (dicts: method, path, status, ua). Returns (group, reasons)."""
    uas = " ".join({r["ua"] for r in reqs})
    paths = {(r["method"], r["path"]) for r in reqs}
    why: list[str] = []
    if all(r["ua"].startswith("Google-Cloud-Scheduler") for r in reqs):
        return "scheduler", ["Cloud Scheduler tick"]
    if mine:
        return "you", ["address is on your own list"]
    hits = sorted({r["path"] for r in reqs if PROBE_PATHS.search(r["path"])})
    if hits:
        return "probe", ["asked for " + ", ".join(hits[:5])]
    named = KNOWN_SCANNERS.search(uas + " " + rdns)
    if named:
        return "known scanner", [f"name matches '{named.group(1).lower()}'"]
    if ("GET", "/history") in paths and ("POST", "/mark") in paths and SCRIPTS.match(next(iter({r['ua'] for r in reqs}), "")):
        return "deploy check", ["GET /history + POST /mark, the smoke test pattern"]
    if CRAWLERS.search(uas):
        return "crawler / link preview", ["user agent looks like a crawler or link preview"]
    if SCRIPTS.match(uas):
        return "script", ["command-line or library user agent"]
    if re.search(r"(compute|amazonaws|googleusercontent|vps|server|cloud|hosting|your-server|contabo|ovh|digitalocean|linode|vultr|scanner)", rdns, re.I):
        return "known scanner", [f"browser-like agent from a data-centre host ({rdns})"]
    return "browser", ["ordinary browser user agent"]


def parse(entries: list[dict]) -> dict[str, list[dict]]:
    """Group gcloud log entries by client address."""
    by: dict[str, list[dict]] = defaultdict(list)
    for e in entries:
        h = e.get("httpRequest") or {}
        if not h.get("remoteIp"):
            continue
        by[h["remoteIp"]].append({
            "ts": e.get("timestamp", ""), "method": h.get("requestMethod", ""), "path": path_of(h.get("requestUrl", "")),
            "status": h.get("status"), "ua": h.get("userAgent") or "", "service": (e.get("resource") or {}).get("labels", {}).get("service_name", "")})
    return by


def summarize(by: dict[str, list[dict]], mine: set[str] = frozenset(), rdns: dict[str, str] | None = None) -> list[dict]:
    rdns = rdns or {}
    out = []
    for ip, reqs in by.items():
        group, why = classify(reqs, rdns.get(ip, ""), ip in mine)
        reqs.sort(key=lambda r: r["ts"])
        out.append({"ip": ip, "group": group, "why": why, "n": len(reqs), "first": reqs[0]["ts"], "last": reqs[-1]["ts"],
                    "rdns": rdns.get(ip, ""), "paths": Counter((r["method"], r["path"], r["status"]) for r in reqs),
                    "ua": Counter(r["ua"][:80] for r in reqs).most_common(2)})
    out.sort(key=lambda v: (ORDER.index(v["group"]), -v["n"]))
    return out
