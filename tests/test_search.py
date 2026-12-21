import re
import unittest

from flightnoise import glossary
from flightnoise.cli import load_config
from flightnoise.web import App


def get(app, path):
    st, h, body = app.respond("GET", path, {}, "1.1.1.1")
    return st, h, body.decode("utf-8", "replace")


class SearchEngines(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(None)
        self.pub = App(self.cfg, True, None, None, public=True)
        self.priv = App(self.cfg, True, None, None, public=False)

    def test_public_home_is_indexable_and_described(self):
        st, h, page = get(self.pub, "/")
        self.assertEqual(st, 200)
        self.assertTrue(h["X-Robots-Tag"].startswith("index, follow"))
        seo = glossary.seo(self.cfg)
        self.assertIn(f"<title>{seo['title']}</title>", page)
        self.assertRegex(page, r'<meta name=description content="[^"]{60,}">')
        self.assertIn(glossary.num(self.cfg["source"]["radius_km"], "pt") + " km", seo["intro"])
        self.assertIn('property=og:title', page)
        self.assertNotIn("__TITLE__", page)
        self.assertNotIn("__DESC__", page)
        self.assertNotIn("{radius}", page.split("<script")[0])   # the script holds the template on purpose
        # real text is in the HTML for crawlers that do not run scripts
        self.assertIn(f"<span data-k=title>{seo['title']}</span>", page)

    def test_everything_else_is_noindex(self):
        for app in (self.pub, self.priv):
            for path in ("/api", "/stats.json", "/robots.txt", "/nope"):
                _, h, _ = get(app, path)
                self.assertEqual(h["X-Robots-Tag"], "noindex, nofollow", path)
        self.assertEqual(get(self.priv, "/")[1]["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(get(self.priv, "/history")[1]["X-Robots-Tag"], "noindex, nofollow")

    def test_robots_txt(self):
        st, h, body = get(self.pub, "/robots.txt")
        self.assertEqual((st, h["Content-Type"].split(";")[0]), (200, "text/plain"))
        self.assertIn("Allow: /\n", body)
        for p in ("/mark", "/history", "/tick"):
            self.assertIn("Disallow: " + p, body)
        self.assertNotIn("Disallow: /\n", body)
        self.assertEqual(get(self.priv, "/robots.txt")[2], "User-agent: *\nDisallow: /\n")

    def test_robots_txt_only_answers_get(self):
        self.assertEqual(self.pub.respond("POST", "/robots.txt", {}, "1.1.1.1")[0], 405)

    def test_meta_values_cannot_break_out_of_attributes(self):
        page = get(self.pub, "/")[2]
        for m in re.findall(r'content="([^"]*)"', page.split("</style>")[0]):
            self.assertNotIn("<", m)


if __name__ == "__main__":
    unittest.main()
