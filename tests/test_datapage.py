import os
import unittest
from unittest import mock

from flightnoise import cli, datapage
from flightnoise.web import App

URL = "https://lookerstudio.google.com/embed/reporting/abc-123_X/page/p_9"


def make(public=True, url=URL):
    cfg = cli.load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    with mock.patch.dict(os.environ, {"DATA_REPORT_URL": url} if url is not None else {}, clear=False):
        return App(cfg, True, None, None, public=public, ga_id="")


def get(app, path):
    return app.respond("GET", path, {}, "8.8.8.8")


class DataPage(unittest.TestCase):
    def test_only_looker_studio_embed_addresses_are_accepted(self):
        for bad in ("http://lookerstudio.google.com/embed/reporting/abc", "https://evil.example/embed/reporting/abc",
                    "https://lookerstudio.google.com.evil.example/embed/reporting/abc", "https://lookerstudio.google.com/reporting/abc",
                    "https://lookerstudio.google.com/embed/reporting/abc\"><script>", "javascript:alert(1)", "", None):
            self.assertIsNone(datapage.clean_url(bad), bad)
        self.assertEqual(datapage.clean_url(URL), URL)

    def test_page_in_both_languages_with_iframe_and_menu(self):
        app = make()
        for path, lang in (("/dados", "pt"), ("/en/data", "en")):
            status, headers, body = get(app, path)
            page = body.decode()
            self.assertEqual(status, 200)
            self.assertIn(f'<iframe src="{URL}"', page)
            self.assertIn(datapage.TEXT[lang]["title"], page)
            self.assertIn("<nav id=hm>", page)
            self.assertIn("frame-src https://lookerstudio.google.com", headers["Content-Security-Policy"])
            self.assertIn("noindex", headers["X-Robots-Tag"])

    def test_frames_are_allowed_only_on_the_data_page(self):
        app = make()
        for path in ("/", "/en"):
            self.assertNotIn("frame-src", get(app, path)[1]["Content-Security-Policy"], path)

    def test_menu_on_home_links_the_data_page(self):
        app = make()
        self.assertIn('<a href="/dados"', get(app, "/")[2].decode())
        self.assertIn('<a href="/en/data"', get(app, "/en")[2].decode())

    def test_no_page_without_a_configured_report_or_on_the_private_service(self):
        for app in (make(url=None), make(public=False), make(url="https://evil.example/x")):
            self.assertEqual(get(app, "/dados")[0], 404)
            self.assertNotIn("/dados", get(app, "/", )[2].decode())


if __name__ == "__main__":
    unittest.main()
