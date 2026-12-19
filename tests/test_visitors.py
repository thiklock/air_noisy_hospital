import unittest

from flightnoise import visitors as v


def r(method="GET", path="/", status=200, ua="Mozilla/5.0 (X11; Linux x86_64) Chrome/140"):
    return {"ts": "2026-12-19T14:00:00Z", "method": method, "path": path, "status": status, "ua": ua}


class Classify(unittest.TestCase):
    def test_probe_beats_everything(self):
        g, why = v.classify([r(path="/.env", status=404), r()], mine=False)
        self.assertEqual(g, "probe")
        self.assertIn(".env", why[0])

    def test_your_own_address_is_you_even_if_it_probes(self):
        self.assertEqual(v.classify([r(path="/.env")], mine=True)[0], "you")

    def test_scheduler(self):
        self.assertEqual(v.classify([r(path="/tick", ua="Google-Cloud-Scheduler")])[0], "scheduler")

    def test_named_scanners(self):
        self.assertEqual(v.classify([r()], rdns="o037.scanner.modat.io")[0], "known scanner")
        self.assertEqual(v.classify([r(ua="Mozilla/5.0 (compatible; ForestEngine/1.0)")])[0], "known scanner")

    def test_datacentre_browser_is_flagged_but_plain_browser_is_not(self):
        self.assertEqual(v.classify([r()], rdns="vps-1.vps.ovh.net")[0], "known scanner")
        self.assertEqual(v.classify([r()], rdns="")[0], "browser")

    def test_deploy_smoke_test_pattern(self):
        reqs = [r(ua="curl/8.18.0"), r(path="/history", status=404, ua="curl/8.18.0"), r("POST", "/mark", 405, "curl/8.18.0")]
        self.assertEqual(v.classify(reqs)[0], "deploy check")

    def test_other_scripts_and_crawlers(self):
        self.assertEqual(v.classify([r(ua="python-requests/2.31")])[0], "script")
        self.assertEqual(v.classify([r(ua="WhatsApp/2.23 link preview")])[0], "crawler / link preview")

    def test_parse_and_summarize(self):
        entries = [{"timestamp": "2026-12-19T14:00:01Z", "resource": {"labels": {"service_name": "s"}},
                    "httpRequest": {"remoteIp": "1.2.3.4", "requestMethod": "GET", "requestUrl": "https://x.example/wp-login.php?a=1",
                                    "status": 404, "userAgent": "Mozilla"}}]
        rows = v.summarize(v.parse(entries))
        self.assertEqual((rows[0]["ip"], rows[0]["group"], rows[0]["n"]), ("1.2.3.4", "probe", 1))


if __name__ == "__main__":
    unittest.main()
