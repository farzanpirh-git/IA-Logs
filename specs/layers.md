# Layer contracts and validation

These are logical models for planning the first implementation. Names below identify concepts. Bind them to actual wire fields, database columns, or model tensors at the owning boundary. Use [schema.sql](schema.sql) for exact persisted column types, keys, nullability, and checks. Use [Spec.md](Spec.md) for required behavior.

## Models shared across boundaries

| Model | Fields and invariants |
|---|---|
| Source | Required strings for service, log stream, cluster, namespace, node, pod, and container. Read the source from the manifest. A pod change creates a distinct source but can reuse a template assessment. |
| Completed batch | Identity is the full manifest location (bucket and key in storage). Carry source, run, producer batch ID, raw input identities and both Parquet references. A raw identity consists of bucket, key and revision. Prefer version ID, then ETag, with a key-only identity for an explicitly immutable source. Join entries to templates on batch-local template ID. |
| Event and assessment | An entry has a batch-local ID, template ID, UTC event timestamp and original text. The stable template key is (service, log stream, normalized pattern). The assessment key adds scoring-set and model versions. A successful assessment has priority P1–P4 and optional score, confidence in [0,1], and reason. A stored event-minute is a UTC Unix second divisible by 60, with a positive occurrence count and a reference back to its historical assessment via the batch template. |
| Report scope | UTC from and to with from < to, interpreted as [from, to). Optional cluster, namespace, node, pod, container, service, priority, and search. Include selected template IDs or incident identity for investigations. Preserve the validated range and source filters when opening chat or retrieving additional matching lines. |
| Alert decision | Default eligibility applies to P1. Per-template policies are default, always eligible, or muted. Default means absence of an override row. Effective threshold and window in minutes are positive integers. Open incident key is (template, cluster, namespace). A pending digest snapshots the shared recipients and the newly qualifying incidents for the batch. |
| Settings and conversation | Retention days for each store are positive integers or null to disable expiry. All three default to 30. Persist the approved chat endpoint key. Deployment configuration supplies its exact scheme, host, port, base path, model ID, and optional secret. Threads belong to users and retain their prompt version, scope, messages, and evidence links. |

## Layer ownership

| Owner | Input → output | Validate at this boundary | First evaluation |
|---|---|---|---|
| Web | Filter form and selected rows → report request or chat scope. API results → totals, chart, detail, empty/loading/error states. | Parse form dates as UTC, check range order, clear stale dependent selections, and surface validation or request errors. | WEB-01 |
| FastAPI | HTTP body, query, cookie and CSRF token → authenticated command or query → public response. | Validate payload types, UTC bounds, session, thread ownership, CSRF on mutations and current password for credential changes. Exclude secrets and hashes from responses and logs. | API-01, API-02 |
| Worker | Local manifest reference or SQS delivery → import command → durable imported, skipped, or held outcome. Pending digest → delivery result. | Validate envelope and configured location before fetching. Distinguish a handled outcome from a read or commit failure. Acknowledge only after a durable outcome. | WORKER-01 |
| Application | Validated commands and repository state → import outcome, scoped report, incident changes, digest, or chat turn. | Enforce input overlap policy, versioned assessment reuse, transaction scope, and ownership. Preserve conversation usability on chat failure. | APP-01, APP-02, CHAT-01 |
| Domain | Source, pattern, versions, event-time counts and policy → template key, assessment key, and alert eligibility. | Preserve meaningful literals, ignore only recognized leading timestamp artifacts, check priority and threshold, and isolate incident scopes. | DOMAIN-01, DOMAIN-02 |
| SQLite adapter | Application records → rows, scoped projections and transaction outcome. | Map to strict schema, enable foreign keys per connection, use WAL, and enforce uniqueness and rollback. Expire counts, samples and linked evidence while retaining input claims and conversations. | DB-01, DB-02 |
| LogAn and scoring adapters | Manifest and two Parquet files → batch records. Stable scoring input → validated assessment. | Check source, input revisions, paired files, required columns and template references. Validate model input/output against artifact metadata and the assessment model before persistence. | LOGAN-01, SCORE-01 |
| Chat, email and storage adapters | Approved endpoint and scoped context → complete reply. Pending digest → local capture or SES receipt. Retention settings → managed lifecycle rules. | Check destination at request time, disable redirects, bound request size and timeout. Preserve send status and unrelated lifecycle rules. | CHAT-01, DELIVERY-01, STORAGE-01 |
| Compose | Explicit local profile, archive path, volume, chat endpoint → local service topology. | Bind the UI to loopback, proxy the API, mount archive read-only, migrate before serving, and capture email locally. | LOCAL-01 |
| EKS | Deployment configuration and secret references → frontend, backend and LLM workloads. | Require cloud bootstrap credentials, workload IAM role, separate frontend and LLM pods, a single backend pod with shared persistent SQLite, and same-origin routing. | EKS-01 |
| Cross-layer evaluation | Fixed clock, versioned scorer and fixture provenance → observations through normal entry points. | Compare calls, counts and externally visible state before and after replay or failure. | ACCEPT-01 |

## HTTP contract blueprint

Use the [TypeScript DTOs](../apps/web/frontend-app/src/types/) as the HTTP contract blueprint. The API maps SQLite identities to opaque string IDs and Unix seconds to ISO 8601 UTC timestamps. Wire fields use camelCase. Counts are events, rates are events per minute, and chart intervals are in seconds. Report bounds are required and end-exclusive. Omit unused filters. FastAPI validates values before querying storage.

- Collection responses use `{ items, page, pageSize, total }`. Page is a one-based integer and page size is an integer from 1 through 100. Total counts all matches under the same filters. An out-of-range page returns an empty array and the matching total. Apply a stable public ID tie-breaker at equal sort keys. Validation failures use HTTP 422 and `{ code, message, details? }`.
- A ranked row's priority is the highest historical priority among its matching events. Individual events identify their historical assessment. Each detail page carries the assessments referenced by that page, including distinct model or scoring-set versions. Scoring-set versions are positive integers. Source events expose `originalText` and templates expose `normalizedPattern`.
- A bootstrap account can have a null email. Session responses carry a CSRF token and expiry timestamp, with session authentication carried by the HttpOnly cookie. Mutations that change account credentials require the current password.
- A resolved incident has an actor and timestamp. Its resolution text and optional root cause map to separate SQLite fields. The existing single textarea can supply the resolution text. Digest recipients are a send-time snapshot, and each incident belongs to one digest. The contract fixture shows a single digest for INC-1042 to match the persistence rule.
- Retention null disables expiry. Unconfigured SES fields, chat endpoint, prompt and scoring set are represented by null. A supplied chat base URL is validated against deployment configuration and resolves to an endpoint key internally. The API returns the public base URL for display.

The Stage 2A client reads its base URL and mock flag from public environment variables. It returns typed JSON or an explicitly requested empty response and exposes HTTP status, error code, and message for failures. The client accepts per-request headers for CSRF and an optional bearer token provider. Mutations are sent once per call.

### Stage 2B GET routes

Existing clients and storage are unaffected. All reads use the authenticated session and have no write side effects. HTTP 422 validates query input, HTTP 404 covers missing or inaccessible detail IDs, and other HTTP failures use the standard error shape. The web layer displays pending, empty, and retry states. Mock mode mirrors these contracts with local fixtures.

| GET path under `/api/v1` | Query and result |
|---|---|
| `/dashboard` | Report scope and page parameters → DashboardResponse. Totals and buckets cover the full filtered scope. Source options narrow in cluster, namespace, node, pod, container order. |
| `/templates/{id}` | Same scope and page parameters → LogDetailResponse. Known templates outside the scope return an empty event page and a null ranked row. |
| `/account`, `/settings` | No query → Account and SettingsResponse. |
| `/alerts/rules`, `/alerts/recipients` | No query → AlertRulesResponse and AlertRecipient array. Rule choices include their template and current priority. |
| `/alerts/digests`, `/incidents`, `/incidents/{id}` | List accepts page parameters → paginated AlertDigest or Incident records. Incident detail takes its ID → Incident. |
| `/chat/threads`, `/chat/threads/{id}` | List accepts paging and optional incident ID or comma-separated template IDs → paginated ChatThreadSummary records, including incident status and resolution when linked. Detail takes its ID → ChatThreadResponse. |

### Stage 2C action routes

All paths are under `/api/v1`. The default live flow uses the HttpOnly session cookie and `X-CSRF-Token` on writes after login. An optional access token is held in browser memory and sent as Bearer when supplied by the API. Cookie sessions are restored with `GET /auth/session`. Mock credentials are `sre-admin` / `demo-password`, separate from the Compose bootstrap account. Mock sessions expire after eight hours. Credential updates refresh the current session and invalidate other sessions. Mock storage persists settings, rules, recipients, incidents and conversations in the browser, while log fixtures and captured digest history continue to represent worker-owned records.

| Method and path | Request → response and effects |
|---|---|
| POST `/auth/login` | LoginRequest → SessionResponse and session cookie. Invalid credentials return 401. |
| GET `/auth/session` | SessionResponse, or 401 when signed out or expired. |
| POST `/auth/logout` | No body → 204. Invalidate the session and clear the cookie. |
| PATCH `/account` | UpdateAccountRequest → refreshed SessionResponse. Require the current password and at least one change. Mock replacement passwords use at least eight characters. |
| PUT `/settings/retention` | UpdateRetentionSettingsRequest → RetentionSettings. Accept positive whole days or null. Apply retention independently of form submission. |
| PUT `/settings/email` | UpdateEmailSettingsRequest → EmailSettings. Require SES region and a valid sender email. |
| PUT `/settings/chat-endpoint` | UpdateChatEndpointRequest → endpoint settings after matching the deployment allowlist. |
| POST `/settings/chat-endpoint/test` | UpdateChatEndpointRequest → ChatEndpointTestResponse. Validate before testing. Simulate the approved endpoint in mock mode without outbound traffic. |
| PUT `/settings/chat-prompt` | UpdateChatPromptRequest → ChatPrompt. Save a new version only when instructions change. Empty instructions are valid. |
| PUT `/settings/scoring-questions` | UpdateScoringQuestionsRequest → ScoringQuestions. Require at least one nonblank question and version only changes. |
| PUT `/alerts/rules/{templateId}` | UpdateAlertRuleRequest → AlertRule. Default clears the override. Always eligible requires positive integer threshold and window. |
| POST `/alerts/rules/{templateId}/preview` | UpdateAlertRuleRequest → AlertRulePreviewResponse. Report peak and eligibility per cluster and namespace without sending or changing records. |
| POST `/alerts/recipients` | CreateAlertRecipientRequest → AlertRecipient. Conflicting addresses return 409, case-insensitively. |
| DELETE `/alerts/recipients/{id}` | 204, including retries for an already removed ID. Keep digest snapshots. |
| PATCH `/incidents/{id}` | UpdateIncidentRequest → Incident. Require resolution text. An already resolved incident returns 409. |
| POST `/chat/threads` | CreateChatThreadRequest → ChatThreadResponse. Validate scope, associate the current account, and snapshot the active prompt. |
| POST `/chat/threads/{id}/messages` | CreateChatMessageRequest → ChatTurnResponse. Accept 1–500 trimmed characters. Successful turns append both messages. Failed turns leave prior messages available and can be retried. |

For protected mutations, expired sessions return 401, CSRF failures return 403, unknown identifiers return 404, and invalid inputs return 422 through the common error DTO. The mock session supplies the same auth boundary locally. Preview, connection test, and chat simulation use local fixtures in mock mode.

## Decisions to close for the affected slice

- Record model artifact version, preprocessing, tensors, and output-to-priority mapping when the bundled scorer is available. Keep the deterministic scorer contract identical.
- Confirm route paths and retry-visible outcomes with the first route consumer. Resolve late-event alert window boundaries, digest delivery after an ambiguous provider response, and retention cutoffs in the relevant slice before coding them.

## Milestone 1 archive and local runtime decisions

- The mounted archive root maps to object keys. Discover `processed/**/_SUCCESS.json` ordered by manifest run (timestamped logsynth name), then key. The bucket and Kubernetes fields come from JSON. Service defaults to the manifest's source. Stream defaults to the literal "unknown" if log_stream is absent. The producer batch ID comes from the batch= directory. The two named Parquet files are siblings. Raw keys carry a version ID or ETag. A local immutable archive can explicitly use key-only revisions.
- Read integer template_id, template and occurrence_count from the template file and integer entry_id, template_id, UTC Unix timestamp, original_text and nullable file_source from entries. Reject missing files, count mismatches, duplicate IDs, and missing joins atomically. For Apache, remove the recognized leading bracketed weekday/month LogAn timestamp. For MySQL, remove the leading masked ISO timestamp. Preserve the suffix including meaningful literals such as HTTP 503 versus HTTP 403.
- Index every event in log_events using the existing schema. Both endpoints match a case-insensitive literal substring in the normalized pattern or individual original text, then apply minimum events/minute to each group over the whole requested duration. Use stable (event_time, id) order for detail. Use the handoff DTOs including every event's historical assessment and source. Exact UTC bounds apply even inside a minute.
- Local Compose mounts logs read-only at /archive and a project-scoped named volume at /data. A one-shot migration/seed service precedes API and worker startup. Only the web service publishes a loopback port (3000 by default). Import is an explicit one-shot worker command. Dashboard access uses the existing forced-password-change flow. The bootstrap is restricted to the explicit local profile. No retention job runs during this milestone.

## Milestone 2 settings and resolution

The Settings and Issues routes use the existing handoff DTOs, cookie, rotation gate and CSRF header. A successful write returns its committed public representation. Invalid fields return 422. New writes use the existing schema version 1.

- GET /settings returns deployment storage locations, nullable email and retention values, the public URL for the saved endpoint key, and the active scoring questions. The existing chatPrompt response field is nullable for compatibility. The live settings form exposes one chat connection field, baseUrl.
- PUT /settings/retention accepts all three integer day counts (positive or null). PUT /settings/email accepts region and sender. PUT /settings/scoring-questions trims entries, discards blank lines, requires at least one question, and versions a changed list atomically. Repeated saves reuse the active version. Existing events keep their assessment.
- PUT /settings/chat-endpoint accepts an exact deployment-approved baseUrl, allowing surrounding whitespace and a trailing slash. Store the deployment key. POST /settings/chat-endpoint/test checks the same URL and returns reachable or unreachable without changing settings. Credentials and model IDs are server-only. The test sends no log context, follows no redirects and makes no request to unapproved destinations.
- GET /incidents and GET /incidents/{id} project the stored group pattern as title and expose source, times, and resolver ID. Sort by opened time then ID descending. PATCH /incidents/{id} accepts resolved status, nonblank resolution text and optional rootCause. Set the authenticated resolver and server time in the same transaction. Missing IDs return 404 and a second resolution returns 409. Loading or resolving an issue creates no incident or notification.

## Milestone 3 implementation contracts

- Scorer output carries priority P1–P4, nullable risk score on 0–100, confidence on 0–1, and reason. The model key is kev-q4-5a827091-template-v1. For the ten reference questions use weights 20,15,10,5,15,5,5,5,10,10. Legacy custom string lists retain their effective equal weights. Wording edits retain the active IDs, order and weights. Ignore unknown or best probability below .65. Risk thresholds are 75/50/25. Counts never enter scoring. Stable free-text demo overrides are excluded. Run inference outside SQLite write transactions and recheck the scoring configuration before commit.
- Alert routes follow the frontend handoff. Default override deletes its row. Preview computes peak exact-window events per source scope and writes nothing. Recipient deletion retains digest snapshots. Queue processing is local-only and uses one atomic capture file named digest-ID.json. Failures record failed status and last_error and can be retried with the dispatcher.
- Chat routes follow the handoff DTOs. Thread scope is a validated immutable JSON snapshot plus existing indexed scope columns and group links. Prompt versions are retained. Message requests accept 1–500 trimmed characters. Evidence consists of at most six scoped original events (bounded text) with historical assessments and matching counts. Retain up to four preceding messages within a character budget. User/assistant messages and evidence commit together. A changed conversation during inference returns 409. An unreachable endpoint returns 502 without saving a partial turn. Unknown or another user's thread returns 404.
- Local Compose exposes SCORER=test or kev, a persistent model cache, capture directory and Gemma URL/model configuration. Real archive verification uses a separate project/SQLite volume. No schema migration is needed.

### Assessment provenance display

Provisional P4 is exposed as optional boolean provisional on ranked rows and assessment DTOs. For existing persisted Kev rows, derive it from the immutable "Provisional priority" reason marker. Historical rows need no migration. The UI labels that state P4 · Provisional and displays each detail page's assessment reason, model version, scoring-set version and confidence. Other clients can omit the optional flag.


## Settings wording compatibility

- scoring_sets.questions_json continues to accept legacy string arrays. New versions store objects with id, question and weight. Public scoringQuestions retains questions:string[] and adds definitions:{id,question,weight}[] in the same order. Existing default strings map to Kev's canonical IDs and weights. Legacy custom strings retain the prior effective equal weights and receive stable positional IDs (canonical IDs for ten-item sets). Existing rows are immutable.
- PUT /settings/scoring-questions keeps the questions:string[] body. Require the active set's exact count and nonblank wording. Preserve active definitions' IDs, order and weights on each new version. Identical saves reuse the version. Empty items and changed counts return 422. Import translates the stored definitions to wording and explicit weights at the scoring port, preserving the existing scoring formula and thresholds.
- Initialization seeds actual defaults for a fresh database. If an existing active set equals the single bootstrap placeholder, create a new default set and activate it. Other valid custom sets keep their active IDs and stored content. No inference or assessment writes occur during initialization or Settings saves.
- PUT /settings/chat-prompt accepts instructions:string, including empty, up to 4000 characters. GET /settings returns the active editable system instruction in chatPrompt. Saves create immutable versions only when changed; an empty saved value uses the approved default for new chats. No system instruction is silently truncated.
- New chat creation snapshots the full active instruction verbatim (falling back to the approved default for empty values) in an immutable effective prompt record. Settings now edits the full system instruction instead of an addition to the retired built-in prompt. Existing custom settings text is kept verbatim and used as the new chat system instruction; no new default is prepended to it. Existing threads keep their original effective prompt IDs and complete text. Cookie, CSRF, endpoint save and Test connection behavior remain unchanged.

Chat prompt ownership uses additive schema migration 2. chat_prompts gains kind = legacy/admin/effective, with legacy as the default for existing rows. This distinguishes the old app-only default from newly saved admin text, including admin wording identical to the app default. Old prompt IDs and instructions remain intact. Migration 1 in schema.sql is preserved.


## Calendar chart and local preview retirement

The main local dashboard is port 3100. The temporary Kev preview services, image and Compose override are retired. Shared scorer, assessment-display, Settings and evaluation code remain part of the main application.

For report scopes from seven days through 31 days inclusive, use one-day chart intervals anchored to midnight UTC. For any one-day interval, floor the first bucket start to midnight UTC. Counts continue to use the exact selected inclusive-start/exclusive-end range. Pass the bucket origin from the application to the reporting adapter so SQL and public bucket timestamps agree. Other adaptive intervals retain their existing behavior. Chart tooltips expose the full bucket start and end. Day-axis labels use MM-DD with the selected UTC year visible in the From/To controls. When at most four daily buckets contain events, always label those buckets, including the seven-day boundary case.

## Investigation names

Application naming uses a service and a short normalized-log excerpt, preferring the selected template or first ranked matching template. Multiple selected templates append a pattern count. With no matching logs, use service and the scope's UTC dates. Titles are at most 120 characters. No model call is made. New threads persist the generated title. Legacy `Dashboard investigation` titles are projected descriptively without changing stored history; custom titles remain intact.

PATCH `/chat/threads/{id}` accepts `{title:string}` (trimmed, 1–120 characters), returns ChatThreadResponse, and persists only the owning user's title. Requires a workspace session and CSRF. Unknown or other-user IDs return 404; invalid names return 422; session and CSRF errors retain existing 401/403 responses. Repeating the same rename is safe. Scope, prompt, messages, evidence, assessments and alert state remain unchanged. Web provides Rename, Save and Cancel with pending/error feedback; history shows the saved title and creation time.

Additive SQLite migration 3 adds chat_threads.title_custom (integer 0/1, default 1). Existing bootstrap Dashboard investigation titles are marked 0 for descriptive projection; all other titles remain custom. Renames mark 1 so even a user-chosen Dashboard investigation is preserved. Existing schema migrations, thread IDs, messages and prompts remain intact.

## S3/SQS local ingestion boundary

Worker receives direct S3 notification JSON from SQS Body (not SNS/EventBridge). Records require eventSource=aws:s3, eventName starting ObjectCreated:, bucket equal to ARCHIVE_BUCKET, and URL-decoded key under PROCESSED_PREFIX ending /batch=ID/_SUCCESS.json. Validate the entire envelope before I/O. Recognize {Event:s3:TestEvent,Bucket:configured bucket} separately; it writes no batch and can be acknowledged. Malformed/foreign/unsupported notifications remain unacknowledged and are reported as failures.

S3 adapter uses the event bucket/key as the durable batch identity; manifest bucket must match it. Raw inputs must be in that bucket under RAW_PREFIX and have a version ID or ETag (no raw downloads needed). Parquet names are fixed siblings templates.parquet and log_entries.parquet, decoded by the same CompletedArchive as local imports. Temporary downloads are removed after each batch, including failures. No new SQLite schema is required.

Application import returns only after commit. Worker processes all references and then deletes the receipt handle; a failure in a multi-record message may leave earlier batches committed, and replay checks their existing checkpoints. Read/decode/scoring/commit/delete failures are visible and retryable. Visibility renewals run outside SQLite transactions and their failure prevents acknowledgement. One worker per SQLite volume avoids redundant concurrent inference; standard queue duplicates remain harmless for stored events. Configurable visibility seconds default 300, long polling defaults 20; bounded --max-messages and --idle-polls support local acceptance. No purge or DLQ draining.

Compose AWS override mounts credentials only into the queue worker, read-only, and uses a distinct m4_sqlite volume for init/worker. Main API/web keep their existing volumes. SCORER remains selectable with the existing default, without changing question wording, weights, thresholds or model versions. Test operator publishing replay notifications uses separate SQS SendMessage permission, not a new runtime permission.

Replay publishing is an explicit evaluation-operator command using AWS_OPERATOR_PROFILE. It is separate from the running ingestion worker; no sqs:SendMessage permission is added to the worker policy. If operator publishing is unavailable, use the local queue doubles for duplicate handling and mark live replay pending. The initial acceptance replay was published with the ia-logs profile before this operator separation was requested; retain that measured provenance.

AWS envelope/receipt behavior follows [S3 notification structure](https://docs.aws.amazon.com/AmazonS3/latest/userguide/notification-content-structure.html) and [SQS receipt-handle deletion](https://docs.aws.amazon.com/boto3/latest/reference/services/sqs/client/delete_message.html).

## Single SES smoke delivery

The one-shot worker requires EMAIL_DELIVERY_MODE=ses-smoke, a selected digest ID, region us-east-1 and the authorized address as both configured sender and sole snapshotted recipient. Default compose delivery mode is capture. The application coordinates a delivery store and sender port; SQLite and SES adapters own I/O. Reserve only a pending, never-attempted digest in a short transaction: increment attempt_count, mark failed with an explicit reserved/uncertain error and next_attempt_at far in the future. Commit reservation before the SES request. Use a single SDK attempt (total_max_attempts=1). Mark sent with provider_message_id and sent_at after SES accepts it. On error, retain the failed attempt and do not automatically resend. A crash or ambiguous result requires reconciliation, since SES SendEmail has no application idempotency token. Repeating the command refuses a second request. Capture dispatch respects next_attempt_at so it cannot silently consume an uncertain live attempt. No schema change.

The acceptance fixture uses normal alert policy/evaluation, not a manually inserted email. It restores sender settings, recipients and override after sending, while retaining the incident and delivery audit record. SES acceptance is distinct from confirmed Gmail receipt.

## Alert email formatting boundary

Application-owned pure formatter accepts immutable incident facts (id, group_id, normalized title, service, nullable priority/provisional, cluster/namespace/pod/container, first/last observed epoch seconds, nullable qualifying window start/end and matching count) and optional advisory checks. It returns subject, body (plain text), and html. Dynamic HTML is escaped; header values collapse controls. Only credential-free HTTP(S) dashboard origins/paths are accepted. The primary Open incident in IA-Logs action uses the existing dashboard `pattern` detail route, scoped by recorded cluster/namespace and first/last seen (rounded out to UTC minutes). If that metadata is incomplete, retain the existing incident-chat route as a primary fallback. Ask AI Copilot is a separate secondary action only when the existing authenticated `/chat?issue=ID` route is available and distinct from the primary link. Never invent a new frontend route. The bundled original IA-Logs PNG is a CID attachment, with a visible text brand as the images-disabled fallback.

Single subject: `[IA-Logs][P1] cluster/namespace/service — short factual summary`; provisional appends ` · Provisional` within the priority brackets. Shared cluster/namespace/service digests use count and shared scope. Mixed services use count, distinct service count and highest recorded priority; mixed clusters also include cluster count. Missing metadata is omitted. Badge labels are P1 Critical, P2 High, P3 Medium, P4 Low, with Provisional when recorded. Facts never contain an inferred diagnosis.

Forward migration 5 adds nullable `facts_json`, `html_body`, `enrichment_json` to alert_emails; historical records remain unchanged. Queue creation snapshots incident facts and the deployment dashboard URL in the import transaction. The unchanged sliding-window rule uses (end-window, end]; store the earliest maximum qualifying witness, its exact count and seconds, separately from incident first/last seen. Include pod/container only when the qualifying events identify one source. Priority/provisional derive from the triggering batch assessment, never a later score. No public API shape change.

An application preparation use case calls an optional checks port outside SQLite write transactions. A delivery adapter resolves the deployment-approved chat endpoint and saved endpoint key, model ID and token; the Settings fields do not change. A single digest has a total five-second wall-clock deadline and bounded evidence/output. The LLM selects up to three grounded read-only checks from evidence-derived candidates per incident; it cannot supply arbitrary commands, priorities, causes or triggering evidence. Label the section LLM-assisted, keep it separate from facts, and state causes are unconfirmed. No model output is trusted as HTML. Timeout, unavailable config, malformed/truncated completion or too much evidence yields a complete fact-only digest. Persist prepared text/HTML and enrichment status once; retries reuse them. No external I/O in the import transaction; no change to recipients, rule evaluation, digest cadence, grouping or deduplication. Capture JSON and SES share these persisted alternatives. SES sends both alternatives as multipart/alternative; historical text-only records remain text-only. No live SES without explicit approval after local review.

### Incident email layout revision (EMAIL-LAYOUT)

Keep the current subject algorithm and historical outbox/sent alternatives exactly as recorded. Use the text wordmark and existing delivery preparation. One navy header has a priority-colored top border, left-aligned IA-Logs/Incident Alert text and right-aligned stored priority/provisional badge (highest recorded priority for a digest). Each incident block has ID, factual short title and observation, with reporting service distinguished from a literal upstream dependency when recognized in trusted error syntax. Do not copy screenshot counts, selectors, relative detection times or dependencies.

Lead the metrics strip with `matching_events` only when its recorded `window_start` and `window_end` are also available and valid. Use (start,end] UTC. This flow currently has no raw-scanned, compression, baseline or replica-total snapshot for the qualifying incident scope: omit those tiles and all affected-replica ratios. Never substitute database-wide/batch counts. A lone tile fills the row; with no available metrics omit the strip. Stable `group_id` is the template ID; do not label it a Drain cluster ID. Source/time facts use two columns, stacking on mobile; normalized templates use a dark wrapping monospace block.

Optional Where to look first is a light-blue advisory panel. Extend email-only check selections to structured {id,text,command?} records; the LLM still selects only candidate IDs, in most-useful-first order. The application owns evidence-derived candidates and re-derives any displayed command from the selected ID plus recorded metadata; ignore model-supplied command strings. Accept historical string checks for compatibility, but do not turn arbitrary strings into executable code boxes. Up to three checks and two read-only command boxes per incident. Commands target the reporting pod/container, never an invented upstream workload or selector. Require known cluster, valid namespace/pod and (for logs) container; explicitly ask the user to verify their current kubectl context targets the recorded cluster, without assuming the cluster label is a context name. Missing resource context suppresses commands. Label any possible cause as a hypothesis; current candidates assert no cause. Timeout/unavailable LLM omits the advisory panel and keeps all facts. No schema/API/settings/rule/scoring/recipient/timing/deduplication changes.

Local-capture fixtures cover single, multi, absent metrics, absent source context, provisional, images blocked, invalid/hostile model text and timeout. Review precedes any further live SES send.

## Approved investigation default upgrade

Use existing chat_prompts versions and app_settings.active_chat_prompt_id; no schema change. Startup performs a transactional data migration: when active instructions are absent, whitespace-only, or exactly the retired built-in default (ignoring outer whitespace), append the approved text as a new admin prompt version and activate it. Otherwise preserve the active ID, text and version. Rerunning with approved or custom text creates nothing. Never update/delete prompt rows or thread/message/evidence history. Preserve inactive historical versions.

New API chats send their exact full prompt snapshot in a system message; selected event/template evidence stays in the separately labeled user-message data block. Evidence includes normalized pattern and the stored assessment's provisional flag alongside priority, event IDs and Kubernetes source. The existing evidence/history bounds remain; remove only the old 1200-character system truncation. Settings's existing textarea/Save flow expands to 4000 characters to accommodate the entire approved instruction and ordinary edits. Old 800-character clients remain compatible. This changes only investigation chat, with no scoring, alert or email changes.

## Bounded local-Gemma investigation chat

Create dashboard chats with 0–2 distinct template IDs; >2 returns 422 before writing or calling the LLM. Reject duplicate IDs. Zero explicit IDs selects at most the first two ranked matching templates for evidence; incident scope has one. Saved legacy threads with larger scopes remain readable and usable, with at most two patterns supplied per turn; starting a new chat from such a scope requires selecting two or fewer. Dashboard shows 0/2, 1/2, 2/2 and disables unchecked rows at the limit, with a state-level guard.

Use at most one representative event per pattern (<=2 events) and a bounded last user/assistant pair; do not delete saved history. Retain approved/editable system instruction verbatim. Add compact per-turn guidance for question-first concise replies, first-check questions without the full template, uncertainty about cause/impact, synthetic provenance when recorded LogSynth context identifies it, and stored priority separately from advisory urgency. Evidence retains selected pattern/event IDs, Kubernetes source and stored priority/provisional status.

Local Gemma defaults: CHAT_CONTEXT_TOKENS=2048, CHAT_MAX_OUTPUT_TOKENS=512, 64-token safety margin. For llama.cpp Gemma, measure the fully applied chat template with /apply-template and /tokenize, using server /props n_ctx as an upper bound. Drop oldest outbound history first to fit; reject over-budget system+evidence+question rather than truncate saved instructions or silently drop a selected pattern. Other OpenAI-compatible test endpoints use a bounded estimate. Settings retains its approved default and editing controls.

Completion preserves exact raw content and returns finishReason, usage (promptTokens, completionTokens, totalTokens), requestedMaxTokens, contextTokens, inputTokens and truncated=(finishReason == length). Persist optional generation metadata only on new assistant messages using additive schema migration 4 (chat_messages.generation_json nullable object); old messages project null metadata, preserving IDs, text and evidence. Readiness/bootstrap supports prior schema versions. A truncated response is saved with a visible UI warning, never silently reported as complete or automatically retried. Basic Markdown uses react-markdown with raw HTML disabled and safe links; user text remains literal, evidence links remain separate app links.

The local 1B Gemma failed grounding pilots even with explicit prompt guidance. For first-check requests and the known synthetic MySQL corruption sample, use a schema-constrained check plan: the model may select only evidence-derived read-only checks; the application renders recorded observations, explicit unknown cause/impact, synthetic provenance, priority and exact resource commands into Markdown. No causes/impact are invented. Raw provider plan content is retained as generation.rawContent with responseFormat=grounded-check-plan; API/saved content is the intentional Markdown rendering, not the raw JSON. A truncated/incomplete plan is labeled rather than rendered as completed checks. Other questions retain free-form Markdown responses. Approved instructions remain verbatim and editable.
