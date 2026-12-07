import json
import unittest
from unittest.mock import patch
from pydantic import ValidationError
from starlette.requests import Request

import evals.test_m3 as fixtures
from backend.adapters.accounts import Accounts
from backend.adapters.chat_connection import complete, completion_request
from backend.adapters.chat_store import SQLiteChat
from backend.adapters.database import transaction
from backend.api.chat import Create, create, get_thread, Message, send
from backend.api.sessions import csrf
from backend.application.chat import Completion, conversation_messages, DEFAULT_PROMPT
from backend.application.import_batch import import_batch
from backend.application.reports import Report


class ChatBounds(unittest.TestCase):
    def setUp(self):
        fixtures.Milestone3.setUp(self)
        self.batch.patterns[9]='third pattern'
        self.batch.events.append((9,900,60,None,'third'))
        import_batch(self.manifest,lambda:self.batch,self.store,self.scorer)
        self.db.execute('UPDATE users SET must_change_password=0')
        self.db.execute("UPDATE app_settings SET llm_endpoint_key='deployment-chat'")
        token,_=Accounts(self.db).issue(1)
        self.request=Request({'type':'http','headers':[(b'cookie',f'ia_session={token}'.encode()),(b'x-csrf-token',csrf(token).encode())]})
        self.enterContext(patch.dict('os.environ',CHAT_BASE_URL='http://fixture:8080/v1',CHAT_MODEL_ID='fixture'))

    def payload(self,ids):
        return {'scope':{'kind':'dashboard','report':{'from':'1970-01-01T00:01:00Z','to':'1970-01-01T00:02:00Z'},'templateIds':ids}}

    def test_selection_cap_and_one_event_per_pattern(self):
        for ids in (['1'],['1','2']):
            item=create(self.request,Create.model_validate(self.payload(ids)))
            evidence,links=SQLiteChat(self.db).evidence(Report(60,120,{},1,25),ids)
            self.assertEqual(len(json.loads(evidence)),len(ids));self.assertEqual(len(links),len(ids))
        count=self.db.execute('SELECT count(*) FROM chat_threads').fetchone()[0]
        for ids in (['1','2','3'],['1','1']):
            with self.assertRaises(ValidationError):Create.model_validate(self.payload(ids))
        self.assertEqual(self.db.execute('SELECT count(*) FROM chat_threads').fetchone()[0],count)
        evidence,_=SQLiteChat(self.db).evidence(Report(60,120,{},1,25),['1','2','3'])
        self.assertLessEqual(len(json.loads(evidence)),2)

    def test_truncation_metadata_round_trip_and_history(self):
        thread=create(self.request,Create.model_validate(self.payload(['1'])))['thread']
        metadata=dict(finishReason='length',usage=dict(promptTokens=500,completionTokens=16,totalTokens=516),
            requestedMaxTokens=16,contextTokens=2048,inputTokens=500,truncated=True)
        text='**Observed**\n1. Check logs\n```sh\nkubectl get pods\n```'
        with patch('backend.api.chat.complete',return_value=Completion(text,metadata)):
            result=send(self.request,thread['id'],Message(content='Suggest the first checks'))
        saved=get_thread(self.request,thread['id'])['messages'][-1]
        self.assertEqual(result['assistantMessage'],saved)
        self.assertEqual(saved['content'],text);self.assertEqual(saved['generation'],metadata)
        self.assertTrue(saved['evidence'])
        history=[dict(role='user' if i%2==0 else 'assistant',content='x'*1000) for i in range(20)]
        outbound=conversation_messages(DEFAULT_PROMPT,'[]',history,'Suggest the first checks')
        self.assertEqual(len(outbound),4);self.assertEqual(outbound[0]['content'],DEFAULT_PROMPT)
        self.assertLessEqual(len(outbound[1]['content']),240)
        self.assertIn('skip the investigation template',outbound[-1]['content'])

    def test_exact_budget_history_reduction_and_rejection(self):
        self.enterContext(patch.dict('os.environ',CHAT_MODEL_ID='gemma-3-1b-it'))
        messages=[dict(role='system',content=DEFAULT_PROMPT),dict(role='user',content='old'),dict(role='assistant',content='old'),dict(role='user',content='current')]
        with patch('backend.adapters.chat_connection.request_json',return_value={'default_generation_settings':{'n_ctx':2048}}),patch('backend.adapters.chat_connection.measure_tokens',side_effect=lambda m:1800 if len(m)>2 else 1000):
            body,context,tokens=completion_request(messages)
            self.assertEqual(len(body['messages']),2)
            self.assertEqual(body['max_tokens'],512)
            self.assertLessEqual(tokens+512+64,context)
        with patch('backend.adapters.chat_connection.request_json',return_value={}),patch('backend.adapters.chat_connection.measure_tokens',return_value=2000):
            with self.assertRaisesRegex(ValueError,'context budget'):completion_request(messages)

    def test_upstream_finish_usage_and_exact_content(self):
        raw={'choices':[{'message':{'content':'  **Partial reply**\n'},'finish_reason':'length'}],
             'usage':{'prompt_tokens':10,'completion_tokens':16,'total_tokens':26}}
        with patch('backend.adapters.chat_connection.request_json',return_value=raw):
            item=complete([dict(role='system',content='brief'),dict(role='user',content='question')])
        self.assertEqual(item.content,'  **Partial reply**\n')
        self.assertTrue(item.generation['truncated'])
        self.assertEqual(item.generation['usage']['completionTokens'],16)

    def test_grounded_synthetic_mysql_plan_and_first_checks(self):
        from backend.application.chat_grounding import check_plan, render_plan
        row=dict(templateId='1',eventId='42',priority='P4',provisional=True,
                 normalizedPattern='[InnoDB] Assertion failure: buffer page is corrupted.',
                 provenance={'synthetic':True},source=dict(service='mysql',namespace='ns',pod='pod-a',container='mysql'))
        for question in ('Explain this log','Suggest the first checks'):
            messages=conversation_messages(DEFAULT_PROMPT,json.dumps([row]),[],question)
            plan=check_plan(messages)
            self.assertIsNotNone(plan)
            raw=json.dumps({'checks':[c['id'] for c in plan['checks']]})
            rendered=render_plan(plan,raw,False)
            self.assertIn('root cause and impact are not independently established',rendered)
            self.assertIn('Synthetic LogSynth sample',rendered)
            self.assertIn('P4 · Provisional',rendered)
            self.assertIn('logs pod-a -c mysql',rendered)
            if 'Suggest' in question:self.assertTrue(rendered.startswith('1. Verify'))
            with self.assertRaises(ValueError):render_plan(plan,'{"checks":["invented"]}',False)
            self.assertIn('stopped',render_plan(plan,'partial',True))
