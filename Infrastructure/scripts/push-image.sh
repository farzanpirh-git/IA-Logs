#!/usr/bin/env bash

set -euo pipefail

AWS_REGION="${AWS_REGION:-us-east-1}"
IMAGE_TAG="${IMAGE_TAG:-logsynth-0.3.1-v1}"
LOCAL_IMAGE="${LOCAL_IMAGE:-logsynth:$IMAGE_TAG}"
REPOSITORY="ia-logs/logsim"

AWS_ACCOUNT_ID=$(aws sts get-caller-identity \
  --query Account --output text)

REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

REMOTE_IMAGE="${REGISTRY}/${REPOSITORY}:${IMAGE_TAG}"

echo "Logging into ECR..."

aws ecr get-login-password \
  --region "$AWS_REGION" |
docker login \
  --username AWS \
  --password-stdin "$REGISTRY"

echo "Tagging existing local image..."

docker image inspect "$LOCAL_IMAGE" > /dev/null
docker tag "$LOCAL_IMAGE" "$REMOTE_IMAGE"

echo "Pushing image to ECR..."

docker push "$REMOTE_IMAGE"

echo "Image pushed successfully:"
echo "$REMOTE_IMAGE"

