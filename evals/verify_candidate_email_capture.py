"""Inspect an existing smoke capture and rerun idempotency checks without sending again."""
from html.parser import HTMLParser
from html import unescape
import hashlib
import json
import os
from pathlib import Path
import sys

from backend.adapters.database import connect
from backend.adapters.candidate_scoring import run
from backend.application.email_format import incident_links,readable_time
from backend.application.email_diagnostics import selected_checks
from backend.worker.dispatch import dispatch
from evals.candidate_email_smoke import imported,counts


class Elements(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.images=[]
 def handle_starttag(self,tag,attrs):
  attrs=dict(attrs)
  if tag=='a':self.links.append(attrs.get('href'))
  if tag=='img':self.images.append(attrs)


def main():
 root=Path(sys.argv[1]);db=connect();assert os.environ['EMAIL_DELIVERY_MODE']=='capture'
 capture=root/'capture/digest-1.json';message=json.loads(capture.read_text());row=dict(db.execute('SELECT * FROM alert_emails').fetchone())
 fact=json.loads(row['facts_json'])['incidents'][0];enrichment=json.loads(row['enrichment_json']);parser=Elements();parser.feed(message['html'])
 assert counts(db)==dict(log_events=12,assessments=2,candidate_observations=2,incidents=1,alert_emails=1)
 assert message['html']==row['html_body'] and message['body']==row['body'] and message['subject']==row['subject']
 assert fact['priority']=='P1' and fact['service']=='apache' and fact['matching_events']==6
 assert not parser.images
 for value in [fact['title'],readable_time(fact['window_start']),readable_time(fact['window_end']),'Matching events in alert window: 6']:
  assert value in message['body'],value
 links=incident_links(os.environ['DASHBOARD_BASE_URL'],fact);assert all(link in parser.links for link in links)
 assert enrichment['status']=='available',enrichment
 checks=selected_checks(dict(fact,suggested_checks=enrichment['checks'][str(fact['id'])]))
 assert 1<=len(checks)<=3 and all(c['text'] in message['body'] for c in checks)
 for check in checks:
  if check.get('command'):assert check['command'].startswith('kubectl -n log-generators ')
 before=counts(db);digest=hashlib.sha256(capture.read_bytes()).hexdigest()
 replay=imported(root/'stages/all');assert replay['scorer_calls_this_run']==0
 run(root/'stages/all',root)
 assert before==counts(db) and dispatch(db,root/'capture')==0
 assert digest==hashlib.sha256(capture.read_bytes()).hexdigest()
 assert len(list((root/'capture').glob('*.json')))==1
 assert dict(db.execute('SELECT priority,count(*) FROM candidate_final GROUP BY priority'))==dict(P1=6,P4=6)
 assert not db.execute("SELECT 1 FROM incidents i JOIN log_groups g ON g.id=i.group_id WHERE g.service='haproxy'").fetchone()
 runs=[json.loads(l) for l in (root/'candidate-runs.jsonl').read_text().splitlines()]
 assert runs[1]['scoringCalls']==0 and runs[-1]['scoringCalls']==0
 result=dict(policy='final-priority-v2',synthetic=True,syntheticImpact=dict(requests=200,failedRequests=150,affectedPods=2),
  subject=message['subject'],expectedNewEmails=dict(p1=1,replay=0,p4=0),actualNewEmails=dict(p1=1,replay=0,p4=0),
  replayImport=replay,after=counts(db),captureSHA256=digest,links=dict(incident=links[0],copilot=links[1]),
  facts=fact,enrichment=enrichment,
  checks=checks,deliveryRecord={k:row[k] for k in ('id','status','attempt_count','provider_message_id','sent_at')},
  harnessNote='Initial run completed all capture/replay/P4 assertions; report serialization of a connection probe failed. Fixed test harness; verified the same capture and repeated full replay without a second capture.')
 (root/'email-smoke-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
