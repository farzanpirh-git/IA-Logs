#!/usr/bin/env bash
set -euo pipefail

: "${COMPOSE_PROJECT_NAME:?Set COMPOSE_PROJECT_NAME to a fresh release project}"
compose=(docker compose -f deploy/compose/release.yaml)
"${compose[@]}" up -d --wait web
"${compose[@]}" build logsynth logan
"${compose[@]}" run --rm --no-deps logsynth
"${compose[@]}" run --rm --no-deps logan
"${compose[@]}" run --rm --no-deps worker python -m evals.candidate_email_smoke /demo --capture-dir /data/captured-emails
