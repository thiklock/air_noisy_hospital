import math
import unittest

from flightnoise.geo import Aircraft, predict_pass
from flightnoise.noise import classify, level_dba
from flightnoise.sources import demo, parse_readsb
from flightnoise.cli import analyse, load_config

LAT, LON = -23.5, -46.6


def ac(**kw):
    base = dict(icao="X", callsign="T", lat=LAT, lon=LON, alt_m=1000, speed_ms=100,
                track_deg=0, vrate_ms=0, category="A3", type_code="A320")
    base.update(kw)
    return Aircraft(**base)


class Geo(unittest.TestCase):
    def test_overhead_pass(self):
        # 5 km south of home heading north at 100 m/s, 1000 m up -> CPA ~1000 m in ~50 s
        a = ac(lat=LAT - 5000 / 111320)
        p = predict_pass(a, LAT, LON, 0)
        self.assertAlmostEqual(p.cpa_m, 1000, delta=15)
        self.assertAlmostEqual(p.t_cpa_s, 50, delta=1)

    def test_receding_clamps_to_now(self):
        a = ac(lat=LAT + 5000 / 111320)  # north, heading north: moving away
        p = predict_pass(a, LAT, LON, 0)
        self.assertEqual(p.t_cpa_s, 0)
        self.assertGreater(p.cpa_m, 5000)

    def test_descending_does_not_go_underground(self):
        a = ac(lat=LAT - 1000 / 111320, alt_m=200, vrate_ms=-20)
        p = predict_pass(a, LAT, LON, 0)
        self.assertGreaterEqual(p.alt_agl_cpa_m, 0)


class Noise(unittest.TestCase):
    def test_inverse_distance(self):
        a = ac()
        self.assertLess(level_dba(a, 1200), level_dba(a, 300) - 11)

    def test_classify(self):
        self.assertEqual(classify(ac(type_code="B77W", category="A5")), "heavy")
        self.assertEqual(classify(ac(type_code="R44", category="A7")), "helicopter")


class Sources(unittest.TestCase):
    def test_parse_readsb(self):
        pl = {"ac": [
            {"hex": "abc", "flight": "TAM1 ", "lat": -23.4, "lon": -46.6, "alt_baro": 3000,
             "gs": 200, "track": 90, "baro_rate": -600, "t": "A320", "category": "A3"},
            {"hex": "gnd", "lat": -23.4, "lon": -46.6, "alt_baro": "ground"},
            {"hex": "nopos"},
        ]}
        out = parse_readsb(pl)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0].callsign, "TAM1")
        self.assertAlmostEqual(out[0].alt_m, 914.4, places=1)
        self.assertTrue(out[1].on_ground)

    def test_demo_pipeline(self):
        cfg = load_config(None)
        cfg["home"].update(lat=LAT, lon=LON)
        rows = analyse(demo(LAT, LON), cfg)
        self.assertTrue(rows)
        self.assertTrue(any(sev != "quiet" for _, _, sev in rows))


if __name__ == "__main__":
    unittest.main()


class Airlines(unittest.TestCase):
    def test_lookup(self):
        from flightnoise.airlines import airline_for
        self.assertEqual(airline_for("TAM3040"), "LATAM Brasil")
        self.assertEqual(airline_for("GLO1234"), "GOL")
        self.assertIn("Private", airline_for("N123HX"))
        self.assertIn("Unknown airline", airline_for("ZZZ12"))
