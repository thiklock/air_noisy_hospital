#!/usr/bin/env bash
# Deploy flightnoise to Google Cloud Run (container built by Cloud Build from ./Dockerfile),
# with Firestore for saved "noisy" reports. Cost: ~$0 inside the always-free tier.
# Requires: gcloud CLI, signed in (gcloud auth login), a project with billing enabled.
# Access: Google sign-in via Identity-Aware Proxy (IAP), limited to ALLOWED_EMAIL, PLUS the app password.
#   PUBLIC=1 skips IAP (password only; not recommended).
# Usage: APP_PASSWORD='choose-a-strong-one' ./deploy/gcp_deploy.sh   (omit to auto-generate one)
#        GCP_PROJECT=my-project REGION=us-central1 ./deploy/gcp_deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

NAME=flightnoise
REGION="${REGION:-us-central1}"
PROJECT="${GCP_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
[ -n "$PROJECT" ] || { echo "No project set. Run: gcloud config set project YOUR_PROJECT_ID"; exit 1; }
PASSWORD="${APP_PASSWORD:-$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')}"
[ "${#PASSWORD}" -ge 16 ] || { echo "APP_PASSWORD must be at least 16 characters"; exit 1; }
read -r LAT LON < <(python3 -c 'import tomllib;h=tomllib.load(open("config.toml","rb"))["home"];print(h["lat"],h["lon"])')
ALLOWED_EMAIL="${ALLOWED_EMAIL:-$(gcloud config get-value account 2>/dev/null)}"
SA="$NAME-sa@$PROJECT.iam.gserviceaccount.com"
echo "Project $PROJECT, region $REGION"

gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  firestore.googleapis.com secretmanager.googleapis.com --project "$PROJECT"

# Firestore (native mode) for saved reports. The location cannot be changed later.
gcloud firestore databases describe --project "$PROJECT" >/dev/null 2>&1 || \
  gcloud firestore databases create --location="$REGION" --project "$PROJECT"

# Dedicated service account that can only use Firestore
gcloud iam service-accounts describe "$SA" --project "$PROJECT" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$NAME-sa" --display-name "flightnoise Cloud Run" --project "$PROJECT"
# IAM changes right after creating the account can collide ("concurrent policy changes"): retry with backoff
for i in 1 2 3 4 5 6; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$SA" \
    --role roles/datastore.user --condition=None >/dev/null 2>&1 && break
  echo "IAM busy, retrying ($i)..."; sleep $((i * 4))
done

# Password lives in Secret Manager (not in plain env vars, which any project viewer can read).
SECRET=flightnoise-password
if gcloud secrets describe "$SECRET" --project "$PROJECT" >/dev/null 2>&1; then
  [ -z "${APP_PASSWORD:-}" ] || printf %s "$PASSWORD" | gcloud secrets versions add "$SECRET" --data-file=- --project "$PROJECT" >/dev/null
else
  printf %s "$PASSWORD" | gcloud secrets create "$SECRET" --data-file=- --replication-policy=automatic --project "$PROJECT" >/dev/null
fi
gcloud secrets add-iam-policy-binding "$SECRET" --member "serviceAccount:$SA" \
  --role roles/secretmanager.secretAccessor --project "$PROJECT" >/dev/null

# Env vars go in a file so a password with commas or quotes can't break the command (JSON is valid YAML)
ENVF=$(mktemp); trap 'rm -f "$ENVF"' EXIT
LAT="$LAT" LON="$LON" PROJECT="$PROJECT" python3 - > "$ENVF" <<'PY'
import json, os
for k, v in {"HOME_LAT": os.environ["LAT"], "HOME_LON": os.environ["LON"],
             "REPORTS_STORE": "firestore", "GOOGLE_CLOUD_PROJECT": os.environ["PROJECT"]}.items():
    print(f"{k}: {json.dumps(v)}")
PY

# Deployed private (no public access). IAP is switched on below. max-instances 1 caps cost and abuse.
gcloud run deploy "$NAME" --source . --project "$PROJECT" --region "$REGION" \
  --service-account "$SA" --no-allow-unauthenticated \
  --min-instances 0 --max-instances 1 --concurrency 20 --memory 256Mi --cpu 1 --timeout 30 \
  --env-vars-file "$ENVF" --set-secrets "APP_PASSWORD=$SECRET:latest" --quiet

if [ "${PUBLIC:-0}" = "1" ]; then
  gcloud run services add-iam-policy-binding "$NAME" --region "$REGION" --project "$PROJECT" \
    --member allUsers --role roles/run.invoker >/dev/null
  IAP_STATE=public
else
  gcloud services enable iap.googleapis.com cloudresourcemanager.googleapis.com --project "$PROJECT"
  PNUM=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
  # Create the IAP service agent (the gcloud "services identity" command is beta-only, so call the API directly)
  curl -sf -X POST -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "x-goog-user-project: $PROJECT" \
    -H "Content-Type: application/json" -d '{}' \
    "https://serviceusage.googleapis.com/v1beta1/projects/$PNUM/services/iap.googleapis.com:generateServiceIdentity" >/dev/null
  sleep 8
  gcloud run services add-iam-policy-binding "$NAME" --region "$REGION" --project "$PROJECT" \
    --member "serviceAccount:service-$PNUM@gcp-sa-iap.iam.gserviceaccount.com" --role roles/run.invoker >/dev/null
  IAPERR=$(mktemp)
  if gcloud run services update "$NAME" --region "$REGION" --project "$PROJECT" --iap >/dev/null 2>"$IAPERR"; then
    gcloud iap web add-iam-policy-binding --member="user:$ALLOWED_EMAIL" --role=roles/iap.httpsResourceAccessor \
      --region="$REGION" --resource-type=cloud-run --service="$NAME" --project "$PROJECT" >/dev/null
    IAP_STATE=on
  else
    IAP_STATE=pending
  fi
fi

URL=$(gcloud run services describe "$NAME" --project "$PROJECT" --region "$REGION" --format 'value(status.url)')
echo; echo "Deployed: $URL"; echo "Username: flight"; echo "Password: $PASSWORD"
case "$IAP_STATE" in
  on) echo "Google sign-in (IAP) is ON: only $ALLOWED_EMAIL can reach the URL, then the password is asked." ;;
  public) echo "WARNING: PUBLIC=1, protected by the password only." ;;
  pending) cat <<MSG

The service is deployed PRIVATE: nobody can reach it yet (safe). Google sign-in needs a one-time step in the console,
because this project has no organization. Last gcloud message:
$(tail -3 "$IAPERR")

Do this once:
  1. https://console.cloud.google.com/auth/overview?project=$PROJECT  -> Get started. App name: flightnoise,
     support email: $ALLOWED_EMAIL, Audience: EXTERNAL, then Create.
  2. Audience -> Test users -> Add users -> $ALLOWED_EMAIL
  3. https://console.cloud.google.com/run?project=$PROJECT -> flightnoise -> Security tab -> tick "Identity-Aware Proxy" -> Save.
  4. Re-run this script (it is safe to repeat): it will grant your account access.
MSG
  ;;
esac
echo "(Save the password now. It is stored in Secret Manager as '$SECRET'.)"
