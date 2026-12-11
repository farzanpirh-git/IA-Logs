"""Run the candidate in the isolated pilot DB; real Kev, real default alerts, capture only."""
import json
from pathlib import Path
import sys
from backend.adapters.database import connect,transaction
from backend.adapters.candidate_scoring import run
from backend.worker.dispatch import dispatch


def totals(db):
 return {table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('log_events','assessments','candidate_observations','candidate_event_observations','candidate_final','incidents','alert_emails')}


def main():
 archive,output=map(Path,sys.argv[1:]);db=connect()
 assert not db.execute('SELECT count(*) FROM alert_emails').fetchone()[0], 'Legacy alerts must be deferred in candidate mode'
 with transaction(db,write=True):db.execute("INSERT OR IGNORE INTO alert_recipients(email) VALUES ('oncall@example.test')")
 run(archive,output);before=totals(db)
 run(archive,output);after=totals(db);assert before==after,(before,after)
 runs=[json.loads(l) for l in (output/'candidate-runs.jsonl').read_text().splitlines()];assert runs[-1]['scoringCalls']==0
 # Real outbox/capture dispatcher; LLM enrichment not configured, factual fallback.
 count=dispatch(db,output/'captured-emails');assert dispatch(db,output/'captured-emails')==0
 emails=[dict(r) for r in db.execute('SELECT id,subject,status,provider_message_id,facts_json FROM alert_emails')]
 for email in emails:
  assert email['status']=='sent';assert all(i['priority']=='P1' for i in json.loads(email['facts_json'])['incidents'])
 summary=dict(beforeReplay=before,afterReplay=after,additionalScoringCalls=runs[-1]['scoringCalls'],captured=count,emails=emails)
 (output/'candidate-replay-alerts.json').write_text(json.dumps(summary,indent=2)+'\n')
 print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
