from contextlib import contextmanager, closing
import os
from pathlib import Path
import sqlite3
from secrets import token_urlsafe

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
    profile = os.environ.get("IA_LOGS_PROFILE")
    if profile not in ("local", "eks"):
        raise RuntimeError("Bootstrap requires IA_LOGS_PROFILE=local or eks")
    bootstrap = "admin"
    if profile == "eks":
        filename = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD_FILE")
        bootstrap = (Path(filename).read_text().rstrip("\n") if filename
                     else os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", ""))
        if not 12 <= len(bootstrap) <= 1024 or bootstrap.lower() == "adminadminadmin":
            raise RuntimeError("EKS bootstrap requires a non-default private password of 12–1024 characters")
    with closing(connect()) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            db.executescript(SCHEMA.read_text())
            version = 1
        if version == 1:
            migration = Path(__file__).with_name("migrations") / "002_chat_prompt_kind.sql"
            db.executescript(migration.read_text())
            version = 2
        if version == 2:
            migration = Path(__file__).with_name("migrations") / "003_chat_title_custom.sql"
            db.executescript(migration.read_text())
            version = 3
        if version == 3:
            migration = Path(__file__).with_name("migrations") / "004_chat_generation.sql"
            db.executescript(migration.read_text())
            version = 4
        if version == 4:
            migration = Path(__file__).with_name("migrations") / "005_email_design.sql"
            db.executescript(migration.read_text())
        elif version != 5:
            raise ValueError(f"Unsupported schema version {version}")
        with transaction(db, write=True):
            fresh = not db.execute("SELECT 1 FROM users LIMIT 1").fetchone()
            if profile == "eks" and not fresh:
                from argon2.exceptions import VerifyMismatchError
                admin = db.execute("SELECT password_hash FROM users WHERE username='admin'").fetchone()
                if admin:
                    try:
                        passwords.verify(admin[0], "admin")
                    except VerifyMismatchError:
                        pass
                    else:
                        raise RuntimeError("Rotate the local default account before using this database on EKS")
            setup_file = os.environ.get("IA_LOGS_LOCAL_SETUP_FILE") if profile == "local" else None
            if fresh and setup_file:
                path = Path(setup_file)
                if not path.is_absolute():
                    raise ValueError("Local setup requires an absolute token path")
                if not path.exists():
                    temporary = path.with_suffix(".tmp")
                    temporary.unlink(missing_ok=True)
                    with open(temporary, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
                        out.write(token_urlsafe(32) + "\n")
                    temporary.replace(path)
            elif fresh:
                db.execute("INSERT INTO users(username,password_hash) VALUES ('admin',?)",
                           (passwords.hash(bootstrap),))
            from backend.adapters.settings import SQLiteSettings
            settings = SQLiteSettings(db)
            settings.initialize_questions()
            settings.initialize_chat_prompt()
            if profile == "eks" and fresh and os.environ.get("CHAT_BASE_URL") and os.environ.get("CHAT_MODEL_ID"):
                settings.save_endpoint("deployment-chat")


if __name__ == "__main__":
    initialize()
