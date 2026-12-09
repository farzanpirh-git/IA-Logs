#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || ! "$1" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]]; then
  echo "Usage: $0 unique-image-tag" >&2
  exit 2
fi

cd "$(dirname "$0")/.."
tag="$1"
#region="$(terraform -chdir=terraform/eks output -raw aws_region)"
region="us-east-1"
repositories="$(terraform -chdir=terraform/eks output -json ecr_urls)"

image_repo() {
  python3 -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1" <<< "$repositories"
}

registry="$(image_repo logsim)"
registry="${registry%%/*}"
aws ecr get-login-password --region "$region" |
  docker login --username AWS --password-stdin "$registry"

docker buildx build --platform linux/amd64 --provenance=false --sbom=false \
  --push --tag "$(image_repo logsim):$tag" simulator
docker buildx build --platform linux/amd64 --provenance=false --sbom=false \
  --push --tag "$(image_repo logan):$tag" logan-lambda
docker buildx build --platform linux/amd64 --provenance=false --sbom=false \
  --push --tag "$(image_repo gemma):$tag" -f LLM/Dockerfile.gemma-chat LLM
