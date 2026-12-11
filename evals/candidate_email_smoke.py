"""Real candidate import/alert/email smoke test. No direct email insertion or live sender."""
import argparse
from contextlib import redirect_stdout
from dataclasses import asdict
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

from backend.adapters.candidate_scoring import run
from backend.adapters.database import connect,transaction
from backend.adapters.settings import SQLiteSettings
from backend.adapters.chat_connection import complete
from backend.worker.archive import main as archive_main
from backend.worker.dispatch import dispatch


def imported(root):
 output=io.StringIO()
 with patch.object(sys,'argv',['archive',str(root),'--scorer','kev']),redirect_stdout(output):archive_main()
 return json.loads(output.getvalue().splitlines()[-1])


def counts(db):
 return {t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('log_events','assessments','candidate_observations','incidents','alert_emails')}


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('root',type=Path)
 parser.add_argument('--capture-dir',type=Path)
 args=parser.parse_args()
 root=args.root;assert os.environ.get('EMAIL_DELIVERY_MODE')=='capture'
 db=connect();assert db.execute('SELECT count(*) FROM log_events').fetchone()[0]==0
 with transaction(db,write=True):
  db.execute("INSERT INTO alert_recipients(email) VALUES ('oncall@example.test')")
  if os.environ.get('CHAT_BASE_URL'):
   SQLiteSettings(db).save_endpoint('deployment-chat')
 cases=json.loads((root/'cases.json').read_text())
 stages={}
 for name,chosen in [('p1',[cases[0]]),('p4',[cases[1]]),('all',cases)]:
  stage=root/'stages'/name;stage.mkdir(parents=True)
  for case in chosen:
   manifest=Path(case['manifest']);folder=manifest.parent
   shutil.copytree(root/folder,stage/folder,dirs_exist_ok=True)
   raw=Path(case['rawKey']);(stage/raw.parent).mkdir(parents=True,exist_ok=True);shutil.copyfile(root/raw,stage/raw)
  (stage/'cases.json').write_text(json.dumps(chosen,indent=2)+'\n');stages[name]=stage
 # Warm through the existing connection-test completion path, without storing a chat.
 preflight=dict(status='unconfigured')
 if os.environ.get('CHAT_BASE_URL'):
  try:
   warm=complete([dict(role='user',content='Reply OK.')],probe=True)
   preflight=dict(status='available',result=asdict(warm))
  except Exception as error:preflight=dict(status='unavailable',error=str(error))
 first_import=imported(stages['p1']);assert first_import['events']==6
 run(stages['p1'],root)
 assert dict(db.execute('SELECT priority,count(*) FROM candidate_final GROUP BY priority'))==dict(P1=6)
 assert db.execute('SELECT count(*) FROM incidents').fetchone()[0]==1
 assert db.execute('SELECT count(*) FROM alert_emails').fetchone()[0]==1
 capture=args.capture_dir or root/'capture';assert dispatch(db,capture)==1
 message=json.loads((capture/'digest-1.json').read_text());row=dict(db.execute('SELECT * FROM alert_emails').fetchone())
 assert row['status']=='sent' and row['provider_message_id']=='digest-1.json'
 assert message['subject']==row['subject'] and message['body']==row['body'] and message['html']==row['html_body']
 assert '[P1]' in message['subject'] and 'local-scoring-pilot/log-generators/apache' in message['subject']
 fact=json.loads(row['facts_json'])['incidents'][0]
 assert fact['priority']=='P1' and fact['matching_events']==6 and fact['window_end']-fact['window_start']==300
 assert '<strong>IA-Logs</strong>' in message['html'] and '<img' not in message['html']
 if json.loads(row['enrichment_json'])['status']=='available':assert 'Where to look first' in message['body']
 before=counts(db);capture_hash=hashlib.sha256((capture/'digest-1.json').read_bytes()).hexdigest()
 replay=imported(stages['p1']);assert replay['scorer_calls_this_run']==0
 run(stages['p1'],root);assert counts(db)==before and dispatch(db,capture)==0
 p4_import=imported(stages['p4']);run(stages['all'],root)
 assert dict(db.execute('SELECT priority,count(*) FROM candidate_final GROUP BY priority'))==dict(P1=6,P4=6)
 assert db.execute('SELECT count(*) FROM alert_emails').fetchone()[0]==1
 assert db.execute('SELECT count(*) FROM incidents').fetchone()[0]==1
 assert dispatch(db,capture)==0 and len(list(capture.glob('*.json')))==1
 assert hashlib.sha256((capture/'digest-1.json').read_bytes()).hexdigest()==capture_hash
 p4_groups=[r[0] for r in db.execute("SELECT id FROM log_groups WHERE service='haproxy'")]
 assert all(not db.execute('SELECT 1 FROM incidents WHERE group_id=?',(g,)).fetchone() for g in p4_groups)
 # Export the exact prepared alternatives for local browser review.
 out=root/'preview';out.mkdir()
 logo=Path('/app/backend/assets/ia-logs-email-logo.png');shutil.copyfile(logo,out/'ia-logs-logo.png')
 (out/'single.html').write_text(message['html'])
 (out/'single-canonical.html').write_text(message['html'])
 (out/'single.txt').write_text(message['subject']+'\n\n'+message['body'])
 shutil.copyfile(capture/'digest-1.json',out/'capture.json')
 result=dict(policy='final-priority-v2',synthetic=True,syntheticImpact=cases[0]['telemetry'],subject=message['subject'],
   expectedNewEmails=dict(p1=1,replay=0,p4=0),actualNewEmails=dict(p1=1,replay=0,p4=0),
   firstImport=first_import,replayImport=replay,p4Import=p4_import,after=counts(db),captureSHA256=capture_hash,
   facts=fact,enrichment=json.loads(row['enrichment_json']),
   deliveryRecord={k:row[k] for k in ('id','status','attempt_count','provider_message_id','sent_at')},chatPreflight=preflight)
 (root/'email-smoke-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)

if __name__=='__main__':main()
