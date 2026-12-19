import base64
import json
import unittest

from flightnoise.cli import load_config
from flightnoise.web import App

AUTH = {"authorization": "Basic " + base64.b64encode(b"flight:pw").decode()}


def make(saved, password="pw"):
    cfg = load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    return App(cfg, demo=True, password=password, saver=saved.append)


class Web(unittest.TestCase):
    def test_auth(self):
        a = make([])
        self.assertEqual(a.respond("GET", "/", {})[0], 401)
        bad = {"authorization": "Basic " + base64.b64encode(b"flight:no").decode()}
        self.assertEqual(a.respond("GET", "/api", bad)[0], 401)
        self.assertEqual(a.respond("GET", "/", AUTH)[0], 200)

    def test_open_when_no_password(self):
        self.assertEqual(make([], password=None).respond("GET", "/api", {})[0], 200)

    def test_api_and_page(self):
        a = make([])
        st, _, body = a.respond("GET", "/api", AUTH)
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(body))
        self.assertIn(b"-27.5894", a.respond("GET", "/", AUTH)[2])  # home injected into page

    def test_mark_requires_header_and_saves(self):
        saved = []
        a = make(saved)
        self.assertEqual(a.respond("POST", "/mark", AUTH)[0], 403)
        self.assertEqual(saved, [])
        st, _, body = a.respond("POST", "/mark", {**AUTH, "x-mark": "1"})
        self.assertEqual(st, 200)
        self.assertEqual(len(saved), 1)
        self.assertTrue(json.loads(body)["noisy"])

    def test_save_failure_reports_error(self):
        a = make([])
        a.saver = lambda rec: (_ for _ in ()).throw(RuntimeError("boom"))
        self.assertEqual(a.respond("POST", "/mark", {**AUTH, "x-mark": "1"})[0], 500)

    def test_unknown_route(self):
        self.assertEqual(make([]).respond("GET", "/nope", AUTH)[0], 404)


if __name__ == "__main__":
    unittest.main()


class PublicAndHeard(unittest.TestCase):
    def pub(self):
        cfg = load_config(None)
        cfg["home"].update(lat=-27.5894, lon=-48.5870)
        saved = []
        return App(cfg, demo=True, password=None, saver=saved.append, public=True), saved

    def test_public_is_read_only(self):
        a, saved = self.pub()
        self.assertEqual(a.respond("GET", "/", {}, "8.8.8.8")[0], 200)
        self.assertEqual(a.respond("GET", "/api", {}, "8.8.8.8")[0], 200)
        self.assertEqual(a.respond("POST", "/mark", {"x-mark": "1"}, "8.8.8.8")[0], 405)
        self.assertEqual(a.respond("PUT", "/", {}, "8.8.8.8")[0], 405)
        self.assertEqual(saved, [])
        page = a.respond("GET", "/", {}, "8.8.8.8")[2]
        self.assertIn(b'"readonly": true', page)
        self.assertNotIn(b"id=mk", page)
        self.assertNotIn(b"id=marks", page)
        self.assertIn(b"id=tb", page)  # the rest of the page is intact

    def test_public_rate_limit(self):
        a, _ = self.pub()
        codes = [a.respond("GET", "/api", {}, "9.9.9.9")[0] for _ in range(130)]
        self.assertEqual(codes[:120], [200] * 120)
        self.assertEqual(set(codes[120:]), {429})
        self.assertEqual(a.respond("GET", "/api", {}, "1.1.1.1")[0], 200)  # other addresses unaffected

    def test_could_not_hear_is_stored(self):
        saved = []
        a = make(saved)
        icao = json.loads(a.respond("GET", "/api", AUTH)[2])[0]["icao"]
        st, _, body = a.respond("POST", "/mark", {**AUTH, "x-mark": "1", "x-heard": "0", "x-icao": icao})
        self.assertEqual(st, 200)
        self.assertFalse(saved[0]["heard"])
        self.assertFalse(saved[0]["noisy"])
        self.assertEqual(saved[0]["aircraft"]["icao"], icao)

    def test_bad_icao_rejected(self):
        saved = []
        a = make(saved)
        st = a.respond("POST", "/mark", {**AUTH, "x-mark": "1", "x-icao": "zz'; drop"})[0]
        self.assertEqual(st, 400)
        self.assertEqual(saved, [])


class History(unittest.TestCase):
    def app(self, rows, public=False):
        cfg = load_config(None)
        cfg["home"].update(lat=-27.5894, lon=-48.5870)
        return App(cfg, demo=True, password=None if public else "pw", public=public, loader=lambda: rows)

    def test_history_json_and_page(self):
        rows = [{"ts": "2026-12-19T10:00:00+00:00", "heard": False, "aircraft": {"flight": "GLO1", "est_now_dba": 40}}]
        a = self.app(rows)
        st, _, body = a.respond("GET", "/history.json", AUTH)
        self.assertEqual((st, json.loads(body)), (200, rows))
        st, h, page = a.respond("GET", "/history", AUTH)
        self.assertEqual(st, 200)
        self.assertIn(b"Marks history", page)
        self.assertIn("nonce-", h["Content-Security-Policy"])

    def test_history_needs_login(self):
        a = self.app([])
        self.assertEqual(a.respond("GET", "/history.json", {})[0], 401)
        self.assertEqual(a.respond("GET", "/history", {})[0], 401)

    def test_history_hidden_on_public_site(self):
        a = self.app([{"ts": "x"}], public=True)
        self.assertEqual(a.respond("GET", "/history.json", {}, "8.8.8.8")[0], 404)
        self.assertEqual(a.respond("GET", "/history", {}, "8.8.8.8")[0], 404)

    def test_history_failure_is_generic(self):
        cfg = load_config(None)

        def boom():
            raise RuntimeError("secret internal detail")
        a = App(cfg, demo=True, password=None, loader=boom)
        st, _, body = a.respond("GET", "/history.json", {})
        self.assertEqual(st, 500)
        self.assertNotIn(b"secret internal detail", body)

    def test_file_loader_sorts_newest_first(self):
        import os, tempfile
        from flightnoise.web import file_loader
        d = tempfile.mkdtemp(); old = os.getcwd(); os.chdir(d)
        try:
            open("reports.demo.jsonl", "w").write(
                '{"ts":"2026-01-01T00:00:00"}\nnot json\n{"ts":"2026-03-01T00:00:00"}\n')
            self.assertEqual([r["ts"][:7] for r in file_loader(True)()], ["2026-03", "2026-01"])
        finally:
            os.chdir(old)


class Stats(unittest.TestCase):
    def mk(self):
        from flightnoise import stats
        cfg = load_config(None)
        cfg["home"].update(lat=-27.5894, lon=-48.5870)
        return cfg, stats

    def test_record_summary_and_hours(self):
        from flightnoise import cli, sources
        cfg, stats = self.mk()
        rows = cli.analyse(sources.demo(cfg["home"]["lat"], cfg["home"]["lon"], 0), cfg)
        st = stats.empty("2026-12-19", 25, 50.0)
        now = 1_800_000_000.0
        for i in range(3):
            stats.record(st, rows, now + 60 * i)
        s = stats.summary(st, "2026-12-19", 25, 50.0)
        self.assertEqual(s["detected"], len(rows))
        hearing = [r for r in rows if r[0].hearing]
        self.assertEqual(s["disturbed"], len(hearing))
        if hearing:
            self.assertGreater(s["disturbed_min"], 0)
            self.assertAlmostEqual(sum(s["hours_min"]), s["disturbed_min"], delta=0.2)
            self.assertGreaterEqual(s["max_dba"], 50.0)
        else:
            self.assertIsNone(s["max_dba"])

    def test_gap_is_capped_and_single_sample_counts_one_interval(self):
        _, stats = self.mk()

        class P:  # minimal stand-ins for a Pass and Aircraft
            def __init__(s, hearing):
                s.hearing, s.now_dba, s.dist_now_m = hearing, 60.0, 1000
                s.ac = type("A", (), {"icao": "abc123", "callsign": "TST1", "type_code": "B738"})()
        st = stats.empty("d", 25, 50.0)
        stats.record(st, [], 1000.0)
        stats.record(st, [(P(True), 60, "loud")], 1060.0)   # disturbed only at this sample
        stats.record(st, [], 1120.0)
        self.assertAlmostEqual(st["disturbed_s"], 60.0)      # 30 s credit on each side
        stats.record(st, [(P(True), 60, "loud")], 100000.0)  # huge gap: capped, not 1 day
        self.assertLessEqual(st["disturbed_s"], 60.0 + 75.0 + 1e-6)

    def test_file_store_roundtrip_and_endpoints(self):
        import os, tempfile
        from flightnoise import cli, stats
        cfg, _ = self.mk()
        d = tempfile.mkdtemp()
        store = stats.FileStore(d)
        a = App(cfg, demo=True, password=None, public=True, stats=store, stats_write=True)
        self.assertEqual(a.respond("GET", "/tick", {}, "8.8.8.8")[0], 204)
        st, _, body = a.respond("GET", "/stats.json", {}, "8.8.8.8")
        s = json.loads(body)
        self.assertEqual(st, 200)
        self.assertGreater(s["detected"], 0)
        self.assertEqual(len(s["hours_min"]), 24)
        self.assertTrue(os.listdir(d))

    def test_private_site_does_not_write_stats(self):
        import tempfile
        from flightnoise import stats
        cfg, _ = self.mk()
        store = stats.FileStore(tempfile.mkdtemp())
        a = App(cfg, demo=True, password=None, stats=store, stats_write=False)
        a.respond("GET", "/api", {})
        self.assertEqual(json.loads(a.respond("GET", "/stats.json", {})[2])["detected"], 0)

    def test_stats_failure_never_breaks_api(self):
        cfg, _ = self.mk()

        class Bad:
            def update(self, *a, **k):
                raise RuntimeError("bucket down")
        a = App(cfg, demo=True, password=None, stats=Bad(), stats_write=True)
        self.assertEqual(a.respond("GET", "/api", {})[0], 200)
