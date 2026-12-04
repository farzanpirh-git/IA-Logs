# IA-Logs

IA-Logs gives SREs one place to prioritize Kubernetes logs, investigate incidents, and manage alerts. It consumes LogAn completion manifests and Parquet files from archived logs.

- A Python worker imports completed batches, deduplicates raw inputs, assigns P1–P4 priorities with an ONNX model, and queues alert digests for newly qualifying incidents.
- FastAPI and the worker share SQLite. The Next.js dashboard uses the API to show log trends and details, filter by Kubernetes source and UTC time range, manage incidents and settings, and start investigations.
- A separate, approved chat model answers investigation questions using log evidence scoped to the selected templates or incident.

The local Docker Compose profile imports a downloaded LogAn archive and captures digests locally. The EKS profile reads SQS completion messages, retrieves data from S3, and delivers digests through SES.

Use the product brief for v1 behavior and acceptance criteria, the layer contracts for data models and validation, and the root agent guide for file placement and implementation workflow. [Product brief](specs/Spec.md) · [Layer contracts](specs/layers.md) · [AGENTS.md](AGENTS.md)

## Run Milestone 1 locally

Use Docker Compose from the repository root. Place the extracted archive under `logs/processed/` with each `_SUCCESS.json` beside its two Parquet files. The following commands use a new Compose project and SQLite volume for a clean measurement. Choose an available loopback port.

```sh
export COMPOSE_PROJECT_NAME="ia-logs-m1-$(date +%Y%m%d%H%M%S)"
export WEB_PORT=3102
dc() { docker compose -f deploy/compose/compose.yaml "$@"; }

dc build init web
dc up -d web
dc run --rm worker
dc run --rm worker
```

The worker prints one JSON result per run. For the November 30 and December 1, 2026 logsynth archive, the measured results were:

| Measurement | First import | Replay |
|---|---:|---:|
| Committed batches | 6 | 6 |
| Claimed raw inputs | 16 | 16 |
| Indexed events | 63,000 | 63,000 |
| Occurrences in minute rollups | 63,000 | 63,000 |
| Scorer calls during this run | 9 | 0 |
| Cumulative scorer calls | 9 | 9 |
| Stored assessments with model_version `test-stub-v1` | 9 | 9 |

Open [the archive dashboard](http://127.0.0.1:3102/?preset=custom&from=2026-11-30T00%3A00&to=2026-12-02T00%3A00). Sign in with `admin` / `admin` on the fresh volume and choose a new password. The link selects the UTC range covering both runs. Select a pod and open a ranked pattern, then expand an individual event to see its source fields and original text.

Run the API checks through the Next.js proxy after changing the bootstrap password. The script prompts for the new password. The import regression tests create their own temporary databases.

```sh
python3 evals/check_m1_report.py "http://127.0.0.1:$WEB_PORT"
dc run --rm --no-deps worker python -m unittest -v evals.test_m1_import
dc down
```

The HTTP check compares full and pod-filtered dashboard counts with chart buckets, checks event pagination and historical assessment references, and checks original-text and sub-minute filters. `dc down` stops this project and retains its SQLite volume. Reuse its project name to resume it.

## Run Milestone 2 locally

Upgrade the existing local project from the repository root. Its SQLite volume retains the current account and imported events.

```sh
WEB_PORT=3100 docker compose -f deploy/compose/compose.yaml up -d --build web
docker compose -f deploy/compose/compose.yaml run --rm worker
```

Open [Settings](http://127.0.0.1:3100/settings) to edit your account, retention, SES sender, approved chat base URL and scoring questions. Sign in using your current credentials. A fresh local volume starts with admin/admin and requires a new password. In that form, Current password is the password used to sign in.

Deployment configuration supplies CHAT_BASE_URL (default http://host.docker.internal:8080/v1), CHAT_MODEL_ID and optional CHAT_API_TOKEN. The UI accepts the approved URL and tests it with a short synthetic completion. Configure these variables before starting Compose to check your own server. The model ID and token stay on the API. ARCHIVE_BUCKET, RAW_PREFIX and PROCESSED_PREFIX supply read-only storage display values. When ARCHIVE_BUCKET is empty, the API displays the unique bucket recorded by imported batches.

Use the archive dates in the Milestone 1 dashboard link and combine filters. Saved retention and SES settings are configuration for later expiry and delivery work. Issue resolution acts on stored incidents. The following isolated acceptance setup supplies one sample incident and an HTTP chat fixture.

```sh
export COMPOSE_PROJECT_NAME=ia-logs-m2-review
export WEB_PORT=3104
dc() { docker compose -f deploy/compose/compose.yaml -f evals/compose.m2.yaml "$@"; }
dc build init web
dc up -d web chat-fixture
dc run --rm worker
dc run --rm --no-deps worker python -m evals.m2_issue_fixture
```

Open [the isolated review workspace](http://127.0.0.1:3104/?preset=custom&from=2026-11-30T00%3A00&to=2026-12-02T00%3A00), rotate admin/admin, then save settings and resolve the issue under Alerts & Issues. Set the chat URL to http://chat-fixture:8080/v1 to exercise the synthetic connection check. Restart with `dc restart api web` and reload to confirm persistence. Replay with `dc run --rm worker` to confirm 6 batches, 63,000 events, 9 stored test-stub-v1 assessments and 0 calls during replay.

For automated browser acceptance, use a fresh project from the setup above and stop before signing in. Install playwright-core in a temporary directory and make Chrome available. The browser test rotates credentials and edits the isolated account.

```sh
npm install --prefix /tmp/ia-logs-m2-browser playwright-core@1.63.0
export NODE_PATH=/tmp/ia-logs-m2-browser/node_modules
read -s "M2_TEST_PASSWORD?Choose a disposable test password (8+ characters): "
export M2_TEST_PASSWORD
node evals/check_m2_browser.cjs http://127.0.0.1:3104
dc restart api web
node evals/check_m2_browser.cjs http://127.0.0.1:3104 --verify
dc run --rm worker
dc run --rm --no-deps worker python -m unittest -v evals.test_m1_import
dc down
```

Observed Milestone 2 checks on December 3, 2026 passed M2-SETTINGS, M2-ISSUE, M2-FILTERS, API-01/API-02 and the import regression cases APP-01, APP-02, LOGAN-01 and DOMAIN-01. The combined-filter fixture produced 2,101 matching events in a single UTC minute, independently counted from Parquet. The connection check used the synthetic HTTP fixture. The first import made 9 scoring calls and replay made 0. Chrome confirmed persisted settings and resolution after restart.
