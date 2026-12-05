"""Local capture dispatcher. One durable, atomically linked file per digest."""
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile

from backend.adapters.database import connect, transaction


def dispatch(db, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    sent = 0
    with transaction(db, write=True):
        rows = db.execute("""SELECT * FROM alert_emails WHERE status IN ('pending','failed')
            AND next_attempt_at <= unixepoch() ORDER BY id""").fetchall()
        for row in rows:
            target = directory / f"digest-{row['id']}.json"
            message = dict(id=str(row["id"]), recipients=json.loads(row["recipient_snapshot_json"]),
                           subject=row["subject"], body=row["body"])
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
    if os.environ.get("IA_LOGS_PROFILE") != "local":
        raise RuntimeError("This dispatcher captures local messages only")
    with closing(connect()) as db:
        print(json.dumps(dict(captured=dispatch(db, os.environ["CAPTURE_DIR"]))))
