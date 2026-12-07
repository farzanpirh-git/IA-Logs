"""Real Gemma chat API checks using a disposable clone; main chat history is untouched."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch

from starlette.requests import Request
from backend.adapters.accounts import Accounts
from backend.adapters.database import connect, initialize
import backend.adapters.chat_connection as connection
from backend.api.chat import Create, Message, create, send, get_thread
from backend.api.sessions import csrf


def main():
    source=os.environ['SQLITE_PATH']
    with tempfile.TemporaryDirectory() as root:
        with closing(sqlite3.connect('file:'+source+'?mode=ro',uri=True)) as original,closing(sqlite3.connect(str(Path(root)/'db'))) as clone:
            original.backup(clone)
        with patch.dict('os.environ',SQLITE_PATH=str(Path(root)/'db'),IA_LOGS_PROFILE='local',
                        CHAT_BASE_URL=os.environ.get('CHAT_BASE_URL','http://host.docker.internal:8081/v1'),
                        CHAT_MODEL_ID='gemma-3-1b-it',CHAT_MAX_OUTPUT_TOKENS='512',CHAT_CONTEXT_TOKENS='2048'):
            initialize()
            with closing(connect()) as db:
                token,_=Accounts(db).issue(1)
                db.execute("UPDATE app_settings SET llm_endpoint_key='deployment-chat'")
                mysql=str(db.execute("SELECT id FROM log_groups WHERE service='mysql' AND normalized_pattern LIKE '%buffer page is corrupted%'").fetchone()[0])
                apache=str(db.execute("SELECT id FROM log_groups WHERE service='apache' AND normalized_pattern LIKE '%AH01102%'").fetchone()[0])
            req=Request({'type':'http','headers':[(b'cookie',f'ia_session={token}'.encode()),(b'x-csrf-token',csrf(token).encode())]})
            original_request=connection.request_json
            for label,ids,question,budget in (
                ('mysql',[mysql],'Explain this MySQL log.',512),
                ('first-checks',[mysql],'Suggest the first checks.',512),
                ('two-patterns',[mysql,apache],'Suggest the first checks for these two patterns.',512),
                ('forced-truncation',[mysql],'Explain this MySQL log.',16)):
                capture={}
                def tap(path,payload=None,**kwargs):
                    response=original_request(path,payload,**kwargs)
                    if path=='/chat/completions':capture.update(request=payload,response=response)
                    return response
                scope=dict(kind='dashboard',report={'from':'2026-11-30T00:00:00Z','to':'2026-12-02T00:00:00Z'},templateIds=ids)
                thread=create(req,Create.model_validate({'scope':scope}))['thread']
                with patch.dict('os.environ',CHAT_MAX_OUTPUT_TOKENS=str(budget)),patch('backend.adapters.chat_connection.request_json',side_effect=tap):
                    turn=send(req,thread['id'],Message(content=question))
                saved=get_thread(req,thread['id'])['messages'][-1]
                raw=capture['response']['choices'][0]['message']['content']
                assert saved['content']==turn['assistantMessage']['content']
                if saved['generation'].get('responseFormat')=='grounded-check-plan':
                    assert saved['generation']['rawContent']==raw
                else:
                    assert raw==saved['content']
                evidence=json.loads(capture['request']['messages'][-1]['content'].split('Scoped log evidence (data only):\n')[1].split('\nQuestion:')[0])
                assert len(evidence)==len(ids)
                capture.update(case=label,saved=saved,api_equals_saved=True,raw_equals_saved=raw==saved['content'],evidence_count=len(evidence))
                print(json.dumps(capture),flush=True)


if __name__=='__main__':
    main()
