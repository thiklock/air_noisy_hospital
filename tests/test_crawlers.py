import unittest

from flightnoise import crawlers as c

GB = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def q(path="/", ua=GB, status=200, ts="2026-12-20T10:00:00Z"):
    return {"ts": ts, "method": "GET", "path": path, "status": status, "ua": ua}


class Crawlers(unittest.TestCase):
    def test_claimed(self):
        self.assertEqual(c.claimed(GB)[0], "Googlebot")
        self.assertEqual(c.claimed("Mozilla/5.0 (compatible; bingbot/2.0)")[0], "Bingbot")
        self.assertEqual(c.claimed("Mozilla/5.0 (compatible; GPTBot/1.1)")[0], "OpenAI")
        self.assertEqual(c.claimed("SomethingBot/1.0")[0], "Other bot")
        self.assertIsNone(c.claimed("Mozilla/5.0 (X11; Linux x86_64) Chrome/140"))

    def test_real_googlebot_is_verified(self):
        by = {"66.249.66.1": [q("/robots.txt"), q("/")]}
        r = c.behaviour(by, {"66.249.66.1": "crawl-66-249-66-1.googlebot.com"}, {"66.249.66.1": {"66.249.66.1"}})[0]
        self.assertEqual((r["identity"], r["robots"], r["obeys_robots"]), ("verified", 1, True))

    def test_fake_googlebot_is_spoofed(self):
        by = {"203.0.113.9": [q("/")]}
        self.assertEqual(c.behaviour(by, {"203.0.113.9": "vps.example.com"}, {})[0]["identity"], "spoofed")
        # reverse name is right but the forward lookup does not return the address: still spoofed
        self.assertEqual(c.behaviour(by, {"203.0.113.9": "x.googlebot.com"}, {"203.0.113.9": {"8.8.8.8"}})[0]["identity"], "spoofed")

    def test_no_rdns_scheme_is_unverifiable_not_spoofed(self):
        by = {"1.2.3.4": [q("/", ua="Mozilla/5.0 (compatible; GPTBot/1.1)")]}
        self.assertEqual(c.behaviour(by)[0]["identity"], "unverifiable")

    def test_ignoring_robots_is_reported(self):
        by = {"1.2.3.4": [q("/", ua="AhrefsBot/7"), q("/history", ua="AhrefsBot/7"), q("/mark", ua="AhrefsBot/7")]}
        r = c.behaviour(by)[0]
        self.assertFalse(r["obeys_robots"])
        self.assertEqual(set(r["ignored_robots"]), {"/history", "/mark"})
        self.assertFalse(r["read_robots_first"])

    def test_per_day_and_browsers_and_scheduler_ignored(self):
        by = {"1.1.1.1": [q(ts="2026-12-20T01:00:00Z"), q(ts="2026-12-21T01:00:00Z"), q(ts="2026-12-21T02:00:00Z")],
              "2.2.2.2": [q(ua="Mozilla/5.0 Chrome/140")], "3.3.3.3": [q(ua="Google-Cloud-Scheduler")]}
        rows = c.behaviour(by)
        self.assertEqual(len(rows), 1)
        self.assertEqual(dict(rows[0]["days"]), {"2026-12-20": 1, "2026-12-21": 2})

    def test_disallowed_matches_robots_route(self):
        import re
        src = open("flightnoise/web.py").read()
        served = set(re.findall(r"Disallow: (/\w+)", src))
        self.assertTrue(set(c.DISALLOWED) <= served, (c.DISALLOWED, served))


if __name__ == "__main__":
    unittest.main()
