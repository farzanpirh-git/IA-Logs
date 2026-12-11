from contextlib import closing
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend.adapters.accounts import Accounts
from backend.adapters.database import connect, initialize
from backend.adapters.local_setup import redeem


class LocalSetupTests(unittest.TestCase):
    def test_fresh_token_is_private_stable_and_single_use(self):
        with TemporaryDirectory() as folder:
            token_file = Path(folder) / "admin-token"
            environment = {
                "SQLITE_PATH": str(Path(folder) / "test.sqlite"),
                "IA_LOGS_PROFILE": "local",
                "IA_LOGS_LOCAL_SETUP_FILE": str(token_file),
            }
            with patch.dict(os.environ, environment):
                initialize()
                token = token_file.read_text().strip()
                self.assertEqual(stat.S_IMODE(token_file.stat().st_mode), 0o600)
                initialize()
                self.assertEqual(token_file.read_text().strip(), token)
                with closing(connect()) as db:
                    accounts = Accounts(db)
                    self.assertIsNone(accounts.login("admin", "admin"))
                    self.assertIsNone(accounts.login("admin", token))
                    with self.assertRaisesRegex(ValueError, "Invalid setup token"):
                        redeem(db, token_file, "invalid", "new-password")
                    with self.assertRaisesRegex(ValueError, "different password"):
                        redeem(db, token_file, token, token)
                    redeem(db, token_file, token, "new-password")
                    self.assertFalse(token_file.exists())
                    with self.assertRaisesRegex(ValueError, "already complete"):
                        redeem(db, token_file, token, "another-password")
                initialize()
                self.assertFalse(token_file.exists())
                with closing(connect()) as db:
                    accounts = Accounts(db)
                    self.assertIsNone(accounts.login("admin", token))
                    self.assertIsNone(accounts.login("admin", "another-password"))
                    _, session = accounts.login("admin", "new-password")
                    self.assertFalse(session["must_change_password"])

    def test_existing_account_does_not_get_a_setup_token(self):
        with TemporaryDirectory() as folder:
            token_file = Path(folder) / "admin-token"
            environment = {"SQLITE_PATH": str(Path(folder) / "test.sqlite"), "IA_LOGS_PROFILE": "local"}
            with patch.dict(os.environ, environment):
                os.environ.pop("IA_LOGS_LOCAL_SETUP_FILE", None)
                initialize()
                os.environ["IA_LOGS_LOCAL_SETUP_FILE"] = str(token_file)
                initialize()
                self.assertFalse(token_file.exists())
                with closing(connect()) as db:
                    with self.assertRaisesRegex(ValueError, "already complete"):
                        redeem(db, token_file, "unused-token", "another-password")
                    self.assertIsNotNone(Accounts(db).login("admin", "admin"))
