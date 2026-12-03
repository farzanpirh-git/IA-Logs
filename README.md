# IA-Logs

IA-Logs gives SREs one place to prioritize Kubernetes logs, investigate incidents, and manage alerts. It consumes LogAn completion manifests and Parquet files from archived logs.

- A Python worker imports completed batches, deduplicates raw inputs, assigns P1–P4 priorities with an ONNX model, and queues alert digests for newly qualifying incidents.
- FastAPI and the worker share SQLite. The Next.js dashboard uses the API to show log trends and details, filter by Kubernetes source and UTC time range, manage incidents and settings, and start investigations.
- A separate, approved chat model answers investigation questions using log evidence scoped to the selected templates or incident.

The local Docker Compose profile imports a downloaded LogAn archive and captures digests locally. The EKS profile reads SQS completion messages, retrieves data from S3, and delivers digests through SES.

Use the product brief for v1 behavior and acceptance criteria, the layer contracts for data models and validation, and the root agent guide for file placement and implementation workflow. [Product brief](specs/Spec.md) · [Layer contracts](specs/layers.md) · [AGENTS.md](AGENTS.md)
