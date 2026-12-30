import random
import re
import unittest

from flightnoise import cli, designs
from flightnoise.web import App


def make(public=True):
    cfg = cli.load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    return App(cfg, True, None, None, public=public, ga_id="")


def home(app, path="/"):
    status, headers, body = app.respond("GET", path, {}, "8.8.8.8")
    return status, headers, body.decode()


def bare(page: str) -> str:
    """The page with everything design-specific removed, to prove the content is identical across designs."""
    page = re.sub(r"<style nonce=\"[^\"]+\">", "<style>", page)
    page = re.sub(r"nonce=\"[^\"]+\"", "", page)
    page = re.sub(r"<body data-d=\d>", "<body>", page)
    page = re.sub(r"<nav class=dz.*?</nav>", "", page, flags=re.S)
    for d in designs.CSS:
        page = page.replace(designs.css(d), "")
    return page


class Designs(unittest.TestCase):
    def test_pick_is_random_over_all_designs_and_can_be_pinned(self):
        seen = {designs.pick("", random.Random(i)) for i in range(60)}
        self.assertEqual(seen, {1, 2, 3})
        for n in (1, 2, 3):
            self.assertEqual(designs.pick(f"design={n}"), n)
            self.assertEqual(designs.pick(f"a=b&design={n}&c=d"), n)
        for bad in ("design=0", "design=4", "design=x", "design=12", "xdesign=2"):
            self.assertIn(designs.pick(bad, random.Random(1)), (1, 2, 3))

    def test_every_load_of_the_public_page_gets_one_design(self):
        app = make()
        seen = set()
        for _ in range(80):
            status, headers, page = home(app)
            self.assertEqual(status, 200)
            seen.add(int(re.search(r"<body data-d=(\d)>", page).group(1)))
        self.assertEqual(seen, {1, 2, 3})

    def test_query_pins_the_design_and_the_other_language_too(self):
        app = make()
        for n in (1, 2, 3):
            for path in (f"/?design={n}", f"/en?design={n}"):
                page = home(app, path)[2]
                self.assertIn(f"<body data-d={n}>", page, path)
                self.assertIn(designs.CSS[n].strip()[:40], page)
                self.assertEqual(page.count('aria-current=true'), 1)

    def test_content_and_script_are_identical_in_every_design(self):
        app = make()
        pages = [bare(home(app, f"/?design={n}")[2]) for n in (1, 2, 3)]
        self.assertEqual(pages[0], pages[1])
        self.assertEqual(pages[1], pages[2])

    def test_designs_are_plain_css_under_the_existing_security_headers(self):
        for n, css in designs.CSS.items():
            for bad in ("url(", "@import", "http", "expression(", "<", "javascript:"):
                self.assertNotIn(bad, css, (n, bad))
        status, headers, page = home(make(), "/?design=2")
        csp = headers["Content-Security-Policy"]
        directive = re.search(r"(?:^|; )style-src ([^;]*)", csp).group(1)      # style-src, not the existing style-src-attr
        self.assertEqual(re.fullmatch(r"'nonce-[^']+'", directive) is not None, True, directive)
        nonce = re.search(r"style-src 'nonce-([^']+)'", csp).group(1)
        self.assertIn(f'<style nonce="{nonce}">', page)

    def test_private_service_keeps_the_original_look(self):
        cfg = cli.load_config(None)
        cfg["home"].update(lat=-27.5894, lon=-48.5870)
        app = App(cfg, True, None, None, public=False)
        page = app.respond("GET", "/?design=3", {}, "127.0.0.1")[2].decode()
        self.assertIn("<body data-d=0>", page)
        self.assertNotIn("nav class=dz", page)
        self.assertNotIn("body[data-d", page)

    def test_no_placeholder_is_left_in_any_design(self):
        for n in (1, 2, 3):
            self.assertNotRegex(home(make(), f"/?design={n}")[2], r"__(D|DESIGN|SWITCH|MENU|MENU_CSS|ATTACKERS|HEAD)__")


if __name__ == "__main__":
    unittest.main()
