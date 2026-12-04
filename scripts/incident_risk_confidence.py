#!/usr/bin/env python3
"""Local, advisory incident prioritization for LogAn grouped JSON records."""
import argparse
import json
import re
from pathlib import Path
from collections import Counter

REPO = 'onnx-community/kev-0.6b-ONNX'
QUESTIONS = [
 ('data_loss',20,'Does the evidence indicate data loss or corruption?'),
 ('irreversibility',15,'Could delaying intervention cause irreversible damage?'),
 ('availability',10,'Is service availability currently impaired?'),
 ('blast_radius',5,'Are many users or components affected?'),
 ('security',15,'Does the evidence indicate an actual or imminent security breach?'),
 ('recovery_failure',5,'Has automatic recovery failed or become unavailable?'),
 ('escalation',5,'Is the problem worsening over time, rather than merely recurring?'),
 ('cascade',5,'Is there evidence of failure spreading to dependencies?'),
 ('business_impact',10,'Is there evidence of serious business impact or SLO violation?'),
 ('urgency',10,'Is immediate human intervention needed to prevent serious harm?'),
]
OPTIONS = ['none: evidence indicates no material risk', 'minor: limited risk', 'moderate: meaningful risk', 'significant: serious risk', 'severe: extreme risk', 'unknown: insufficient evidence to judge']
LEVELS = ['none','minor','moderate','significant','severe','unknown']

class Kev:
    def __init__(self, local=None):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        from huggingface_hub import snapshot_download
        self.np = np
        root = Path(local or snapshot_download(REPO, revision='5a827091b3d58fe4fdfc02a5a5b2ce364047d678', allow_patterns=['config.json','tokenizer.json','onnx/model_q4.onnx*']))
        self.tokenizer = Tokenizer.from_file(str(root/'tokenizer.json'))
        self.ids = json.loads((root/'config.json').read_text())['kev']['delimiter_ids']
        self.session = ort.InferenceSession(str(root/'onnx/model_q4.onnx'), providers=['CPUExecutionProvider'])
    def encode(self, text):
        text = re.sub(r'<\|([A-Za-z0-9_]+)\|>', r'<¦\1¦>', text)
        ids = self.tokenizer.encode(text, add_special_tokens=False).ids
        if set(ids) & set(self.ids.values()):
            raise ValueError('Unexpected delimiter in caller text')
        return ids
    def assess(self, state):
        np = self.np
        d = self.ids
        state_ids = self.encode(state)
        if len(state_ids)>384:
            raise ValueError('State exceeds conservative 384-token limit; shorten input')
        tokens = [d['state'], *state_ids]
        groups = []
        for key, weight, question in QUESTIONS:
            tokens.extend([d['question'], *self.encode(question)])
            ends = []
            for option in OPTIONS:
                tokens.extend([d['option_start'], *self.encode(option), d['option_end']])
                ends.append(len(tokens)-1)
            tokens.append(d['decide'])
            groups.append(ends)
        arr = np.array([tokens], dtype=np.int64)
        raw = self.session.run(['logits'], {'input_ids':arr,'attention_mask':np.ones_like(arr)})[0]
        logits = np.asarray(raw, dtype=np.float64).reshape(-1)
        if logits.size != len(tokens):
            raise ValueError(f'Unexpected logits shape: {raw.shape}')
        answers = {}
        for (key, weight, _), ends in zip(QUESTIONS, groups):
            x = logits[ends]; p = np.exp(x-x.max()); p /= p.sum()
            if not np.isfinite(p).all(): raise ValueError('Nonfinite probabilities')
            answers[key] = dict(zip(LEVELS, map(float,p)))
        return answers

def state_for(row):
    n = row['occurrences']; span = max(0,row['last_seen']-row['first_seen'])
    return (f"Observed sample log: {row['sample_log'].strip()}\n"
            f"Source: {row['file_source']}\nHTTP status: {row.get('http_status')}\n"
            f"Group occurrences: {n}; seconds from first to last observation: {span}.\n"
            'No other evidence about user impact, redundancy, recovery, trend or business criticality is supplied. Judge only the available evidence.')

# Demonstration rules: validate against service-specific trusted event codes before production.
CRITICAL = [r'unrecoverable tablespace corruption',r'permanent data loss (?:detected|confirmed)',r'active data exfiltration confirmed',r'all critical service replicas unavailable']

def rules(row):
    log = row['sample_log'].lower(); status = row.get('http_status'); n = row['occurrences']
    # Access-log paths/user agents are user-controlled: never use free text overrides there.
    if status is None and any(re.search(p,log) for p in CRITICAL):
        return 'P1','Explicit critical event pattern (demo rule; verify source)'
    if status is None and 'no live upstreams' in log:
        return 'P2','No live upstreams; investigate availability immediately'
    if status is not None and 500 <= status <= 599:
        return ('P2' if n>=10 else 'P3'), 'HTTP server errors; count threshold is a demo heuristic'
    if status is None and any(s in log for s in ['upstream timed out','connection refused','upstream prematurely closed','certificate verify failed','worker process exited on signal 9']):
        return ('P2' if n>=10 else 'P3'), 'Infrastructure failure pattern; impact not verified'
    if status is not None and 200<=status<400:
        return 'P4','Successful or redirect HTTP sample; not proof of overall health'
    return 'P4','No deterministic escalation rule matched'

def decide(row, answers, debug=False):
    score = 0.0
    confidence = 0.0
    known_weight = 0

    if answers is not None:
        for key, weight, _ in QUESTIONS:
            probabilities = answers[key]
            best = max(probabilities, key=probabilities.get)
            probability = probabilities[best]

            if debug:
                print(f"  {key}: {best} ({probability:.1%})")

            if best == 'unknown' or probability < 0.65:
                continue

            score += weight * LEVELS.index(best) / 4
            confidence += weight * probability
            known_weight += weight

    if score >= 75:
        model_priority = 'P1'
    elif score >= 50:
        model_priority = 'P2'
    elif score >= 25:
        model_priority = 'P3'
    else:
        model_priority = 'P4'

    rule_priority, _ = rules(row)
    priority = min(model_priority, rule_priority)
    names = {'P1': 'Critical', 'P2': 'High',
             'P3': 'Medium', 'P4': 'Low'}
    risk_level = f'{priority} - {names[priority]}'

    # Do not label insufficient evidence as confirmed low risk.
    if priority == 'P4' and known_weight < 65:
        risk_level = 'P4 - Low (provisional; review needed)'

    return {
        'log': row['sample_log'].strip(),
        'risk_level': risk_level,
        'risk_score': round(score, 2) if known_weight else None,
        'confidence_level': round(confidence, 2) if answers is not None else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('-o', '--output', type=Path,
                        default=Path('decision_output.json'))
    parser.add_argument('--model-dir')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--rules-only', action='store_true')
    parser.add_argument('--debug', action='store_true')
    args = parser.parse_args()

    if args.input.resolve() == args.output.resolve():
        parser.error('Output must differ from input')

    rows = json.loads(args.input.read_text())
    if not isinstance(rows, list):
        parser.error('Expected a JSON array')

    model = None if args.rules_only else Kev(args.model_dir)
    results = []
    for i, row in enumerate(rows[:args.limit], 1):
        # Fail explicitly if inference fails; do not silently label it low risk.
        answers = model.assess(state_for(row)) if model else None
        result = decide(row, answers, args.debug)
        results.append(result)
        print(f"{i}: {result['risk_level']} | score={result['risk_score']}",
              flush=True)

    # Valid JSON array, with one compact line per log record.
    lines = [json.dumps(result, ensure_ascii=False) for result in results]
    args.output.write_text('[\n' + ',\n'.join(lines) + '\n]\n')
    print('Summary:', dict(Counter(r['risk_level'] for r in results)))
    print('Saved:', args.output)


if __name__=='__main__': main()
