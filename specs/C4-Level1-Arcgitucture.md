# C1 · IA-Logs backend system context

This diagram focuses on the backend. The SRE admin uses the separate Next.js web application to review prioritized logs, investigate issues, chat, and manage settings.

```mermaid
flowchart TD
    Admin["SRE admin"] -->|"Uses"| UI["Next.js web application"]
    UI -->|"Reports, settings, issues, and chat"| Backend["IA-Logs backend"]

    Fluent["Fluent Bit"] -->|"Archives raw logs"| S3["Amazon S3"]
    LogAn["LogAn"] -->|"Reads raw logs and writes Parquet and completion manifests"| S3
    S3 -->|"Notifies on completed batch manifests"| Queue["Amazon SQS"]
    Queue -->|"Delivers batch references"| Backend
    Backend -->|"Reads batch data and log details and manages retention"| S3
    Backend -->|"Sends scoped prompts and receives replies"| LLM["Chat LLM service"]
    Backend -->|"Sends alert digests"| SES["Amazon SES"]
    SES -->|"Delivers email"| Recipients["Alert recipients"]
```

- LogAn writes a completion manifest after the Parquet output is ready. The backend imports completed batches and assigns P1–P4 priorities using its decision model.
- The separate chat LLM answers investigation questions. The backend sends scoped log context to the OpenAI-compatible base URL configured in Settings.
- This is the AWS context. The local profile imports the downloaded LogAn archive and captures alert digests locally.

See the [container diagram](C4-Level2-Arcgitucture.md.md) for the backend containers and deployment layout.
