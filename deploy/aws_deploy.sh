#!/usr/bin/env bash
# Deploy the flightnoise container image to AWS Lambda (Function URL) + ECR + DynamoDB.
# Cost: ~$0 (Lambda/DynamoDB always-free tier; ECR image storage is a few cents a month).
# Requires: Docker, AWS CLI v2 configured (aws configure), python3, an x86_64 machine.
# Usage: APP_PASSWORD='choose-a-strong-one' ./deploy/aws_deploy.sh      (omit to auto-generate one)
set -euo pipefail
cd "$(dirname "$0")/.."

NAME=flightnoise
export AWS_DEFAULT_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"
[ "$(uname -m)" = "x86_64" ] || { echo "Build on x86_64 (Lambda arch is x86_64)"; exit 1; }
PASSWORD="${APP_PASSWORD:-$(python3 -c 'import secrets;print(secrets.token_urlsafe(18))')}"
read -r LAT LON < <(python3 -c 'import tomllib;h=tomllib.load(open("config.toml","rb"))["home"];print(h["lat"],h["lon"])')
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$AWS_DEFAULT_REGION.amazonaws.com"
IMAGE="$REGISTRY/$NAME:latest"
ROLE_ARN="arn:aws:iam::$ACCOUNT:role/$NAME-role"
echo "Account $ACCOUNT, region $AWS_DEFAULT_REGION"

# 1. Build + push image (Lambda rejects multi-manifest images, so disable provenance when supported)
aws ecr describe-repositories --repository-names "$NAME" >/dev/null 2>&1 || \
  aws ecr create-repository --repository-name "$NAME" >/dev/null
aws ecr put-lifecycle-policy --repository-name "$NAME" --lifecycle-policy-text \
  '{"rules":[{"rulePriority":1,"description":"keep last 2","selection":{"tagStatus":"any","countType":"imageCountMoreThan","countNumber":2},"action":{"type":"expire"}}]}' >/dev/null
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null
docker build -f deploy/Dockerfile.lambda --provenance=false -t "$IMAGE" . 2>/dev/null || docker build -f deploy/Dockerfile.lambda -t "$IMAGE" .
docker push "$IMAGE" >/dev/null

# 2. DynamoDB table for "noisy" reports (on-demand)
aws dynamodb describe-table --table-name "$NAME-reports" >/dev/null 2>&1 || {
  aws dynamodb create-table --table-name "$NAME-reports" --billing-mode PAY_PER_REQUEST \
    --attribute-definitions AttributeName=pk,AttributeType=S AttributeName=ts,AttributeType=S \
    --key-schema AttributeName=pk,KeyType=HASH AttributeName=ts,KeyType=RANGE >/dev/null
}

# 3. IAM role: logs + write to that one table only
if ! aws iam get-role --role-name "$NAME-role" >/dev/null 2>&1; then
  aws iam create-role --role-name "$NAME-role" --assume-role-policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
  aws iam attach-role-policy --role-name "$NAME-role" --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  aws iam put-role-policy --role-name "$NAME-role" --policy-name write-reports --policy-document \
    "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"dynamodb:PutItem\",\"Resource\":\"arn:aws:dynamodb:$AWS_DEFAULT_REGION:$ACCOUNT:table/$NAME-reports\"}]}"
  echo "Waiting for IAM role to propagate..."; sleep 12
fi

# 4. Lambda function from the image
ENVJSON="{\"Variables\":{\"HOME_LAT\":\"$LAT\",\"HOME_LON\":\"$LON\",\"APP_PASSWORD\":\"$PASSWORD\",\"REPORTS_TABLE\":\"$NAME-reports\",\"MAP\":\"1\"}}"
if aws lambda get-function --function-name "$NAME" >/dev/null 2>&1; then
  aws lambda update-function-code --function-name "$NAME" --image-uri "$IMAGE" >/dev/null
  aws lambda wait function-updated --function-name "$NAME"
  aws lambda update-function-configuration --function-name "$NAME" --environment "$ENVJSON" >/dev/null
else
  aws lambda create-function --function-name "$NAME" --package-type Image --code ImageUri="$IMAGE" \
    --role "$ROLE_ARN" --memory-size 128 --timeout 15 --environment "$ENVJSON" >/dev/null
  aws lambda wait function-active --function-name "$NAME"
  aws lambda create-function-url-config --function-name "$NAME" --auth-type NONE >/dev/null
  # Public invoke is allowed at the URL level; the app itself enforces the password.
  aws lambda add-permission --function-name "$NAME" --statement-id url-public --action lambda:InvokeFunctionUrl \
    --principal '*' --function-url-auth-type NONE >/dev/null
  aws lambda add-permission --function-name "$NAME" --statement-id url-public-invoke --action lambda:InvokeFunction \
    --principal '*' --invoked-via-function-url >/dev/null 2>&1 || true
fi

URL=$(aws lambda get-function-url-config --function-name "$NAME" --query FunctionUrl --output text)
echo; echo "Deployed: $URL"; echo "Username: flight"; echo "Password: $PASSWORD"
echo "(Save the password now; it is stored only as a Lambda environment variable in your account.)"
