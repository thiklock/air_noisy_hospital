#!/usr/bin/env bash
# Remove the Cloud Run service, its service account and the build repository.
# Saved reports in Firestore are kept: delete them in the console if you want them gone.
set -uo pipefail
NAME=flightnoise
REGION="${REGION:-us-central1}"
PROJECT="${GCP_PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
gcloud run services delete "$NAME" --region "$REGION" --project "$PROJECT" --quiet
gcloud secrets delete flightnoise-password --project "$PROJECT" --quiet
gcloud iam service-accounts delete "$NAME-sa@$PROJECT.iam.gserviceaccount.com" --project "$PROJECT" --quiet
gcloud artifacts repositories delete cloud-run-source-deploy --location "$REGION" --project "$PROJECT" --quiet
echo "Removed."
