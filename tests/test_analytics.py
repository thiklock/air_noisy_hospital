import json
import re
import unittest

from flightnoise.cli import load_config
from flightnoise.web import App

GA = "G-ABC123XYZ9"


def home(app):
    st, h, body = app.respond("GET", "/", {}, "1.1.1.1")
    page = body.decode()
    cfg = json.loads(re.search(r"const HOME=(\{.*?\});", page).group(1))
    return st, h, page, cfg


class Analytics(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(None)

    def test_off_by_default_and_csp_unchanged(self):
        _, h, page, cfg = home(App(self.cfg, True, None, None, public=True, ga_id=""))
        self.assertIsNone(cfg["ga"])
        self.assertNotIn("googletagmanager", h["Content-Security-Policy"])
        self.assertNotIn("google-analytics", h["Content-Security-Policy"])

    def test_enabled_on_public_page_only_extends_csp_for_google(self):
        _, h, page, cfg = home(App(self.cfg, True, None, None, public=True, ga_id=GA))
        self.assertEqual(cfg["ga"], GA)
        csp = h["Content-Security-Policy"]
        self.assertIn("script-src 'nonce-", csp)
        self.assertIn("https://www.googletagmanager.com", csp.split("script-src")[1].split(";")[0])
        self.assertIn("https://*.google-analytics.com", csp.split("connect-src")[1].split(";")[0])
        self.assertNotIn("unsafe-inline", csp.split("script-src")[1].split(";")[0])
        self.assertNotIn("'unsafe-eval'", csp)
        self.assertIn("default-src 'none'", csp)

    def test_private_site_never_gets_analytics_even_if_configured(self):
        _, h, page, cfg = home(App(self.cfg, True, None, None, public=False, ga_id=GA))
        self.assertIsNone(cfg["ga"])
        self.assertNotIn("googletagmanager", h["Content-Security-Policy"])

    def test_invalid_ids_are_ignored(self):
        for bad in ("UA-12345-1", "G-", "G-abc", '"><script>alert(1)</script>', "G-AAAA'; x", "x" * 40):
            self.assertIsNone(App(self.cfg, True, None, None, public=True, ga_id=bad).ga_id, bad)

    def test_only_the_home_page_gets_the_relaxed_csp(self):
        app = App(self.cfg, True, None, None, public=True, ga_id=GA)
        for path in ("/api", "/stats.json", "/robots.txt", "/nope"):
            _, h, _ = app.respond("GET", path, {}, "1.1.1.1")
            self.assertNotIn("googletagmanager", h["Content-Security-Policy"], path)

    def test_loading_waits_for_consent(self):
        page = home(App(self.cfg, True, None, None, public=True, ga_id=GA))[2]
        self.assertIn("id=consent", page)
        self.assertIn("function loadGA()", page)
        # the only call that loads the script is guarded by the stored choice
        self.assertIn("ch=='yes'?loadGA()", page)
        self.assertEqual(page.count("googletagmanager.com/gtag/js"), 1)

    def test_consent_texts_in_both_languages(self):
        from flightnoise import glossary
        for lang in ("en", "pt"):
            for k in ("consent", "accept", "decline", "cookies"):
                self.assertTrue(glossary.UI[lang][k].strip(), (lang, k))


if __name__ == "__main__":
    unittest.main()
