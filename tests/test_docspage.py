import re
import unittest

from flightnoise import cli, docspage, glossary
from flightnoise.web import App


class Store:
    def read(self, key):
        return None

    def update(self, key, fn):
        return fn(None)


def make(public=True, cfg_change=None):
    cfg = cli.load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    for (a, b), v in (cfg_change or {}).items():
        cfg[a][b] = v
    return App(cfg, True, None, None, public=public, ga_id="", stats=Store(), stats_write=True)


def get(app, path):
    return app.respond("GET", path, {}, "8.8.8.8")


class DocsPage(unittest.TestCase):
    def test_both_languages_render_every_section_without_script(self):
        app = make()
        for path, lang in (("/documentacao", "pt"), ("/en/docs", "en")):
            status, headers, body = get(app, path)
            page = body.decode()
            self.assertEqual(status, 200, path)
            self.assertNotIn("<script", page)
            self.assertIn("noindex", headers["X-Robots-Tag"])
            self.assertIn("<nav id=hm>", page)
            for sid, heading, _ in docspage.DOC[lang][2]:
                self.assertIn(f'id="{sid}"', page, (lang, sid))

    def test_no_placeholder_is_left_and_numbers_follow_the_configuration(self):
        app = make(cfg_change={("alert", "noticeable_dba"): 57.0, ("alert", "loud_dba"): 73.0, ("alert", "audible_dba"): 52.0,
                               ("alert", "disturb_radius_km"): 9.5, ("source", "radius_km"): 31})
        for path, lang in (("/documentacao", "pt"), ("/en/docs", "en")):
            visible = get(app, path)[2].decode()
            self.assertNotRegex(visible, r"\{(aud|lo|hi|radius|dradius)\}", path)
            for needle in ("57", "73", "52", "31 km", "9,5 km" if lang == "pt" else "9.5 km"):
                self.assertIn(needle, visible, (path, needle))

    def test_every_link_on_the_page_leads_somewhere(self):
        app = make()
        for path in ("/documentacao", "/en/docs"):
            page = get(app, path)[2].decode()
            for href in set(re.findall(r'href="(/[^"#]*)"', page)):
                self.assertIn(get(app, href)[0], (200,), (path, href))

    def test_menu_on_home_links_the_docs_in_each_language(self):
        app = make()
        self.assertIn('<a href="/documentacao"', get(app, "/")[2].decode())
        self.assertIn('<a href="/en/docs"', get(app, "/en")[2].decode())

    def test_not_on_the_private_service(self):
        app = make(public=False)
        self.assertEqual(get(app, "/documentacao")[0], 404)
        self.assertNotIn("/documentacao", get(app, "/")[2].decode())

    def test_text_does_not_hardcode_the_configured_numbers(self):
        for lang in ("pt", "en"):
            blob = " ".join(str(b) for _, _, bl in docspage.DOC[lang][2] for b in bl)
            for hard in ("25 km", "12,5", "12.5", "55 dBA", "70 dBA", "50 dBA"):
                self.assertNotIn(hard, blob, (lang, hard))
            for ph in ("{radius}", "{dradius}", "{lo}", "{hi}", "{aud}"):
                self.assertIn(ph, blob, (lang, ph))


if __name__ == "__main__":
    unittest.main()
