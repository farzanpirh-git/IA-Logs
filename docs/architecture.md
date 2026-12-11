# Architecture

IA-Logs turns repetitive log lines into ranked patterns while retaining the original events operators need to investigate them. LogAn owns template extraction, the application owns import and priority decisions, and the web app reads those results through FastAPI.

## Components

| Component | Role |
| --- | --- |
| LogSynth | Generates repeatable synthetic service logs with fresh timestamps for demos and acceptance checks. |
| Fluent Bit | Collects Kubernetes generator output and uploads raw log fragments to Amazon S3 in the EKS preview. Local demo generation writes an archive directly. |
| LogAn and Apache Parquet | LogAn groups repeated messages and publishes a template table and an event table in Parquet. Columnar files preserve the relationship between each original line and its template for import and replay. |
| Python worker and SQLite | The worker validates inputs, joins events to templates, and owns import, scoring and alert evaluation. SQLite WAL gives the worker and FastAPI a shared, persistent store with migrations and transactional writes. |
| Next.js and FastAPI | Next.js renders the dashboard, detail, alerts, settings and chat. Its same-origin API proxy keeps the browser on one origin. FastAPI owns authentication, scope validation, settings and investigation requests. |
| Kev Q4 and ONNX Runtime | The pinned CPU model answers questions about stable log evidence. The final-priority policy combines evidence with source validation, event windows and supported recovery or impact signals. |
| Gemma and llama.cpp | The optional OpenAI-compatible server handles scoped investigation replies and, when enabled, advisory email checks. The EKS lab chart has a separate CPU Gemma workload. |
| Amazon S3 and SQS | S3 retains raw and processed data. A completed manifest triggers an SQS notification so ingestion can resume or retry independently of LogAn. |
| Local capture and Amazon SES | A dispatcher reads the durable outbox and can write branded captures locally. The SES adapter supports a separately configured one-shot delivery path. |
| EKS, Terraform and Helm | EKS schedules the workloads. Terraform manages AWS resources and identity. Helm configures the app and its supporting Kubernetes workloads. The preview uses one backend pod with persistent SQLite. |

## Ingestion and alerts

```mermaid
flowchart TD
    gen["LogSynth demo logs"] --> local["Local LogAn processing"]
    k8s["Kubernetes generator logs"] --> fluent["Fluent Bit"]
    fluent --> raw["S3 raw fragments"]
    raw --> lambda["LogAn Lambda"]
    lambda --> processed["S3 Parquet pair, then completion manifest"]
    processed --> queue["SQS completion queue"]
    local --> archive["Local Parquet pair and completion manifest"]
    archive --> worker["Validate manifest and source, join events to templates"]
    queue --> worker
    worker --> replay{"Fresh batch and inputs?"}
    replay -->|Fresh| score["Reuse or compute model observations"]
    replay -->|Replay or overlap| checkpoint["Record or reuse durable skip or hold outcome"]
    score --> policy["Compute final priority and evaluate alert policy"]
    policy --> state["SQLite events, checkpoints, incidents and digest outbox"]
    checkpoint --> ack["Acknowledge eligible SQS deliveries"]
    state --> ack
    state --> api["FastAPI"]
    api --> web["Next.js dashboard, alerts and chat"]
    api --> chat["Approved chat endpoint"]
    state --> dispatch["Explicit digest dispatcher"]
    dispatch --> capture["Branded local capture"]
    dispatch -.-> ses["Opt-in SES delivery"]
```

1. LogAn writes `templates.parquet` and `log_entries.parquet` before it writes `_SUCCESS.json`. The importer joins on the batch-local template ID and uses the original timestamp and text alongside manifest source fields.
2. The worker identifies a batch by its full manifest location and claims raw objects using bucket, key and version or ETag where available. A full replay preserves counts. The worker holds a partial overlap so LogAn can process the fresh inputs separately.
3. Scorer observations are reusable across events that share stable evidence and versioned model inputs. Final priority and alert qualification also need event-time and source context. In the release profile, archive import runs first. Finalization commits the priority projection, incident changes and outbox together. Reporting and alert evaluation use that same final result.
4. Default alerting uses P1 plus a configured threshold and window. An open incident suppresses repeat notifications for the same template, cluster and namespace. Newly qualifying incidents can share a digest, with recipients snapshotted when the digest is queued.
5. Queue acknowledgement follows a durable outcome for every referenced batch. A failed import stays eligible for retry. Dispatch runs separately from ingestion and local capture reuses its digest file across retries.

## Storage and deployment boundaries

The backend owns SQLite and its migrations. The archive remains the source of original inputs and replay manifests. The browser reaches the application over one origin, and the API sends selected evidence to the approved chat endpoint server-side.
