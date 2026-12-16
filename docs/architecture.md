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
| Kev Q4 and ONNX Runtime | The pinned CPU model evaluates template or event evidence, depending on the runtime profile. |
| Gemma and llama.cpp | The optional OpenAI-compatible server handles scoped investigation replies and, when enabled, advisory email checks. The EKS lab chart has a separate CPU Gemma workload. |
| Amazon S3 and SQS | S3 retains raw and processed data. A completed manifest triggers an SQS notification so ingestion can resume or retry independently of LogAn. |
| Local capture and Amazon SES | A dispatcher reads the durable outbox and can write branded captures locally. The SES adapter supports a separately configured one-shot delivery path. |
| EKS, Terraform and Helm | EKS schedules the workloads. Terraform manages AWS resources and identity. Helm configures the app and its supporting Kubernetes workloads. The preview uses one backend pod with persistent SQLite. |

## Runtime profiles

- **Local release Compose.** The [release profile](../deploy/compose/release.yaml) sets `IA_LOGS_PROFILE=local` and `CANDIDATE_PRIORITY_POLICY=final-priority-v2`. Archive import records the events, then the demo runs candidate finalization. The [scoring adapter](../backend/adapters/candidate_scoring.py) prepares evidence, runs Kev inference as needed and persists observations. The [domain policy](../backend/domain/candidate_priority.py) applies source, time-window, recovery and impact rules to decide P1–P4. The Apache P1 in the [demo fixture](../evals/fixtures/candidate-email-smoke.json) uses synthetic request failures and affected-pod counts. The release check recorded **12 synthetic events and one captured incident email, with zero extra scorer calls or captures on replay**. [Release verification](v0.1.0.md#local-demo)
- **EKS preview.** The [Helm example](../Infrastructure/helm/ia-logs/values.lab.yaml.example) runs the SQS worker with `--scorer kev`. The CPU Kev template scorer runs during import. The candidate policy requires the local profile. FastAPI and the queue worker share persistent SQLite in a single backend pod. Terraform validation and Helm lint and render passed during release verification. A fresh packaged EKS rollout, runtime Pod Identity and live SES delivery still need validation. [Manual Lambda bring-up](eks-preview.md#deployment-order)
- **Optional Gemma chat.** Local Compose leaves the chat endpoint unset by default. With an approved endpoint configured, the API sends scoped log evidence for the investigation. For supported first-check requests, the application builds a bounded set of read-only pod and container checks from recorded Kubernetes fields. It validates the model's selection and links the reply to its source event. [Check plan implementation](../backend/application/chat_grounding.py) · [Local chat configuration](local.md#optional-chat)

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
    replay -->|Fresh local batch| score["Record events and reuse or compute candidate observations"]
    replay -->|Fresh SQS batch| legacy["Run or reuse the legacy CPU Kev template scorer"]
    replay -->|Replay or overlap| checkpoint["Record or reuse durable skip or hold outcome"]
    score --> policy["Compute final-priority-v2 and evaluate alert policy"]
    legacy --> legacyAlert["Evaluate alerts using the legacy assessment"]
    policy --> state["SQLite events, checkpoints, incidents and digest outbox"]
    legacyAlert --> state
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
3. Both profiles reuse scoring results for matching versioned inputs. In local Compose, candidate finalization commits the priority projection, incident changes and outbox after archive import. Reporting and alert evaluation use that same final result. In EKS, the queue worker imports with the legacy assessment and evaluates alerts in the import transaction.
4. Default alerting uses P1 plus a configured threshold and window. An open incident suppresses repeat notifications for the same template, cluster and namespace. Newly qualifying incidents can share a digest, with recipients snapshotted when the digest is queued.
5. Queue acknowledgement follows a durable outcome for every referenced batch. A failed import stays eligible for retry. Dispatch runs separately from ingestion and local capture reuses its digest file across retries.

## Storage and deployment boundaries

The backend owns SQLite and its migrations. The archive remains the source of original inputs and replay manifests. The browser reaches the application over one origin, and the API sends selected evidence to the approved chat endpoint server-side.
