"""Search-engine markup for the public page: canonical + hreflang, Open Graph, JSON-LD and the sitemap.

Pure functions. Absolute URLs come only from the configured public base URL (never from request headers,
which a visitor controls), so nothing here can be steered by a forged Host header.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from html import escape

from . import glossary

BASE_RE = re.compile(r"^https://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d+)?$")
OG_LOCALE = {"pt": "pt_BR", "en": "en_US"}
LANG_TAG = {"pt": "pt-BR", "en": "en"}
PATH = {"pt": "/", "en": "/en"}
SITE_NAME = {"pt": "Ruído de aeronaves – Hospital Florianópolis", "en": "Aircraft noise – Hospital Florianópolis"}


def clean_base(v: str | None) -> str | None:
    v = (v or "").strip().rstrip("/")
    return v if BASE_RE.match(v) else None


def jsonld(cfg: dict, lang: str, base: str, today: str) -> str:
    """One JSON-LD graph: site, page (about the hospital's location) and the FAQ. Safe to embed in a script tag."""
    s, url = glossary.seo(cfg, lang), base + PATH[lang]
    h = cfg["home"]
    place = {"@type": "Place", "name": "Hospital Florianópolis",
             "address": {"@type": "PostalAddress", "addressLocality": "Florianópolis", "addressRegion": "SC", "addressCountry": "BR"}}
    if isinstance(h.get("lat"), (int, float)) and isinstance(h.get("lon"), (int, float)):
        place["geo"] = {"@type": "GeoCoordinates", "latitude": round(h["lat"], 3), "longitude": round(h["lon"], 3)}
    graph = [
        {"@type": "WebSite", "@id": base + "/#site", "url": base + "/", "name": SITE_NAME[lang],
         "inLanguage": [LANG_TAG["pt"], LANG_TAG["en"]]},
        {"@type": "WebPage", "@id": url + "#page", "url": url, "name": s["title"], "description": s["desc"],
         "inLanguage": LANG_TAG[lang], "isPartOf": {"@id": base + "/#site"}, "dateModified": today,
         "primaryImageOfPage": {"@type": "ImageObject", "url": base + "/og.png", "width": 1200, "height": 630},
         "about": place},
        {"@type": "FAQPage", "@id": url + "#faq", "inLanguage": LANG_TAG[lang],
         "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                        for q, a in glossary.faq(cfg, lang)]},
    ]
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")


def head(cfg: dict, lang: str, base: str | None, public: bool, today: str) -> str:
    """Everything that goes in <head> after the title."""
    s = glossary.seo(cfg, lang)
    e = lambda v: escape(v, quote=True)  # noqa: E731
    out = [f'<meta name=description content="{e(s["desc"])}">',
           f'<meta name=robots content="{"index,follow,max-image-preview:large" if public else "noindex,nofollow"}">',
           '<meta name=theme-color content="#0b1220">']
    if base:
        url = base + PATH[lang]
        out += [f'<link rel=canonical href="{e(url)}">']
        if public:
            out += [f'<link rel=alternate hreflang="{LANG_TAG[k]}" href="{e(base + PATH[k])}">' for k in ("pt", "en")]
            out += [f'<link rel=alternate hreflang=x-default href="{e(base + "/")}">']
        img = base + "/og.png"
        out += [f'<link rel=icon href="{e(base)}/favicon.ico" sizes=48x48><link rel=apple-touch-icon href="{e(base)}/icon-192.png">',
                f'<meta property=og:type content=website><meta property=og:site_name content="{e(SITE_NAME[lang])}">',
                f'<meta property=og:url content="{e(url)}"><meta property=og:title content="{e(s["title"])}">',
                f'<meta property=og:description content="{e(s["desc"])}"><meta property=og:locale content={OG_LOCALE[lang]}>',
                f'<meta property=og:locale:alternate content={OG_LOCALE["en" if lang == "pt" else "pt"]}>',
                f'<meta property=og:image content="{e(img)}"><meta property=og:image:width content=1200><meta property=og:image:height content=630>',
                f'<meta property=og:image:alt content="{e(s["title"])}">',
                f'<meta name=twitter:card content=summary_large_image><meta name=twitter:title content="{e(s["title"])}">',
                f'<meta name=twitter:description content="{e(s["desc"])}"><meta name=twitter:image content="{e(img)}">']
        if public:
            out += [f'<script type="application/ld+json">{jsonld(cfg, lang, base, today)}</script>']
    else:
        out += [f'<meta property=og:type content=website><meta property=og:title content="{e(s["title"])}">',
                f'<meta property=og:description content="{e(s["desc"])}">']
    return "\n".join(out) + "\n"


def sitemap(base: str, today: str) -> str:
    alts = "".join(f'<xhtml:link rel="alternate" hreflang="{LANG_TAG[k]}" href="{base + PATH[k]}"/>' for k in ("pt", "en")) \
        + f'<xhtml:link rel="alternate" hreflang="x-default" href="{base}/"/>'
    urls = "".join(f"<url><loc>{base + PATH[k]}</loc><lastmod>{today}</lastmod><changefreq>always</changefreq>"
                   f"<priority>{'1.0' if k == 'pt' else '0.8'}</priority>{alts}</url>" for k in ("pt", "en"))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:xhtml="http://www.w3.org/1999/xhtml">{urls}</urlset>\n')


def today_utc(now: float) -> str:
    return dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime("%Y-%m-%d")
