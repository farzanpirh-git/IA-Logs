# IA-Logs

IA-Logs gives SREs one place to prioritize Kubernetes logs, investigate incidents, and manage alerts. It consumes LogAn completion manifests and Parquet files from archived logs.

- A Python worker imports completed batches, deduplicates raw inputs, assigns P1–P4 priorities with an ONNX model, and queues alert digests for newly qualifying incidents.
- FastAPI and the worker share SQLite. The Next.js dashboard uses the API to show log trends and details, filter by Kubernetes source and UTC time range, manage incidents and settings, and start investigations.
- A separate, approved chat model answers investigation questions using log evidence scoped to the selected templates or incident.

The local Docker Compose profile imports a downloaded LogAn archive and captures digests locally. The EKS profile reads SQS completion messages, retrieves data from S3, and delivers digests through SES.

Use the product brief for v1 behavior and acceptance criteria, the layer contracts for data models and validation, and the root agent guide for file placement and implementation workflow. [Product brief](specs/Spec.md) · [Layer contracts](specs/layers.md) · [AGENTS.md](AGENTS.md)

## Run Milestone 1 locally

Use Docker Compose from the repository root. Place the extracted archive under `logs/processed/` with each `_SUCCESS.json` beside its two Parquet files. The following commands use a new Compose project and SQLite volume for a clean measurement. Choose an available loopback port.

```sh
export COMPOSE_PROJECT_NAME="ia-logs-m1-$(date +%Y%m%d%H%M%S)"
export WEB_PORT=3102
dc() { docker compose -f deploy/compose/compose.yaml "$@"; }

dc build init web
dc up -d web
dc run --rm worker
dc run --rm worker
```

The worker prints one JSON result per run. For the November 30 and December 1, 2026 logsynth archive, the measured results were:

| Measurement | First import | Replay |
|---|---:|---:|
| Committed batches | 6 | 6 |
| Claimed raw inputs | 16 | 16 |
| Indexed events | 63,000 | 63,000 |
| Occurrences in minute rollups | 63,000 | 63,000 |
| Scorer calls during this run | 9 | 0 |
| Cumulative scorer calls | 9 | 9 |
| Stored assessments with model_version `test-stub-v1` | 9 | 9 |

Open [the archive dashboard](http://127.0.0.1:3102/?preset=custom&from=2026-11-30T00%3A00&to=2026-12-02T00%3A00). Sign in with `admin` / `admin` on the fresh volume and choose a new password. The link selects the UTC range covering both runs. Select a pod and open a ranked pattern, then expand an individual event to see its source fields and original text.

Run the API checks through the Next.js proxy after changing the bootstrap password. The script prompts for the new password. The import regression tests create their own temporary databases.

```sh
python3 evals/check_m1_report.py "http://127.0.0.1:$WEB_PORT"
dc run --rm --no-deps worker python -m unittest -v evals.test_m1_import
dc down
```

The HTTP check compares full and pod-filtered dashboard counts with chart buckets, checks event pagination and historical assessment references, and checks original-text and sub-minute filters. `dc down` stops this project and retains its SQLite volume. Reuse its project name to resume it.

## Run Milestone 2 locally

Upgrade the existing local project from the repository root. Its SQLite volume retains the current account and imported events.

```sh
WEB_PORT=3100 docker compose -f deploy/compose/compose.yaml up -d --build web
docker compose -f deploy/compose/compose.yaml run --rm worker
```

Open [Settings](http://127.0.0.1:3100/settings) to edit your account, retention, SES sender, approved chat base URL and scoring questions. Sign in using your current credentials. A fresh local volume starts with admin/admin and requires a new password. In that form, Current password is the password used to sign in.

Deployment configuration supplies CHAT_BASE_URL (default http://host.docker.internal:8080/v1), CHAT_MODEL_ID and optional CHAT_API_TOKEN. The UI accepts the approved URL and tests it with a short synthetic completion. Configure these variables before starting Compose to check your own server. The model ID and token stay on the API. ARCHIVE_BUCKET, RAW_PREFIX and PROCESSED_PREFIX supply read-only storage display values. When ARCHIVE_BUCKET is empty, the API displays the unique bucket recorded by imported batches.

Use the archive dates in the Milestone 1 dashboard link and combine filters. Saved retention and SES settings are configuration for later expiry and delivery work. Issue resolution acts on stored incidents. The following isolated acceptance setup supplies one sample incident and an HTTP chat fixture.

```sh
export COMPOSE_PROJECT_NAME=ia-logs-m2-review
export WEB_PORT=3104
dc() { docker compose -f deploy/compose/compose.yaml -f evals/compose.m2.yaml "$@"; }
dc build init web
dc up -d web chat-fixture
dc run --rm worker
dc run --rm --no-deps worker python -m evals.m2_issue_fixture
```

Open [the isolated review workspace](http://127.0.0.1:3104/?preset=custom&from=2026-11-30T00%3A00&to=2026-12-02T00%3A00), rotate admin/admin, then save settings and resolve the issue under Alerts & Issues. Set the chat URL to http://chat-fixture:8080/v1 to exercise the synthetic connection check. Restart with `dc restart api web` and reload to confirm persistence. Replay with `dc run --rm worker` to confirm 6 batches, 63,000 events, 9 stored test-stub-v1 assessments and 0 calls during replay.

For automated browser acceptance, use a fresh project from the setup above and stop before signing in. Install playwright-core in a temporary directory and make Chrome available. The browser test rotates credentials and edits the isolated account.

```sh
npm install --prefix /tmp/ia-logs-m2-browser playwright-core@1.63.0
export NODE_PATH=/tmp/ia-logs-m2-browser/node_modules
read -s "M2_TEST_PASSWORD?Choose a disposable test password (8+ characters): "
export M2_TEST_PASSWORD
node evals/check_m2_browser.cjs http://127.0.0.1:3104
dc restart api web
node evals/check_m2_browser.cjs http://127.0.0.1:3104 --verify
dc run --rm worker
dc run --rm --no-deps worker python -m unittest -v evals.test_m1_import
dc down
```

Observed Milestone 2 checks on December 3, 2026 passed M2-SETTINGS, M2-ISSUE, M2-FILTERS, API-01/API-02 and the import regression cases APP-01, APP-02, LOGAN-01 and DOMAIN-01. The combined-filter fixture produced 2,101 matching events in a single UTC minute, independently counted from Parquet. The connection check used the synthetic HTTP fixture. The first import made 9 scoring calls and replay made 0. Chrome confirmed persisted settings and resolution after restart.

## Run Milestone 3 locally

The real scorer uses Kev Q4 pinned to revision `5a827091b3d58fe4fdfc02a5a5b2ce364047d678`. The implementation derives its delimiter encoding and decision mapping from the supplied `incident_risk_confidence.py`. Model input contains service, stream and normalized pattern. Occurrence counts and event-time windows are evaluated by alert rules. The model version is `kev-q4-5a827091-template-v1`, distinct from `test-stub-v1`. The ten reference questions retain their weights. Question wording edits preserve the active question IDs, order and weights. Legacy custom string sets retain their prior effective weights.

Use a fresh project name for a separate real-scoring database. Models download into its named cache volume.

```sh
export COMPOSE_PROJECT_NAME=ia-logs-m3-review
export WEB_PORT=3105
export CHAT_BASE_URL=http://host.docker.internal:8081/v1
export CHAT_MODEL_ID=gemma-3-1b-it
dc() { docker compose -f deploy/compose/compose.yaml "$@"; }

dc build init web
dc up -d web
dc run --rm worker python -m backend.worker.archive /archive --scorer kev --reference-questions
dc run --rm worker python -m backend.worker.archive /archive --scorer kev --reference-questions
dc run --rm --no-deps worker python -m unittest -v evals.test_m1_import evals.test_m3
```

First import measured 6 batches, 16 raw inputs, 63,000 events, 9 assessments and 9 inference calls. Replay measured the same totals with 0 calls. All nine results were provisional P4, null risk score and confidence 0.0 because none of the answers met the reference's .65 known-evidence criterion. Count-dependent demo rules from the reference are excluded from cached scoring. Inference failures report the manifest, error and call count and leave that batch uncommitted. The regression suite injects malformed output and an inference failure to check this path.

The deterministic scorer remains selectable with `--scorer test` or `SCORER=test`. Replaying a committed batch preserves its historical assessment. To measure a different scorer on the full archive, use another project/volume. Changing scoring questions applies to fresh imports and retains prior assessments.

Open Settings in the review workspace, rotate admin/admin, save the approved Gemma base URL and click Test connection. Open [the archive dashboard](http://127.0.0.1:3105/?preset=custom&from=2026-11-30T00%3A00&to=2026-12-02T00%3A00), select a pattern, and choose Investigate in Chat. The backend snapshots scope and prompt, supplies bounded evidence, and commits a complete turn. Reload and open the entry in Related chat history. The UI exposes only the base URL for LLM configuration.

The host URL was verified from FastAPI. If host networking is unavailable, attach the running Gemma container to the review network and restart the API with the container URL:

```sh
docker network connect ia-logs-m3-review_default ia-logs-gemma-chat
CHAT_BASE_URL=http://ia-logs-gemma-chat:8080/v1 dc up -d api
```

Save the new approved URL in Settings. Deployment configuration resolves the model ID and optional token. Chat replies are advisory. A measured Gemma reply distinguished observations from a possible cause but confused a pod name with a container name. Evidence links retain the actual source metadata for inspection.

### Local digest acceptance

Alert rules and recipients are live in Alerts & Issues. Default applies to P1. Always eligible can qualify any priority, and muted suppresses qualification. A preview writes nothing. Imports evaluate exact event-time windows and enqueue one digest for newly opened issues. The dispatcher captures messages under `/data/captured-emails/digest-ID.json`. Capture retries reuse the same file.

Use another fresh project for the synthetic alert fixture. This fixture returns P2 from a deterministic scorer so alert behavior is reproducible.

```sh
export COMPOSE_PROJECT_NAME=ia-logs-m3-alert-review
export WEB_PORT=3106
dc up -d --build web
dc run --rm --no-deps worker python -m evals.m3_alert_fixture initial
```

Open [the alert review UI](http://127.0.0.1:3106/alerts), rotate admin/admin, add ops@example.test, set template 1 to Always eligible at 5 events within 5 minutes, and set template 2 to Muted. Then run:

```sh
dc run --rm --no-deps worker python -m evals.m3_alert_fixture qualifying
dc run --rm --no-deps worker python -m backend.worker.dispatch
dc run --rm --no-deps worker python -m evals.m3_alert_fixture repeat
dc run --rm --no-deps worker python -m backend.worker.dispatch
dc exec -T api cat /data/captured-emails/digest-1.json
```

Measured results were 1 incident and 1 digest after qualification, 1 captured message, then the same 1 incident and 1 digest after another fresh qualifying batch, followed by 0 captures. The muted template created no incident. The browser displayed the sent digest and its recipient snapshot. The regression suite also deletes the recipient and confirms the original snapshot survives.

### Browser checks

The browser checks require Chrome and playwright-core, as in Milestone 2. Use a fresh review volume and set M3_TEST_PASSWORD to a disposable password before running the first check. The script rotates admin/admin.

```sh
export NODE_PATH=/tmp/ia-logs-m2-browser/node_modules
read -s "M3_TEST_PASSWORD?Choose a disposable test password (8+ characters): "
export M3_TEST_PASSWORD
node evals/check_m3_browser.cjs http://127.0.0.1:3105
docker compose -p ia-logs-m3-review -f deploy/compose/compose.yaml restart api web
node evals/check_m3_browser.cjs http://127.0.0.1:3105 --verify
```

The browser script checks live Gemma, saved alert overrides, preview, recipient persistence and scoped conversation history. For the separate synthetic alert volume, `check_m3_alerts_browser.cjs` configures rules before fixture qualification, and its `--verify` mode checks the sent digest afterward. Use that script in place of manually configuring the alert review UI.

Milestone 3 verification used real Kev for the archive and real Gemma for connection, scoped replies and persisted history. Alert acceptance used the deterministic synthetic P2 fixture. Chat failure/retry and ownership tests used a recording completion double. Nine regression tests passed, along with Next.js production build and lint. AWS deployment remains a later milestone.

### Settings question wording and default chat instructions

Settings now loads the scorer's actual questions from FastAPI. The local bootstrap placeholder is upgraded to a new scoring-set version. Existing custom sets stay active. Each question has its own wording field with a read-only ID and weight. Save scoring questions versions a changed set for future imports. Existing assessment rows and priorities keep their original scoring-set references.

Default chat instructions has its own Save button under Chat LLM. New investigations snapshot the complete active system instruction. Existing investigations retain their original prompt records. The field accepts up to 4,000 characters; system instructions are sent without truncation. The base URL and Test connection controls continue to operate independently.

Verify at [Settings on port 3100](http://127.0.0.1:3100/settings). Edit one wording, save and reload. Save a chat instruction, reload, then start a New chat and expand Instructions for this chat. Changes apply to future assessments and chats.

The additive schema version 2 migration adds prompt ownership metadata while preserving historical prompt IDs and text. Settings verification passed 14 regression tests and browser save/reload/new-chat checks. Full-row comparisons confirmed all nine existing assessments in each local database, existing thread prompts, events and digests were preserved. Temporary browser-test wording and chat defaults were restored after verification.

```sh
docker compose -f deploy/compose/compose.yaml run --rm --no-deps worker \
  python -m unittest -v evals.test_settings evals.test_m1_import evals.test_m3
```


### Main dashboard chart

The temporary port 3101 Kev preview has been retired. Run the main application on port 3100. Month-long ranges use daily UTC buckets. The supplied archive has 3,000 events on November 30, 2026 and 60,000 on December 1, 2026. Hover a chart bar to inspect its complete UTC bucket range.

### Investigation names

New chats use a short log excerpt and service, such as `apache · AH01102: error reading status line…`. Existing generic dashboard titles display the same descriptive names; empty scopes show the service and UTC range. History includes creation time. Open a chat, choose **Rename chat**, enter 1–120 characters, and choose **Save name** or **Cancel**. Saved names persist after reload. Naming does not call an LLM or change log assessments, messages, scope or instructions.

```sh
docker compose -f deploy/compose/compose.yaml run --rm --no-deps worker \
  python -m unittest -v evals.test_chat_names evals.test_settings evals.test_report_calendar
```

## Milestone 4A: local S3/SQS ingestion

The opt-in AWS worker reads direct S3 `ObjectCreated` completion notifications from SQS. It validates the configured bucket/prefix, downloads the manifest and sibling Parquet files, and uses the existing importer and scoring policy. It renews message visibility while processing and deletes a receipt only after every referenced batch commits (or has an existing durable checkpoint). Malformed messages and read, decode, scoring or commit failures remain unacknowledged. Multi-record retries preserve earlier committed batches. S3 test messages are acknowledged without a batch. The local-file import command remains available.

Public deployment identifiers are in `deploy/compose/m4a.env`. Credentials are never stored there or baked into the image. The AWS worker uses `AWS_PROFILE=ia-logs` from the read-only `~/.aws` mount (override `AWS_CREDENTIALS_DIR` when necessary). The SDK credential chain is used; no IAM policies are modified. Keep `sqs:SendMessage` out of the worker policy. Email continues to use the local capture dispatcher, with no SES or lifecycle calls. Main web/API/Gemma stay local and keep their current database.

From the repository root:

```sh
dc4() { docker compose --env-file deploy/compose/m4a.env \
  -f deploy/compose/compose.yaml -f deploy/compose/aws-ingestion.yaml "$@"; }

dc4 build init
dc4 run --rm aws-init
dc4 run --rm aws-worker python -m backend.worker.queue \
  --max-messages 7 --idle-polls 2 --wait-seconds 5
dc4 run --rm --no-deps aws-worker python -m evals.m4a_acceptance
```

The test SQLite file is `/data/ia-logs.sqlite` in `ia-logs-m4a-test_sqlite`, separate from main's `ia-logs_sqlite`. The current deployment selects real Kev and reuses the pinned model cache `ia-logs-m3-real_models`. Override `M4_MODELS_VOLUME` for another preexisting model-cache volume. To measure a fresh import, set a new `M4_SQLITE_VOLUME` before initialization. Existing imported data and assessments are intentionally retained on restart; an empty queue imports nothing.

The normal continuous worker is started with `dc4 up -d --no-deps aws-worker` and stopped with `dc4 stop aws-worker`. Stop it before running a bounded replay test, so two consumers do not race. Do not run `down --volumes` against the main project.

Replay publishing is an **operator-only** action with explicit credentials allowed to send to this test queue. The worker requires only receive/delete/change-visibility access. If no operator profile is available, skip publishing, run the local duplicate tests below, and report live replay pending.

```sh
dc4 stop aws-worker
export AWS_OPERATOR_PROFILE=your-test-operator-profile
dc4 run --rm --no-deps aws-replay-operator
dc4 run --rm --no-deps aws-worker python -m backend.worker.queue \
  --max-messages 6 --idle-polls 2 --wait-seconds 5
dc4 run --rm --no-deps aws-worker python -m evals.m4a_acceptance
dc4 up -d --no-deps aws-worker
```

For a fresh database with no pending original S3 notifications, the operator command republishes all six restored manifest references. With a completed test database it verifies replay. It does not copy or modify S3 objects, configure notifications, alter IAM, purge a queue or drain the DLQ.

```sh
dc4 run --rm --no-deps aws-worker python -m unittest -v \
  evals.test_aws_ingestion evals.test_m1_import evals.test_m3 \
  evals.test_settings evals.test_chat_names evals.test_report_calendar
```

Measured Milestone 4A results and message-level evidence are in `docs/milestone-4a/`. The live first import used real Kev: six batches, 63,000 events, nine unique templates, nine calls, plus one acknowledged S3 test message. Replaying all six added zero events and zero calls. Each template shares exactly one assessment across two distinct batches. The earlier replay was published using the `ia-logs` profile before operator separation was requested; no worker policy was changed. Local-file import/replay was also checked against a disposable database using the deterministic test scorer. SES sending and EKS deployment await approval.

### Authorized SES smoke test

The one authorized live digest was accepted on December 5, 2026 in us-east-1, with the verified Gmail address as both sender and sole recipient. It came from normal alert evaluation of Apache AH01102 under a temporary always-eligible override in the existing isolated M4A database. No log priorities or events changed. The test restored the original recipient/rule/sender settings and left `EMAIL_DELIVERY_MODE=capture`. The sent delivery audit record remains in `ia-logs-m4a-test_sqlite`; details and SES message ID are in `docs/ses-smoke/delivery-record.json`.

`backend.worker.ses_smoke` is an explicit one-digest command, not a production dispatcher. It refuses previously attempted digests and makes one SDK attempt. A reserved/uncertain attempt is never automatically retried or captured. Do not rerun the live test to check receipt. SES acceptance does not prove Gmail receipt; confirm in the inbox. EKS deployment remains unapproved.

Tests (recording sender, no live email):

```sh
dc4 run --rm --no-deps aws-worker python -m unittest -v evals.test_ses_smoke
```

### Readable incident email previews

New digests use the approved navy header and bundled IA-Logs logo, a priority-colored top border and right-aligned priority/provisional badge, factual summaries, two-column source metadata, UTC first/last observed times, separate qualifying alert window/count, dark wrapping templates and existing scoped dashboard/chat links. Both HTML and plain text use the same snapshotted facts. Set `DASHBOARD_BASE_URL` to enable the existing incident-investigation link. Schema migration 5 is additive and retains historical queued/sent content.

The worker reuses the deployment chat URL/model/token and the saved approved endpoint key. The light-blue Where to look first panel shows up to three LLM-assisted, evidence-derived diagnostics in selected usefulness order and at most two separate read-only command boxes; they cannot change priority or triggering facts. Preparation has a hard five-second total deadline per digest. Unavailable, oversized, invalid, truncated or timed-out model responses yield a complete fact-only email. Commands are derived from candidate IDs and known reporting-source metadata, not from model-supplied command text. Verify the current kubectl context targets the recorded cluster before running them. Prepared alternatives are persisted and reused on retry. Capture remains the default and no periodic SES sender is enabled.

Review `docs/email-layout/single.html`, `multi.html` and their `.txt` alternatives. `missing-metrics.html` simulates a snapshot without a recorded matching count; the metrics strip is omitted. `single-no-images.html` removes the logo to check text-only readability. `timeout.html`/`.txt` show a forced timeout fallback. These use synthetic P1 assessment fixtures and `ops@example.test` in disposable databases; they do not change the active database, rules, recipients or scoring. The preview command uses real local Gemma for check selection and records any fact-only timeout/unavailable fallback. No live email is sent:

```sh
docker compose -f deploy/compose/compose.yaml build init
mkdir -p docs/email-layout
docker run --rm \
  -e CHAT_BASE_URL=http://host.docker.internal:8081/v1 \
  -e CHAT_MODEL_ID=gemma-3-1b-it -e CHAT_CONTEXT_TOKENS=2048 \
  --mount "type=bind,source=$PWD/docs/email-layout,target=/results" \
  ia-logs-backend:m3 python -m evals.email_previews --output /results --live-llm

docker run --rm ia-logs-backend:m3 python -m unittest discover -v -s evals -p 'test_*.py'
python3 -m http.server 8767 --bind 127.0.0.1 --directory docs/email-layout
```

The preview command always injects a model timeout for the timeout artifact; the regression suite also kills an actual stalled child process after five seconds. SES multipart equality uses a recording client. Current implementation results are in `docs/email-layout/verification.md`. Review precedes a separately authorized sample send or EKS deployment. Apply migration 5 through the normal Compose init step before using the updated worker against an existing database; the preview command initializes only disposable databases.

### Approved investigation-chat default

New databases activate the approved SRE investigation instruction as a versioned SQLite chat prompt. Startup upgrades only missing, blank or retired built-in instructions; it preserves custom text and never rewrites old prompt records or conversations. Repeating startup adds no prompt versions when the active approved/custom text is unchanged. No schema migration is needed.

The existing Settings → Chat LLM → Default chat instructions textarea now edits the complete system instruction (up to 4,000 characters). Save, reload, and start a New chat to use the saved version. Existing chats retain the instruction they started with. Selected templates/events and Kubernetes metadata stay in the separate evidence block, with stored priority and provisional status.

Verification uses normal Settings and chat HTTP routes plus a recording OpenAI-compatible HTTP endpoint to inspect the exact outgoing system/evidence messages. It does not rely on the model following the wording.

```sh
docker compose -f deploy/compose/compose.yaml run --rm --no-deps worker \
  python -m unittest -v evals.test_investigation_prompt evals.test_settings evals.test_chat_names evals.test_m3
```

### Local Gemma chat completeness and scope

Ranked log patterns now shows 0/2, 1/2, or 2/2 selected; unchecked rows are disabled at two and the API rejects more than two or duplicate IDs with 422. Each turn supplies at most one representative event per pattern, with two patterns maximum. Existing chats remain readable and retain their prompts/messages/evidence; only outbound history is shortened.

The existing Gemma server has a 2048-token context. Chat now reserves 512 output tokens plus a 64-token margin. The adapter measures the applied llama.cpp chat template with /apply-template and /tokenize, removes outbound history first when needed, and refuses an oversized instruction/evidence combination instead of silently truncating it. CHAT_CONTEXT_TOKENS and CHAT_MAX_OUTPUT_TOKENS are deployment settings, not new LLM fields in Settings.

Assistant messages support basic Markdown with raw HTML disabled. Generation details show upstream finish reason, prompt/reply usage, requested reply budget and context. Length-limited replies have a visible cut-short warning. Additive migration 4 stores optional generation metadata; old messages have no inferred finish reason.

The local 1B Gemma still invented causes and resource names in free-form grounding pilots. For first-check requests and the known thin synthetic MySQL corruption sample, it now returns a constrained plan of allowed checks. The app renders that plan with recorded facts, exact read-only commands, synthetic provenance, unknown cause/impact and stored priority. This is intentionally different from the provider's raw JSON plan, retained in generation.rawContent for diagnosis. Other questions retain free-form Markdown; the approved instruction remains verbatim and editable.

Measured results and the rendered MySQL answer are in docs/chat-gemma/. The original 256-token cut-off was upstream finish_reason=length, with 863 prompt tokens. The current browser-verified response has finish_reason=stop, 724 prompt tokens and 44 generated plan tokens; its formatted Markdown is saved and rendered by the app. A forced 16-token test retains length status and shows truncation. No scoring, alert rules, recipients or email records changed.

```sh
docker compose -f deploy/compose/compose.yaml run --rm --no-deps worker \
  python -m unittest -v evals.test_chat_bounds evals.test_investigation_prompt \
  evals.test_settings evals.test_chat_names evals.test_m3
node evals/check_chat_render.mjs

# Real Gemma test; disposable SQLite clone, no main-history changes:
docker compose -f deploy/compose/compose.yaml run --rm --no-deps worker \
  python -m evals.gemma_chat_check
```

## Local scoring display and HAProxy pilot

The isolated review setup distinguishes **Unassessed · insufficient evidence** from assessed P4 and projects a source-validated local HAProxy investigation suggestion separately from Kev. It uses fresh LogSynth → local LogAn → normal Parquet import with real Kev, a fresh Compose SQLite volume and no AWS credentials. It does not deploy or change the main database or alerts.

From the repo root, use an unused port and a fresh project name:

```sh
PILOT_PROJECT="ia-logs-scoring-pilot-$(date -u +%Y%m%d%H%M%S)" \
PILOT_PORT=3104 scripts/run_local_scoring_pilot.sh
```

See [the measured pilot results and review commands](docs/milestone-4b/local-scoring-pilot-2026-12-10.md). Raw generated data, temporary credentials and run evidence stay under ignored `.local-scoring-pilot/`.

## Seven-service local scoring evaluation

Compare captured current Kev input/questions (A), cleaner evidence/current questions (B), and cleaner evidence/observable questions (C) using frozen development/held-out labels. The optional MySQL rule is independently source checked and remains a local advisory suggestion alongside HAProxy; no active scoring or email policy changes.

```sh
PILOT_SUITE=seven-service \
PILOT_PROJECT="ia-logs-seven-$(date -u +%Y%m%d%H%M%S)" \
PILOT_PORT=3106 scripts/run_local_scoring_pilot.sh
```

[Measured A/B/C results, per-case table and reproduction commands](docs/milestone-4b/seven-service-evaluation-2026-12-11/report.md). Requires the cached local images from 4B preparation, no AWS credentials or EKS. Uses its own fresh Compose volume and generated LogSynth/LogAn archive.


## Current local candidate: final-priority-v2

The latest isolated candidate uses four final dashboard priorities (P1–P4), with P4 as the last fallback for missing or insufficient evidence. Internal reasons stay in local diagnostics. P1–P3 criteria and source checks are unchanged; the main database and EKS policy are not switched by these experiments. The earlier scoring-pilot reports above describe historical stages.

- [Four-priority verification and exact rerun commands](docs/milestone-4b/four-priority-fallback-2026-12-11/report.md): 43 scenarios, 116 events, P1=12/P2=37/P3=9/P4=58; replay and capture checks.
- [Branded incident email verification](docs/milestone-4b/email-candidate-v2-2026-12-11/report.md): one fresh captured P1 email, zero duplicate replay emails, and zero P4 emails.
- [Saved email image for documentation](docs/milestone-4b/email-candidate-v2-2026-12-11/incident-email-preview.jpg).

Use a fresh isolated project and available port, from the repository root:

```sh
PILOT_SUITE=final-policy PILOT_PROJECT="ia-logs-final-$(date -u +%Y%m%d%H%M%S)" \
PILOT_PORT=3112 bash scripts/run_local_scoring_pilot.sh

PILOT_PROJECT="ia-logs-email-$(date -u +%Y%m%d%H%M%S)" \
PILOT_PORT=3113 bash scripts/run_candidate_email_smoke.sh
```

Cached local images are required; these tests do not require AWS credentials. Private databases, credentials, local run folders, Terraform state and generated deployment bindings remain Git-ignored.
