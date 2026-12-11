"""EKS-01 / M4B-IMAGES-HELM: bootstrap before serving, no cloud or live DB I/O."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.adapters.database import connect, initialize, passwords


class EKSBootstrap(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path=self.root/'db'
        self.env=self.enterContext(patch.dict('os.environ',IA_LOGS_PROFILE='eks',SQLITE_PATH=str(self.path),
            BOOTSTRAP_ADMIN_PASSWORD='',BOOTSTRAP_ADMIN_PASSWORD_FILE=''))

    def test_missing_and_default_rejected_before_database_creation(self):
        for value in ('','admin','adminadminadmin'):
            with patch.dict('os.environ',BOOTSTRAP_ADMIN_PASSWORD=value):
                with self.assertRaisesRegex(RuntimeError,'private password'):
                    initialize()
            self.assertFalse(self.path.exists())

    def test_fresh_login_rotation_and_restart_preserve_account_and_settings(self):
        secret='A-private-disposable-test-password'
        with patch.dict('os.environ',BOOTSTRAP_ADMIN_PASSWORD=secret,
                        CHAT_BASE_URL='http://ia-logs-gemma:8080/v1',CHAT_MODEL_ID='gemma-3-1b-it'):
            initialize()
            with closing(connect()) as db:
                row=dict(db.execute('SELECT * FROM users').fetchone())
                self.assertNotEqual(row['password_hash'],secret)
                self.assertTrue(passwords.verify(row['password_hash'],secret))
                self.assertEqual(row['must_change_password'],1)
                self.assertEqual(db.execute('SELECT llm_endpoint_key FROM app_settings').fetchone()[0],'deployment-chat')
                db.execute("UPDATE users SET username='operator',must_change_password=0")
                db.execute("UPDATE app_settings SET llm_endpoint_key=NULL")
                before=[tuple(r) for r in db.execute('SELECT * FROM users')]
            initialize()
            with closing(connect()) as db:
                self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM users')],before)
                self.assertIsNone(db.execute('SELECT llm_endpoint_key FROM app_settings').fetchone()[0])
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],5)

    def test_secret_file_and_normal_login_api(self):
        from fastapi import Response,HTTPException
        from starlette.requests import Request
        from backend.api.main import login,Login
        secret='A-disposable-file-secret-value'
        source=self.root/'bootstrap';source.write_text(secret+'\n')
        with patch.dict('os.environ',BOOTSTRAP_ADMIN_PASSWORD_FILE=str(source)):
            initialize()
        request=Request({'type':'http','scheme':'http','path':'/api/v1/auth/login','headers':[],'server':('test',8000)})
        response=Response()
        result=login(Login(username='admin',password=secret),request,response)
        self.assertTrue(result['account']['mustChangePassword'])
        self.assertIn('ia_session=',response.headers['set-cookie'])
        self.assertNotIn(secret,str(result))
        with self.assertRaises(HTTPException) as error:
            login(Login(username='admin',password='admin'),request,Response())
        self.assertEqual(error.exception.status_code,401)

    def test_local_default_preserved_but_cannot_move_unrotated_to_eks(self):
        with patch.dict('os.environ',IA_LOGS_PROFILE='local'):
            initialize()
        with closing(connect()) as db:
            row=dict(db.execute('SELECT * FROM users').fetchone())
            self.assertTrue(passwords.verify(row['password_hash'],'admin'))
        with patch.dict('os.environ',BOOTSTRAP_ADMIN_PASSWORD='A-private-disposable-test-password'):
            with self.assertRaisesRegex(RuntimeError,'Rotate the local default'):
                initialize()
        with closing(connect()) as db:
            self.assertEqual(dict(db.execute('SELECT * FROM users').fetchone()),row)
