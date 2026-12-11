"""Installer-only first-account setup for the local release profile."""
import argparse
from contextlib import closing
from getpass import getpass
from hmac import compare_digest
import os
from pathlib import Path
import sys

from backend.adapters.database import connect, passwords, transaction


def require_pending(db):
    if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        raise ValueError("Initial setup is already complete.")


def redeem(db, path, token, password):
    with transaction(db, write=True):
        require_pending(db)
        expected = path.read_text().strip()
        if not expected or not compare_digest(expected.encode(), token.encode()):
            raise ValueError("Invalid setup token.")
        if not 8 <= len(password) <= 1024 or password == token:
            raise ValueError("Choose a different password of 8–1024 characters.")
        db.execute(
            "INSERT INTO users(username,password_hash,must_change_password) VALUES ('admin',?,0)",
            (passwords.hash(password),),
        )
    try:
        path.unlink(missing_ok=True)
    except OSError:
        print("Setup completed. The consumed token file could not be removed.", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("show-token", "set-password"))
    args = parser.parse_args()
    filename = os.environ.get("IA_LOGS_LOCAL_SETUP_FILE", "")
    if os.environ.get("IA_LOGS_PROFILE") != "local" or not Path(filename).is_absolute():
        parser.exit(1, "Local setup is unavailable.\n")
    # Require an interactive terminal so neither secrets nor password input
    # go through Compose logs, command arguments or shell history.
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.exit(1, "Use a private interactive terminal.\n")
    path = Path(filename)
    try:
        with closing(connect()) as db:
            require_pending(db)
            if args.action == "show-token":
                with transaction(db):
                    require_pending(db)
                    print(path.read_text().strip())
            else:
                token = getpass("Setup token: ")
                password = getpass("New admin password: ")
                if password != getpass("Confirm new password: "):
                    raise ValueError("Passwords do not match.")
                redeem(db, path, token, password)
                print("Admin setup complete.")
    except (ValueError, OSError) as error:
        parser.exit(1, (str(error) if isinstance(error, ValueError) else "Setup token is unavailable.") + "\n")


if __name__ == "__main__":
    main()
