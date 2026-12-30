"""Guards against the words drifting from the behaviour: every configured number must be explained, in both languages."""
import re
import unittest

from flightnoise import glossary
from flightnoise.cli import load_config
from flightnoise.web import App


class Texts(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(None)

    def test_every_configured_number_appears_in_the_visible_texts(self):
        for lang in ("pt", "en"):
            s = glossary.seo(self.cfg, lang)
            blob = " ".join([s["intro"], s["desc"], glossary.article_html(self.cfg, lang)])
            for key, value in glossary._lim(self.cfg, lang).items():
                self.assertIn(value, blob, f"{lang}: setting '{key}' = {value} is not mentioned anywhere in the texts")

    def test_intro_and_description_mention_both_radii(self):
        for lang in ("pt", "en"):
            s = glossary.seo(self.cfg, lang)
            for text in (s["intro"], s["desc"]):
                self.assertIn(glossary.num(self.cfg["source"]["radius_km"], lang) + " km", text)
                self.assertIn(glossary.num(self.cfg["alert"]["disturb_radius_km"], lang) + " km", text)

    def test_no_placeholder_is_left_unfilled_in_any_page(self):
        for public in (True, False):
            app = App(self.cfg, True, None, None, public=public, ga_id="")
            for path in ("/", "/en", "/documentacao", "/en/docs"):
                page = app.respond("GET", path, {}, "1.1.1.1")[2].decode()
                visible = re.sub(r"<script.*?</script>", "", page, flags=re.S)
                self.assertNotRegex(visible, r"\{(aud|lo|hi|radius|dradius)\}", (public, path))

    def test_glossary_has_both_languages_and_every_entry_is_filled(self):
        for key, per in glossary.GLOSSARY.items():
            for lang in ("pt", "en"):
                self.assertTrue(per[lang][0].strip() and per[lang][1].strip(), (key, lang))


if __name__ == "__main__":
    unittest.main()
