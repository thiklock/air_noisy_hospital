"""Cloud Function (gen2, Pub/Sub trigger): unlink billing from the project when the budget is exceeded.

Budget notifications are JSON with costAmount and budgetAmount. When costAmount >= budgetAmount the
project's billing account is removed, which stops every paid service in the project.
Env: PROJECT_ID (required), BUDGET_NAME (optional filter), DRY_RUN=1 to only log.
"""
import base64
import json
import os
import urllib.request

try:
    import functions_framework
    cloud_event = functions_framework.cloud_event
except ImportError:  # local tests
    def cloud_event(f):
        return f


def _metadata_token() -> str:
    req = urllib.request.Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
        headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)["access_token"]


def unlink_billing(project_id: str) -> None:
    req = urllib.request.Request(
        f"https://cloudbilling.googleapis.com/v1/projects/{project_id}/billingInfo",
        data=json.dumps({"billingAccountName": ""}).encode(), method="PUT",
        headers={"Authorization": f"Bearer {_metadata_token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        print("billing unlinked:", r.read().decode())


def decide(msg: dict, budget_name: str = "") -> tuple[bool, str]:
    """Return (cut_off, reason)."""
    if budget_name and msg.get("budgetDisplayName") != budget_name:
        return False, f"ignored: other budget {msg.get('budgetDisplayName')!r}"
    cost, budget = float(msg.get("costAmount", 0)), float(msg.get("budgetAmount", 0))
    if budget <= 0:
        return False, "ignored: no budgetAmount"
    if cost < budget:
        return False, f"ok: {cost:.2f} of {budget:.2f} {msg.get('currencyCode', '')}"
    return True, f"LIMIT REACHED: {cost:.2f} >= {budget:.2f} {msg.get('currencyCode', '')}"


@cloud_event
def on_budget(event):
    msg = json.loads(base64.b64decode(event.data["message"]["data"]))
    cut, reason = decide(msg, os.environ.get("BUDGET_NAME", ""))
    print(reason)
    if not cut:
        return
    if os.environ.get("DRY_RUN") == "1":
        print("DRY_RUN: would unlink billing")
        return
    unlink_billing(os.environ["PROJECT_ID"])
