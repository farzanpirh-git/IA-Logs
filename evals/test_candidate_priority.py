"""CANDIDATE-FINAL-V1: deterministic time, trusted source, recovery and cache boundaries."""
import unittest
from backend.domain.candidate_priority import facts,decide
from backend.domain.scoring_evidence import clean_evidence

SRC=dict(service='postgres',log_stream='stdout',cluster='local-scoring-pilot',namespace='log-generators',node='mac',pod='logsynth-postgres-a',container='logsynth-postgres')
EMPTY=[dict(effective='unknown')]*10

def event(i,t,msg,service='postgres',pod=None):
 source=dict(SRC,service=service,container='logsynth-'+service,pod=pod or 'logsynth-'+service+'-a')
 raw='2026-12-11T12:00:00Z '+(f'redis[123]: # {msg}' if service=='redis' else f'[123] ERROR: {msg}')
 return dict(id=i,time=t,source=source,facts=facts(source,raw,clean_evidence(service,raw,''),EMPTY))

class Candidate(unittest.TestCase):
 def test_window_and_unique_evidence(self):
  e=event(1,1000,'deadlock detected transaction=a')
  self.assertEqual(decide([e],1000)['priority'],'P3')
  self.assertEqual(decide([e],1300)['priority'],'P4')
  self.assertEqual(decide([e],1299)['priority'],'P3')
  self.assertEqual(decide([event(i,1000,'deadlock detected') for i in range(3)],1000)['priority'],'P2')
 def test_recovery_correlation(self):
  failure=event(1,1000,'deadlock detected transaction=a')
  for tx,expected in [('a','P4'),('b','P3')]:
   self.assertEqual(decide([failure,event(2,1060,'transaction retry completed successfully transaction='+tx)],1060)['priority'],expected)
  # Missing recovery is not a new failure; explicit failure alone stays P3.
  self.assertEqual(decide([failure],1000)['priority'],'P3')
 def test_redis_requires_later_same_instance(self):
  fail=event(1,1000,'Background saving error: test quota reached','redis')
  good=event(2,1060,'Background saving terminated with success','redis')
  self.assertEqual(decide([fail,good],1060)['priority'],'P4')
  good['source']['pod']='logsynth-redis-other'
  self.assertEqual(decide([fail,good],1060)['priority'],'P3')
  good['time']=940
  self.assertEqual(decide([good,fail],1000)['priority'],'P3')
 def test_critical_impact_not_model_or_missing_recovery(self):
  e=event(1,1000,'deadlock detected')
  telemetry=dict(authority='pilot-verified-telemetry',time=1000,requests=100,failedRequests=50,affectedPods=2)
  self.assertEqual(decide([e],1000,telemetry)['priority'],'P1')
  for changes in [dict(requests=99),dict(failedRequests=49),dict(affectedPods=1),dict(time=700)]:
   self.assertNotEqual(decide([e],1000,dict(telemetry,**changes))['priority'],'P1')
  for changes in [dict(time=float('nan')),dict(authority='log message'),dict(failedRequests=101)]:
   with self.assertRaises(ValueError):decide([e],1000,dict(telemetry,**changes))
 def test_missing_source_never_trusted(self):
  e=event(1,1000,'deadlock detected');e['facts']['valid']=False
  self.assertEqual(decide([e],1000)['priority'],'P4')
 def test_stable_cache_discriminates_http_status(self):
  from backend.adapters.candidate_scoring import prepare
  source=dict(SRC,service='nginx',container='logsynth-nginx',pod='logsynth-nginx-a')
  raw='192.0.2.1 - - [11/Dec/2026:12:00:00 +0000] "GET /ready HTTP/1.1" 200 321 "-" "test"'
  a=prepare(source,raw,'same template')[0]
  self.assertNotEqual(a,prepare(source,raw.replace(' 200 ',' 500 '),'same template')[0])
  self.assertEqual(a,prepare(source,raw.replace('12:00:00','12:01:00'),'same template')[0])
 def test_fallback_reasons_and_untrusted_critical_evidence(self):
  e=event(1,1000,'outcome unknown')
  self.assertEqual(decide([e],1000)['reasonCode'],'insufficient_evidence')
  e['facts']['valid']=False
  result=decide([e],1000,dict(authority='pilot-verified-telemetry',time=1000,confirmedDataLoss=True))
  self.assertEqual(result['priority'],'P4')
  self.assertEqual(result['reasonCode'],'missing_or_untrusted_source')
  self.assertEqual(decide([],1000)['priority'],'P4')
  normal=event(2,1000,'checkpoint complete: wrote 12 buffers')
  self.assertEqual(decide([normal],1000)['reasonCode'],'routine_success')
  failure=event(3,940,'deadlock detected transaction=t')
  recovery=event(4,1000,'transaction retry completed successfully transaction=t')
  self.assertEqual(decide([failure,recovery],1000)['reasonCode'],'confirmed_recovery')
 def test_recurrence_across_pods(self):
  a=event(1,1000,'deadlock detected',pod='logsynth-postgres-a');b=event(2,1001,'deadlock detected',pod='logsynth-postgres-b')
  self.assertEqual(decide([a,b],1001)['priority'],'P2')


class CandidateBoundaries(unittest.TestCase):
 def setUp(self):
  import tempfile,os
  from pathlib import Path
  from unittest.mock import patch
  from backend.adapters.database import initialize,connect
  from backend.adapters.candidate_scoring import SCHEMA
  self.enterContext(patch.dict(os.environ,IA_LOGS_PROFILE='local',CANDIDATE_PRIORITY_POLICY='final-priority-v2',SQLITE_PATH=str(Path(self.enterContext(tempfile.TemporaryDirectory()))/'test.sqlite')))
  initialize();self.db=connect();self.addCleanup(self.db.close);self.db.executescript(SCHEMA)
  self.db.execute("INSERT INTO alert_recipients(email) VALUES ('oncall@example.test')")
 def add(self,key,priority,count=5):
  from backend.application.import_batch import Manifest,Batch,import_batch
  from backend.domain.logs import Source
  from backend.adapters.import_store import SQLiteImportStore
  from evals.test_scoring_pilot import Fixed,ZERO
  m=Manifest('test',key,'run',key,Source(**SRC),(('test',key,'etag'),))
  # Stub inference here tests only the boundary; real ONNX is exercised end to end.
  import_batch(m,lambda:Batch({1:key},[(1,i,1000+i,None,'test') for i in range(count)]),SQLiteImportStore(self.db),Fixed('kev-unit',ZERO))
  bid=self.db.execute('SELECT max(id) FROM log_batches').fetchone()[0]
  self.db.execute("INSERT INTO candidate_final SELECT id,?,'final-priority-v2','unit final',1005,'{}' FROM log_events WHERE batch_id=?",(priority,bid))
  gid=self.db.execute('SELECT group_id FROM assessments ORDER BY id DESC LIMIT 1').fetchone()[0]
  return bid,gid
 def test_final_report_consistency_and_hidden_diagnostics(self):
  from backend.adapters.reports import SQLiteReports
  from backend.application.reports import Report,dashboard,detail
  _,gid=self.add('low','P4');self.add('unknown','P4')
  repo=SQLiteReports(self.db)
  for priority in ('P4','unassessed'):
   request=Report(900,1100,dict(priority=priority),1,100);data=dashboard(request,repo)
   self.assertEqual(data['metrics']['matchingEvents'],10)
   self.assertEqual(sum(sum(b['counts'].values()) for b in data['buckets']),10)
   row=data['ranked']['items'][0];self.assertEqual(row['priority'],'P4')
   d=detail(request,repo,row['template']['id']);self.assertEqual(d['assessments'],[])
   self.assertNotIn('confidence',str(d));self.assertNotIn('investigationSuggestion',str(d))
   self.assertNotIn('finalReason',str(d));self.assertNotIn('reasonCode',str(d))
   self.assertEqual(set(data['buckets'][0]['counts']),{'P1','P2','P3','P4'})
   self.assertNotIn('unassessedEvents',data['metrics'])
   self.assertEqual(data['scope']['priority'],'P4')
 def test_default_eligibility_threshold_mute_override_and_dedup(self):
  from backend.adapters.alerts import SQLiteAlerts
  alerts=SQLiteAlerts(self.db)
  p4,g4=self.add('fallback','P4',12);alerts.evaluate(p4)
  self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],0)
  p2,g2=self.add('p2','P2');alerts.evaluate(p2)
  p1,g1=self.add('p1-below','P1',4);alerts.evaluate(p1)
  self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],0)
  p1,g1=self.add('p1-qualified','P1');alerts.evaluate(p1);alerts.evaluate(p1)
  self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],1)
  muted,gm=self.add('muted','P1');alerts.save_rule(gm,'muted',None,None);alerts.evaluate(muted)
  self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],1)
  alerts.save_rule(g2,'always_eligible',5,5);alerts.evaluate(p2)
  self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],2)
  import json
  bodies=[json.loads(r[0]) for r in self.db.execute('SELECT facts_json FROM alert_emails')]
  self.assertEqual([b['incidents'][0]['priority'] for b in bodies],['P1','P2'])

 def test_observation_failure_is_retryable_and_not_cached(self):
  import json,tempfile
  from pathlib import Path
  from unittest.mock import patch
  from backend.adapters.candidate_scoring import run
  self.add('input','P3',1)
  root=Path(self.enterContext(tempfile.TemporaryDirectory()))
  (root/'cases.json').write_text(json.dumps([dict(case='input',manifest='input',expectedFinal='P3')]))
  (root/'input').write_text('{}')
  with patch('backend.adapters.candidate_scoring.Kev',return_value=object()),patch('backend.adapters.candidate_scoring.infer',side_effect=ValueError('inference failure')):
   with self.assertRaisesRegex(ValueError,'inference failure'):run(root,root)
  self.assertEqual(self.db.execute('SELECT count(*) FROM candidate_observations').fetchone()[0],0)
  self.assertEqual(self.db.execute('SELECT count(*) FROM candidate_event_observations').fetchone()[0],0)
  self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],0)

if __name__=='__main__':unittest.main()
