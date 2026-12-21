import json
import re
import unittest

from flightnoise import cli, glossary
from flightnoise.cli import load_config
from flightnoise.web import App

COLUMNS = ["flight", "airline", "type", "class", "from", "now_km", "cpa_m", "in_s", "agl_m", "dba", "severity"]


class Glossary(unittest.TestCase):
    def test_every_term_has_both_languages(self):
        for key, per in glossary.GLOSSARY.items():
            self.assertEqual(set(per), set(glossary.LANGS), key)
            for lang, (title, text) in per.items():
                self.assertTrue(title.strip() and len(text) > 20, f"{key}/{lang}")

    def test_ui_texts_match_across_languages(self):
        self.assertEqual(set(glossary.UI["en"]), set(glossary.UI["pt"]))
        for lang in glossary.LANGS:
            self.assertTrue(all(v.strip() for v in glossary.UI[lang].values()))

    def test_placeholders_are_known(self):
        known = {"aud", "lo", "hi", "radius", "dradius"}
        texts = [t for per in glossary.GLOSSARY.values() for _, t in per.values()]
        texts += [v for lang in glossary.UI.values() for v in lang.values()]
        for t in texts:
            self.assertLessEqual(set(re.findall(r"\{(\w+)\}", t)), known, t)

    def test_every_column_and_page_term_is_explained(self):
        for c in COLUMNS:
            self.assertIn(c, glossary.GLOSSARY)
            self.assertIn("col_" + c, glossary.UI["en"])
            self.assertIn("col_" + c, glossary.UI["pt"])
        used = set(re.findall(r"data-g=\"?(\w+)", cli.PAGE))
        self.assertLessEqual(used, set(glossary.GLOSSARY), used - set(glossary.GLOSSARY))
        keys = set(re.findall(r"data-k=(\w+)", cli.PAGE))
        self.assertLessEqual(keys, set(glossary.UI["en"]), keys - set(glossary.UI["en"]))

    def test_numbers_come_from_the_config(self):
        cfg = load_config(None)
        cfg["alert"]["noticeable_dba"], cfg["alert"]["loud_dba"] = 58.0, 72.0
        data = json.loads(glossary.bundle(cfg))
        self.assertEqual((data["lim"]["lo"], data["lim"]["hi"]), (58.0, 72.0))

    def test_bundle_cannot_break_out_of_the_script(self):
        self.assertNotIn("</", glossary.bundle(load_config(None)))

    def test_page_serves_the_bundle_and_switch(self):
        cfg = load_config(None)
        for public in (False, True):
            st, _, body = App(cfg, True, None, None, public=public).respond("GET", "/", {}, "1.1.1.1")
            page = body.decode()
            self.assertEqual(st, 200)
            self.assertNotIn("__I18N__", page)
            self.assertIn("id=l_pt", page)
            self.assertIn('"cpa_m"', page)
            self.assertIn("aproxima\\u00e7\\u00e3o", page)   # the Portuguese text is embedded


if __name__ == "__main__":
    unittest.main()
