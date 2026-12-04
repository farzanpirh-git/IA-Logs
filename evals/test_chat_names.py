from fastapi import HTTPException
from pydantic import ValidationError
from starlette.requests import Request

import evals.test_m3 as fixtures
from backend.adapters.accounts import Accounts
from backend.adapters.chat_store import SQLiteChat
from backend.api.chat import Create, Rename, create, get_thread, listing, rename_thread
from backend.api.sessions import csrf
from backend.application.import_batch import import_batch
from backend.application.chat import investigation_title


def request(token, protected=True):
    headers=[(b'cookie',f'ia_session={token}'.encode())]
    if protected:
        headers.append((b'x-csrf-token',csrf(token).encode()))
    return Request({'type':'http','headers':headers})


class ChatNames(fixtures.Milestone3):
    def test_names_and_rename_api(self):
        self.batch.patterns[7] = '[proxy http:error] [pid <:NUM:>] AH01102: error reading status line from remote server'
        import_batch(self.manifest, lambda:self.batch, self.store, self.scorer)
        self.db.execute('UPDATE users SET must_change_password=0')
        token, _ = Accounts(self.db).issue(1)
        owner=request(token)
        payload=Create.model_validate({'scope':{'kind':'dashboard','report':{'from':'1970-01-01T00:01:00Z','to':'1970-01-01T00:01:05Z'},'templateIds':['1']}})
        original=create(owner,payload)
        identifier=original['thread']['id']
        self.assertTrue(original['thread']['title'].startswith('api · AH01102:'))
        assessments=[tuple(r) for r in self.db.execute('SELECT * FROM assessments')]
        for title in ('  Orders backend failure  ','Dashboard investigation'):
            rename_thread(owner,identifier,Rename(title=title))
            detail=get_thread(owner,identifier)
            self.assertEqual(detail['thread']['title'],title.strip())
            self.assertEqual(detail['thread']['scope'],original['thread']['scope'])
            self.assertEqual(detail['thread']['prompt'],original['thread']['prompt'])
            self.assertEqual(detail['messages'],[])
            self.assertEqual(listing(owner)['items'][0]['title'],title.strip())
        for title in ('','  ','x'*121):
            with self.assertRaises(ValidationError):
                Rename(title=title)
        for caller,identity,status in ((request(token,False),identifier,403),(owner,'999',404)):
            with self.assertRaises(HTTPException) as error:
                rename_thread(caller,identity,Rename(title='Missing'))
            self.assertEqual(error.exception.status_code,status)
        self.db.execute("INSERT INTO users(username,password_hash,must_change_password) SELECT 'other',password_hash,0 FROM users WHERE id=1")
        other,_=Accounts(self.db).issue(2)
        with self.assertRaises(HTTPException) as error:
            rename_thread(request(other),identifier,Rename(title='Foreign'))
        self.assertEqual(error.exception.status_code,404)
        self.assertEqual(assessments,[tuple(r) for r in self.db.execute('SELECT * FROM assessments')])
        self.db.execute("UPDATE chat_threads SET title='Dashboard investigation',title_custom=0 WHERE id=?",(identifier,))
        self.assertIn('AH01102',SQLiteChat(self.db).thread(identifier,1)['title'])

    def test_title_bound_and_empty_scope(self):
        title=investigation_title([dict(service='apache',normalizedPattern='AH01102: '+'x'*200)],'2026-11-30T00:00Z','2026-12-01T00:00Z')
        self.assertEqual(len(title),120)
        self.assertTrue(title.endswith('…'))
        self.assertEqual(investigation_title([],'2026-11-30T00:00Z','2026-12-01T00:00Z'),'All services · 2026-11-30T00:00 to 2026-12-01T00:00 UTC')
