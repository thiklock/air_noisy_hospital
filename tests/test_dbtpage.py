import json
import re
import unittest
from pathlib import Path

from flightnoise import cli, dbtpage, docspage
from flightnoise.web import App

DBT = json.loads((Path(__file__).parent / "fixtures" / "dbt_summary.json").read_text())
SUMMARY = {"generated_at": "2026-12-30T15:00:00Z", "daily": [], "hourly": [], "airlines": [], "calibration": [], "snapshots": {}, "dbt": DBT}


class Store:
    def __init__(self, data):
        self.data = data

    def read(self, key):
        return self.data if key == "datasummary" else None

    def update(self, key, fn):
        return fn(None)


def make(data=SUMMARY, public=True):
    cfg = cli.load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    return App(cfg, True, None, None, public=public, ga_id="", stats=Store(data), stats_write=True)


def get(app, path):
    return app.respond("GET", path, {}, "8.8.8.8")


class DbtPage(unittest.TestCase):
    def test_both_languages_show_layers_models_diagram_and_rules(self):
        app = make()
        for path, lang in (("/documentacao/dbt", "pt"), ("/en/docs/dbt", "en")):
            status, headers, body = get(app, path)
            page = body.decode()
            self.assertEqual(status, 200, path)
            self.assertNotIn("<script", page)
            self.assertIn("noindex", headers["X-Robots-Tag"])
            self.assertEqual(page.count("<svg"), 1)
            for layer in dbtpage.LAYERS:
                self.assertIn(dbtpage.TEXT[lang][layer][0], page)
            for m in ("dim_date", "dim_aircraft", "fct_flight_passes", "fct_marks", "mart_daily_summary", "int_passes", "stg_marks"):
                self.assertIn(f"<code>{m}</code>", page, (lang, m))
            self.assertIn(dbtpage.TEXT[lang]["tests_total"].format(n=DBT["tests_total"]), page)

    def test_every_model_published_by_dbt_has_a_layer_and_a_grain(self):
        for m in DBT["models"]:
            self.assertIn(m["layer"], ("silver", "gold"), m["name"])
            self.assertTrue(m["grain"] and m["grain_pt"] and m["description_pt"], m["name"])

    def test_portuguese_page_uses_portuguese_descriptions(self):
        page = get(make(), "/documentacao/dbt")[2].decode()
        self.assertIn(next(m for m in DBT["models"] if m["name"] == "fct_marks")["grain_pt"], page)
        en = get(make(), "/en/docs/dbt")[2].decode()
        self.assertIn(next(m for m in DBT["models"] if m["name"] == "fct_marks")["grain"], en)

    def test_star_diagram_draws_one_line_per_fact_dimension_pair(self):
        svg = dbtpage.star_svg(DBT["models"], DBT["relationships"], "en")
        pairs = {(e["from"], e["to"]) for e in DBT["relationships"]}
        self.assertEqual(svg.count("<line"), len(pairs))
        for n in ("fct_aircraft_readings", "dim_severity"):
            self.assertIn(n, svg)

    def test_subnav_links_both_tabs_and_every_link_works(self):
        app = make()
        for path in ("/documentacao", "/en/docs", "/documentacao/dbt", "/en/docs/dbt"):
            page = get(app, path)[2].decode()
            self.assertIn("<nav class=tabs>", page, path)
            for href in set(re.findall(r'href="(/[^"#]*)"', page)):
                self.assertEqual(get(app, href)[0], 200, (path, href))
        self.assertRegex(get(app, "/documentacao/dbt")[2].decode(), r'href="/documentacao/dbt" aria-current=page')

    def test_still_explains_the_architecture_when_the_model_list_is_missing(self):
        for data in (None, {"generated_at": "2026-12-30T15:00:00Z"}):
            page = get(make(data), "/documentacao/dbt")[2].decode()
            self.assertIn(dbtpage.TEXT["pt"]["none"], page)
            self.assertIn(dbtpage.TEXT["pt"]["bronze"][1], page)
            self.assertNotIn("<svg", page)

    def test_hostile_values_are_escaped_or_dropped(self):
        bad = dict(DBT, models=[{"name": "<script>x</script>", "layer": "gold"},
                                {"name": "dim_ok", "layer": "gold", "kind": "dimension", "grain": "<b>g</b>", "description": "<img src=x onerror=1>",
                                 "depends_on": ["<i>", "ok_dep"], "tests": "many", "materialized": "<u>"},
                                "junk", None], relationships=[{"from": "x", "to": "y"}, "bad"], sources="nope", tests_total="x")
        page = get(make(dict(SUMMARY, dbt=bad)), "/en/docs/dbt")[2].decode()
        for evil in ("<script>x", "<b>g</b>", "<img src=x", "<i>", "<u>"):
            self.assertNotIn(evil, page)
        self.assertEqual(get(make(dict(SUMMARY, dbt="nope")), "/en/docs/dbt")[0], 200)

    def test_not_on_the_private_service(self):
        self.assertEqual(get(make(public=False), "/documentacao/dbt")[0], 404)


if __name__ == "__main__":
    unittest.main()
