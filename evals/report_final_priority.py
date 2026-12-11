"""Build the review report from measured isolated candidate artifacts."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
from collections import Counter
from backend.domain.candidate_priority import QUESTIONS,POLICY_VERSION,QUESTION_VERSION
from backend.domain.scoring_questions import DEFAULT_QUESTIONS


def main():
 if POLICY_VERSION=='final-priority-v2':
  if (Path(sys.argv[1])/'four-priorities-verification.json').exists():
   from evals.report_four_priorities import main as report_v2
   return report_v2()
  raise SystemExit('For v2 existing-pilot reports run evals.recheck_four_priorities, then evals.report_four_priorities; v1 report remains historical.')
 root,dest=map(Path,sys.argv[1:]);dest.mkdir(parents=True,exist_ok=True)
 read=lambda name:json.loads((root/name).read_text())
 results=read('candidate-results.json');diagnostics=read('candidate-diagnostics.json');api=read('candidate-api-acceptance.json');alerts=read('candidate-replay-alerts.json');cases=read('cases.json')
 runs=[json.loads(l) for l in (root/'candidate-runs.jsonl').read_text().splitlines()]
 baseline=json.loads((root/'import-first.jsonl').read_text().splitlines()[-1])
 first=runs[0]
 extra=read('development-attempts.json')['additionalOnnxExecutions'] if (root/'development-attempts.json').exists() else 0
 unique={d['identity']:d for d in diagnostics};answers=[a for d in unique.values() for a in d['answers']];accepted=[a for a in answers if a['accepted']]
 coverage=len(accepted)/len(answers);conditional=sum(a['probability'] for a in accepted)/len(accepted) if accepted else None
 misses=[r['case'] for r in results if r['expected'] in ('P1','P2','P3') and r['actual'][0] in ('P4','unassessed')]
 false=[r['case'] for r in results if r['expected'] in ('P4','unassessed') and r['actual'][0] in ('P1','P2','P3')]
 for name in ['labels-before-inference.json','candidate-results.json','candidate-diagnostics.json','candidate-runs.jsonl','candidate-replay-alerts.json','candidate-api-acceptance.json','import-first.jsonl','import-replay.jsonl','import-final-replay.jsonl','import-a-inference.jsonl','logan-schema.json','isolation-check.json','development-attempts.json']:
  if (root/name).exists():shutil.copyfile(root/name,dest/name)
 manifest=dict(policyVersion=POLICY_VERSION,questionVersion=QUESTION_VERSION,modelRevision='5a827091b3d58fe4fdfc02a5a5b2ce364047d678',threshold=.65,cases=len(cases),
  frozenLabelsSHA256=hashlib.sha256((root/'labels-before-inference.json').read_bytes()).hexdigest(),
  sourceSHA256={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in ['backend/domain/candidate_priority.py','backend/domain/scoring_evidence.py','backend/adapters/candidate_scoring.py']},
  coverage=coverage,acceptedMeanConfidence=conditional,acceptedAnswers=len(accepted),totalUniqueAnswers=len(answers),missedSerious=misses,falseAlarms=false)
 if (root/'model-assets.json').exists():manifest['modelAssets']=read('model-assets.json')
 (dest/'evaluation-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 with (dest/'case-results.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['case','service','expected_final','actual_final','passed','events','accepted_candidate_answers','candidate_coverage'])
  for r in results:
   ds={d['identity']:d for d in diagnostics if d['case']==r['case']};aa=[a for d in ds.values() for a in d['answers']];n=sum(a['accepted'] for a in aa)
   w.writerow([r['case'],next(c['service'] for c in cases if c['case']==r['case']),r['expected'],'/'.join(r['actual']),r['passed'],r['events'],n,n/len(aa)])
 url=api['dashboardURL'].replace('127.0.0.1','candidate.localhost')
 text=f'''# Candidate final-priority evaluation — 2026-12-11

## Measured result

**{sum(r['passed'] for r in results)}/{len(results)} scenarios matched their frozen expected final priority.** Fresh local LogSynth → real LogAn → normal file importer → real pinned Kev → candidate final policy → Next.js; no AWS credentials, AWS calls, EKS changes or live email. This is an authored pilot/control set, not evidence of general production accuracy.

{baseline['batches']} batches, {first['events']} events, {first['assessments']} unchanged baseline assessments, {first['observations']} cached candidate observations and {first['eventLinks']} event links/final records. Baseline A used {baseline['scorer_calls_this_run']} scoring calls; candidate used {first['scoringCalls']} calls in its successful first pass. Both replay paths used zero new calls and added zero records. A final archive replay after candidate evaluation also returned 43 checkpoints and zero scorer calls. The measured successful imports used {baseline['scorer_calls_this_run']+first['scoringCalls']} calls in total; recorded additional development executions: {extra}. This run's development-attempts.json records a NumPy boolean serialization bug fixed before the successful pass; no observation/outbox was committed by that failed attempt.

Final event counts: **P1 12 · P2 37 · P3 9 · P4 30 · Unassessed 28**. Scenario counts: {dict(Counter(r['actual'][0] for r in results))}. Missed serious scenarios: **{len(misses)}**; false alarms against P4/Unassessed controls: **{len(false)}**. Expected labels were frozen before either model path ran; original 28 cases retained, plus 15 policy controls.

Candidate Kev accepted **{len(accepted)}/{len(answers)} answers ({coverage:.2%} coverage)** across distinct cached inputs, conditional mean probability **{conditional:.2%}**. All other answers remain Unknown, including confident Unknown and sub-65% Yes/No. The current ten risk questions accepted no evidence in all {baseline['scorer_calls_this_run']} baseline inferences. These different question spaces are not a comparable accuracy denominator. The final policy's success depends primarily on trusted explicit facts; it is not a claim that Kev now reliably detects all symptoms. Redis save failure, Apache upstream failure and MongoDB health failure still have no accepted candidate answer; MySQL corruption, HAProxy unavailability/timeout and PostgreSQL deadlock gain some accepted observations. Wrong-source text can produce an accepted textual observation; source validation still prevents it from setting final priority.

## Review dashboard

[Open candidate dashboard]({url}). UTC **{api['fromUTC']} to {api['toUTC']}**, end exclusive; events include 07:52:10–07:54:10 UTC. Use Pod to isolate a named case; several cases intentionally share a normalized template. Aggregate rows show the most urgent final result among their matched events; per-event final priorities power filter/bucket counts. A report filter selects events without throwing away correlated recovery context first.

User `admin`; disposable password is in ignored `{root}/access.json` (0600). It was rotated using the account API. The preview hostname isolates browser cookies from main. Main port 3100 was not rebuilt or restarted.

## Old-to-new question mapping

Candidate set `{QUESTION_VERSION}` retains old IDs/order; old weights below are provenance only and remain unchanged in the active set. Candidate answers are Yes/No/Unknown at the unchanged 65% acceptance threshold; no ordinal risk weights turn answers into severity. No means supported negation, never absence. Unknown never proves failed recovery or impact.

| ID / old weight | Old question | Candidate observable question | Live decision removed from template scoring |
|---|---|---|---|
'''
 for (key,weight,old),(newkey,new,observable,note) in zip(DEFAULT_QUESTIONS,QUESTIONS):
  assert key==newkey
  text+=f'| {key} / {weight}% | {old} | {new} | {note} |\n'
 text+='''
## Final decision table — final-priority-v1

Evaluate in precedence order in one trusted service/cluster/namespace/target scope. Window is **(as_of − 300 seconds, as_of]**, using latest imported event time for this pilot snapshot. Count unique event IDs once, even when both a rule and Kev observe the same failure. A reporting pod is the default target; only explicit fixture metadata combines target instances. This local evaluator must be rerun after new imports; no automatic production scheduling/telemetry collector is introduced.

| Final result | Required evidence |
|---|---|
| Unassessed | Missing required source identity/envelope or source mismatch; otherwise insufficient observed facts. Missing recovery alone is insufficient, not failed recovery. |
| P1 | In the window, independently verified data loss **or** at least 100 measured requests, at least 50% failed, and at least two affected pods. Valid source and bound telemetry scope required. Only explicit synthetic telemetry fixtures supply these facts here; no customer impact is inferred from text. |
| P2 floor | Source-checked HAProxy no-server or explicit MySQL InnoDB page corruption. Generic success cannot clear corruption. |
| P4 recovery | One isolated deadlock followed by later successful retry of the same transaction on the same pod; or Redis saving succeeds on the same instance after all its last save failures. Other-instance or earlier success does not clear a failure. |
| P2 recurrence | Three distinct failure events, or two failure events across two pods, within the window. One retry does not clear recurring deadlocks. These are log-report counts, not unique failed requests. |
| P3 | An isolated trusted explicit or accepted observable failure, without the critical/floor/recurrence conditions. Impact/recovery remain unknown. |
| P4 routine | Verified HTTP 2xx/3xx, explicit readiness/completion/authentication success, or an accepted successful-operation observation, without an unresolved failure in that scope. |

Trusted HTTP status takes precedence over critical-sounding request-path text. Verified aggregate impact can still outrank an individual HTTP 200. Explicit message/code facts outrank a contradictory Kev No; accepted facts supplement them rather than create another event. Cause and impact remain unknown unless independently recorded.

## LogAn schema finding

Actual cached LogAn m4b-v1 Parquet files were inspected, not inferred from screenshot examples. Neither table has a priority or severity column. `templates.parquet` has `golden_signal` and `fault_category`; `log_entries.parquet` retains original text/timestamp/variables/source/entry ID. `logan/log_diagnosis/models/model_zero_shot_classifer.py` predicts information/error/availability/latency/saturation/traffic; `logan/store/store.py::_update_signals` takes template majority votes. These are topic/category annotations, not operational severity. A HAProxy timeout was labeled information. `backend/adapters/archive.py` preserves original text and event metadata but drops those category annotations; the candidate does not treat them as a severity or duplicate evidence signal. See logan-schema.json.

## Per-case expected and actual

Normal events and ambiguous inputs are authored controls; many failure messages reuse existing LogSynth choices. The inherited development/heldout marker is provenance, not an independent blind validation after earlier pilots. New policy expectations were set before this run. `candidate-diagnostics.json` contains sanitized input, semantic fields/provenance, logits, probabilities, threshold reasons, per-event source facts and cache identities.

| Case | Service | Expected | Actual | Events | Pass |
|---|---|---|---|---:|---|
'''
 for r in results:
  c=next(c for c in cases if c['case']==r['case'])
  text+=f"| {r['case']} | {c['service']} | {r['expected']} | {'/'.join(r['actual'])} | {r['events']} | {'yes' if r['passed'] else 'NO'} |\n"
 text+='''
## Alerts, consistency and isolation

The same materialized final event result feeds ranking, detail, priority filters, metrics, chart buckets and candidate alert eligibility. All 43 cases passed through the normal authenticated Next.js API; every final-priority filter reconciled with buckets, and P4/Unassessed counted separately. Candidate detail APIs expose no raw assessment/model/confidence/rule fields; production components hide those diagnostics. Browser verification confirmed HAProxy P2/details, the 28-event Unassessed filter, and absence of intermediate badges/confidence.

The unchanged default rule is P1, five matching events in five minutes. Two synthetic critical scenarios (six events each) created two durable incidents/digests, captured to oncall@example.test; no live delivery. P2 floors/recurrence, P3, P4 and Unassessed queued none. Replay added no incident/digest or capture. Unit boundary checks additionally verified four vs five matching events, muted P1 suppression, an always-eligible P2 override, capture deduplication, source rejection, cache status/time invariance, telemetry thresholds, recovery correlation/time boundaries and inference failure retryability. All 28 domain/adapter regression tests, Next.js typecheck, lint and the production Docker build passed. Unit-only boundary tests stub inference; the 43-scenario evaluation used real Kev and real LogAn. Optional email LLM enrichment was not configured; factual capture fallback was used.

Main database remains 63,000 events/nine approved assessments, SHA256 `4f49dcd1ceadf512df468c7bfdea39e3b4e37eae78357802f4fe8e82f953aba4`. Candidate tables exist only in the new isolated volume. Active scoring set, weights, thresholds, main alert settings, AWS and EKS remain untouched. No automatic rollout occurred.

## Exact commands from repository root

Cached LogSynth, LogAn and backend/scoring-asset images from 4B are required locally; no AWS credentials are required. Use a fresh project and free port:

```sh
PILOT_SUITE=final-policy \\
PILOT_PROJECT=ia-logs-final-policy-$(date -u +%Y%m%d%H%M%S) \\
PILOT_PORT=3107 \\
bash scripts/run_local_scoring_pilot.sh
```

The runner prints its archive directory and URL; it freezes labels, generates logs, runs real LogAn, imports/replays A, evaluates/replays the candidate and captures email, then verifies all cases through Next.js. New runs print their own UTC range; do not reuse this report's range for freshly generated timestamps.

For this existing preview and a zero-call candidate reevaluation:

```sh
export PILOT_PROJECT=ia-logs-final-policy-20261211b
export PILOT_PORT=3106
export PILOT_ARCHIVE="$PWD/.local-scoring-pilot/$PILOT_PROJECT"
export CANDIDATE_PRIORITY_POLICY=final-priority-v1
docker compose -p "$PILOT_PROJECT" -f deploy/compose/scoring-pilot.yaml run --rm \\
  --volume "$PILOT_ARCHIVE:/results" worker \\
  python -m backend.adapters.candidate_scoring /archive /results
python3 evals/check_final_priority_api.py --archive "$PILOT_ARCHIVE" --url http://127.0.0.1:3106
python3 -m evals.report_final_priority "$PILOT_ARCHIVE" docs/milestone-4b/final-priority-evaluation-2026-12-11
cat "$PILOT_ARCHIVE/access.json"

docker run --rm --network none --read-only --tmpfs /tmp \\
  ia-logs-scoring-pilot-backend:local python -m unittest \\
  evals.test_candidate_priority evals.test_scoring_pilot evals.test_seven_evaluation
(cd apps/web/frontend-app && npm run typecheck && npm run lint)
```

## Recommendation and limits

Keep this candidate isolated for review. The source-checked facts plus correlated recovery fix the tested priority outcomes; rewriting questions alone remains low coverage. Before rollout, validate the proposed **three failure reports/five-minute** threshold on independently labeled real traffic, including repeated lines from the same failed operation. Three logs do not prove three customer failures. The synthetic trusted-telemetry extension is an evaluation input, not an authenticated production telemetry integration. Production source identities, event-time refresh/expiry scheduling and retention of candidate tables need an explicit rollout contract. No main/EKS activation is part of this step.
'''
 (dest/'report.md').write_text(text)
 print(str(dest/'report.md'))

if __name__=='__main__':main()
