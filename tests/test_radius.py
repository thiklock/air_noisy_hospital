import unittest

from flightnoise import glossary, stats as statsmod
from flightnoise.cli import DEFAULTS, load_config
from flightnoise.web import App


class FakeStore:
    def __init__(self, st=None):
        self.st = st

    def update(self, day, fn):
        self.st = fn(self.st)

    def read(self, day):
        return self.st


class Radius(unittest.TestCase):
    def test_default_is_12_5_km(self):
        self.assertEqual(DEFAULTS["source"]["radius_km"], 12.5)
        self.assertEqual(load_config(None)["source"]["radius_km"], 12.5)

    def test_number_format_follows_language(self):
        self.assertEqual(glossary.num(12.5, "pt"), "12,5")
        self.assertEqual(glossary.num(12.5, "en"), "12.5")
        self.assertEqual(glossary.num(25.0, "pt"), "25")
        self.assertEqual(glossary.num(50.0, "en"), "50")

    def test_texts_use_the_configured_radius_with_the_right_separator(self):
        cfg = load_config(None)
        self.assertIn("12,5 km", glossary.seo(cfg, "pt")["intro"])
        self.assertIn("12.5 km", glossary.seo(cfg, "en")["intro"])
        self.assertIn("12,5 km", glossary.meta_desc(cfg, "pt"))
        self.assertIn("12,5 km", glossary.article_html(cfg, "pt"))
        self.assertIn("12.5 km", glossary.article_html(cfg, "en"))
        self.assertNotIn("25 km", glossary.article_html(cfg, "pt").replace("12,5 km", ""))

    def test_changing_the_radius_starts_the_days_tally_afresh(self):
        cfg = load_config(None)
        day = statsmod.day_and_hour(1_800_000_000.0)[0]
        old = statsmod.empty(day, 25, 50.0)
        old["aircraft"]["abc123"] = {"flight": "X1", "type": "A320", "max_dba": 60.0, "min_dist_m": 1000, "disturbed": True}
        store = FakeStore(old)
        app = App(cfg, True, None, None, public=True, stats=store, stats_write=True, ga_id="")
        app._record([], 1_800_000_000.0)
        self.assertEqual(store.st["radius_km"], 12.5)
        self.assertEqual(store.st["aircraft"], {})

    def test_same_radius_keeps_the_tally(self):
        cfg = load_config(None)
        day = statsmod.day_and_hour(1_800_000_000.0)[0]
        cur = statsmod.empty(day, 12.5, 50.0)
        cur["aircraft"]["abc123"] = {"flight": "X1", "type": "A320", "max_dba": 60.0, "min_dist_m": 1000, "disturbed": True}
        store = FakeStore(cur)
        app = App(cfg, True, None, None, public=True, stats=store, stats_write=True, ga_id="")
        app._record([], 1_800_000_000.0)
        self.assertIn("abc123", store.st["aircraft"])


if __name__ == "__main__":
    unittest.main()
