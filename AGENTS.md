# Working in IA-Logs

Start with the [project overview](README.md) and the relevant parts of the [product brief](specs/Spec.md). Read the AGENTS.md files from the root down to every folder you change. For a cross-layer change, inspect the consumer's instructions as well as the producer's.

## Repository structure

Place new files with the layer that owns their behavior. Use this map and the folder's AGENTS.md when choosing where a change belongs.

```text
specs/                   Product behavior, architecture diagrams, UI reference,
                         initial SQLite schema, and shared data contracts
apps/
  web/                   Next.js screens, view state, and same-origin API client
backend/                 Shared Python image and backend startup conventions
  api/                   FastAPI routes, HTTP models, sessions, and CSRF
  worker/                Archive and queue entry points, digest and expiry jobs
  application/           Use cases, commands and queries, ports, and transactions
  domain/                Framework-independent models and business rules
  adapters/              SQLite, LogAn and Parquet, ONNX, chat, email, and AWS I/O
deploy/
  compose/               Local service topology, mounts, and profile configuration
  eks/                   Kubernetes workloads, routing, storage, and identity
evals/                   Evaluation catalog, shared fixtures, and acceptance checks
```

## Before implementation

1. Identify the use case, the owner of each rule, and every caller affected. Locate the corresponding row in [the layer contracts](specs/layers.md) and cases in [the evaluation catalog](evals/cases.json).
2. Define or revise the boundary models first. Record field types, identifiers, units, required and nullable fields, valid ranges, response or error shape, and side effects relevant to the change. Document compatibility for existing clients, data, and retries where applicable.
3. Add concrete inputs and expected outcomes for success, invalid input, and relevant boundary or failure conditions before implementing the behavior. Name the layer that observes each outcome. Turn the cases into runnable tests as soon as the layer has a test harness.
4. If the work changes product behavior, architecture, a persisted model, or a shared interface, **update the affected specification and cases before changing implementation**. If ownership, dependency rules, or an agent workflow changes, **update the relevant AGENTS.md first**. A change already covered can cite the existing contract and cases. Resolve discrepancies in the sources with a documented decision before implementing the affected behavior.

## During implementation and review

Keep rules with one owner. Domain code is independent of frameworks and I/O. Application code defines its ports. API, worker, and web translate at their boundaries. Keep concrete adapters behind the ports and select them at startup. Keep the same import and incident rules across local and EKS profiles.

Run the affected layer cases and the producer/consumer checks for changed boundaries. Use the [brief's acceptance checks](specs/Spec.md#acceptance-checks) for complete slices. Report case IDs, commands, observed results, and any unavailable fixture or service. Distinguish expected results from measured results.
