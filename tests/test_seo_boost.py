import json
import os
import re
import unittest
from unittest import mock

from flightnoise import glossary, seo
from flightnoise.cli import load_config
from flightnoise.web import App

BASE = "https://flight-noise-flp.tik.rocks"


def app(public=True, base=BASE):
    env = {"FLIGHTNOISE_PUBLIC_URL": base} if base else {}
    with mock.patch.dict(os.environ, env, clear=False):
        if not base:
            os.environ.pop("FLIGHTNOISE_PUBLIC_URL", None)
        return App(load_config(None), True, None, None, public=public, ga_id="")


def get(a, path):
    st, h, body = a.respond("GET", path, {}, "1.1.1.1")
    return st, h, body


class Seo(unittest.TestCase):
    def test_pt_home_has_canonical_hreflang_og_and_jsonld(self):
        st, h, body = get(app(), "/")
        page = body.decode()
        self.assertEqual(st, 200)
        self.assertIn("<html lang=pt-BR>", page)
        self.assertIn(f'<link rel=canonical href="{BASE}/">', page)
        self.assertIn(f'hreflang="pt-BR" href="{BASE}/"', page)
        self.assertIn(f'hreflang="en" href="{BASE}/en"', page)
        self.assertIn(f'hreflang=x-default href="{BASE}/"', page)
        self.assertIn(f'og:image content="{BASE}/og.png"', page)
        self.assertIn("twitter:card content=summary_large_image", page)
        self.assertIn("index, follow", h["X-Robots-Tag"])

    def test_en_page_is_english_and_indexable(self):
        st, h, body = get(app(), "/en")
        page = body.decode()
        self.assertEqual(st, 200)
        self.assertIn("<html lang=en>", page)
        self.assertIn(f'<link rel=canonical href="{BASE}/en">', page)
        self.assertIn("Flights disturbing the rest", page.split("<script")[0])
        self.assertIn("Frequently asked questions", page)
        self.assertIn("index, follow", h["X-Robots-Tag"])
        self.assertEqual(json.loads(re.search(r"const HOME=(\{.*?\});", page).group(1))["lang"], "en")

    def test_one_h1_and_description_length(self):
        for path in ("/", "/en"):
            page = get(app(), path)[2].decode()
            self.assertEqual(page.count("<h1"), 1)
            d = re.search(r'<meta name=description content="([^"]*)"', page).group(1)
            self.assertLessEqual(len(d), 160, d)

    def test_jsonld_parses_and_cannot_break_out(self):
        page = get(app(), "/")[2].decode()
        raw = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1)
        data = json.loads(raw)
        types = [n["@type"] for n in data["@graph"]]
        self.assertEqual(types, ["WebSite", "WebPage", "FAQPage"])
        self.assertGreaterEqual(len(data["@graph"][2]["mainEntity"]), 5)
        self.assertNotIn("</", raw)

    def test_article_is_server_rendered_with_real_numbers(self):
        page = get(app(), "/")[2].decode()
        self.assertIn("<section id=about", page)
        self.assertIn("Perguntas frequentes", page)
        self.assertNotRegex(page.split("<script")[0], r"\{(aud|lo|hi|radius)\}")
        self.assertIn("CPA, ponto de maior aproximação", page)

    def test_no_base_url_means_no_absolute_tags_and_no_sitemap(self):
        a = app(base=None)
        page = get(a, "/")[2].decode()
        self.assertNotIn("rel=canonical", page)
        self.assertEqual(get(a, "/sitemap.xml")[0], 404)
        self.assertNotIn("Sitemap:", get(a, "/robots.txt")[2].decode())

    def test_bad_base_urls_are_rejected(self):
        for bad in ("http://x.com", "https://x.com/path", 'https://x"><script>', "javascript:alert(1)", "https://", ""):
            self.assertIsNone(seo.clean_base(bad), bad)
        self.assertEqual(seo.clean_base("https://a.b-c.example/"), "https://a.b-c.example")

    def test_host_header_cannot_change_the_urls(self):
        a = app()
        st, h, body = a.respond("GET", "/", {"host": "evil.example", "x-forwarded-host": "evil.example"}, "1.1.1.1")
        self.assertNotIn("evil.example", body.decode())

    def test_sitemap_and_robots(self):
        a = app()
        st, h, body = get(a, "/sitemap.xml")
        x = body.decode()
        self.assertEqual(st, 200)
        self.assertIn("application/xml", h["Content-Type"])
        self.assertIn(f"<loc>{BASE}/</loc>", x)
        self.assertIn(f"<loc>{BASE}/en</loc>", x)
        self.assertIn(f"Sitemap: {BASE}/sitemap.xml", get(a, "/robots.txt")[2].decode())

    def test_static_assets(self):
        a = app()
        for path, magic in (("/og.png", b"\x89PNG"), ("/favicon.ico", b"\x00\x00\x01\x00"), ("/icon-192.png", b"\x89PNG")):
            st, h, body = get(a, path)
            self.assertEqual(st, 200, path)
            self.assertTrue(body.startswith(magic), path)
            self.assertIn("max-age", h["Cache-Control"])

    def test_private_site_stays_closed(self):
        a = app(public=False)
        for path in ("/", "/en"):
            st, h, body = get(a, path)
            self.assertEqual(h["X-Robots-Tag"], "noindex, nofollow")
            page = body.decode()
            self.assertNotIn("rel=canonical", page)
            self.assertNotIn("application/ld+json", page)
            self.assertNotIn("<section id=about", page)
            self.assertIn("noindex,nofollow", page)
        self.assertEqual(get(a, "/sitemap.xml")[0], 404)
        self.assertEqual(get(a, "/og.png")[0], 404)

    def test_faq_has_both_languages_with_same_questions(self):
        self.assertEqual(len(glossary.FAQ["pt"]), len(glossary.FAQ["en"]))
        for lang in ("pt", "en"):
            for k in glossary.GLOSSARY_PUBLIC:
                self.assertIn(k, glossary.GLOSSARY)

    def test_csp_still_blocks_inline_scripts(self):
        h = get(app(), "/")[1]
        script_src = h["Content-Security-Policy"].split("script-src")[1].split(";")[0]
        self.assertNotIn("unsafe-inline", script_src)
        self.assertNotIn("unsafe-eval", script_src)


if __name__ == "__main__":
    unittest.main()
