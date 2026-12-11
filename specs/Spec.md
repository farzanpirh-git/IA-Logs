# IA-Logs v1 implementation brief

Build one working project with Next.js, FastAPI, a Python batch worker, and SQLite. Run the full stack on a Mac with Docker Compose and the downloaded LogAn archive. Package the same application for a later deployment to the existing EKS cluster.

## Runtime and configuration

| Concern | Local Docker Compose | EKS |
|---|---|---|
| Web and API | Run Next.js and FastAPI as separate Docker Compose services. Publish Next.js on loopback and proxy same-origin `/api/v1` requests to FastAPI. | Give Next.js its own container image, Deployment, and Kubernetes Service. Run its pod separately from the backend pod and deploy them independently. Route the same HTTPS origin to the frontend Service for UI requests and the backend Service for `/api/v1` requests. |
| Backend and storage | FastAPI and the worker share one Python image and one persistent SQLite volume. Mount the extracted LogAn archive read-only. | Give the backend its own Deployment and Service. Start with one backend pod containing FastAPI and the worker. Mount the SQLite volume only in the backend pod. Run the chat LLM in its own pod and expose it through an internal Service. |
| Import and alerts | Provide an import command that finds `_SUCCESS.json` files in the extracted archive and runs the normal importer. Capture alert digests locally for inspection. | Poll SQS for completed LogAn manifests. Read raw and processed files from S3 and deliver alert digests through SES. Use the workload's AWS IAM role. |
| Chat server | Use an approved base URL such as `http://host.docker.internal:8080/v1` for a compatible server running on the Mac. Provide a stub for repeatable tests. | Use the approved internal Kubernetes Service for the LLM, for example `http://chat-llm.inference.svc.cluster.local:8000/v1`. |
| Initial account | Seed `admin / admin` once in the explicit local development profile. Let the user change both in Settings. | Require a unique bootstrap password from a deployment secret. Reject the local default in cloud mode. |

Use SQLite WAL and short transactions. Share schema and data access between the API and worker. Apply migrations before the two processes begin handling requests. Keep the S3 bucket and allowed prefixes in deployment configuration and display them as read-only in Settings. Use the existing infrastructure and AWS manifests where available.

## Import, scoring, and retention

1. Read and validate the completion manifest, its source metadata, its raw input list, and its paired `templates.parquet` and `log_entries.parquet`. Join via `template_id` within the batch. Use `timestamp` as the event time, `original_text` for samples, and the manifest to identify the Kubernetes source.
2. Identify a completed batch by its full manifest location. Record each raw input's bucket, key, and version ID or ETag when available. A repeat batch and a batch consisting entirely of previously imported inputs leave counts intact. Hold a partially overlapping batch for LogAn to process only the fresh objects. Distinct object keys are separate inputs in v1.
3. Resolve a template by stable service, log stream, and normalized pattern. Strip only recognized leading timestamp artifacts. Apache and MySQL need this for the sample. Preserve the grouping produced by LogAn and meaningful error literals. Exclude run and pod identifiers from the scoring key.
4. Find an assessment for the template, model version, and scoring-question version. Invoke the bundled ONNX scorer only when that combination is new. Keep a deterministic test scorer available in the local test profile. Store per-source event-minute counts and representative samples with their assessment references so historical priorities stay accurate.
5. Commit the results, input ledger, batch checkpoint, incident changes, and pending digest in one transaction. Acknowledge SQS after commit. Process pending emails independently and show send status in the UI.
6. Evaluate the existing default P1 rule and per-template overrides using the configured threshold and event-time window. Maintain one open incident per template, cluster, and namespace. Group newly qualifying incidents into one digest for the shared recipient list. Suppress repeat digests for an open issue.
7. Default raw S3, processed Parquet, and SQLite log retention to 30 days each. Purge expired SQLite counts and samples, including linked chat evidence. Keep conversations. In EKS, update the two managed S3 lifecycle rules while preserving other rules and coordinating ownership with Terraform. In local mode, store the settings and exercise SQLite expiry without making AWS calls.

Core tables include users, sessions, settings, versioned prompts and scoring sets, sources, batches, batch inputs, templates, assessments, minute counts, samples, incidents, alert rules and recipients, email digests and their incidents, and chat threads, messages, and evidence.

## FastAPI and Next.js

| Route family under `/api/v1` | Behavior |
|---|---|
| `/auth`, `/account` | Login, logout, current account, and username, email, or password changes. Require the current password for credential changes and invalidate other sessions after a change. |
| `/dashboard`, `/templates` | Summary, trends, ranked templates, and paginated details. Filter by cluster, namespace, node, pod, container, service, and priority. Accept explicit UTC `from` and `to` date-times with an inclusive start and exclusive end. Search patterns and indexed samples. Retrieve extra matching lines from Parquet using the same filters. |
| `/incidents`, `/alerts` | List and resolve incidents. Manage default, always-eligible, and muted template policies, thresholds, shared recipients, and digest history. |
| `/settings` | Manage retention, SES region and sender, chat base URL, default prompt, and scoring questions. Show deployment-managed storage paths. |
| `/chat/threads` | Start a scoped investigation, post messages, and fetch history. Build context from selected templates or an incident. |
| `/health/live`, `/health/ready` | Provide process and application readiness checks. |

Build the Next.js dashboard, log detail, alerts and issues, chat, and Settings screens using the existing demo as the interaction reference. Show loading states and actionable errors for slow or failed requests. In Log Overview, provide Kubernetes source filters and UTC From/To inputs with short presets and 24-hour, 7-day, 30-day, and 90-day presets. Narrow source options as selections change and adapt chart intervals for longer ranges. Apply the same time and source scope to totals, trends, details, and chat started from the dashboard.

## Login and chat endpoint safeguards

- Hash passwords with Argon2id. Use expiring server-side sessions and an HttpOnly cookie with SameSite enabled, Secure on HTTPS, and CSRF protection for state-changing requests. Restrict the development default to loopback and require replacing its password before enabling the rest of the app.
- In Settings, expose a single editable OpenAI-compatible base URL and a connection test that sends a short synthetic prompt. Match the URL to a deployment-configured endpoint, save its key, and resolve the model ID and optional token server-side. The API sends that model ID to `/chat/completions` under the configured base URL and receives complete replies in v1.
- Validate each outbound destination server-side against the deployment allowlist. Configure approved scheme, host, port, and base path. Disable redirects and restrict the chat client's network access to approved destinations. Keep the cloud metadata service and other unapproved destinations out of reach.
- Store any bearer token in a backend deployment secret associated with that endpoint. Use a bounded timeout and input size. Keep credentials, prompts, and raw log context out of application request logs.

## Acceptance checks

1. From a fresh Compose volume, sign in locally as `admin / admin`, change the credentials, and verify the previous password fails. Verify that the cloud profile rejects the development default.
2. Import the sample chronologically using the test scorer. Before retention runs, expect **6 committed batches, 16 raw input identities, 63,000 occurrences, and 9 distinct scoring requests** with one scoring configuration. Replay the archive and confirm the dashboard counts and scorer calls remain identical. Test a partial raw-input overlap and a new scoring configuration separately. Use a fixed test clock or explicitly disable purge for historical fixtures.
3. From Next.js, combine a multi-day or multi-month UTC range with Kubernetes source filters and verify that totals, chart, and log details agree. Change an alert rule and verify one captured digest for new incidents and no repeated digest for the same open issue.
4. Test chat with the stub and then with the configured Mac-hosted model. Verify that Settings rejects an unapproved destination and that a failed LLM response leaves the conversation usable.
5. Verify that SQLite retention removes expired counts and samples and preserves conversation history. Keep live SES delivery off during local testing.

## References

See the [layer contracts](layers.md) for model ownership and validation boundaries. Use the [evaluation catalog](../evals/cases.json) alongside the acceptance checks above.

- [Docker Desktop container-to-host networking](https://docs.docker.com/desktop/features/networking/networking-how-tos/)
- [OpenAI Chat Completions request format](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
- [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- [OWASP CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- [OWASP outbound request safeguards](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)

## Milestone 1 local profile

Import the downloaded archive in run order with expiry disabled. Index every original event in SQLite for this milestone. Dashboard and detail queries can then apply the same exact UTC range, literal text search and minimum group rate to every Parquet line, including partial minutes. Keep minute counts for reconciliation. Report calls made by the scorer during each invocation independently of the number of stored assessments. The stub owns the fixed version `test-stub-v1`. In Milestone 3 the ONNX adapter must supply its own distinct artifact version when looking up or creating assessments. Preserve the original assessment on historical events.

## Milestone 2 local workspace

The live Settings screen persists account details, retention periods, SES sender settings, the approved chat base URL and versioned log-scoring questions. The chat base URL is the sole editable chat-model setting. The deployment owns the approved endpoint, model ID and optional token. The connection test sends a synthetic prompt to that endpoint. Retention and email configuration can be saved locally without running expiry or delivery. Use the existing schema and preserve Milestone 1 users, sessions, events and assessments on upgrade.

The live Issues screen lists stored incidents and records their resolution. For acceptance, explicitly load an open incident referencing an imported template into a test volume. Automatic incident creation, digest delivery, investigation chat and ONNX inference belong to later work.

## Milestone 3 local scoring, alerts and investigation

Use Kev Q4 from onnx-community/kev-0.6b-ONNX at revision 5a827091b3d58fe4fdfc02a5a5b2ce364047d678. The reference script supplies delimiter encoding, six risk options, softmax selection and weighted risk/confidence calculation. Score stable service, stream and normalized pattern only. Exclude occurrence counts, observation times and pod identities from model input. Apply count/window decisions exclusively in alert evaluation. Give this preprocessing and mapping its own model version. Scoring question edits create a new scoring-set version. Inference errors fail the batch visibly, with no successful checkpoint or fallback priority. Confidence is the reference's weighted total divided by 100. Preserve immutable historical assessments.

Evaluate exact event-time sliding windows independently per template, cluster and namespace after accepted import. The rightmost event is included and the event exactly one window earlier is excluded. Default P1, always-eligible and muted policies govern qualification. Commit new incidents and one batch digest with the import, snapshot recipients, and suppress repeat digests for an open incident. With no recipients, keep the incident and omit the digest. Local delivery writes a deterministic message file per digest and marks it sent. Restart/retry reuses that file.

Chat uses the approved deployment URL and server-side model ID gemma-3-1b-it. Snapshot the report or incident scope and prompt at thread creation. Bound log evidence and conversation context for the model's context limit. Treat evidence as untrusted data, request short replies distinguishing observations and possible causes, and link the supplied events. Store both messages only after a successful completion. Enforce thread ownership and serialize concurrent turn commits optimistically. A failed completion leaves the thread usable for retry.

## Settings wording and chat defaults

At local initialization, replace only the exact bootstrap scoring placeholder with a new version containing the Kev defaults. Preserve historical scoring sets and assessments. Existing custom question sets remain active. Admins edit question wording while IDs, order and weights remain fixed. A save versions changed wording and affects future assessments only.

Settings includes an independently saved Default chat instructions field under Chat LLM. New threads snapshot the complete active system instruction. Previously created threads retain their original prompt records.

## Calendar chart dates

Scopes from seven through 31 days display daily UTC buckets so events on November 30 and December 1 appear on their actual days, including Last 7 days. Dates with events remain labeled when at most four buckets contain events. The downloaded archive contains November 30 and December 1, 2026 timestamps. Preserve those event timestamps and all approved assessments.

## Investigation names

Name new investigations with a short part of the selected log and its service. Make existing generic history names descriptive, preserving custom names. Users can rename their own chats with 1–120 characters, save across reloads, or cancel without changes. Show creation time in history to distinguish repeated investigations of the same log.

## Milestone 4A local AWS ingestion

Keep the web app, API, SQLite and chat model local. Add a separately invoked SQS worker configured with AWS_REGION, ARCHIVE_BUCKET, RAW_PREFIX, PROCESSED_PREFIX and SQS_QUEUE_URL. Use the SDK credential chain, including a read-only mounted local AWS profile. Retain the local archive command. Email stays in local capture mode; do not call SES, change lifecycle rules or deploy EKS in this milestone.

Read S3 ObjectCreated notifications for configured-prefix _SUCCESS.json objects and acknowledge the S3 test event without importing. Validate every location before reading objects. Fetch the manifest and its paired Parquet files, then use the same decoding, normalized templates, scoring policy and SQLite import transaction as local files. Delete an SQS delivery only after every referenced batch has a durable imported/skipped/held/checkpoint outcome. Failures remain unacknowledged for retry and eventual configured DLQ handling. Renew visibility during processing. A replay after a lost delete leaves event and scoring totals unchanged.

Use a separate test database: six restored batches must contain 63,000 events, 16 raw identities and nine templates. Measure scoring calls and prove that a matching template in a later batch reuses its assessment under the same model and scoring-question versions. Preserve the main database, approved priorities and running local services.

## Authorized SES smoke test only

Use the existing isolated Milestone 4A SQLite database and verified operator@example.test as sender and sole recipient in us-east-1. Temporarily enable an existing template with an always-eligible override, run normal SQLiteAlerts evaluation to create one incident and one pending digest, and restore that temporary alert configuration afterward. Keep archive events and assessments unchanged. Send only that explicitly selected digest with a one-shot worker; local capture remains the default mode. No periodic SES dispatcher or EKS deployment is enabled.

## Readable alert email presentation

New digests use the approved navy-header IA-Logs design, a white single column, readable priority/provisional badges, factual summaries, Kubernetes source, UTC observed times, separate snapshotted qualifying window/count, wrapping normalized template, and an optional Open incident button. Deliver both HTML and plain text from the same immutable facts. The navy header displays the IA-Logs wordmark as text. Use the subject scope/count formats in layers.md. Optional LLM-assisted checks select at most three evidence-grounded read-only diagnostics and never change priority or triggering facts. A five-second per-digest deadline and any LLM failure fall back to facts on schedule. Preserve existing historical outbox records, rules, recipients, cadence and deduplication. Preview single/multi and timeout messages locally; wait for user review before another live send or EKS deployment.

## Approved investigation instruction

Seed the user-approved SRE investigation text as a versioned active default on fresh installs. Upgrade existing blank/retired built-in defaults only; retain any custom active text. The migration is safe to rerun and leaves existing chat history and immutable prompt snapshots untouched. The Settings textarea edits the full instruction with a 4000-character bound. New investigations use the saved instruction as their system message, with logs supplied separately as evidence. Existing investigations retain their starting instructions.

## Complete, bounded Gemma chat replies

Limit ranked-pattern chat selections to two in UI and API. Send one representative event per pattern with bounded history, reserve room for a concise answer and preserve historical chats. Persist upstream finish reason and usage; label length-limited replies as cut short. Render assistant Markdown (bold, lists, code) without raw HTML. Preserve the approved instruction and Settings editing. Answer requests for first checks directly; distinguish MySQL's logged corruption assertion from unverified root cause/impact and identify recorded synthetic LogSynth samples. Change only chat behavior.

## Incident email layout revision

Use the reference layout with a single branded navy header, priority-colored top rule and right-aligned priority/provisional badge. Keep the current subject formats. Incident blocks show ID, factual title/summary, matching count and its recorded window first, compact two-column source/timing details, template ID and dark wrapping template. Unavailable scoped metrics and replica ratios are omitted. Where to look first uses a light-blue panel, most useful advisory check first and at most two separate read-only code boxes grounded in known resource context. Primary Open incident in IA-Logs opens scoped dashboard details; secondary Ask AI Copilot uses the existing authenticated incident-chat route when available. Reuse the same HTML/plain-text delivery flow, preserving history, alert decisions, recipients and timing. Show single, multi and missing-metrics local captures for review before any further SES send.

## Local scoring pilot: unassessed and HAProxy investigation suggestion

Zero accepted Kev evidence is displayed as **Unassessed · insufficient evidence**, separately from an assessed P4. Preserve stored immutable assessments and alert decisions. Dashboard counts, chart categories, priority filters and details distinguish unassessed events from assessed P4. Existing test-stub assessments are not inferred to be unassessed from missing numeric fields.

An explicitly enabled local-only HAProxy pilot may project **P2 · Investigate** as an advisory suggestion alongside the untouched Kev assessment. Require the configured pilot source identity and an anchored parsed HAProxy ALERT message `backend <name> has no server available`. Do not match substrings in other messages or sources. Show rule provenance and keep customer impact/root cause unknown. Suggestions do not enter assessed-P2 counts, priority filtering, alert evaluation or delivery.

Verify with fresh LogSynth timestamps, actual local LogAn processing and normal local-file Parquet import in an isolated Compose project and fresh SQLite. Cover positive, other HAProxy message, same phrase in non-HAProxy source, HTTP 200 and replay. Use real Kev; keep simpler-question comparisons offline. No AWS credentials, active database changes, EKS changes or live email.

## Local seven-service scoring evaluation

Compare A (unchanged current template input/questions), B (cleaner message/structured fields, current questions) and C (same clean input, five Yes/No/Unknown observable questions) offline with the pinned Kev artifact and 65% acceptance. Freeze labels/questions/rules and development/held-out assignments before inference. Preserve original events and metadata. Recover HTTP status/error codes only from recorded original/structured evidence; missing or normalized-away values remain unknown. Exclude timestamps, process IDs, changing counts/windows from cleaner input. This is evaluation preprocessing, not active scoring or cache policy.

Reuse fresh LogSynth, real local LogAn and the normal local-file importer in a new Compose SQLite/project without AWS/EKS. A's real assessments remain unchanged; B/C never write assessments or settings. Extend the explicitly enabled local pilot with a source-checked MySQL InnoDB page-corruption suggestion, independently flagged, displayed separately from Kev. It is an advisory P2 investigation suggestion; customer impact/root cause remain unknown. Both pilot rules must reject wrong-source and normal messages. Verify zero queued email and replay without extra events/assessments/scoring calls. Report per-case A/B/C outputs, coverage, conditional accepted confidence, missed serious symptoms, false positives, Unassessed and held-out results; do not silently compare different question spaces as the same accuracy task.

## Isolated candidate final-priority policy

Candidate `final-priority-v1` is opt-in only for IA_LOGS_PROFILE=local and CANDIDATE_PRIORITY_POLICY=final-priority-v1. Preserve legacy assessments and the active question set. A separate immutable candidate question set maps the ten old IDs to ten short observable Yes/No/Unknown questions; no ordinal weighting is used to determine severity. Cache candidate observations by pinned model revision, candidate question/input version, cleaned semantic message, service/stream and verified HTTP/error/component fields. Never put counts/windows/pod identity in that key. Evaluate live priority separately, deduplicating evidence by event ID.

Final precedence: valid source/scope required; verified critical evidence P1; explicit source-checked HAProxy no-server/MySQL page corruption P2 floors (generic success cannot clear corruption); confirmed correlated recovery of an isolated deadlock or Redis save failure P4; >=3 unique failure events or >=2 failures on >=2 pods in (as_of-300,as_of] P2; isolated explicit failure P3; explicit routine success/readiness or verified HTTP 2xx/3xx P4; insufficient evidence Unassessed. Redis recovery must be on the same target/instance after the last failure. Deadlock recovery requires the same transaction ID, after failure, and no unresolved other failed transaction. Unknown recovery is not recovery failure. HTTP 5xx is a failure signal, not proof of customer/business impact. Rule and Kev detections of the same event count once.

P1 requires trusted pilot telemetry bound to service/cluster/namespace/target and the same 300-second window: confirmed data loss, or >=100 measured requests with >=50% failed and >=2 measured affected pods. Message text alone, log severity, MySQL corruption alone or absent recovery never meets P1. Local synthetic telemetry is explicitly labeled; no production telemetry connector is claimed. Missing metadata or source/payload mismatch yields Unassessed. Critical aggregate impact outranks an isolated HTTP 200; explicit source facts outrank conflicting Kev No. Diagnostics retain provenance/accepted observations separately.

Candidate reports/alerts use the same materialized final result, as-of the latest imported timestamp per trusted target; chart/filter counts show current final classification of the selected events, not historical priority at event time. Report time filters select events, but do not discard correlated recovery/impact context before policy evaluation. Recompute candidate policy after new events/telemetry; no automatic production rollout. Production dashboard shows only final P1/P2/P3/P4/Unassessed and a factual final explanation, never confidence/raw decisions/rule badges. Detailed observation/policy traces remain local evaluation artifacts. Candidate final state/outbox changes commit atomically; import defers candidate alert evaluation until finalization. Replay preserves observations, event links, incident/digest deduplication and scorer calls.


## Candidate four-priority fallback revision

`final-priority-v2` supersedes v1 only in the isolated local candidate. P1–P3 criteria, source validation, five-minute windows, recovery handling, Kev observations/questions/cache and alert rules are unchanged. After all higher-priority and supported-success/recovery decisions, assign P4 to insufficient evidence or missing/untrusted source. Untrusted evidence cannot qualify P1–P3, even with claimed critical telemetry. P4 does not prove a successful or healthy service.

All final candidate report rows/events/filters/buckets are P1/P2/P3/P4; default ranking is P1, P2, P3, P4. Fold the prior 28 Unassessed events into P4: the fixed 43-scenario, 116-event regression set expects 12/37/9/58. No Unassessed metric/filter/legend/tooltip category is displayed. Public candidate responses omit internal reason/assessment-state fields, while local diagnostics retain reason and P4 reasonCode (insufficient_evidence, missing_or_untrusted_source, routine_success, confirmed_recovery). Old diagnostic reports remain historical. Existing candidate tables allow legacy v1 rows; an explicit v2 recomputation replaces only final rows, never observations or approved assessments, and is idempotent. Stale `priority=unassessed` report links select P4 in candidate mode for compatibility. Flag-off backend behavior remains unchanged. Production web consumes four final categories, with legacy unassessed chart data folded into P4 for compatible rendering.

Verify all 43 expected final values through Next.js, original source/text preservation, exact chart/filter/count reconciliation and absence of public P4 reasons. Validate missing/untrusted source and insufficient evidence stay P4 and queue no alerts under the unchanged default rule. Preserve existing capture records and repeat import/finalization/dispatch without new events, scoring calls or emails. Use only the existing isolated SQLite/Compose project, no AWS or main database changes.
