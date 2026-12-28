#!/usr/bin/env bash
# Email alerts when someone attacks the deployed service. Needs gcloud signed in. Safe to re-run.
#   - log-based metric counting attack events (failed logins, lockouts, scanner probes, CSRF attempts)
#   - alert if >5 such events in 5 minutes, and immediately on any lockout
# Usage: GCP_PROJECT=my-project ALERT_EMAIL=me@example.com ./deploy/gcp_security_alerts.sh
set -euo pipefail
PROJECT="${GCP_PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
EMAIL="${ALERT_EMAIL:-$(gcloud config get-value account 2>/dev/null)}"
SERVICE=flightnoise
gcloud services enable monitoring.googleapis.com logging.googleapis.com --project "$PROJECT"
# Keep request and security logs for 24 hours only (the minimum Cloud Logging allows). The break-in list on the
# public site lives in Cloud Storage, so it survives; audit logs in _Required stay 400 days and cannot be changed.
gcloud logging buckets update _Default --location=global --retention-days=1 --project "$PROJECT" >/dev/null

BASE="resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"$SERVICE\""
metric() {  # name, description, event filter
  gcloud logging metrics describe "$1" --project "$PROJECT" >/dev/null 2>&1 && return 0
  gcloud logging metrics create "$1" --description="$2" --log-filter="$BASE AND $3" --project "$PROJECT"
}
metric flightnoise_attacks "Failed logins, lockouts, scanner probes, CSRF attempts" \
  'jsonPayload.event=("auth_failed" OR "lockout" OR "blocked_locked_out" OR "scanner_probe" OR "csrf_blocked" OR "bad_method")'
metric flightnoise_lockouts "Brute-force lockouts" 'jsonPayload.event="lockout"'
# The public read-only site (flightnoise-public) is probed by scanners all day, so only a flood or a write attempt alerts.
PUBLIC_BASE="resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"flightnoise-public\""
gcloud logging metrics describe flightnoise_public_flood --project "$PROJECT" >/dev/null 2>&1 || \
  gcloud logging metrics create flightnoise_public_flood --description="Rate-limited requests on the public site" \
    --log-filter="$PUBLIC_BASE AND jsonPayload.event=\"rate_limited\"" --project "$PROJECT"

export PROJECT EMAIL
python3 - <<'PY'
import json, os, subprocess, urllib.request
project, email = os.environ["PROJECT"], os.environ["EMAIL"]
tok = subprocess.check_output(["gcloud", "auth", "print-access-token"], text=True).strip()
def call(method, path, body=None):
    req = urllib.request.Request(f"https://monitoring.googleapis.com/v3/{path}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "x-goog-user-project": project})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)
chs = call("GET", f"projects/{project}/notificationChannels").get("notificationChannels", [])
ch = next((c for c in chs if c.get("displayName") == "flightnoise security email"), None)
if not ch:
    ch = call("POST", f"projects/{project}/notificationChannels", {"type": "email",
        "displayName": "flightnoise security email", "labels": {"email_address": email}})
print("notification channel:", ch["name"], "verification:", ch.get("verificationStatus", "n/a"))
existing = {p["displayName"] for p in call("GET", f"projects/{project}/alertPolicies").get("alertPolicies", [])}
def policy(name, metric, threshold, window):
    if name in existing:
        print("policy exists:", name); return
    call("POST", f"projects/{project}/alertPolicies", {
        "displayName": name, "combiner": "OR", "enabled": True, "notificationChannels": [ch["name"]],
        "documentation": {"content": "Someone is attacking the flightnoise service. Search Logs Explorer for jsonPayload.event "
                          "and look at jsonPayload.ip. Legitimate use never triggers this.", "mimeType": "text/markdown"},
        "conditions": [{"displayName": name, "conditionThreshold": {
            "filter": f'metric.type="logging.googleapis.com/user/{metric}" AND resource.type="cloud_run_revision"',
            "comparison": "COMPARISON_GT", "thresholdValue": threshold, "duration": "0s",
            "aggregations": [{"alignmentPeriod": window, "perSeriesAligner": "ALIGN_SUM", "crossSeriesReducer": "REDUCE_SUM"}],
            "trigger": {"count": 1}}}]})
    print("created policy:", name)
policy("flightnoise: attack activity (>5 events / 5 min)", "flightnoise_attacks", 5, "300s")
policy("flightnoise: brute-force lockout", "flightnoise_lockouts", 0, "60s")
policy("flightnoise-public: request flood (>50 rate-limited / 5 min)", "flightnoise_public_flood", 50, "300s")
PY
echo "Done. Alerts go to $EMAIL. Check the inbox for a verification mail if the channel is unverified."
