"""Crawler behaviour: who they really are, what they fetch, and whether they obey robots.txt.

Pure functions, no network. `deploy/visitors_report.py --crawlers` does the DNS lookups and passes the results in.
Identity is checked the way Google and Bing document it: reverse DNS of the address must end in the operator's
domain AND a forward lookup of that name must give the same address. A user agent alone proves nothing.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

# name, user-agent regex, reverse-DNS suffixes that prove it (empty = operator publishes IP lists, not checkable here)
KNOWN = [
    ("Googlebot", r"googlebot|google-inspectiontool|googleother|storebot-google|apis-google|adsbot-google|google-read-aloud",
     (".googlebot.com", ".google.com", ".googleusercontent.com")),
    ("Bingbot", r"bingbot|bingpreview|msnbot", (".search.msn.com",)),
    ("Applebot", r"applebot", (".applebot.apple.com",)),
    ("DuckDuckBot", r"duckduckbot|duckassistbot", ()),
    ("YandexBot", r"yandex", (".yandex.ru", ".yandex.net", ".yandex.com")),
    ("Baidu", r"baiduspider", (".baidu.com", ".baidu.jp")),
    ("Facebook preview", r"facebookexternalhit|meta-externalagent|facebot", (".facebook.com", ".fbsv.net", ".tfbnw.net")),
    ("OpenAI", r"gptbot|oai-searchbot|chatgpt-user", ()),
    ("Anthropic", r"claudebot|claude-web|claude-user|claude-searchbot", ()),
    ("Perplexity", r"perplexity", ()),
    ("Amazonbot", r"amazonbot", (".crawl.amazonbot.amazon",)),
    ("ByteDance", r"bytespider|bytedance", ()),
    ("Common Crawl", r"ccbot", ()),
    ("SEO tools", r"ahrefsbot|semrushbot|mj12bot|dotbot|petalbot|serpstatbot|dataforseo", ()),
    ("Link previews", r"whatsapp|telegrambot|discordbot|slackbot|twitterbot|linkedinbot|skypeuripreview|embedly|"
                      r"preview|urlscan", ()),
]
_COMPILED = [(n, re.compile(rx, re.I), suf) for n, rx, suf in KNOWN]
GENERIC = re.compile(r"(bot|crawl|spider|slurp)", re.I)

# What robots.txt on the public site forbids (keep in step with the /robots.txt route in web.py).
DISALLOWED = ("/mark", "/history", "/tick")


def claimed(ua: str) -> tuple[str, tuple] | None:
    """Which known crawler does this user agent claim to be? None when it is not a recognised crawler."""
    for name, rx, suf in _COMPILED:
        if rx.search(ua or ""):
            return name, suf
    return ("Other bot", ()) if GENERIC.search(ua or "") else None


def verify(name: str, suffixes: tuple, ip: str, rdns: str, forward: set[str]) -> str:
    """'verified', 'spoofed' (claims a name it cannot prove) or 'unverifiable' (operator has no rDNS scheme)."""
    if not suffixes:
        return "unverifiable"
    if rdns and rdns.lower().endswith(suffixes) and ip in forward:
        return "verified"
    return "spoofed"


def disallowed_hit(path: str) -> bool:
    return any(path == d or path.startswith(d + "/") for d in DISALLOWED)


def behaviour(by: dict[str, list[dict]], rdns: dict[str, str] | None = None,
              forward: dict[str, set[str]] | None = None) -> list[dict]:
    """One row per claimed crawler: addresses, identity check, requests per day, paths, robots.txt compliance."""
    rdns, forward = rdns or {}, forward or {}
    rows: dict[str, dict] = {}
    for ip, reqs in by.items():
        for q in reqs:
            c = claimed(q["ua"])
            if not c or q["ua"].startswith("Google-Cloud-Scheduler"):
                continue
            name, suf = c
            row = rows.setdefault(name, {"name": name, "ips": {}, "n": 0, "days": Counter(), "paths": Counter(),
                                         "robots": 0, "ignored_robots": Counter(), "first": q["ts"], "last": q["ts"],
                                         "status": Counter(), "uas": Counter()})
            ident = verify(name, suf, ip, rdns.get(ip, ""), forward.get(ip, set()))
            row["ips"][ip] = ident
            row["n"] += 1
            row["days"][q["ts"][:10]] += 1
            row["status"][q["status"]] += 1
            row["uas"][q["ua"][:90]] += 1
            row["first"], row["last"] = min(row["first"], q["ts"]), max(row["last"], q["ts"])
            if q["path"] == "/robots.txt":
                row["robots"] += 1
            else:
                row["paths"][q["path"]] += 1
            if disallowed_hit(q["path"]):
                row["ignored_robots"][q["path"]] += 1
    out = list(rows.values())
    for r in out:
        idents = set(r["ips"].values())
        r["identity"] = ("spoofed" if "spoofed" in idents else "verified" if idents == {"verified"}
                         else "unverifiable" if idents == {"unverifiable"} else "mixed")
        r["obeys_robots"] = not r["ignored_robots"]
        r["read_robots_first"] = r["robots"] > 0
    out.sort(key=lambda r: -r["n"])
    return out
