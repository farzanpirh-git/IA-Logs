from contextlib import contextmanager, closing
import os
from pathlib import Path
import sqlite3

from argon2 import PasswordHasher

SCHEMA = Path(__file__).resolve().parents[2] / "specs/schema.sql"
passwords = PasswordHasher()


def connect():
    db = sqlite3.connect(os.environ["SQLITE_PATH"], timeout=30, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


@contextmanager
def transaction(db, write=False):
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize():
    if os.environ.get("IA_LOGS_PROFILE") != "local":
        raise RuntimeError("Local bootstrap requires IA_LOGS_PROFILE=local")
    with closing(connect()) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            db.executescript(SCHEMA.read_text())
        elif version != 1:
            raise ValueError(f"Unsupported schema version {version}")
        with transaction(db, write=True):
            if not db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                db.execute("INSERT INTO users(username,password_hash) VALUES ('admin',?)",
                           (passwords.hash("admin"),))
            db.execute("""INSERT OR IGNORE INTO scoring_sets(version,questions_json)
                          VALUES (1,'["What is the operational priority of this log pattern?"]')""")
            db.execute("""UPDATE app_settings SET active_scoring_set_id=(SELECT id FROM scoring_sets WHERE version=1)
                          WHERE active_scoring_set_id IS NULL""")


if __name__ == "__main__":
    initialize()
