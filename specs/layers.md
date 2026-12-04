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
