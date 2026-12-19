#!/usr/bin/env bash
# Keyless CI/CD: lets GitHub Actions deploy to Cloud Run when `main` changes. Safe to re-run.
#   - Workload Identity Federation pool + provider that ONLY trusts this repo's `main` branch
#   - service account `github-deployer` with the minimum roles to push an image and roll out two services
#   - Artifact Registry cleanup (keep recent images, drop old ones)
# No key file is ever created. Prints the four values to store as GitHub Actions secrets.
# Usage: GCP_PROJECT=my-project [GITHUB_REPO=owner/name] ./deploy/gcp_github_cicd.sh
set -euo pipefail
PROJECT="${GCP_PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${GCP_REGION:-us-central1}"
REPO="${GITHUB_REPO:-$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')}"
AR_REPO=cloud-run-source-deploy
PNUM=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
SA_NAME=github-deployer
SA="$SA_NAME@$PROJECT.iam.gserviceaccount.com"
POOL=github
PROVIDER=github-actions
RUNTIME_SAS=(flightnoise-sa flightnoise-public-sa)

gcloud services enable iamcredentials.googleapis.com sts.googleapis.com artifactregistry.googleapis.com \
  run.googleapis.com --project "$PROJECT" >/dev/null

gcloud iam workload-identity-pools describe "$POOL" --location global --project "$PROJECT" >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools create "$POOL" --location global --project "$PROJECT" --display-name "GitHub Actions"

# Only tokens minted for THIS repository on the main branch are accepted. Forks and other branches cannot deploy.
COND="assertion.repository=='$REPO' && assertion.ref=='refs/heads/main'"
ARGS=(--location global --workload-identity-pool "$POOL" --project "$PROJECT" --issuer-uri https://token.actions.githubusercontent.com
      --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref"
      --attribute-condition "$COND")
if gcloud iam workload-identity-pools providers describe "$PROVIDER" --location global --workload-identity-pool "$POOL" --project "$PROJECT" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools providers update-oidc "$PROVIDER" "${ARGS[@]}" >/dev/null
else
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" "${ARGS[@]}" --display-name "GitHub Actions" >/dev/null
fi

gcloud iam service-accounts describe "$SA" --project "$PROJECT" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SA_NAME" --project "$PROJECT" --display-name "GitHub Actions deployer"

retry() { for i in 1 2 3 4 5; do "$@" >/dev/null && return 0; sleep $((i*3)); done; return 1; }  # IAM etag conflicts
# Roll out new revisions (cannot change who may invoke a service or delete anything).
retry gcloud projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$SA" --role roles/run.developer --condition=None
# Push images to the one Artifact Registry repository, nowhere else.
retry gcloud artifacts repositories add-iam-policy-binding "$AR_REPO" --location "$REGION" --project "$PROJECT" \
  --member "serviceAccount:$SA" --role roles/artifactregistry.writer
# Run services as their own runtime accounts (needed to deploy a revision that uses them).
for r in "${RUNTIME_SAS[@]}"; do
  retry gcloud iam service-accounts add-iam-policy-binding "$r@$PROJECT.iam.gserviceaccount.com" --project "$PROJECT" \
    --member "serviceAccount:$SA" --role roles/iam.serviceAccountUser
done
# Let the GitHub identity (this repo only) act as the deployer account.
retry gcloud iam service-accounts add-iam-policy-binding "$SA" --project "$PROJECT" --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/$PNUM/locations/global/workloadIdentityPools/$POOL/attribute.repository/$REPO"

# Keep the 5 newest images per package; delete anything older than 7 days beyond that (storage stays near zero).
POLICY=$(mktemp)
cat > "$POLICY" <<JSON
[{"name":"keep-recent","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":5}},
 {"name":"delete-old","action":{"type":"Delete"},"condition":{"tagState":"any","olderThan":"604800s"}}]
JSON
gcloud artifacts repositories set-cleanup-policies "$AR_REPO" --location "$REGION" --project "$PROJECT" --policy "$POLICY" >/dev/null
rm -f "$POLICY"

echo
echo "Store these as GitHub Actions secrets (Settings > Secrets and variables > Actions):"
echo "  GCP_PROJECT_ID      = $PROJECT"
echo "  GCP_PROJECT_NUMBER  = $PNUM"
echo "  GCP_WIF_PROVIDER    = projects/$PNUM/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
echo "  GCP_DEPLOY_SA       = $SA"
