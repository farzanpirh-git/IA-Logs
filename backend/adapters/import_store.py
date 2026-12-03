from dataclasses import astuple
import json

from backend.adapters.database import transaction


class SQLiteImportStore:
    def __init__(self, db):
        self.db = db

    def transaction(self):
        return transaction(self.db, write=True)

    def checkpoint(self, manifest):
        row = self.db.execute("SELECT status FROM log_batches WHERE manifest_bucket=? AND manifest_key=?",
                              (manifest.bucket, manifest.key)).fetchone()
        return row[0] if row else None

    def claimed(self, manifest):
        sql = "SELECT 1 FROM batch_inputs WHERE raw_bucket=? AND raw_key=? AND object_revision=?"
        return sum(self.db.execute(sql, item).fetchone() is not None for item in manifest.inputs)

    def record(self, manifest, status, count):
        source = astuple(manifest.source)
        self.db.execute("""INSERT INTO log_sources(service,log_stream,cluster,namespace,node,pod,container)
                           VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""", source)
        source_id, = self.db.execute("""SELECT id FROM log_sources WHERE
            (service,log_stream,cluster,namespace,node,pod,container)=(?,?,?,?,?,?,?)""", source).fetchone()
        return self.db.execute("""INSERT INTO log_batches
            (source_id,run_name,producer_batch_id,manifest_bucket,manifest_key,status,entry_count)
            VALUES (?,?,?,?,?,?,?)""", (source_id, manifest.run, manifest.producer_id, manifest.bucket,
                                        manifest.key, status, count)).lastrowid

    def assessment(self, source, pattern, scorer):
        key = (source.service, source.log_stream, pattern)
        self.db.execute("""INSERT INTO log_groups(service,log_stream,normalized_pattern)
                           VALUES (?,?,?) ON CONFLICT DO NOTHING""", key)
        group, = self.db.execute("""SELECT id FROM log_groups WHERE
            (service,log_stream,normalized_pattern)=(?,?,?)""", key).fetchone()
        scoring_set, questions = self.db.execute("""SELECT s.id,s.questions_json FROM app_settings c
            JOIN scoring_sets s ON s.id=c.active_scoring_set_id WHERE c.id=1""").fetchone()
        identity = (group, scoring_set, scorer.model_version)
        existing = self.db.execute("""SELECT id FROM assessments WHERE
            (group_id,scoring_set_id,model_version)=(?,?,?)""", identity).fetchone()
        if existing:
            return existing[0]
        priority, reason = scorer.score(*key, json.loads(questions))
        return self.db.execute("""INSERT INTO assessments(group_id,scoring_set_id,model_version,priority,reason)
            VALUES (?,?,?,?,?)""", (*identity, priority, reason)).lastrowid

    def save(self, batch_id, manifest, batch, assessments):
        self.db.executemany("INSERT INTO batch_inputs VALUES (?,?,?,?)",
                            ((batch_id, *item) for item in manifest.inputs))
        self.db.executemany("INSERT INTO batch_templates VALUES (?,?,?)",
                            ((batch_id, key, assessment) for key, assessment in assessments.items()))
        self.db.executemany("""INSERT INTO log_events
            (batch_id,logan_template_id,entry_id,event_time,file_source,original_text) VALUES (?,?,?,?,?,?)""",
                            ((batch_id, *entry) for entry in batch.events))
        self.db.execute("""INSERT INTO log_counts
            SELECT batch_id,logan_template_id,event_time/60*60,count(*) FROM log_events
            WHERE batch_id=? GROUP BY batch_id,logan_template_id,event_time/60""", (batch_id,))

    def totals(self):
        return dict(self.db.execute("""SELECT
            (SELECT count(*) FROM log_batches WHERE status='imported') batches,
            (SELECT count(*) FROM batch_inputs) raw_inputs,
            (SELECT count(*) FROM log_events) events,
            (SELECT coalesce(sum(occurrence_count),0) FROM log_counts) occurrences,
            (SELECT count(*) FROM assessments WHERE model_version='test-stub-v1') stub_assessments""").fetchone())
