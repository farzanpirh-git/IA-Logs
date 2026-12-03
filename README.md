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
