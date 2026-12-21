import unittest

from flightnoise import glossary, stats as statsmod
from flightnoise.cli import DEFAULTS, analyse, load_config
from flightnoise.geo import Aircraft
from flightnoise.web import App

LAT, LON = -23.5, -46.6


def ac(dist_km, alt_m=300, **kw):
    base = dict(icao="X", callsign="T", lat=LAT - dist_km * 1000 / 111320, lon=LON, alt_m=alt_m, speed_ms=100,
                track_deg=0, vrate_ms=0, category="A5", type_code="B77W")
    base.update(kw)
    return Aircraft(**base)


def cfg_at():
    c = load_config(None)
    c["home"].update(lat=LAT, lon=LON)
    return c


class FakeStore:
    def __init__(self, st=None):
        self.st = st

    def update(self, day, fn):
        self.st = fn(self.st)

    def read(self, day):
        return self.st


class Radius(unittest.TestCase):
    def test_defaults_detect_at_25_and_disturb_at_12_5(self):
        self.assertEqual(DEFAULTS["source"]["radius_km"], 25)
        self.assertEqual(DEFAULTS["alert"]["disturb_radius_km"], 12.5)

    def test_far_aircraft_stay_on_the_list_but_do_not_disturb(self):
        # a heavy jet low over a point 18 km away is loud there, but outside the 12.5 km disturbance radius
        c = cfg_at()
        far = analyse([ac(18, alt_m=60, track_deg=90)], c)
        self.assertEqual(len(far), 1)                       # still listed (within the 25 km detection radius)
        self.assertGreater(far[0][0].now_dba, c["alert"]["audible_dba"] - 40)
        self.assertFalse(far[0][0].hearing)
        beyond = analyse([ac(30, alt_m=60, track_deg=90)], c)
        self.assertEqual(beyond, [])                        # beyond 25 km: not listed at all

    def test_near_loud_aircraft_does_disturb(self):
        c = cfg_at()
        near = analyse([ac(2, alt_m=60, track_deg=0)], c)
        self.assertTrue(near[0][0].hearing)

    def test_distance_gate_applies_even_when_the_level_is_audible(self):
        c = cfg_at()
        c["levels"] = {k: 150 for k in c["levels"]}         # absurdly loud class: audible at any distance
        c["alert"]["disturb_radius_km"] = 12.5
        self.assertTrue(analyse([ac(10, alt_m=60)], c)[0][0].hearing)
        self.assertFalse(analyse([ac(15, alt_m=60)], c)[0][0].hearing)

    def test_number_format_follows_language(self):
        self.assertEqual(glossary.num(12.5, "pt"), "12,5")
        self.assertEqual(glossary.num(12.5, "en"), "12.5")
        self.assertEqual(glossary.num(25.0, "pt"), "25")

    def test_texts_explain_both_radii(self):
        c = load_config(None)
        pt, en = glossary.article_html(c, "pt"), glossary.article_html(c, "en")
        self.assertIn("12,5 km", pt)
        self.assertIn("25 km", pt)
        self.assertIn("12.5 km", en)
        self.assertNotIn("{dradius}", pt + en)
        for lang, a, b in (("pt", "25 km", "12,5 km"), ("en", "25 km", "12.5 km")):
            s = glossary.seo(c, lang)
            for text in (s["intro"], s["desc"]):
                self.assertIn(a, text)
                self.assertIn(b, text)
                self.assertNotIn("{", text)
            self.assertLessEqual(len(s["desc"]), 160)

    def test_changing_a_radius_starts_the_days_tally_afresh(self):
        c = load_config(None)
        day = statsmod.day_and_hour(1_800_000_000.0)[0]
        for old in (statsmod.empty(day, 12.5, 50.0, 12.5),     # detection radius differs
                    statsmod.empty(day, 25, 50.0, None),       # tally from before the disturbance radius existed
                    statsmod.empty(day, 25, 50.0, 20)):        # disturbance radius differs
            old["aircraft"]["abc123"] = {"flight": "X1", "type": "A320", "max_dba": 60.0, "min_dist_m": 1000, "disturbed": True}
            store = FakeStore(old)
            App(c, True, None, None, public=True, stats=store, stats_write=True, ga_id="")._record([], 1_800_000_000.0)
            self.assertEqual((store.st["radius_km"], store.st["disturb_km"], store.st["aircraft"]), (25, 12.5, {}))

    def test_same_radii_keep_the_tally(self):
        c = load_config(None)
        day = statsmod.day_and_hour(1_800_000_000.0)[0]
        cur = statsmod.empty(day, 25, 50.0, 12.5)
        cur["aircraft"]["abc123"] = {"flight": "X1", "type": "A320", "max_dba": 60.0, "min_dist_m": 1000, "disturbed": True}
        store = FakeStore(cur)
        App(c, True, None, None, public=True, stats=store, stats_write=True, ga_id="")._record([], 1_800_000_000.0)
        self.assertIn("abc123", store.st["aircraft"])


if __name__ == "__main__":
    unittest.main()
