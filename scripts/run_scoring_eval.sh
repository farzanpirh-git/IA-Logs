#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
docker run --rm   --env PYTHONPATH=/app --env HF_HOME=/models   --mount "type=bind,source=$root/scripts,target=/scripts,readonly"   --mount "type=bind,source=$root/logs,target=/archive,readonly"   --mount "type=bind,source=$root/docs/scoring-evaluation,target=/results"   --mount type=volume,source=ia-logs-m3-real_models,target=/models   ia-logs-backend:m3 python /scripts/scoring_eval.py   --archive /archive --output /results   --reference /scripts/incident_risk_confidence.py   --gemma-url http://host.docker.internal:8081/v1 "$@"
