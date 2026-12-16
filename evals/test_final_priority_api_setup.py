"""EVAL-RELEASE-SETUP: real setup CLI/API auth; no scoring or cloud changes."""
from contextlib import redirect_stdout,redirect_stderr
import io
import json
import os
from pathlib import Path
import secrets
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener,HTTPCookieProcessor
import http.cookiejar

from backend.adapters.database import initialize,connect
from backend.adapters.local_setup import main as setup_main
from backend.adapters.accounts import Accounts
from evals.check_final_priority_api import private_credentials,authenticate,validate_url,SetupError,NoLoginRedirects,main


class PrivateTerminal(io.StringIO):
 def isatty(self):return True


class CredentialTests(unittest.TestCase):
 def setUp(self):
  self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
  self.secret=secrets.token_urlsafe(32)
  self.path=self.root/'credentials.json'
  self.write(dict(username='admin',password=self.secret))
 def write(self,data):
  self.path.write_text(json.dumps(data));self.path.chmod(0o600)
 def test_explicit_private_file_is_read_only(self):
  before=self.path.read_bytes();user,password=private_credentials(self.path)
  self.assertTrue(user=='admin' and password==self.secret)
  self.assertTrue(before==self.path.read_bytes())
 def test_missing_public_symlink_nonregular_and_large_rejected(self):
  with self.assertRaises(SetupError):private_credentials(self.root/'missing')
  self.path.chmod(0o644)
  with self.assertRaises(SetupError):private_credentials(self.path)
  self.path.chmod(0o600);link=self.root/'link';link.symlink_to(self.path)
  with self.assertRaises(SetupError):private_credentials(link)
  with self.assertRaises(SetupError):private_credentials(self.root)
  self.path.write_text(' '*16385)
  with self.assertRaises(SetupError):private_credentials(self.path)
 def test_malformed_values_do_not_echo_contents(self):
  invalid=[None,[],{},dict(username='',password=self.secret),dict(username='admin',password=None),dict(username='admin',password=''),dict(username='u'*101,password=self.secret),dict(username='admin',password='x'*1025)]
  for data in invalid:
   self.write(data)
   with self.assertRaises(SetupError) as raised:private_credentials(self.path)
   self.assertFalse(self.secret in str(raised.exception))
  self.path.write_text(self.secret+' invalid JSON')
  with self.assertRaises(SetupError) as raised:private_credentials(self.path)
  self.assertFalse(self.secret in str(raised.exception))
 def test_no_implicit_archive_credential_or_default_login(self):
  (self.root/'access.json').write_text(json.dumps(dict(username='admin',password=self.secret)))
  output=io.StringIO()
  with patch('sys.argv',['eval','--archive',str(self.root),'--url','http://127.0.0.1:3000']),redirect_stderr(output),patch('evals.check_final_priority_api.build_opener') as opener:
   with self.assertRaises(SystemExit):main()
   opener.assert_not_called()
  self.assertIn('--credentials-file',output.getvalue());self.assertFalse(self.secret in output.getvalue())
 def test_urls_and_login_errors_are_safe(self):
  for url in ['http://127.0.0.1:3000/','http://[::1]:3000','http://preview.localhost:3000','https://example.test/app']:
   self.assertTrue(validate_url(url))
  for url in ['http://example.test','ftp://127.0.0.1','http://admin:'+self.secret+'@localhost','http://localhost?secret='+self.secret,'http://localhost/#fragment']:
   with self.assertRaises(SetupError) as raised:validate_url(url)
   self.assertFalse(self.secret in str(raised.exception))
  class Rejected:
   def open(inner,*args,**kwargs):raise HTTPError('http://localhost/'+self.secret,401,self.secret,{},io.BytesIO(self.secret.encode()))
  with self.assertRaises(SetupError) as raised:authenticate(Rejected(),'http://localhost','admin',self.secret,attempts=1)
  self.assertFalse(self.secret in str(raised.exception))
  self.assertIsNone(NoLoginRedirects().redirect_request(None,None,302,'',{},'http://other.test'))
 def test_pending_rotation_does_not_mutate_account(self):
  class Response(io.BytesIO):pass
  class Pending:
   def open(inner,*args,**kwargs):return Response(json.dumps(dict(account=dict(mustChangePassword=True),csrfToken=self.secret)).encode())
  with self.assertRaisesRegex(SetupError,'normal account flow'):authenticate(Pending(),'http://localhost','admin',self.secret,attempts=1)


class FreshReleaseSetupTests(unittest.TestCase):
 def test_cli_setup_then_api_login_and_initialized_reuse(self):
  import uvicorn
  root=Path(self.enterContext(tempfile.TemporaryDirectory()));token_file=root/'setup-token'
  self.enterContext(patch.dict(os.environ,SQLITE_PATH=str(root/'database.sqlite'),IA_LOGS_PROFILE='local',IA_LOGS_LOCAL_SETUP_FILE=str(token_file)))
  initialize();token=token_file.read_text().strip();password=secrets.token_urlsafe(32)
  credentials=root/'credentials.json';credentials.write_text(json.dumps(dict(username='admin',password=password)));credentials.chmod(0o600)
  output=PrivateTerminal();errors=io.StringIO()
  # Existing private-terminal CLI, including its real token redemption transaction.
  with patch('sys.argv',['setup','set-password']),patch('sys.stdin',PrivateTerminal()),redirect_stdout(output),redirect_stderr(errors),patch('backend.adapters.local_setup.getpass',side_effect=[token,password,password]):
   setup_main()
  self.assertFalse(token_file.exists());self.assertIn('Admin setup complete.',output.getvalue())
  self.assertFalse(any(s in output.getvalue()+errors.getvalue() for s in (token,password)))
  db=connect();self.addCleanup(db.close)
  self.assertIsNone(Accounts(db).login('admin','admin'));self.assertIsNone(Accounts(db).login('admin',token))
  before=[tuple(r) for r in db.execute('SELECT * FROM users')]
  sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  server=uvicorn.Server(uvicorn.Config('backend.api.main:app',host='127.0.0.1',port=port,log_level='critical',access_log=False,lifespan='off'))
  thread=threading.Thread(target=server.run,kwargs=dict(sockets=[sock]),daemon=True);thread.start()
  def stop():server.should_exit=True;thread.join(5);sock.close()
  self.addCleanup(stop)
  for _ in range(300):
   if server.started:break
   time.sleep(.01)
  self.assertTrue(server.started)
  private_before=credentials.read_bytes()
  for _ in range(2):
   user,secret=private_credentials(credentials)
   client=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()),NoLoginRedirects())
   quiet=io.StringIO()
   with redirect_stdout(quiet),redirect_stderr(quiet):session=authenticate(client,f'http://127.0.0.1:{port}',user,secret,attempts=1)
   self.assertTrue(session['account']['mustChangePassword'] is False)
   self.assertFalse(any(s in quiet.getvalue() for s in (token,password,session['csrfToken'])))
  self.assertTrue(private_before==credentials.read_bytes())
  self.assertTrue(before==[tuple(r) for r in db.execute('SELECT * FROM users')])
  self.assertFalse(token_file.exists())

if __name__=='__main__':unittest.main()
