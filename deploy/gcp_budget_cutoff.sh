#!/usr/bin/env bash
# Hard spending cap: when the project's spend reaches the budget, billing is UNLINKED from the project,
# which stops every paid service in it. Budget -> Pub/Sub topic -> Cloud Function -> Cloud Billing API.
# Usage: GCP_PROJECT=my-project LIMIT_BRL=100 ./deploy/gcp_budget_cutoff.sh
# To re-enable after a cutoff: link the billing account again in the console (Billing -> Account management).
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT="${GCP_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
[ -n "$PROJECT" ] || { echo "Set GCP_PROJECT"; exit 1; }
REGION="${REGION:-us-central1}"
LIMIT="${LIMIT_BRL:-100}"
BUDGET_NAME="cutoff R\$$LIMIT/month ($PROJECT)"
TOPIC=billing-alerts
SA_NAME=budget-cutoff-sa
SA="$SA_NAME@$PROJECT.iam.gserviceaccount.com"
BILLING=$(gcloud billing projects describe "$PROJECT" --format='value(billingAccountName)' | sed 's#billingAccounts/##')
CURRENCY=$(gcloud billing accounts describe "$BILLING" --format='value(currencyCode)')
[ -n "$BILLING" ] || { echo "Project has no billing account linked"; exit 1; }
echo "Project $PROJECT, billing $BILLING ($CURRENCY), limit $LIMIT $CURRENCY"

gcloud services enable pubsub.googleapis.com cloudfunctions.googleapis.com run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com eventarc.googleapis.com cloudbilling.googleapis.com billingbudgets.googleapis.com --project "$PROJECT"

gcloud pubsub topics describe "$TOPIC" --project "$PROJECT" >/dev/null 2>&1 || \
  gcloud pubsub topics create "$TOPIC" --project "$PROJECT"

gcloud iam service-accounts describe "$SA" --project "$PROJECT" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SA_NAME" --display-name "Budget cutoff" --project "$PROJECT"
# Least privilege: manage billing association of THIS project only (not the billing account), plus function plumbing
for ROLE in roles/billing.projectManager roles/eventarc.eventReceiver roles/run.invoker; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$SA" --role "$ROLE" --condition=None >/dev/null
done

gcloud functions deploy budget-cutoff --gen2 --runtime python312 --region "$REGION" --project "$PROJECT" \
  --source deploy/budget_cutoff --entry-point on_budget --trigger-topic "$TOPIC" \
  --service-account "$SA" --memory 128Mi --timeout 60 --max-instances 1 \
  --set-env-vars "PROJECT_ID=$PROJECT,BUDGET_NAME=$BUDGET_NAME" --quiet

# Create or update the budget, wired to the topic. Email alerts at 50/90/100% stay on.
ARGS=(--billing-account="$BILLING" --budget-amount="${LIMIT}${CURRENCY}" --calendar-period=month
      --notifications-rule-pubsub-topic="projects/$PROJECT/topics/$TOPIC" --project "$PROJECT")
EXISTING=$(gcloud billing budgets list --billing-account="$BILLING" --project "$PROJECT" \
  --filter="displayName=\"$BUDGET_NAME\"" --format='value(name)' | head -1)
if [ -n "$EXISTING" ]; then
  gcloud billing budgets update "$EXISTING" "${ARGS[@]}"
else
  gcloud billing budgets create "${ARGS[@]}" --display-name="$BUDGET_NAME" --filter-projects="projects/$PROJECT" \
    --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0 \
    --threshold-rule=percent=1.0,basis=forecasted-spend
fi
echo "Done. At $LIMIT $CURRENCY of spend in $PROJECT, billing is unlinked and paid services stop."
