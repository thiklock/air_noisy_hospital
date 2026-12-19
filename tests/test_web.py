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
