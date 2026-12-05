#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 || ! "$1" =~ ^logsynth-[0-9]{14}$ || ! "$2" =~ ^[1-9][0-9]*$ ]]; then
  echo "Usage: $0 logsynth-YYYYMMDDHHMMSS expected-lines-per-source" >&2
  exit 2
fi

run="$1"
expected_lines="$2"
function_name="$(terraform -chdir=terraform output -raw logan_function_name)"
region="${AWS_REGION:-us-east-1}"
workspace="$(mktemp -d)"
trap 'rm -rf "$workspace"' EXIT

for source in nginx apache mysql; do
  echo "Running logAN for $source ($expected_lines raw lines expected)"
  response="$workspace/$source.json"
  payload="$(printf '{"run":"%s","source":"%s","expected_lines":%s}' "$run" "$source" "$expected_lines")"
  function_error="$(aws lambda invoke \
    --region "$region" --function-name "$function_name" \
    --cli-binary-format raw-in-base64-out --cli-read-timeout 930 \
    --cli-connect-timeout 10 --payload "$payload" \
    --query FunctionError --output text "$response")"
  if [[ "$function_error" != "None" ]]; then
    cat "$response" >&2
    exit 1
  fi
  s3_uri="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["s3_uri"])' "$response")"
  aws s3 sync "$s3_uri" "logs/$run/processed/$source/" --region "$region"
done
