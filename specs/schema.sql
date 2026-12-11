-- IA-Logs v1 initial migration.
-- Apply once to a new database. Enable foreign_keys on every app connection.
-- Timestamps are Unix seconds in UTC. Historical assessments are immutable.
-- Seed the admin, prompt, and questions at application bootstrap.
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
BEGIN IMMEDIATE;

CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    email TEXT,
    password_hash TEXT NOT NULL,
    must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1)),
    created_at INTEGER NOT NULL DEFAULT (unixepoch()),
    updated_at INTEGER NOT NULL DEFAULT (unixepoch())
) STRICT;

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL DEFAULT (unixepoch()),
    expires_at INTEGER NOT NULL CHECK (expires_at > created_at)
) STRICT;

CREATE TABLE chat_prompts (
    id INTEGER PRIMARY KEY,
    version INTEGER NOT NULL UNIQUE CHECK (version > 0),
    instructions TEXT NOT NULL,
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
) STRICT;

CREATE TABLE scoring_sets (
    id INTEGER PRIMARY KEY,
    version INTEGER NOT NULL UNIQUE CHECK (version > 0),
    questions_json TEXT NOT NULL CHECK (
        CASE WHEN json_valid(questions_json)
             THEN json_type(questions_json) = 'array' AND json_array_length(questions_json) > 0
             ELSE 0 END
    ),
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
) STRICT;

CREATE TABLE app_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    raw_retention_days INTEGER DEFAULT 30 CHECK (raw_retention_days > 0),
    parquet_retention_days INTEGER DEFAULT 30 CHECK (parquet_retention_days > 0),
    sqlite_retention_days INTEGER DEFAULT 30 CHECK (sqlite_retention_days > 0),
    ses_region TEXT,
    ses_sender TEXT,
    llm_endpoint_key TEXT,
    default_alert_threshold INTEGER NOT NULL DEFAULT 5 CHECK (default_alert_threshold > 0),
    default_alert_window_minutes INTEGER NOT NULL DEFAULT 5 CHECK (default_alert_window_minutes > 0),
    active_chat_prompt_id INTEGER REFERENCES chat_prompts(id),
    active_scoring_set_id INTEGER REFERENCES scoring_sets(id),
    updated_at INTEGER NOT NULL DEFAULT (unixepoch())
) STRICT;

-- Resolve the endpoint key to its approved base URL, model ID, and optional secret in deployment config.
-- A NULL retention period disables expiry for that store.
INSERT INTO app_settings (id) VALUES (1);

CREATE TABLE log_sources (
    id INTEGER PRIMARY KEY,
    service TEXT NOT NULL,
    log_stream TEXT NOT NULL,
    cluster TEXT NOT NULL,
    namespace TEXT NOT NULL,
    node TEXT NOT NULL,
    pod TEXT NOT NULL,
    container TEXT NOT NULL,
    UNIQUE (service, log_stream, cluster, namespace, node, pod, container)
) STRICT;

CREATE TABLE log_groups (
    id INTEGER PRIMARY KEY,
    service TEXT NOT NULL,
    log_stream TEXT NOT NULL,
    normalized_pattern TEXT NOT NULL,
    created_at INTEGER NOT NULL DEFAULT (unixepoch()),
    UNIQUE (service, log_stream, normalized_pattern)
) STRICT;

CREATE TABLE assessments (
    id INTEGER PRIMARY KEY,
    group_id INTEGER NOT NULL REFERENCES log_groups(id),
    scoring_set_id INTEGER NOT NULL REFERENCES scoring_sets(id),
    model_version TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    score REAL,
    confidence REAL CHECK (confidence BETWEEN 0 AND 1),
    reason TEXT,
    assessed_at INTEGER NOT NULL DEFAULT (unixepoch()),
    UNIQUE (group_id, scoring_set_id, model_version)
) STRICT;

CREATE TABLE log_batches (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES log_sources(id),
    run_name TEXT NOT NULL,
    producer_batch_id TEXT NOT NULL,
    manifest_bucket TEXT NOT NULL,
    manifest_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('imported', 'skipped', 'held')),
    status_reason TEXT,
    entry_count INTEGER NOT NULL DEFAULT 0 CHECK (entry_count >= 0),
    recorded_at INTEGER NOT NULL DEFAULT (unixepoch()),
    UNIQUE (manifest_bucket, manifest_key),
    CHECK (status = 'imported' OR entry_count = 0)
) STRICT;

-- Only accepted imports claim inputs. Keep claims when log samples expire.
-- Store version:<id>, etag:<etag>, or immutable-key for an explicitly immutable source.
CREATE TABLE batch_inputs (
    batch_id INTEGER NOT NULL REFERENCES log_batches(id),
    raw_bucket TEXT NOT NULL,
    raw_key TEXT NOT NULL,
    object_revision TEXT NOT NULL,
    PRIMARY KEY (raw_bucket, raw_key, object_revision)
) STRICT;

-- Preserve the local Parquet template ID so details can be looked up in that batch.
CREATE TABLE batch_templates (
    batch_id INTEGER NOT NULL REFERENCES log_batches(id),
    logan_template_id INTEGER NOT NULL,
    assessment_id INTEGER NOT NULL REFERENCES assessments(id),
    PRIMARY KEY (batch_id, logan_template_id)
) STRICT;

-- Dashboard rollups use minute-aligned UTC bounds: inclusive start, exclusive end.
CREATE TABLE log_counts (
    batch_id INTEGER NOT NULL,
    logan_template_id INTEGER NOT NULL,
    event_minute INTEGER NOT NULL CHECK (event_minute >= 0 AND event_minute % 60 = 0),
    occurrence_count INTEGER NOT NULL CHECK (occurrence_count > 0),
    PRIMARY KEY (batch_id, logan_template_id, event_minute),
    FOREIGN KEY (batch_id, logan_template_id)
        REFERENCES batch_templates(batch_id, logan_template_id)
) STRICT;

CREATE TABLE log_events (
    id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL,
    logan_template_id INTEGER NOT NULL,
    entry_id INTEGER NOT NULL CHECK (entry_id >= 0),
    event_time INTEGER NOT NULL CHECK (event_time >= 0),
    file_source TEXT,
    original_text TEXT NOT NULL,
    UNIQUE (batch_id, entry_id),
    FOREIGN KEY (batch_id, logan_template_id)
        REFERENCES batch_templates(batch_id, logan_template_id)
) STRICT;

CREATE TABLE alert_rules (
    group_id INTEGER PRIMARY KEY REFERENCES log_groups(id),
    policy TEXT NOT NULL CHECK (policy IN ('always_eligible', 'muted')),
    threshold INTEGER CHECK (threshold > 0),
    window_minutes INTEGER CHECK (window_minutes > 0),
    updated_at INTEGER NOT NULL DEFAULT (unixepoch()),
    CHECK (policy <> 'muted' OR (threshold IS NULL AND window_minutes IS NULL))
) STRICT;

-- The absence of an override uses the default P1 rule in app_settings.
CREATE TABLE alert_recipients (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
) STRICT;

CREATE TABLE incidents (
    id INTEGER PRIMARY KEY,
    group_id INTEGER NOT NULL REFERENCES log_groups(id),
    cluster TEXT NOT NULL,
    namespace TEXT NOT NULL,
    opened_at INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL CHECK (last_seen_at >= opened_at),
    resolved_at INTEGER CHECK (resolved_at >= opened_at),
    resolved_by INTEGER REFERENCES users(id),
    root_cause TEXT,
    resolution TEXT,
    CHECK ((resolved_at IS NULL) = (resolved_by IS NULL))
) STRICT;

CREATE TABLE alert_emails (
    id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL UNIQUE REFERENCES log_batches(id),
    recipient_snapshot_json TEXT NOT NULL CHECK (
        CASE WHEN json_valid(recipient_snapshot_json)
             THEN json_type(recipient_snapshot_json) = 'array' AND json_array_length(recipient_snapshot_json) > 0
             ELSE 0 END
    ),
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'failed')),
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at INTEGER NOT NULL DEFAULT (unixepoch()),
    last_error TEXT,
    provider_message_id TEXT,
    sent_at INTEGER,
    created_at INTEGER NOT NULL DEFAULT (unixepoch()),
    CHECK ((status = 'sent') = (sent_at IS NOT NULL))
) STRICT;

CREATE TABLE alert_email_incidents (
    email_id INTEGER NOT NULL REFERENCES alert_emails(id),
    incident_id INTEGER NOT NULL UNIQUE REFERENCES incidents(id),
    PRIMARY KEY (email_id, incident_id)
) STRICT;

-- Store the dashboard's validated filters at chat creation. Time bounds and
-- explicitly selected templates are recorded separately. An empty object is unscoped.
CREATE TABLE chat_threads (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    incident_id INTEGER REFERENCES incidents(id),
    prompt_id INTEGER NOT NULL REFERENCES chat_prompts(id),
    title TEXT NOT NULL,
    from_time INTEGER,
    to_time INTEGER,
    scope_filters_json TEXT NOT NULL DEFAULT '{}' CHECK (
        CASE WHEN json_valid(scope_filters_json)
             THEN json_type(scope_filters_json) = 'object'
             ELSE 0 END
    ),
    created_at INTEGER NOT NULL DEFAULT (unixepoch()),
    CHECK (from_time IS NULL OR to_time IS NULL OR from_time < to_time)
) STRICT;

CREATE TABLE chat_thread_groups (
    thread_id INTEGER NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
    group_id INTEGER NOT NULL REFERENCES log_groups(id),
    PRIMARY KEY (thread_id, group_id)
) STRICT;

CREATE TABLE chat_messages (
    id INTEGER PRIMARY KEY,
    thread_id INTEGER NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
) STRICT;

CREATE TABLE chat_evidence (
    message_id INTEGER NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    event_id INTEGER NOT NULL REFERENCES log_events(id) ON DELETE CASCADE,
    PRIMARY KEY (message_id, event_id)
) STRICT;

CREATE UNIQUE INDEX one_open_incident_per_scope
    ON incidents (group_id, cluster, namespace) WHERE resolved_at IS NULL;
CREATE INDEX sessions_by_user ON sessions (user_id);
CREATE INDEX sessions_by_expiry ON sessions (expires_at);
CREATE INDEX sources_by_kubernetes_scope ON log_sources (cluster, namespace, node, pod, container);
CREATE INDEX batches_by_source ON log_batches (source_id, recorded_at);
CREATE INDEX batch_inputs_by_batch ON batch_inputs (batch_id);
CREATE INDEX batch_templates_by_assessment ON batch_templates (assessment_id);
CREATE INDEX counts_by_event_minute ON log_counts (event_minute);
CREATE INDEX events_by_event_time ON log_events (event_time);
CREATE INDEX events_by_batch_template ON log_events (batch_id, logan_template_id, event_time);
CREATE INDEX pending_email_by_due_time ON alert_emails (next_attempt_at) WHERE status = 'pending';
CREATE INDEX chat_threads_by_incident ON chat_threads (incident_id);
CREATE INDEX chat_threads_by_user ON chat_threads (user_id, created_at);
CREATE INDEX chat_groups_by_template ON chat_thread_groups (group_id);
CREATE INDEX messages_by_thread ON chat_messages (thread_id, id);
CREATE INDEX evidence_by_event ON chat_evidence (event_id);

PRAGMA user_version = 1;
COMMIT;

-- Forward migration 005 adds nullable alert_emails facts_json (qualification snapshot),
-- html_body and enrichment_json. Historical subject/body and delivery rows are retained.

-- Optional local final-priority experiment (not installed by this schema):
-- backend/adapters/candidate_scoring.py::SCHEMA defines candidate_observation_sets,
-- candidate_observations, candidate_event_observations and candidate_final.
-- Exact columns/keys/units/retry compatibility: specs/layers.md, Candidate
-- observation / live-priority boundary. No active assessment or settings migration.
