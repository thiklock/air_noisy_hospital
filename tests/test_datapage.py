import unittest

from flightnoise import cli, datapage
from flightnoise.web import App

SUMMARY = {
    "generated_at": "2026-12-30T15:00:00Z",
    "daily": [{"day": "2026-12-29", "flights": 14, "disturbing_flights": 3, "minutes_disturbed": 12, "loudest_dba": 61.5},
              {"day": "2026-12-30", "flights": 9, "disturbing_flights": 1, "minutes_disturbed": 4, "loudest_dba": 55.0}],
    "hourly": [{"hour": 8, "flights": 5, "disturbing_flights": 2, "avg_peak_dba": 48.2}, {"hour": 17, "flights": 7, "disturbing_flights": 0, "avg_peak_dba": 40.0}],
    "airlines": [{"airline": "GOL", "flights": 9, "disturbing_flights": 2, "avg_peak_dba": 51.3, "loudest_dba": 62.0},
                 {"airline": "unknown", "flights": 2, "disturbing_flights": 0, "avg_peak_dba": 33.0, "loudest_dba": 35.0}],
    "calibration": [{"listener_said": "heard", "marks": 10, "avg_est_dba": 49.6, "model_agreement_pct": 50},
                    {"listener_said": "could not hear", "marks": 2, "avg_est_dba": 57.5, "model_agreement_pct": 0}],
    "snapshots": {"snapshots": 1234, "aircraft_rows": 800},
}


class Store:
    def __init__(self, data=None, fail=False):
        self.data, self.fail, self.reads = data, fail, 0

    def read(self, key):
        self.reads += 1
        if self.fail:
            raise OSError("boom")
        return self.data if key == "datasummary" else None

    def update(self, key, fn):
        return fn(None)


def make(public=True, store="default"):
    cfg = cli.load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    st = Store(SUMMARY) if store == "default" else store
    return App(cfg, True, None, None, public=public, ga_id="", stats=st), st


def get(app, path):
    return app.respond("GET", path, {}, "8.8.8.8")


class DataPage(unittest.TestCase):
    def test_both_languages_show_the_charts_and_tables(self):
        app, _ = make()
        for path, lang in (("/dados", "pt"), ("/en/data", "en")):
            status, headers, body = get(app, path)
            page = body.decode()
            self.assertEqual(status, 200, path)
            self.assertIn(datapage.TEXT[lang]["title"], page)
            self.assertEqual(page.count("<svg"), 2)
            self.assertIn("GOL", page)
            self.assertIn(datapage.TEXT[lang]["heard"], page)
            self.assertNotIn("<script", page)
            self.assertNotIn("<iframe", page)
            self.assertNotIn("frame-src", headers["Content-Security-Policy"])
            self.assertIn("noindex", headers["X-Robots-Tag"])
            self.assertIn("2026-12-30 12:00", page)          # 15:00Z shown in Brasília time

    def test_decimal_comma_in_portuguese_only(self):
        app, _ = make()
        self.assertIn("51,3", get(app, "/dados")[2].decode())
        self.assertIn("51.3", get(app, "/en/data")[2].decode())

    def test_menu_links_the_page_on_home_in_each_language(self):
        app, _ = make()
        self.assertIn('<a href="/dados"', get(app, "/")[2].decode())
        self.assertIn('<a href="/en/data"', get(app, "/en")[2].decode())

    def test_empty_state_when_nothing_is_published_or_the_store_fails(self):
        for store in (Store(None), Store(fail=True)):
            app, _ = make(store=store)
            page = get(app, "/dados")[2].decode()
            self.assertIn(datapage.TEXT["pt"]["none"], page)
            self.assertNotIn("<svg", page)

    def test_hostile_or_broken_values_are_escaped_or_ignored(self):
        bad = dict(SUMMARY, airlines=[{"airline": "<script>alert(1)</script>", "flights": "x", "avg_peak_dba": float("nan")}],
                   daily=[{"day": "../..", "flights": 1e99}], hourly="nope", calibration=[{"listener_said": "<b>x</b>", "marks": None}])
        app, _ = make(store=Store(bad))
        page = get(app, "/dados")[2].decode()
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<b>x</b>", page)
        self.assertEqual(get(app, "/dados")[0], 200)

    def test_summary_is_cached_between_requests(self):
        app, st = make()
        get(app, "/dados"); get(app, "/en/data"); get(app, "/dados")
        self.assertEqual(st.reads, 1)

    def test_no_page_on_the_private_service_or_without_a_store(self):
        for app in (make(public=False)[0], make(store=None)[0]):
            self.assertEqual(get(app, "/dados")[0], 404)
            self.assertNotIn("/dados", get(app, "/")[2].decode())


if __name__ == "__main__":
    unittest.main()
