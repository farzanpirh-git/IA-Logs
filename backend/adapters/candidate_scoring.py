"""Explicit local-only candidate experiment. Does not update legacy assessments/settings."""
from backend.adapters.candidate_config import enabled
import hashlib
import json
import re
from pathlib import Path

from backend.adapters.database import connect,transaction
from backend.adapters.kev import Kev
from backend.domain.candidate_priority import QUESTIONS,QUESTION_VERSION,INPUT_VERSION,POLICY_VERSION,facts,decide
from backend.domain.scoring_evidence import clean_evidence

MODEL_VERSION='kev-q4-5a827091-observations-v1'
OPTIONS=['no','yes','unknown']
SCHEMA='''
CREATE TABLE IF NOT EXISTS candidate_observation_sets(version TEXT PRIMARY KEY,definitions_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS candidate_observations(identity TEXT PRIMARY KEY,model_version TEXT NOT NULL,question_version TEXT NOT NULL,state_json TEXT NOT NULL,answers_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS candidate_event_observations(event_id INTEGER PRIMARY KEY REFERENCES log_events(id),identity TEXT NOT NULL REFERENCES candidate_observations(identity));
CREATE TABLE IF NOT EXISTS candidate_final(event_id INTEGER PRIMARY KEY REFERENCES log_events(id),priority TEXT NOT NULL CHECK(priority IN ('P1','P2','P3','P4','unassessed')),policy_version TEXT NOT NULL,reason TEXT NOT NULL,as_of REAL NOT NULL,evidence_json TEXT NOT NULL);
'''


def prepare(source,original,pattern):
    # Correlation IDs are used only by live policy, not stable model observations.
    stable=re.sub(r'\s+transaction=[A-Za-z0-9_.-]+','',original)
    clean=clean_evidence(source['service'],stable,pattern)
    identity=hashlib.sha256(json.dumps([MODEL_VERSION,QUESTION_VERSION,INPUT_VERSION,source['service'],source['log_stream'],clean['state']],ensure_ascii=False).encode()).hexdigest()
    return identity,clean


def infer(model,state):
    np=model.np;d=model.ids
    encoded=model.encode(state)
    if len(encoded)>384:raise ValueError('Candidate input exceeds 384 tokens')
    tokens=[d['state'],*encoded];positions=[]
    for _,question,_,_ in QUESTIONS:
        tokens.extend([d['question'],*model.encode(question)]);ends=[]
        for option in OPTIONS:
            tokens.extend([d['option_start'],*model.encode(option),d['option_end']]);ends.append(len(tokens)-1)
        tokens.append(d['decide']);positions.append(ends)
    arr=np.array([tokens],dtype=np.int64)
    raw=model.session.run(['logits'],dict(input_ids=arr,attention_mask=np.ones_like(arr)))[0]
    logits=np.asarray(raw,dtype=np.float64).reshape(-1)
    if logits.size!=len(tokens):raise ValueError('Unexpected candidate logit shape')
    answers=[]
    for (old,question,key,_),ends in zip(QUESTIONS,positions):
        x=logits[ends];p=np.exp(x-x.max());p/=p.sum()
        if not np.isfinite(p).all():raise ValueError('Nonfinite candidate probabilities')
        top=int(p.argmax());accepted=bool(OPTIONS[top]!='unknown' and p[top]>=.65)
        answers.append(dict(id=old,observable=key,question=question,logits=dict(zip(OPTIONS,map(float,x))),probabilities=dict(zip(OPTIONS,map(float,p))),top=OPTIONS[top],probability=float(p[top]),accepted=accepted,effective=OPTIONS[top] if accepted else 'unknown',decisionReason='accepted at 65% threshold' if accepted else 'model selected Unknown' if OPTIONS[top]=='unknown' else 'top answer below 65% threshold'))
    return answers


def run(archive,output):
    if not enabled():raise RuntimeError('Explicit local final-priority-v2 flag required')
    import os
    if os.environ.get('EMAIL_DELIVERY_MODE','capture')!='capture':raise RuntimeError('Capture-only evaluation required')
    archive=Path(archive);output=Path(output);cases=json.loads((archive/'cases.json').read_text())
    manifests={c['manifest']:(c,json.loads((archive/c['manifest']).read_text())) for c in cases}
    db=connect();db.executescript(SCHEMA)
    with transaction(db,write=True):
        db.execute('INSERT OR IGNORE INTO candidate_observation_sets VALUES (?,?)',(QUESTION_VERSION,json.dumps(QUESTIONS)))
        if db.execute('SELECT definitions_json FROM candidate_observation_sets WHERE version=?',(QUESTION_VERSION,)).fetchone()[0]!=json.dumps(QUESTIONS):
            raise ValueError('Candidate questions changed without a new version')
    rows=db.execute('''SELECT e.*,g.normalized_pattern,s.*,b.manifest_key FROM log_events e
      JOIN batch_templates t USING(batch_id,logan_template_id) JOIN assessments a ON a.id=t.assessment_id
      JOIN log_groups g ON g.id=a.group_id JOIN log_batches b ON b.id=e.batch_id JOIN log_sources s ON s.id=b.source_id ORDER BY e.event_time,e.id''').fetchall()
    model=None;calls=0;groups={};details=[];case_events={}
    source_keys=('service','log_stream','cluster','namespace','node','pod','container')
    for r in rows:
        source={k:r[k] for k in source_keys};identity,clean=prepare(source,r['original_text'],r['normalized_pattern'])
        cached=db.execute('SELECT answers_json FROM candidate_observations WHERE identity=?',(identity,)).fetchone()
        if cached:answers=json.loads(cached[0])
        else:
            if model is None:model=Kev()
            answers=infer(model,clean['state']);calls+=1
            with transaction(db,write=True):
                db.execute('INSERT INTO candidate_observations VALUES (?,?,?,?,?)',(identity,MODEL_VERSION,QUESTION_VERSION,json.dumps(clean),json.dumps(answers)))
        with transaction(db,write=True):db.execute('INSERT OR IGNORE INTO candidate_event_observations VALUES (?,?)',(r['id'],identity))
        case,manifest=manifests[r['manifest_key']]
        target=manifest.get('pilot_target',source['pod'])
        key=(source['service'],source['cluster'],source['namespace'],target)
        event=dict(id=r['id'],time=r['event_time'],source=source,facts=facts(source,r['original_text'],clean,answers))
        groups.setdefault(key,[]).append(event);case_events.setdefault(case['case'],[]).append(event)
        details.append(dict(case=case['case'],eventId=r['id'],identity=identity,clean=clean,answers=answers,facts=event['facts']))
    decisions={}
    with transaction(db,write=True):
        for key,events in groups.items():
            as_of=max(e['time'] for e in events);telemetry=None
            for case,manifest in manifests.values():
                s=manifest
                if (s['service'],s['cluster'],s['namespace'],s.get('pilot_target','logsynth-'+s['service']+'-'+case['case']))==key:
                    value=manifest.get('pilot_telemetry')
                    if value:
                        if telemetry and telemetry!=value:raise ValueError('Conflicting telemetry')
                        telemetry=value
            decision=decide(events,as_of,telemetry)
            for e in events:
                decisions[e['id']]=decision
                db.execute('''INSERT INTO candidate_final VALUES (?,?,?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET priority=excluded.priority,policy_version=excluded.policy_version,reason=excluded.reason,as_of=excluded.as_of,evidence_json=excluded.evidence_json''',(e['id'],decision['priority'],POLICY_VERSION,decision['reason'],as_of,json.dumps(decision)))
        # Only candidate_final feeds the unchanged default/override/mute alert rules.
        from backend.adapters.alerts import SQLiteAlerts
        for r in db.execute("SELECT id FROM log_batches WHERE status='imported' ORDER BY id").fetchall():SQLiteAlerts(db).evaluate(r[0])
    for record in details:record['finalDecision']=decisions[record['eventId']]
    results=[]
    for c in cases:
        events=case_events[c['case']];actual=sorted({decisions[e['id']]['priority'] for e in events})
        results.append(dict(case=c['case'],expected=c['expectedFinal'],actual=actual,passed=actual==[c['expectedFinal']],events=len(events),reasons=sorted({decisions[e['id']]['reason'] for e in events})))
    summary=dict(policyVersion=POLICY_VERSION,questionVersion=QUESTION_VERSION,modelVersion=MODEL_VERSION,scoringCalls=calls,observations=db.execute('SELECT count(*) FROM candidate_observations').fetchone()[0],eventLinks=db.execute('SELECT count(*) FROM candidate_event_observations').fetchone()[0],events=len(rows),assessments=db.execute('SELECT count(*) FROM assessments').fetchone()[0],queued=db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],passed=sum(r['passed'] for r in results),cases=len(results))
    (output/'candidate-diagnostics.json').write_text(json.dumps(details,indent=2)+'\n')
    (output/'candidate-results.json').write_text(json.dumps(results,indent=2)+'\n')
    with (output/'candidate-runs.jsonl').open('a') as f:f.write(json.dumps(summary)+'\n')
    print(json.dumps(summary),flush=True);db.close()

if __name__=='__main__':
    import sys
    run(*sys.argv[1:])
