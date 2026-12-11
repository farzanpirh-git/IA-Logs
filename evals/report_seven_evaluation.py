"""Build a review report from completed local evaluation artifacts; no inference."""
import csv,json,shutil
from pathlib import Path
import sys


def main():
 root,out=map(Path,sys.argv[1:]);out.mkdir(parents=True,exist_ok=True)
 rows=json.loads((root/'abc-results.json').read_text());s=json.loads((root/'abc-summary.json').read_text());cases=json.loads((root/'cases.json').read_text())
 acceptance=json.loads((root/'acceptance.json').read_text());audit=json.loads((root/'audit.json').read_text())
 assert len(rows)==28 and len(acceptance['cases'])==28 and all(x['passed'] for x in acceptance['cases'])
 assert audit['emails']==0 and audit['active_set']==1 and audit['scoring_sets']==1 and not audit['aws_credentials_present']
 assert s['all']['A']['coverage']==0 and s['all']['B']['coverage']==0
 for name in ['abc-results.json','abc-summary.json','evaluation-manifest.json','labels-before-inference.json','cases.json','acceptance.json','audit.json','import-first.jsonl','import-replay.jsonl','development-summary.json','heldout-summary.json']:
  shutil.copyfile(root/name,out/name)
 rules=[]
 for case in cases:
  detail=json.loads((root/(case['case']+'-detail.json')).read_text());actual=detail['row']['investigationSuggestion'];actual_id=actual['ruleId'] if actual else None
  assert actual_id==case['expectedRule']
  rules.append(dict(case=case['case'],split=case['split'],service=case['service'],expected=case['expectedRule'],actual=actual_id,passed=actual_id==case['expectedRule'],events=detail['events']['total']))
 (out/'rule-results.json').write_text(json.dumps(rules,indent=2)+'\n')
 with (out/'case-results.csv').open('w',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=['case','split','service','expected','A','A_coverage','B','B_coverage','C_accepted','C_coverage','missed_serious','rule','events']);writer.writeheader()
  for r in rows:
   writer.writerow(dict(case=r['case'],split=r['split'],service=r['service'],expected=json.dumps(r['expected']),A=r['A']['assessmentState'],A_coverage=r['A']['coverage'],B=r['B']['assessmentState'],B_coverage=r['B']['coverage'],
       C_accepted='; '.join(a['id']+'='+a['effective']+f" ({a['probability']:.4%})" for a in r['C']['answers'] if a['accepted']) or 'Unknown',C_coverage=r['C']['coverage'],
       missed_serious='; '.join(a['id'] for a in r['C']['answers'] if a['id'] in ('backend_unavailable','page_corruption','operation_failure') and r['expected'][a['id']]=='yes' and a['effective']!='yes'),rule=r['expectedRule'] or '',events=3))
 with (out/'question-results.csv').open('w',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=['case','split','variant','question','top','probability','accepted','effective','expected','probabilities']);writer.writeheader()
  for r in rows:
   for variant in ['A','B','C']:
    for a in r[variant]['answers']:writer.writerow(dict(case=r['case'],split=r['split'],variant=variant,question=a['id'],top=a['top'],probability=a['probability'],accepted=a['accepted'],effective=a['effective'],expected=r['expected'].get(a['id'],'not the same question space'),probabilities=json.dumps(a['probabilities'])))
 p=lambda v:f'{100*v:.2f}%'
 lines=['# Seven-service local scoring evaluation — 2026-12-11','',
 '**Recommendation: keep the source-checked rules as local advisory pilot suggestions; do not replace the active priority scorer with C yet.** Cleaner evidence alone did not overcome the current question set’s abstention. Cleaner input plus observable questions recovered explicit corruption and no-server facts, but still missed most operation failures.','',
 '## Scope and isolation','',
 'Read the repository instructions, Kev diagnosis and prior pilot report before implementation. Reused `scripts/run_local_scoring_pilot.sh`, the existing LogSynth generator/templates, local LogAn CLI and normal archive importer. Fresh project: `ia-logs-eval-seven-20261211`, fresh volume `ia-logs-eval-seven-20261211_sqlite`, loopback port **3105**, capture-only email. No AWS credentials, EKS, S3/SQS/Lambda or live SES calls were used. Original main/previous pilot containers were not restarted.','',
 'Main database before/after: **63,000 events, nine approved assessments**, identical SHA256 `4f49dcd1ceadf512df468c7bfdea39e3b4e37eae78357802f4fe8e82f953aba4`. The active scoring algorithm/questions/weights/65% threshold and version `kev-q4-5a827091-template-v1` remain unchanged. B/C are offline experiments, not saved scoring sets or assessments.','',
 '## Review dashboard','',
 '[Open all seven services](http://evaluation.localhost:3105/?preset=custom&from=2026-12-11T06%3A54&to=2026-12-11T06%3A56&cluster=local-scoring-pilot&namespace=log-generators). UTC From **2026-12-11 06:54**, To **06:56**; actual events at **06:55:19 UTC**. Use the custom range after the events age out of Last hour. `evaluation.localhost` was browser verified and isolates the login cookie from main/EKS/previous pilot. Fallback is 127.0.0.1:3105.','',
 'User `admin`; the disposable password is in ignored `.local-scoring-pilot/ia-logs-eval-seven-20261211/access.json` (0600), not in versioned results. First-login rotation used the normal account API.','',
 'The UI shows **84 matching events, seven services, 28 Unassessed patterns, 84 Unassessed events, four investigation suggestions, zero assessed high/critical patterns**. Only A is stored/displayed as Kev’s assessment. B/C results live in this report/artifacts. Browser verification opened MySQL details and verified its rule source, separate Kev model/version and unknown customer impact/root cause; HAProxy base/variant suggestions and normal rejection were also visible. Wrong-source rows show no suggestion.','',
 '## Frozen set and labels','',
 '28 cases, each with three freshly timestamped LogSynth events: **21 development, seven held out until the final inference phase**. Every service has routine, explicit-failure and ambiguous coverage. Existing error choices are reused where available; new normal/ambiguous/source-spoof/variant cases are explicitly labeled synthetic controls and use the same generator with derived templates. No hand-written Parquet was used. Local LogAn wrote 28 real paired Parquet batches and completion manifests.','',
 'Labels were saved to `labels-before-inference.json` before model work. Yes means an explicit observable claim; No requires explicit negation or a mutually exclusive successful result for that operation; absent/ambiguous facts are Unknown. Customer impact, root cause and present urgency have no supporting evidence here and remain unknown. Text symptom labels and rule source eligibility are separate: a MySQL-looking payload from Redis can say “page corrupted” without qualifying the MySQL rule.','',
 'Held-out cases: HAProxy ambiguous status, PostgreSQL ambiguous transaction, MongoDB ambiguous health, HAProxy billing-backend variant, MySQL alternate page-corruption wording, Apache alternate connection failure, and HTTP 200 `/ready` variant. Questions/cleaner/rules were fixed before inference; development ran first and heldout last, with no tuning between phases. These are authored synthetic holdouts, not a statistically independent production corpus. The two rule grammars were predeclared; their variant matches demonstrate that scope, not universal unseen-message coverage.','',
 '## A/B/C inputs and method','',
 '- **A:** exact current service/stream/normalized-template state, ten current questions and six current risk options/weights. Captured the actual normal worker inference (unmodified scorer math), then asserted the offline risk aggregation equals stored A priority/score/confidence. This avoids a second A inference.','- **B:** cleaner input, the same current ten questions/six options/weights.','- **C:** identical cleaner input as B, five observable Yes/No/Unknown questions, equal weights, same 65% acceptance. C extracts facts; it does not generate a risk priority or urgency.','',
 'All variants use the exact packaged pinned Kev Q4 revision `5a827091b3d58fe4fdfc02a5a5b2ce364047d678`. A is imported normally; B/C run in a network-disabled, read-only-root container with no SQLite mount. Zero accepted weight is Unassessed; conditional confidence is unavailable, not 0% certainty, when there are no accepted answers.','',
 'Cleaner evidence retains service and semantic message literals, strips recognized timestamp/process/thread/connection envelopes, and parses literal HTTP access status, AH/MY codes and component claims from the original. The original event and Kubernetes metadata remain untouched. The two HTTP controls have known status **200** despite LogAn replacing the template number with `<:NUM:>`; MySQL’s literal `MY-013183` / InnoDB is recovered from the original. Missing originals/normalized-away values are unit-tested to remain unknown. No labels, event counts or time windows enter model evidence.','',
 'A future cache cannot blindly adopt representative-event status/code fields: split or enrich the cache identity with stable discriminating fields, or prove them invariant within the template, and use a new preprocessing/model/question version. No cache policy change is implemented here.','',
 'C questions:']
 manifest=json.loads((root/'evaluation-manifest.json').read_text())
 for i,(key,q) in enumerate(manifest['simpleQuestions'],1):lines.append(f'{i}. `{key}` — {q}')
 lines += ['', '## Summary','', '| Split / run | Accepted coverage | Mean confidence among accepted | No accepted answers | Serious facts detected / labeled | False-positive serious facts |', '|---|---:|---:|---:|---:|---:|']
 for split in ['all','development','heldout']:
  for variant in ['A','B','C']:
   m=s[split][variant];conf='unavailable' if m['acceptedMeanConfidence'] is None else p(m['acceptedMeanConfidence'])
   fact=f"{m['serious_detected']}/{m['serious_yes']}" if variant=='C' else 'different question space'
   fp=str(m['false_positive_symptoms']) if variant=='C' else str(m['elevated_without_serious_label'])+' elevated normal/ambiguous cases'
   lines.append(f"| {split} {variant} | {p(m['coverage'])} | {conf} | {m['unassessedCases']}/{m['cases']} | {fact} | {fp} |")
 lines += ['',
 'A/B did not surface any of the 13 serious-labeled cases as assessed P1/P2; all were Unassessed. This is a screening gap, not a claim that these broad risk questions have interchangeable fact labels or that customer impact is proven. C recovered **7/15 serious facts (46.7%)**, missing **8/15**. Those seven detections occur in seven of 13 serious cases; six serious cases received no accepted serious fact.','',
 'C missed eight of nine explicit operation-failure labels: HAProxy timeout, Apache upstream read failure, Redis saving failure, PostgreSQL deadlock, MongoDB lost health response, held-out Apache connection failure, and the failure facet of the two InnoDB assertion payloads (including the wrong-source control). It nevertheless detected page corruption in those payloads. Nginx timeout was the only accepted operation-failure answer. C recognized all three explicit page-corruption and all three no-server text cases, including wrong-source text; rules independently reject the latter.','',
 'C recognized one of two HTTP 200 controls: `/health` accepted Yes at 72.5%, but the held-out `/ready` case stayed Unknown despite the same parsed status. This limits confidence in generalization. Normal completion/recovery labels largely remained Unknown.','',
 'There were **zero accepted false-positive serious facts and zero unsupported accepted answers** in this set. Only eight of 140 C answers were accepted, so this is low coverage, not validated production precision. Total C agreement is 117/140 versus an always-Unknown baseline of 109/140; the high agreement is dominated by Unknown labels. On heldout, C detects 2/3 serious facts, misses the Apache failure, and has no accepted false positives; A/B remain fully Unassessed.','',
 'The previous pilot’s 20% coverage used two questions/five examples; this run uses five questions/28 examples. Those percentages are not directly comparable. B isolates cleaner input under current questions and remains 0%; C changes the question/option task as well, so improved corruption extraction cannot be attributed to cleaning alone.','',
 '## Per-case results','',
 'Every A/B cell below is its visible assessment state and coverage; stored A fallback priority remains P4. C lists **accepted** answers only; all other answers are effectively Unknown. The complete expected five-answer vector and all probabilities are in the CSV/JSON.','',
 '| Case / split | Expected non-Unknown observations | A | B | C accepted observations (probability) | C coverage | Local rule suggestion |', '|---|---|---|---|---|---:|---|']
 for r in rows:
  expected='; '.join(k+'='+v for k,v in r['expected'].items() if v!='unknown') or 'Unknown'
  actual='; '.join(a['id']+'='+a['effective']+f" ({100*a['probability']:.1f}%)" for a in r['C']['answers'] if a['accepted']) or 'Unknown'
  rule='HAProxy P2' if r['expectedRule']=='local-haproxy-no-server-v1' else 'MySQL P2' if r['expectedRule'] else 'None'
  lines.append(f"| {r['case']} ({r['split']}) | {expected} | Unassessed, 0% | Unassessed, 0% | {actual} | {p(r['C']['coverage'])} | {rule} |")
 lines += ['', '## Rules evaluated separately','',
 '| Rule | Expected positives matched | Other cases rejected | Wrong-source phrase rejected | Result |',
 '|---|---:|---:|---|---|',
 '| HAProxy no-server | 2/2 | 26/26 | nginx HAProxy-shaped payload | PASS |',
 '| MySQL explicit InnoDB page corruption | 2/2 | 26/26 | Redis MySQL-shaped payload | PASS |','',
 'Both return an advisory **P2 · Investigate** with their rule ID/source; this is a local investigation suggestion, not a new approved platform priority. MySQL is independently gated by `LOCAL_MYSQL_PILOT=1` and `IA_LOGS_PROFILE=local`, plus expected cluster/namespace/stream/service/container/pod and a complete ERROR/MY-code/InnoDB envelope. It accepts only the two declared explicit page assertions. The existing HAProxy rule is unchanged. Normal, ambiguous, embedded/trailing/multiline and wrong-source cases are rejected; nonlocal profile/flag-off behavior is unit tested. Both rules remain read-only projections, so they cannot create incidents/emails or replace Kev.','',
 '## Replay and email','',
 '| Measurement | First import | Same archive replay |','|---|---:|---:|',
 '| Batches / raw identities | 28 / 28 | 28 / 28 |',
 '| Events / minute-rollup occurrences | 84 / 84 | 84 / 84 |',
 '| Stored real Kev assessments | 28 | 28 |',
 '| Scoring calls during command | 28 | **0** |',
 '| Outcome | 28 imported | 28 checkpoints |','',
 'Database audit after evaluation: **zero alert-email records**, capture delivery, one scoring set / active set 1, no AWS profile/credential variables in the test app. A assessment SHA256 `'+audit['assessmentsSHA']+'`. B/C cannot mutate these records because their container has no database mount.','',
 '## Recommendation','',
 'Retain Unassessed, and keep both narrowly scoped rules as local, separately sourced advisory suggestions for review. C is a useful candidate for shadow observable extraction—especially explicit page corruption—but its 46.7% serious-fact recall, missed routine outcomes and held-out HTTP inconsistency are insufficient to replace the priority policy or drive email. Expand independently authored held-out failure/negative/source-spoof cases before considering adoption. Any approved clean-input/observable model rollout needs a new scoring configuration/version and cache discrimination for structured status/code values; event counts/windows should stay in alert evaluation. No promotion is performed.','',
 '## Exact rerun commands from repo root','',
 'Uses already-cached LogSynth/LogAn/backend images from 4B preparation; no ECR login or AWS profile is needed. Frontend public dependency downloads may be needed if build caches are absent. Use an unused port and fresh project name:', '',
 '```sh',
 'PILOT_SUITE=seven-service \\',
 'PILOT_PROJECT="ia-logs-seven-$(date -u +%Y%m%d%H%M%S)" \\',
 'PILOT_PORT=3106 \\',
 'scripts/run_local_scoring_pilot.sh',
 '```','',
 'The command generates/fixes labels before inference, runs real local LogAn, initializes a fresh SQLite volume, imports/replays with A instrumentation, runs B/C offline (development then heldout) and verifies every case through Next.js. It prints the new run’s UTC range/URL and saves private login credentials in its ignored archive directory.','',
 'Reimport the existing evaluation and repeat the API check:', '',
 '```sh',
 'export PILOT_ARCHIVE="$PWD/.local-scoring-pilot/ia-logs-eval-seven-20261211"',
 'LOCAL_MYSQL_PILOT=1 docker compose -p ia-logs-eval-seven-20261211 \\',
 '  -f deploy/compose/scoring-pilot.yaml run --rm worker',
 'python3 evals/check_local_scoring_pilot.py \\',
 '  --archive "$PILOT_ARCHIVE" --url http://127.0.0.1:3105',
 '```','',
 'Rerun only B/C offline against the saved captured A outputs, with no database mount:', '',
 '```sh',
 'docker run --rm --network none --read-only --tmpfs /tmp --cpus=2 --memory=2g \\',
 '  --mount "type=bind,source=$PILOT_ARCHIVE,target=/archive,readonly" \\',
 '  --mount "type=bind,source=$PILOT_ARCHIVE,target=/results" \\',
 '  ia-logs-scoring-pilot-backend:local \\',
 '  python -m evals.scoring_seven_compare /archive /results',
 '```','',
 'Recreate this review report from completed artifacts:', '',
 '```sh',
 'python3 evals/report_seven_evaluation.py "$PILOT_ARCHIVE" \\',
 '  docs/milestone-4b/seven-service-evaluation-2026-12-11',
 '```','',
 'Stop only this evaluation (retain the disposable volume/evidence):', '',
 '```sh',
 'LOCAL_MYSQL_PILOT=1 docker compose -p ia-logs-eval-seven-20261211 \\',
 '  -f deploy/compose/scoring-pilot.yaml down',
 '```','',
 '## Validation / artifacts','',
 '`EVAL-SEVEN-CLEAN`, `PILOT-MYSQL`, `EVAL-SEVEN-E2E`: passed. Backend regression suite: **88 test executions passed** using temporary fixtures (unit doubles are separate from real acceptance). Cleaner tests cover literal status/code provenance, missing originals, erased values and time/PID invariance. Rule tests cover flags/profile/source/envelope rejection. The production frontend build and all 28 authenticated Next.js API case checks passed; UI inspection verified separate MySQL/HAProxy rule provenance and Unassessed. Python syntax compilation, catalog JSON validation, shell syntax and diff whitespace checks passed.','',
 'Artifacts: `case-results.csv`, `question-results.csv` (700 question rows), full `abc-results.json` with original/normalized/clean states and source metadata, `evaluation-manifest.json` with pinned artifact/question/code hashes, frozen labels/splits, rule results, imports, acceptance and audit. Private raw files/Parquet/cookies/passwords stay in ignored `.local-scoring-pilot/`; no password is copied here.','',
 'Stopped after local verification for review. No active policy, existing assessment, main database, AWS resource or EKS deployment was changed.','']
 (out/'report.md').write_text('\n'.join(lines))
 print(json.dumps(dict(report=str(out/'report.md'),cases=len(rows),rules_passed=len(rules),emails=audit['emails'])))

if __name__=='__main__':main()
