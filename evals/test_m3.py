from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.adapters.database import connect, initialize, transaction
from backend.adapters.import_store import SQLiteImportStore
from backend.adapters.test_scorer import DeterministicScorer
from backend.application.import_batch import Batch, Manifest, import_batch
from backend.application.scoring import Assessment
from backend.domain.logs import Source
from backend.domain.alerts import peak_window
from backend.worker.dispatch import dispatch


class CriticalScorer(DeterministicScorer):
    def score(self, *args):
        self.calls += 1
        return Assessment("P1", "Synthetic critical fixture", 90, .8)


class Milestone3(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", IA_LOGS_PROFILE="local", SQLITE_PATH=str(self.root/"db")))
        initialize()
        self.db = self.enterContext(closing(connect()))
        self.store = SQLiteImportStore(self.db)
        self.scorer = CriticalScorer()
        self.manifest = Manifest("test", "m1", "run", "batch", Source("api", "stderr", "prod", "api", "n", "p", "c"),
                                 (("test", "A", "etag:1"),))
        self.batch = Batch({7:"critical fixture",8:"muted fixture"},
                           [(key, key*100+i, 60+i, None, "fixture") for key in (7,8) for i in range(5)])

    def test_alert_queue_capture_and_repeat(self):
        with transaction(self.db, write=True):
            for pattern in self.batch.patterns.values():
                self.db.execute("INSERT INTO log_groups(service,log_stream,normalized_pattern) VALUES ('api','stderr',?)", (pattern,))
            self.db.execute("INSERT INTO alert_rules VALUES (2,'muted',NULL,NULL,unixepoch())")
            self.db.execute("INSERT INTO alert_recipients(email) VALUES ('ops@example.test')")
        import_batch(self.manifest, lambda:self.batch, self.store, self.scorer)
        self.assertEqual(self.db.execute("SELECT count(*) FROM incidents").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM alert_emails").fetchone()[0],1)
        replay = replace(self.manifest,key="m2",inputs=(("test","B","etag:1"),))
        import_batch(replay, lambda:self.batch, self.store, self.scorer)
        self.assertEqual(self.scorer.calls,2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM alert_emails").fetchone()[0],1)
        self.db.execute("DELETE FROM alert_recipients")
        self.assertEqual(dispatch(self.db,self.root/"capture"),1)
        self.assertEqual(dispatch(self.db,self.root/"capture"),0)
        files=list((self.root/"capture").glob("digest-*.json"))
        self.assertEqual(len(files),1)
        self.assertEqual(json.loads(files[0].read_text())["recipients"],["ops@example.test"])
        self.assertEqual(self.db.execute("SELECT status FROM alert_emails").fetchone()[0],"sent")

    def test_window_boundary(self):
        self.assertEqual(peak_window([0,60],1),1)
        self.assertEqual(peak_window([0,59],1),2)
        self.assertEqual(peak_window([60]*5,1),5)

    def test_inference_failure_commits_nothing(self):
        self.scorer.score = lambda *args: Assessment("P2","invalid confidence",40,1.2)
        with self.assertRaises(ValueError):
            import_batch(self.manifest,lambda:self.batch,self.store,self.scorer)
        self.assertEqual(self.store.totals()["batches"],0)
        self.assertEqual(self.store.totals()["events"],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM assessments").fetchone()[0],0)

    def test_malformed_logits(self):
        import numpy as np
        from backend.adapters.kev import Kev
        model = object.__new__(Kev)
        model.np = np
        model.ids = dict(state=1,question=2,option_start=3,option_end=4,decide=5)
        model.encode = lambda value:[6]
        class Broken:
            def run(self,*args):
                return [np.array([1,2])]
        model.session = Broken()
        with self.assertRaisesRegex(ValueError,"logits shape"):
            model.assess("fixture",["question"])

    def test_chat_failure_retry_and_owner(self):
        from fastapi import HTTPException
        from starlette.requests import Request
        from backend.adapters.accounts import Accounts
        from backend.api.sessions import csrf
        from backend.api.chat import Create, Message, create, get_thread, send

        import_batch(self.manifest, lambda:self.batch, self.store, self.scorer)
        self.db.execute("UPDATE users SET must_change_password=0")
        token, _ = Accounts(self.db).issue(1)
        request = Request({"type":"http","headers":[(b"cookie",f"ia_session={token}".encode()),
                                                   (b"x-csrf-token",csrf(token).encode())]})
        self.enterContext(patch.dict("os.environ", CHAT_BASE_URL="http://fixture:8080/v1", CHAT_MODEL_ID="fixture"))
        self.db.execute("UPDATE app_settings SET llm_endpoint_key='deployment-chat'")
        payload = Create.model_validate({"scope":{"kind":"dashboard","report":{
            "from":"1970-01-01T00:01:00Z","to":"1970-01-01T00:01:05Z","pod":"p"},
            "templateIds":["1"]}})
        thread = create(request,payload)["thread"]["id"]
        with patch("backend.api.chat.complete",side_effect=ValueError("Injected timeout")):
            with self.assertRaises(HTTPException) as error:
                send(request,thread,Message(content="What happened?"))
            self.assertEqual(error.exception.status_code,502)
        self.assertEqual(get_thread(request,thread)["messages"],[])
        with patch("backend.api.chat.complete",return_value="Observed fixture errors. Possible cause needs verification.") as model:
            turn=send(request,thread,Message(content="What happened?"))
            context=model.call_args.args[0][-1]["content"]
            self.assertIn('"templateId": "1"',context)
            self.assertNotIn('"templateId": "2"',context)
        self.assertTrue(turn["assistantMessage"]["evidence"])
        self.assertEqual(len(get_thread(request,thread)["messages"]),2)
        self.db.execute("""INSERT INTO users(username,password_hash,must_change_password)
            SELECT 'other',password_hash,0 FROM users WHERE id=1""")
        other,_=Accounts(self.db).issue(2)
        foreign=Request({"type":"http","headers":[(b"cookie",f"ia_session={other}".encode())]})
        with self.assertRaises(HTTPException) as error:
            get_thread(foreign,thread)
        self.assertEqual(error.exception.status_code,404)
