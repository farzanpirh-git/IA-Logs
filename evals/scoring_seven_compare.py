"""A/B/C local evaluation; no database/network or active-policy writes."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from backend.adapters.archive import discover
from backend.adapters.kev import Kev, QUESTIONS, LEVELS
from evals.clean_scoring_evidence import clean_evidence

SIMPLE = [
 ('backend_unavailable','Does this message report that the backend has no available servers?'),
 ('page_corruption','Does this message report database page corruption?'),
 ('operation_failure','Does this message report a failed or timed-out request, connection, or operation?'),
 ('http_success','Does this message report a successful HTTP request with status 200?'),
 ('recovery','Does this message report a successful completion, retry, or recovery?'),
]
OPTIONS=['no','yes','unknown']
SERIOUS={'backend_unavailable','page_corruption','operation_failure'}

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def summarized(probabilities,keys,weights,risk=False):
 answers=[];known=confidence=score=0.
 for key,pr,weight in zip(keys,probabilities,weights):
  top=max(pr,key=pr.get);p=pr[top];accepted=top!='unknown' and p>=.65
  if accepted:
   known+=weight;confidence+=weight*p
   if risk:score+=weight*LEVELS.index(top)/4
  answers.append(dict(id=key,probabilities=pr,top=top,probability=p,accepted=accepted,effective=top if accepted else 'unknown',weight=weight))
 result=dict(answers=answers,acceptedWeight=known,coverage=known/sum(weights),
             acceptedMeanConfidence=confidence/known if known else None,assessmentState='unassessed' if not known else 'evidence available')
 if risk:result.update(priority='P1' if score>=75 else 'P2' if score>=50 else 'P3' if score>=25 else 'P4',score=round(score,2) if known else None,storedConfidence=round(confidence/100,6))
 return result

def simple(model,state):
 d=model.ids;t=[d['state'],*model.encode(state)];positions=[]
 for _,question in SIMPLE:
  t.extend([d['question'],*model.encode(question)]);ends=[]
  for option in OPTIONS:t.extend([d['option_start'],*model.encode(option),d['option_end']]);ends.append(len(t)-1)
  t.append(d['decide']);positions.append(ends)
 values=np.array([t],dtype=np.int64);raw=model.session.run(['logits'],dict(input_ids=values,attention_mask=np.ones_like(values)))[0][0]
 logits=[];probabilities=[]
 for ends in positions:
  x=np.asarray(raw[ends],dtype=np.float64);p=np.exp(x-x.max());p/=p.sum()
  logits.append(dict(zip(OPTIONS,map(float,x))));probabilities.append(dict(zip(OPTIONS,map(float,p))))
 r=summarized(probabilities,[q for q,_ in SIMPLE],[20]*5);r['logits']=logits;return r

def metrics(rows):
 result={}
 for variant in ['A','B','C']:
  records=[r[variant] for r in rows];accepted=[a for record in records for a in record['answers'] if a['accepted']]
  known=sum(a['weight'] for a in accepted);all_weight=sum(a['weight'] for record in records for a in record['answers'])
  m=dict(cases=len(rows),coverage=known/all_weight if all_weight else 0,acceptedMeanConfidence=sum(a['weight']*a['probability'] for a in accepted)/known if known else None,
         unassessedCases=sum(record['assessmentState']=='unassessed' for record in records))
  serious=[r for r in rows if any(r['expected'][q]=='yes' for q in SERIOUS)]
  if variant=='C':
   m.update(serious_yes=sum(r['expected'][q]=='yes' for r in rows for q in SERIOUS),
            serious_detected=sum(a['effective']=='yes' and r['expected'][a['id']]=='yes' for r in rows for a in r['C']['answers'] if a['id'] in SERIOUS),
            false_positive_symptoms=sum(a['effective']=='yes' and r['expected'][a['id']]!='yes' for r in rows for a in r['C']['answers'] if a['id'] in SERIOUS),
            unsupported_accepted_answers=sum(a['accepted'] and a['effective']!=r['expected'][a['id']] for r in rows for a in r['C']['answers']),
            total_question_agreement=sum(a['effective']==r['expected'][a['id']] for r in rows for a in r['C']['answers']),total_questions=len(rows)*5,
            always_unknown_agreement=sum(v=='unknown' for r in rows for v in r['expected'].values()))
   m['missed_serious_symptoms']=m['serious_yes']-m['serious_detected']
  else:
   m.update(serious_cases=len(serious),serious_cases_not_surfaced=sum(r[variant]['assessmentState']=='unassessed' or r[variant]['priority'] not in ('P1','P2') for r in serious),
            elevated_without_serious_label=sum(not any(r['expected'][q]=='yes' for q in SERIOUS) and r[variant]['assessmentState']!='unassessed' and r[variant]['priority'] in ('P1','P2') for r in rows))
  result[variant]=m
 return result

def main():
 archive,output=map(Path,sys.argv[1:]);cases=json.loads((archive/'cases.json').read_text());catalog=archive/'labels-before-inference.json'
 assert catalog.exists();frozen=json.loads(catalog.read_text());assert [c['case'] for c in cases]==[c['case'] for c in frozen['cases']]
 baseline={}
 for line in (archive/'import-a-inference.jsonl').read_text().splitlines():
  row=json.loads(line);baseline[(row['service'],row['stream'],row['pattern'])]=row
 manifest=dict(model=json.loads(Path('/opt/ia-logs/models/kev/assets.json').read_text()),threshold=.65,catalogSHA256=sha(catalog),simpleQuestions=SIMPLE,
               currentQuestions=QUESTIONS,simpleOptions=OPTIONS,cleanerSHA256=sha(Path('/app/evals/clean_scoring_evidence.py')),evaluatorSHA256=sha(Path(__file__)),
               scope='offline only; A captured from unchanged real import, B/C never open a database',splitPolicy='Frozen labels/questions/rules; development first, heldout last; no tuning between splits')
 (output/'evaluation-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 samples=[]
 for completed in discover(archive):
  c=next(c for c in cases if c['manifest']==completed.manifest.key);batch=completed.decode()
  for tid,pattern in batch.patterns.items():
   original=next(e[4] for e in batch.events if e[0]==tid)
   samples.append((c,completed,pattern,original))
 model=Kev();results=[]
 for split in ['development','heldout']:
  print(json.dumps(dict(phase=split,cases=sum(c['split']==split for c,_,_,_ in samples))),flush=True)
  assert sha(catalog)==manifest['catalogSHA256']
  for case,completed,pattern,original in samples:
   if case['split']!=split:continue
   source=completed.manifest.source
   captured=baseline[(source.service,source.log_stream,pattern)]
   assert captured['questions']==[q for _,_,q in QUESTIONS]
   clean=clean_evidence(source.service,original,pattern)
   a=summarized(list(captured['answers'].values()),[q for q,_,_ in QUESTIONS],[w for _,w,_ in QUESTIONS],True)
   for key in ['priority','score']:assert a[key]==captured['assessment'][key]
   assert a['storedConfidence']==captured['assessment']['confidence']
   bprob=model.assess(clean['state'],[q for _,_,q in QUESTIONS])
   b=summarized(list(bprob.values()),[q for q,_,_ in QUESTIONS],[w for _,w,_ in QUESTIONS],True)
   c=simple(model,clean['state'])
   result=dict(case=case['case'],split=split,service=source.service,provenance=case['provenance'],expected=case['expected'],expectedRule=case['expectedRule'],
               original=original,source=source.__dict__,normalizedTemplate=pattern,currentState=captured['state'],cleanEvidence=clean,
               A=a,B=b,C=c,customerImpact='unknown',rootCause='unknown',currentIncidentUrgency='unknown')
   results.append(result);(output/'abc-results.json').write_text(json.dumps(results,indent=2)+'\n')
   print(json.dumps(dict(case=case['case'],split=split,A=[a['priority'],a['coverage']],B=[b['priority'],b['coverage']],Ccoverage=c['coverage'],C={x['id']:x['effective'] for x in c['answers']})),flush=True)
  (output/(split+'-summary.json')).write_text(json.dumps(metrics([r for r in results if r['split']==split]),indent=2)+'\n')
 summary=dict(all=metrics(results),development=metrics([r for r in results if r['split']=='development']),heldout=metrics([r for r in results if r['split']=='heldout']))
 (output/'abc-summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(dict(summary=summary)),flush=True)

if __name__=='__main__':main()
