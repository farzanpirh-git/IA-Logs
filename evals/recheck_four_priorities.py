"""Reuse the real 43-scenario archive/observations; update only isolated candidate finals."""
import hashlib
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from backend.adapters.database import connect
from backend.adapters.candidate_scoring import run
from backend.domain.candidate_priority import POLICY_VERSION
from backend.worker.archive import main as archive_main
from backend.worker.dispatch import dispatch
from evals.final_priority_evaluation import totals


def main():
 root=Path(sys.argv[1]);db=connect()
 assert POLICY_VERSION=='final-priority-v2'
 assert db.execute('SELECT count(*) FROM log_events').fetchone()[0]==116
 original=json.loads((root/'cases.json').read_text());catalog=json.loads(Path('/app/evals/fixtures/scoring-final-priority.json').read_text())
 expected={c['case']:c['expectedFinal'] for c in catalog['cases']}
 assert set(expected)=={c['case'] for c in original} and len(expected)==43
 # Save the new expected labels before recomputing. Keep original snapshots immutable.
 for name in ['cases.json','candidate-results.json','candidate-diagnostics.json']:
  backup=root/(name.removesuffix('.json')+'-v1.json')
  if not backup.exists():backup.write_bytes((root/name).read_bytes())
 revised=[dict(c,expectedFinal=expected[c['case']]) for c in original]
 (root/'labels-four-priorities-before-evaluation.json').write_text(json.dumps(dict(policy=POLICY_VERSION,cases=revised),indent=2)+'\n')
 (root/'cases.json').write_text(json.dumps(revised,indent=2)+'\n')
 before=totals(db);observations=[tuple(r) for r in db.execute('SELECT * FROM candidate_observations ORDER BY identity')]
 capture_dir=root/'captured-emails'
 captures={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in capture_dir.glob('*.json')}
 prior={r['event_id']:r['priority'] for r in db.execute('SELECT event_id,priority FROM candidate_final')}
 run(root,root)
 actual={r['event_id']:r['priority'] for r in db.execute('SELECT event_id,priority FROM candidate_final')}
 assert all(actual[k]==('P4' if v=='unassessed' else v) for k,v in prior.items())
 run(root,root)
 output=io.StringIO()
 # Normal importer with real configured Kev; no model mock, checkpoints must skip inference.
 with patch.object(sys,'argv',['archive',str(root),'--scorer','kev']),redirect_stdout(output):archive_main()
 replay=json.loads(output.getvalue().splitlines()[-1]);assert replay['scorer_calls_this_run']==0
 after=totals(db);assert before==after,(before,after)
 assert observations==[tuple(r) for r in db.execute('SELECT * FROM candidate_observations ORDER BY identity')]
 assert dispatch(db,capture_dir)==0
 assert captures=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in capture_dir.glob('*.json')}
 results=json.loads((root/'candidate-results.json').read_text());assert all(r['passed'] for r in results)
 counts=dict(db.execute('SELECT priority,count(*) FROM candidate_final GROUP BY priority'))
 assert counts==dict(P1=12,P2=37,P3=9,P4=58),counts
 diagnostics=json.loads((root/'candidate-diagnostics.json').read_text())
 reasons={d['finalDecision']['reasonCode'] for d in diagnostics if d['finalDecision']['priority']=='P4'}
 assert reasons=={'insufficient_evidence','missing_or_untrusted_source','routine_success','confirmed_recovery'}
 runs=[json.loads(s) for s in (root/'candidate-runs.jsonl').read_text().splitlines()]
 assert all(r['scoringCalls']==0 for r in runs[-2:])
 result=dict(policy=POLICY_VERSION,scenariosPassed=len(results),counts=counts,before=before,after=after,
  archiveReplay=replay,candidateAdditionalScoringCalls=0,newQueuedEmails=0,newCaptures=0,existingCaptureCount=len(captures),
  p4ReasonCodes=sorted(reasons),observationsUnchanged=True,higherPrioritiesUnchanged=True)
 (root/'four-priorities-verification.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
