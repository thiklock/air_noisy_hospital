import unittest

from flightnoise import attackers, cli
from flightnoise.web import App


class MemStore:
    def __init__(self):
        self.data, self.writes = {}, 0

    def read(self, key):
        return self.data.get(key)

    def update(self, key, fn):
        self.writes += 1
        self.data[key] = fn(self.data.get(key))
        return self.data[key]


class Clock:
    t = 1_800_000_000.0

    def __call__(self):
        return self.t


def make(public=True, resolver=None, store=None):
    cfg = cli.load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    clock, store = Clock(), store or MemStore()
    app = App(cfg, demo=True, clock=clock, public=public, stats=store, stats_write=True, ga_id="")
    if resolver:
        app.ledger.resolver = resolver
    return app, clock, store


def get(app, path, ip="8.8.8.8", **h):
    return app.respond("GET", path, {k.replace("_", "-"): v for k, v in h.items()}, ip)


class Ledger(unittest.TestCase):
    def test_probe_is_listed_with_dns_and_date(self):
        app, clock, _ = make(resolver=lambda ip: ("scanner.example.net", True))
        self.assertEqual(get(app, "/.env", "1.2.3.4")[0], 404)
        status, headers, body = get(app, "/agressores")
        page = body.decode()
        self.assertEqual(status, 200)
        self.assertIn("1.2.3.4", page)
        self.assertIn("2027-01-15", page)           # Brasilia date of the fixed clock
        self.assertIn("noindex", headers["X-Robots-Tag"])

    def test_dns_name_is_flagged_when_not_confirmed(self):
        app, clock, store = make(resolver=lambda ip: ("evil.google.com", False))
        get(app, "/wp-login.php", "1.2.3.4")
        clock.t += 61
        get(app, "/.git/config", "1.2.3.4")              # second hit triggers the write
        page = get(app, "/en/attackers")[2].decode()
        self.assertIn("evil.google.com", page)
        self.assertIn("unconfirmed", page)
        self.assertEqual(store.data["attackers"]["items"]["1.2.3.4"]["n"], 2)

    def test_dns_text_and_paths_are_escaped(self):
        app, clock, _ = make(resolver=lambda ip: ("<script>alert(1)</script>", True))
        get(app, "/.env", "1.2.3.4")
        page = get(app, "/agressores")[2].decode()
        self.assertNotIn("<script>alert(1)", page)
        self.assertIn("&lt;script&gt;", page)

    def test_forged_forwarded_for_cannot_name_someone_else(self):
        app, _, _ = make()
        get(app, "/.env", "10.0.0.1", x_forwarded_for="6.6.6.6, 1.2.3.4")   # peer is Google's proxy
        page = get(app, "/agressores")[2].decode()
        self.assertIn("1.2.3.4", page)
        self.assertNotIn("6.6.6.6", page)

    def test_ordinary_visits_and_private_addresses_are_not_listed(self):
        app, _, _ = make()
        get(app, "/", "1.1.1.1")
        get(app, "/en", "1.1.1.2")
        get(app, "/nope", "1.1.1.3")
        app.ledger.note("192.168.0.5", "probe")
        app.ledger.note("not-an-ip", "probe")
        self.assertEqual(app.ledger.listing(), [])

    def test_wrong_method_counts(self):
        app, _, _ = make()
        app.respond("POST", "/mark", {}, "1.2.3.4")
        self.assertEqual(app.ledger.listing()[0]["kinds"], ["method"])

    def test_writes_are_batched_and_list_is_capped(self):
        app, clock, store = make(resolver=lambda ip: (None, False))
        for i in range(400):
            app.ledger.note(f"20.0.{i // 250}.{i % 250 + 1}", "probe")
        self.assertLessEqual(store.writes, 1)           # one flush at most inside the same minute
        clock.t += 61
        app.ledger.note("30.0.0.1", "probe")
        self.assertLessEqual(len(store.data["attackers"]["items"]), attackers.MAX_ITEMS)

    def test_storage_failure_never_breaks_a_request(self):
        class Broken(MemStore):
            def update(self, key, fn):
                raise RuntimeError("down")
        app, _, _ = make(store=Broken())
        self.assertEqual(get(app, "/.env", "1.2.3.4")[0], 404)

    def test_page_exists_only_on_the_public_service(self):
        app, _, _ = make(public=False)
        self.assertEqual(get(app, "/agressores", "1.2.3.4")[0], 404)

    def test_home_links_to_the_page_in_the_right_language(self):
        app, _, _ = make()
        self.assertIn('href="/agressores"', get(app, "/")[2].decode())
        self.assertIn('href="/en/attackers"', get(app, "/en")[2].decode())

    def test_hostname_sanitiser(self):
        self.assertTrue(attackers.HOST_OK.match("a-b.example.com"))
        self.assertFalse(attackers.HOST_OK.match("a b<script>"))


if __name__ == "__main__":
    unittest.main()


class Menu(unittest.TestCase):
    def test_hamburger_menu_links_both_pages_in_each_language(self):
        app, _, _ = make()
        for path, lang, home, att in (("/", "pt", "/", "/agressores"), ("/en", "en", "/en", "/en/attackers"),
                                      ("/agressores", "pt", "/", "/agressores"), ("/en/attackers", "en", "/en", "/en/attackers")):
            page = get(app, path)[2].decode()
            self.assertIn("<nav id=hm>", page, path)
            self.assertIn(f'<a href="{home}"', page, path)
            self.assertIn(f'<a href="{att}"', page, path)
        cur = get(app, "/agressores")[2].decode()
        self.assertRegex(cur, r'href="/agressores" aria-current=page')

    def test_no_menu_on_private_service(self):
        app, _, _ = make(public=False)
        self.assertNotIn("id=hm", get(app, "/", "8.8.8.8")[2].decode())
        self.assertNotIn("__MENU", get(app, "/", "8.8.8.8")[2].decode())
