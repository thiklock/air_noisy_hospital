import base64
import contextlib
import io
import json
import os
import unittest
from unittest import mock

from flightnoise import cli
from flightnoise.web import App, Throttle, client_ip

PW = "correct-horse-battery-staple"


def basic(user="flight", pw=PW):
    return {"authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()}


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


def make(saver=None, **kw):
    cfg = cli.load_config(None)
    cfg["home"].update(lat=-27.5894, lon=-48.5870)
    clock = Clock()
    return App(cfg, demo=True, password=PW, saver=saver, clock=clock, **kw), clock


def logs(fn):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = fn()
    return result, [json.loads(l) for l in buf.getvalue().splitlines() if l.startswith("{")]


class Lockout(unittest.TestCase):
    def test_five_failures_lock_the_address_even_for_the_right_password(self):
        app, _ = make()
        ip = "8.8.4.4"
        for _ in range(5):
            self.assertEqual(app.respond("GET", "/", basic(pw="wrong"), ip)[0], 401)
        self.assertEqual(app.respond("GET", "/", basic(), ip)[0], 429)      # right password refused while locked
        self.assertEqual(app.respond("GET", "/", basic(), "8.8.8.8")[0], 200)  # other addresses unaffected

    def test_lock_expires(self):
        app, clock = make()
        for _ in range(5):
            app.respond("GET", "/", basic(pw="x"), "8.8.4.4")
        clock.t += 901
        self.assertEqual(app.respond("GET", "/", basic(), "8.8.4.4")[0], 200)

    def test_success_resets_failure_count(self):
        app, _ = make()
        for _ in range(4):
            app.respond("GET", "/", basic(pw="x"), "8.8.4.4")
        self.assertEqual(app.respond("GET", "/", basic(), "8.8.4.4")[0], 200)
        for _ in range(4):
            self.assertEqual(app.respond("GET", "/", basic(pw="x"), "8.8.4.4")[0], 401)

    def test_distributed_attack_triggers_global_lock(self):
        app, _ = make(throttle=Throttle(per_ip=999, global_max=10))
        for i in range(10):
            app.respond("GET", "/", basic(pw="x"), f"4.4.4.{i}")
        self.assertEqual(app.respond("GET", "/", basic(), "4.4.4.250")[0], 429)

    def test_no_credentials_is_a_challenge_not_a_failure(self):
        app, _ = make()
        for _ in range(20):
            self.assertEqual(app.respond("GET", "/", {}, "8.8.4.4")[0], 401)
        self.assertEqual(app.respond("GET", "/", basic(), "8.8.4.4")[0], 200)


class ClientIp(unittest.TestCase):
    def test_uses_rightmost_public_forwarded_address(self):
        h = {"x-forwarded-for": "6.6.6.6, 1.0.0.1"}   # attacker prepends a fake address
        self.assertEqual(client_ip(h, "10.0.0.1"), "1.0.0.1")

    def test_ignores_forwarded_header_from_direct_public_peer(self):
        self.assertEqual(client_ip({"x-forwarded-for": "6.6.6.6"}, "1.0.0.1"), "1.0.0.1")

    def test_skips_private_hops(self):
        self.assertEqual(client_ip({"x-forwarded-for": "1.0.0.1, 169.254.1.1"}, "10.0.0.1"), "1.0.0.1")


class Logging(unittest.TestCase):
    def test_failed_login_is_logged_without_the_password(self):
        app, _ = make()
        _, events = logs(lambda: app.respond("GET", "/api", {**basic(user="admin", pw="hunter2-secret"), "user-agent": "curl/8"}, "8.8.4.4"))
        e = [x for x in events if x["event"] == "auth_failed"]
        self.assertEqual(len(e), 1)
        self.assertEqual((e[0]["ip"], e[0]["user"], e[0]["severity"]), ("8.8.4.4", "admin", "WARNING"))
        self.assertNotIn("hunter2", json.dumps(events))
        self.assertNotIn("authorization", json.dumps(events).lower())

    def test_lockout_and_blocked_attempts_are_logged(self):
        app, _ = make()
        _, events = logs(lambda: [app.respond("GET", "/", basic(pw="x"), "8.8.4.4") for _ in range(7)])
        names = [x["event"] for x in events]
        self.assertIn("lockout", names)
        self.assertIn("blocked_locked_out", names)

    def test_scanner_paths_are_logged(self):
        app, _ = make()
        for path in ("/.env", "/wp-login.php", "/.git/config", "/../../etc/passwd", "/phpmyadmin/"):
            _, events = logs(lambda p=path: app.respond("GET", p, {}, "9.9.9.9"))
            self.assertIn("scanner_probe", [x["event"] for x in events], path)

    def test_control_characters_cannot_forge_log_lines(self):
        app, _ = make()
        _, events = logs(lambda: app.respond("GET", "/x", {"user-agent": 'a"}\n{"severity":"CRITICAL","event":"fake"}'}, "8.8.4.4"))
        self.assertNotIn("fake", [x["event"] for x in events])

    def test_errors_do_not_leak_internals(self):
        app, _ = make()
        with mock.patch.object(app, "rows", side_effect=RuntimeError("secret-internal-detail /home/x")):
            (st, _, body), events = logs(lambda: app.respond("GET", "/api", basic(), "8.8.4.4"))
        self.assertEqual(st, 502)
        self.assertNotIn(b"secret-internal", body)
        self.assertIn("upstream_error", [x["event"] for x in events])  # but the detail is logged server-side


class Hardening(unittest.TestCase):
    def test_headers_and_nonce_csp(self):
        app, _ = make()
        st, h, body = app.respond("GET", "/", basic(), "8.8.4.4")
        self.assertEqual(st, 200)
        csp = h["Content-Security-Policy"]
        nonce = csp.split("script-src 'nonce-")[1].split("'")[0]
        self.assertIn(f'<script nonce="{nonce}">'.encode(), body)
        self.assertNotIn("script-src 'unsafe-inline'", csp)
        self.assertNotIn("'unsafe-eval'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(h["X-Frame-Options"], "DENY")
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertIn("max-age", h["Strict-Transport-Security"])
        self.assertEqual(h["Referrer-Policy"], "strict-origin")
        self.assertNotEqual(nonce, make()[0].respond("GET", "/", basic(), "1.1.1.1")[1]["Content-Security-Policy"].split("script-src 'nonce-")[1].split("'")[0])

    def test_page_has_no_inline_handlers_and_escapes_data(self):
        page = cli.PAGE
        self.assertNotRegex(page.lower(), r"\son(click|error|load)=")
        self.assertIn("const esc=", page)
        compact = page.replace(" ", "")
        self.assertNotIn("${o.flight}", compact)          # never interpolated raw into markup
        self.assertNotIn("<td>'+o[x]+'", compact)         # table cells are escaped
        self.assertIn("ban.textContent=", compact)        # banner uses textContent, not innerHTML

    def test_unexpected_methods_rejected(self):
        app, _ = make()
        for m in ("PUT", "DELETE", "PATCH", "OPTIONS", "TRACE"):
            self.assertEqual(app.respond(m, "/", basic(), "8.8.4.4")[0], 405)

    def test_cross_site_post_blocked(self):
        saved = []
        app, _ = make(saver=saved.append)
        h = {**basic(), "x-mark": "1", "sec-fetch-site": "cross-site"}
        self.assertEqual(app.respond("POST", "/mark", h, "8.8.4.4")[0], 403)
        self.assertEqual(saved, [])

    def test_weak_password_refused_at_startup(self):
        cfg = cli.load_config(None)
        cfg["home"].update(lat=0.0, lon=0.0)
        with mock.patch.dict(os.environ, {"APP_PASSWORD": "short"}), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.serve(cfg, True, 0, "0.0.0.0"), 2)


if __name__ == "__main__":
    unittest.main()
