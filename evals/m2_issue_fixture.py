"""Explicit local test fixture. Use on a disposable, already-imported volume."""
from contextlib import closing
import os

from backend.adapters.database import connect, transaction


def seed():
    if os.environ.get("IA_LOGS_PROFILE") != "local":
        raise RuntimeError("Use this fixture with a local test volume")
    with closing(connect()) as db, transaction(db, write=True):
        row = db.execute("""SELECT a.group_id,s.cluster,s.namespace,min(e.event_time),max(e.event_time)
            FROM log_events e JOIN batch_templates t USING(batch_id,logan_template_id)
            JOIN assessments a ON a.id=t.assessment_id JOIN log_batches b ON b.id=e.batch_id
            JOIN log_sources s ON s.id=b.source_id WHERE s.service='apache'
            GROUP BY a.group_id,s.cluster,s.namespace ORDER BY a.group_id LIMIT 1""").fetchone()
        if not row:
            raise RuntimeError("Import the downloaded archive before loading the issue fixture")
        existing = db.execute("""SELECT id FROM incidents WHERE (group_id,cluster,namespace,opened_at)=(?,?,?,?)
                                 ORDER BY id LIMIT 1""", tuple(row)[:4]).fetchone()
        if existing:
            return existing["id"]
        return db.execute("""INSERT INTO incidents(group_id,cluster,namespace,opened_at,last_seen_at)
                             VALUES(?,?,?,?,?)""", tuple(row)).lastrowid


if __name__ == "__main__":
    print("Issue fixture ID", seed())
