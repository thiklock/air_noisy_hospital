#!/usr/bin/env bash
# Remove everything deploy.sh created. NOTE: this deletes the saved noisy-report history table.
set -uo pipefail
NAME=flightnoise
export AWS_DEFAULT_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"
aws lambda delete-function-url-config --function-name "$NAME"
aws lambda delete-function --function-name "$NAME"
aws ecr delete-repository --repository-name "$NAME" --force >/dev/null
aws dynamodb delete-table --table-name "$NAME-reports" >/dev/null
aws iam delete-role-policy --role-name "$NAME-role" --policy-name write-reports
aws iam detach-role-policy --role-name "$NAME-role" --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam delete-role --role-name "$NAME-role"
echo "Removed."
