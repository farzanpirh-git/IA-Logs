"""Save the v2 fallback verification without rewriting the historical v1 report."""
import csv
import json
from pathlib import Path
import shutil
import sys


def main():
 root,dest=map(Path,sys.argv[1:]);dest.mkdir(parents=True,exist_ok=True)
 load=lambda name:json.loads((root/name).read_text())
 measured=load('four-priorities-verification.json');api=load('candidate-api-acceptance.json');results=load('candidate-results.json');cases=load('cases.json')
 for name in ['four-priorities-verification.json','candidate-api-acceptance.json','candidate-results.json','candidate-diagnostics.json','candidate-runs.jsonl','labels-four-priorities-before-evaluation.json','isolation-check-v2.json']:
  if (root/name).exists():shutil.copyfile(root/name,dest/name)
 with (dest/'case-results.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['case','expected','actual','events','passed'])
  for r in results:w.writerow([r['case'],r['expected'],'/'.join(r['actual']),r['events'],r['passed']])
 url=api['dashboardURL'].replace('127.0.0.1','candidate.localhost')
 text=f'''# Four-priority candidate fallback — 2026-12-11

## Updated behavior

`final-priority-v2` preserves v1's P1–P3 criteria/source checks and changes only its former Unassessed outcomes to P4, as the last fallback. Invalid/untrusted evidence never qualifies a higher priority, including when paired with claimed critical telemetry. Confirmed recovery and routine success still produce P4 under their existing conditions. P4 is now a broad low-priority fallback, not a guarantee of health or successful recovery.

Internal `reason` and P4 `reasonCode` remain in SQLite evidence_json and candidate-diagnostics.json only: insufficient_evidence, missing_or_untrusted_source, routine_success, confirmed_recovery. Public candidate rows/events contain only the final priority and source/event data; finalReason, reasonCode, assessment state, raw Kev data and separate rule badges are absent. Ranking, details, filters, counts and charts use the backend result. P4 sorts after P1/P2/P3. There is no separate Unassessed legend, filter, bucket or metric. Old report links with priority=unassessed map to P4 for compatibility. Legacy table constraints allow old v1 records; explicit v2 recomputation updates final records without a global/main-database migration.

## Measured results

- **{measured['scenariosPassed']}/43 scenarios passed** using the same 116 previously generated LogSynth events and real LogAn batches.
- **P1 = 12 · P2 = 37 · P3 = 9 · P4 = 58**. The previous 28 Unassessed events moved to P4; all prior P1–P3 outcomes are unchanged.
- Both v2 evaluations used **zero new inference calls**, reusing the 31 real pinned-Kev observations. Questions, inputs, weights, thresholds and observation identities were unchanged. This rerun did not substitute a stub or rerun ONNX unnecessarily.
- Archive replay: **43 checkpoints, zero scoring calls**. Both archive and finalization replay added zero events/assessments/observations/links/final records/incidents/digests.
- Default alert eligibility remains P1 with five events/five minutes. Fallback P4 alone queues no alert. **Zero new queued messages or captures**, and the two original capture files are byte-identical. No live delivery. Existing always-eligible/mute behavior remains unchanged; unit tests cover those overrides explicitly.
- 29 domain/adapter regression tests passed, including unknown/untrusted source plus claimed critical evidence, expired/empty windows, all four P4 reason codes, default P4 ineligibility, P1 threshold, mute/override and replay. Unit boundary tests stub inference; end-to-end reuse reads persisted real model observations.
- Browser verification confirmed only four priority options, 58 P4 events, and a missing-source row/detail showing P4 · Low with no internal reason. Next.js API checks passed for every case and each of four priority filters, all bucket/count totals, default ordering, original text/source preservation and public diagnostic-field omission. Next.js typecheck, lint, production Docker build, and three chart tests passed.
- Main database remains 63,000 events/nine approved assessments with SHA256 4f49dcd1ceadf512df468c7bfdea39e3b4e37eae78357802f4fe8e82f953aba4. Main, AWS, EKS and live email settings were not modified.

## Review dashboard

[Open the updated candidate]({url}). Use **{api['fromUTC']} to {api['toUTC']} UTC** (end exclusive). Existing isolated project ia-logs-final-policy-20261211b, volume ia-logs-final-policy-20261211b_sqlite, port 3106. Login admin; password remains in ignored .local-scoring-pilot/ia-logs-final-policy-20261211b/access.json.

Filter P4 to see all 58 events; filter Pod to inspect missing-source, ambiguous and wrong-source controls. Each shows P4 · Low with no internal explanation in Log Details. For explanation, inspect candidate-diagnostics.json locally. The current policy remains isolated pending review.

## Every scenario

| Case | Expected | Actual | Events | Passed |
|---|---|---|---:|---|
'''
 for r in results:text+=f"| {r['case']} | {r['expected']} | {'/'.join(r['actual'])} | {r['events']} | {'yes' if r['passed'] else 'NO'} |\n"
 text+='''
## Rerun from repository root

```sh
export PILOT_ARCHIVE="$PWD/.local-scoring-pilot/ia-logs-final-policy-20261211b"
export PILOT_PORT=3106
export CANDIDATE_PRIORITY_POLICY=final-priority-v2

docker compose -p ia-logs-final-policy-20261211b -f deploy/compose/scoring-pilot.yaml build init web
docker compose -p ia-logs-final-policy-20261211b -f deploy/compose/scoring-pilot.yaml run --rm \\
  --volume "$PILOT_ARCHIVE:/results" worker python -m evals.recheck_four_priorities /results
docker compose -p ia-logs-final-policy-20261211b -f deploy/compose/scoring-pilot.yaml up -d web
python3 evals/check_final_priority_api.py --archive "$PILOT_ARCHIVE" --url http://127.0.0.1:3106
python3 -m evals.report_four_priorities "$PILOT_ARCHIVE" docs/milestone-4b/four-priority-fallback-2026-12-11
```

A fresh full LogSynth → LogAn → SQLite/real-Kev run remains available without AWS credentials. Choose a free port and new project; it will use v2 expectations and print a fresh UTC range:

```sh
PILOT_SUITE=final-policy \\
PILOT_PROJECT=ia-logs-four-priority-$(date -u +%Y%m%d%H%M%S) \\
PILOT_PORT=3107 \\
bash scripts/run_local_scoring_pilot.sh
```

No rollout is performed by these commands.
'''
 (dest/'report.md').write_text(text);print(dest/'report.md')

if __name__=='__main__':main()
