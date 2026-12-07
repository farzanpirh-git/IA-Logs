from contextlib import closing
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request

from backend.adapters.accounts import Accounts
from backend.adapters.chat_store import SQLiteChat
from backend.adapters.database import connect, initialize, transaction
from backend.adapters.import_store import SQLiteImportStore
from backend.adapters.kev import KevScorer, QUESTIONS
from backend.adapters.settings import SQLiteSettings
from backend.adapters.test_scorer import DeterministicScorer
from backend.api.sessions import csrf
from backend.api.workspace import ChatInstructions, ScoringQuestions, set_chat_instructions, set_questions
from backend.application.chat import DEFAULT_PROMPT, conversation_messages
from backend.application.import_batch import Batch, Manifest, import_batch
from backend.application.reports import Report
from backend.domain.logs import Source
from backend.domain.scoring_questions import BOOTSTRAP_QUESTION, default_definitions


class SettingsCases(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", IA_LOGS_PROFILE="local", SQLITE_PATH=str(root/"db")))
        initialize()
        self.db = self.enterContext(closing(connect()))
        self.store = SQLiteSettings(self.db)
        self.db.execute("UPDATE users SET must_change_password=0")
        token, _ = Accounts(self.db).issue(1)
        self.request = Request({"type":"http","headers":[
            (b"cookie", f"ia_session={token}".encode()), (b"x-csrf-token",csrf(token).encode())]})
        self.source = Source("fixture","stderr","prod","api","node","pod","container")
        self.scorer = DeterministicScorer()
        self.manifest = Manifest("test","m1","run","m1",self.source,(("test","A","etag:1"),))
        self.batch = Batch({i:f"approved pattern {i}" for i in range(9)},
                           [(i,i,60,None,f"event {i}") for i in range(9)])
        import_batch(self.manifest,lambda:self.batch,SQLiteImportStore(self.db),self.scorer)
        self.original = self.assessments()

    def assessments(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM assessments ORDER BY id")]

    def test_placeholder_upgrade_keeps_nine_assessments(self):
        old = self.db.execute("""INSERT INTO scoring_sets(version,questions_json)
            SELECT max(version)+1,? FROM scoring_sets""", (json.dumps([BOOTSTRAP_QUESTION]),)).lastrowid
        self.db.execute("UPDATE app_settings SET active_scoring_set_id=?", (old,))
        initialize()
        current = self.store.questions()
        self.assertEqual(current["definitions"], default_definitions())
        self.assertNotEqual(current["id"], str(old))
        self.assertEqual(json.loads(self.db.execute("SELECT questions_json FROM scoring_sets WHERE id=?", (old,)).fetchone()[0]),
                         [BOOTSTRAP_QUESTION])
        self.assertEqual(self.assessments(),self.original)
        self.assertEqual(self.scorer.calls,9)

    def test_valid_legacy_custom_set_is_preserved(self):
        custom = ["Custom data question?", "Custom availability question?"]
        identifier = self.db.execute("""INSERT INTO scoring_sets(version,questions_json)
            SELECT max(version)+1,? FROM scoring_sets""", (json.dumps(custom),)).lastrowid
        self.db.execute("UPDATE app_settings SET active_scoring_set_id=?", (identifier,))
        initialize()
        current = self.store.questions()
        self.assertEqual(current["id"],str(identifier))
        self.assertEqual(current["questions"],custom)
        self.assertEqual([q["weight"] for q in current["definitions"]],[50,50])
        self.assertEqual(self.assessments(),self.original)

    def test_edit_versions_wording_and_preserves_identity_and_weights(self):
        before = self.store.questions()
        wording = list(before["questions"])
        wording[0] = "Does this log explicitly report data loss or corruption?"
        saved = set_questions(self.request,ScoringQuestions(questions=wording))
        self.assertGreater(saved["version"],before["version"])
        self.assertEqual([(q["id"],q["weight"]) for q in before["definitions"]],
                         [(q["id"],q["weight"]) for q in saved["definitions"]])
        self.assertEqual(set_questions(self.request,ScoringQuestions(questions=wording)),saved)
        with closing(connect()) as reopened:
            self.assertEqual(SQLiteSettings(reopened).questions(), saved)
        for invalid in (wording[:-1],[""]+wording[1:]):
            with self.assertRaises(HTTPException) as error:
                set_questions(self.request,ScoringQuestions(questions=invalid))
            self.assertEqual(error.exception.status_code,422)
        self.assertEqual(self.assessments(),self.original)
        self.assertEqual(self.scorer.calls,9)
        captured = []
        class RecordingScorer(DeterministicScorer):
            def score(self, service, stream, pattern, questions, weights=None):
                captured.append((questions,weights))
                return super().score(service,stream,pattern,questions,weights)
        fresh = Manifest("test","m2","run","m2",self.source,(("test","B","etag:1"),))
        import_batch(fresh,lambda:Batch({0:"fresh pattern"},[(0,0,61,None,"fresh")]),
                     SQLiteImportStore(self.db),RecordingScorer())
        self.assertEqual(captured,[(wording,[w for _,w,_ in QUESTIONS])])
        self.assertEqual(self.assessments()[:9],self.original)

    def test_edited_kev_wording_keeps_original_weighted_result(self):
        class Known:
            def assess(self,state,questions):
                return {i:dict(none=0.,minor=0.,moderate=0.,significant=0.,severe=1.,unknown=0.)
                        if i==0 else dict(none=1.,minor=0.,moderate=0.,significant=0.,severe=0.,unknown=0.)
                        for i in range(len(questions))}
        scorer = KevScorer()
        scorer.model = Known()
        original = [q for _,_,q in QUESTIONS]
        edited = ["Edited first wording"]+original[1:]
        weights = [w for _,w,_ in QUESTIONS]
        self.assertEqual(scorer.score("s","stderr","pattern",original),
                         scorer.score("s","stderr","pattern",edited,weights))
        self.assertEqual(scorer.score("s","stderr","pattern",edited,weights).score,20)

    def test_prompt_save_and_thread_snapshot(self):
        chats = SQLiteChat(self.db)
        scope = dict(kind="dashboard",report={"from":"1970-01-01T00:00:00Z","to":"1970-01-01T00:02:00Z"},templateIds=[])
        report = Report(0,120,{},1,25)
        with transaction(self.db,write=True):
            old = chats.create(1,scope,report,[])
        first = set_chat_instructions(self.request,ChatInstructions(instructions="Use concise operational language."))
        self.assertEqual(set_chat_instructions(self.request,ChatInstructions(instructions=first["instructions"])),first)
        with closing(connect()) as reopened:
            self.assertEqual(SQLiteSettings(reopened).chat_prompt(),first)
        with transaction(self.db,write=True):
            new = chats.create(1,scope,report,[])
        self.assertEqual(first["instructions"],new["prompt"]["instructions"])
        self.assertIn(first["instructions"],new["prompt"]["instructions"])
        self.assertEqual(chats.thread(old["id"],1),old)
        self.assertEqual(conversation_messages(new["prompt"]["instructions"],"[]",[],"hello")[0]["content"],
                         new["prompt"]["instructions"])
        set_chat_instructions(self.request,ChatInstructions(instructions="Different wording."))
        self.assertEqual(chats.thread(new["id"],1),new)
        set_chat_instructions(self.request,ChatInstructions(instructions=""))
        with transaction(self.db,write=True):
            cleared = chats.create(1,scope,report,[])
        self.assertEqual(cleared["prompt"]["instructions"],DEFAULT_PROMPT)
        same_as_app = set_chat_instructions(self.request,ChatInstructions(instructions=DEFAULT_PROMPT))
        self.assertEqual(same_as_app["instructions"],DEFAULT_PROMPT)
        from backend.application.investigation_prompt import MAX_CHAT_INSTRUCTIONS
        self.assertLessEqual(len(DEFAULT_PROMPT),MAX_CHAT_INSTRUCTIONS)
        self.assertEqual(conversation_messages("x"*MAX_CHAT_INSTRUCTIONS,"[]",[],"hello")[0]["content"],
                         "x"*MAX_CHAT_INSTRUCTIONS)
        self.assertEqual(self.assessments(),self.original)
