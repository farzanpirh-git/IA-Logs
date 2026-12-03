# C2 · IA-Logs backend containers

The backend contains the FastAPI service, the batch worker, and their shared SQLite database. The Next.js application and chat LLM connect to the backend as separate services.

```mermaid
flowchart TD
    Admin["SRE admin"] -->|"Uses"| UI["Next.js web application"]
    UI -->|"Reports, settings, issues, and chat"| API

    subgraph Backend["IA-Logs backend"]
        API["FastAPI service"]
        Worker["Python batch worker with bundled ONNX scorer"]
        DB[("SQLite on persistent volume")]

        API -->|"Queries reports and stores settings, issues, and chats"| DB
        Worker -->|"Reuses assessments and commits counts, checkpoints, and digests"| DB
        Worker -->|"Purges expired SQLite log records"| DB
    end

    Fluent["Fluent Bit"] -->|"Archives raw logs"| S3["Amazon S3"]
    LogAn["LogAn"] -->|"Reads raw logs and writes Parquet and manifests"| S3
    S3 -->|"Publishes completion events"| Queue["Amazon SQS"]
    Worker -->|"Polls for references and acknowledges handled batches"| Queue
    Worker -->|"Reads completion manifests and Parquet"| S3
    API -->|"Fetches log details and manages S3 retention rules"| S3
    API -->|"Calls the configured OpenAI-compatible chat endpoint"| LLM["Chat LLM service"]
    Worker -->|"Sends pending alert digests"| SES["Amazon SES"]
    SES -->|"Delivers email"| Recipients["Alert recipients"]
```

| Container | Responsibility |
|---|---|
| FastAPI | Serves the API for the Next.js dashboard, including Kubernetes source filters and custom UTC date-time ranges. Manages settings, incidents, and investigation chats. |
| Batch worker | Validates and imports completed batches. Reuses a saved priority for the same normalized template, scoring-question version, and model version. Runs ONNX on a cache miss, counts fresh events, and evaluates alert rules. |
| SQLite | Stores source metadata, assessments, counts, samples, batch and raw-input checkpoints, settings, incidents, pending digests, and chat history. |

## Deployment

- **EKS.** Next.js has its own image, Deployment, Service, and pod. The backend starts with one pod that runs FastAPI and the worker as two containers from the same Python image. Only the backend pod mounts the SQLite volume. The chat LLM runs in a separate pod behind an internal Service. Browser requests share one HTTPS origin. UI routes go to Next.js, and `/api/v1` routes go to FastAPI.
- **Docker Compose.** Run Next.js separately from FastAPI and the worker. Share a SQLite volume between the backend processes and mount the downloaded archive read-only. The importer uses the same processing logic and captures digests locally.

See the [system context diagram](C4-Level1-Arcgitucture.md) for the external systems and user.
