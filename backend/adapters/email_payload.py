"""Persist one prepared alternative pair; model I/O is outside write transactions."""
import json

from backend.adapters.database import transaction
from backend.adapters.email_checks import LLMEmailChecks
from backend.application.email_prepare import prepare_email


def prepare(db, identifier, checker=None):
    row = db.execute('SELECT * FROM alert_emails WHERE id=?',(identifier,)).fetchone()
    if row is None:
        raise ValueError('Digest not found')
    if row['facts_json'] and row['enrichment_json'] is None and row['status']=='pending' and row['attempt_count']==0:
        if db.in_transaction:
            raise RuntimeError('Email checks must run outside a write transaction')
        if checker is None:
            key = db.execute('SELECT llm_endpoint_key FROM app_settings WHERE id=1').fetchone()[0]
            checker = LLMEmailChecks(approved=key=='deployment-chat')
        message, result = prepare_email(json.loads(row['facts_json']),checker)
        with transaction(db,write=True):
            db.execute('''UPDATE alert_emails SET subject=?,body=?,html_body=?,enrichment_json=?
                WHERE id=? AND enrichment_json IS NULL AND status='pending' AND attempt_count=0''',
                (message['subject'],message['body'],message['html'],json.dumps(result),identifier))
        row = db.execute('SELECT * FROM alert_emails WHERE id=?',(identifier,)).fetchone()
    message = dict(subject=row['subject'],body=row['body'])
    if row['html_body']:
        message['html'] = row['html_body']
    return message
