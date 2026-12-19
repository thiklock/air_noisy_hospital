import base64
import importlib.util
import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

spec = importlib.util.spec_from_file_location(
    "cutoff", Path(__file__).resolve().parents[1] / "deploy" / "budget_cutoff" / "main.py")
cutoff = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cutoff)


def event(**msg):
    data = base64.b64encode(json.dumps(msg).encode()).decode()
    return SimpleNamespace(data={"message": {"data": data}})


class Cutoff(unittest.TestCase):
    def test_decide(self):
        self.assertFalse(cutoff.decide({"costAmount": 99.99, "budgetAmount": 100})[0])
        self.assertTrue(cutoff.decide({"costAmount": 100, "budgetAmount": 100})[0])
        self.assertTrue(cutoff.decide({"costAmount": 250, "budgetAmount": 100})[0])
        self.assertFalse(cutoff.decide({"costAmount": 5})[0])  # no budget amount: never cut
        self.assertFalse(cutoff.decide({"costAmount": 500, "budgetAmount": 100, "budgetDisplayName": "other"}, "mine")[0])

    def test_under_budget_does_not_unlink(self):
        with mock.patch.object(cutoff, "unlink_billing") as u:
            cutoff.on_budget(event(costAmount=5, budgetAmount=100, budgetDisplayName="b"))
            u.assert_not_called()

    def test_over_budget_unlinks_project(self):
        with mock.patch.object(cutoff, "unlink_billing") as u, mock.patch.dict(os.environ, {"PROJECT_ID": "p1"}):
            cutoff.on_budget(event(costAmount=120, budgetAmount=100))
            u.assert_called_once_with("p1")

    def test_dry_run_never_unlinks(self):
        with mock.patch.object(cutoff, "unlink_billing") as u, mock.patch.dict(os.environ, {"PROJECT_ID": "p1", "DRY_RUN": "1"}):
            cutoff.on_budget(event(costAmount=120, budgetAmount=100))
            u.assert_not_called()

    def test_unlink_request_shape(self):
        seen = {}

        class R:
            def read(self): return b"{}"
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_open(req, timeout=0):
            seen.update(url=req.full_url, method=req.get_method(), body=json.loads(req.data))
            return R()
        with mock.patch.object(cutoff, "_metadata_token", return_value="t"), mock.patch("urllib.request.urlopen", fake_open):
            cutoff.unlink_billing("p1")
        self.assertEqual(seen["url"], "https://cloudbilling.googleapis.com/v1/projects/p1/billingInfo")
        self.assertEqual(seen["method"], "PUT")
        self.assertEqual(seen["body"], {"billingAccountName": ""})


if __name__ == "__main__":
    unittest.main()
