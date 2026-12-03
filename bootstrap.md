# IA-Logs bootstrap

IA-Logs turns completed LogAn batches into prioritized log reports, incidents, alert digests, and scoped investigation chats for an SRE. Fluent Bit and LogAn produce the input. This project begins at the completion manifest. The worker assigns priority with the bundled ONNX model. The API uses a separately configured chat model for investigations.

## Start here

Read the [root agent instructions](AGENTS.md), [product brief](specs/Spec.md), and [layer contracts](specs/layers.md). The [context diagram](specs/C4-Level1-Arcgitucture.md) and [container diagram](specs/C4-Level2-Arcgitucture.md.md) show deployment boundaries. The [initial migration](specs/schema.sql) defines stored records. The [interactive mock](specs/Front-Mock.html) demonstrates the UI. The [evaluation catalog](evals/cases.json) records example inputs and observable outcomes before runtime code exists.

The repository map and file placement guidance live in the [root agent instructions](AGENTS.md#repository-structure).

## How the pieces fit

- The browser calls FastAPI through same-origin `/api/v1`. API and worker translate external inputs into application commands or queries. Use cases depend on domain rules and small ports they own. Adapters implement those ports. Only process startup code selects and connects concrete adapters.
- Local archive discovery and SQS delivery feed the same import use case. File reads and scoring can take time. Keep them outside the short SQLite write transaction and recheck identities when claiming inputs. A durable outcome precedes acknowledgement. The digest sender reads committed work separately.
- The API and worker share SQLite access code and migrations. The web app consumes HTTP models. Scoring, chat, and email have separate interfaces and test doubles so a report query can run without contacting any of them.

## Implementation order

| Slice | Before writing behavior | Evidence to collect |
|---|---|---|
| 1. Foundation | Define profile configuration, migration startup, session and account contracts, and fixtures for credential rotation. | Fresh Compose volume, development credential change, other-session invalidation, and EKS default-password rejection. |
| 2. Import and score | Inspect a real manifest, both Parquet schemas and model metadata. Record exact external types, normalization examples, model inputs and outputs, and golden cases. | Local import with fixed clock and deterministic scorer. Verify archive totals, replay, partial overlap, failure rollback, and assessment versioning. |
| 3. Report and investigate | Define the HTTP scope, search, pagination and time-boundary examples. Share them with SQLite queries, Parquet detail reads, and the web client. | Totals, chart, details, and chat selection agree for the same range and Kubernetes source. |
| 4. Alert and retain | Specify event-window boundaries, incident transitions, digest retries and expiry cutoffs with fixtures. | Local capture shows one digest for newly qualifying incidents. SQLite expiry removes evidence links and keeps messages and input claims. |
| 5. Chat and deploy | Define approved endpoint settings, failure responses, and profile wiring. Check available cluster manifests and lifecycle-rule ownership before changing cloud configuration. | Stub and configured Mac model checks, conversation recovery, and EKS manifest validation. |

Slices can proceed independently once their shared contracts and cases agree. The checkout starts with specifications and a UI mock. The archive, ONNX artifact, deployment-specific configuration, runtime projects, and test runners are inputs or deliverables for later implementation. Use small synthetic fixtures for independent work and record which acceptance checks require the real artifacts.
