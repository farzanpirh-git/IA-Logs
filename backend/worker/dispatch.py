"""Local capture dispatcher. One durable, atomically linked file per digest."""
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile

from backend.adapters.database import connect, transaction
from backend.adapters.email_payload import prepare


def dispatch(db, directory, checker=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    sent = 0
    rows = db.execute("""SELECT id FROM alert_emails WHERE status IN ('pending','failed')
        AND next_attempt_at <= unixepoch() ORDER BY id""").fetchall()
    for selected in rows:
        prepared = prepare(db,selected['id'],checker)
        with transaction(db, write=True):
            row = db.execute("""SELECT * FROM alert_emails WHERE id=? AND status IN ('pending','failed')
                AND next_attempt_at <= unixepoch()""",(selected['id'],)).fetchone()
            if row is None:
                continue
            target = directory / f"digest-{row['id']}.json"
            message = dict(id=str(row["id"]), recipients=json.loads(row["recipient_snapshot_json"]),**prepared)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as out:
                    temporary = Path(out.name)
                    json.dump(message, out)
                    out.flush()
                    os.fsync(out.fileno())
                try:
                    os.link(temporary, target)
                except FileExistsError:
                    if json.loads(target.read_text()) != message:
                        raise ValueError("Capture conflicts with queued digest")
                descriptor = os.open(directory, os.O_RDONLY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                db.execute("""UPDATE alert_emails SET status='sent',sent_at=unixepoch(),
                    attempt_count=attempt_count+1,last_error=NULL,provider_message_id=? WHERE id=?""", (target.name, row["id"]))
                sent += 1
            except (OSError, ValueError) as error:
                db.execute("""UPDATE alert_emails SET status='failed',attempt_count=attempt_count+1,last_error=?
                    WHERE id=?""", (str(error), row["id"]))
            finally:
                if temporary:
                    temporary.unlink(missing_ok=True)
    return sent


if __name__ == "__main__":
    if os.environ.get("IA_LOGS_PROFILE") not in ("local", "eks") or os.environ.get("EMAIL_DELIVERY_MODE", "capture") != "capture":
        raise RuntimeError("This dispatcher requires local capture delivery mode")
    with closing(connect()) as db:
        print(json.dumps(dict(captured=dispatch(db, os.environ["CAPTURE_DIR"]))))
