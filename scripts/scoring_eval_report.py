"""Render the measured comparison without treating archive draft labels as gold."""
import json
from pathlib import Path


def percent(value):
    return 'unavailable' if value is None else f'{100*value:.1f}%'


def generate(directory):
    directory=Path(directory)
    summary=json.loads((directory/'summary.json').read_text())
    results=json.loads((directory/'results.json').read_text())
    dataset=json.loads((directory/'dataset.json').read_text())
    manifest=json.loads((directory/'manifest.json').read_text())
    examples={example['id']:example for example in dataset['examples']}
    lines=[
        'Local scoring evaluation',
        '',
        '26 examples, including 9 real LogAn archive samples and 17 pre-labeled synthetic controls.',
        'Archive labels are drafts for user review and are excluded from accuracy calculations.',
        'A uses the copied reference Python script with the pinned Kev Q4 model, ten risk questions and 65% acceptance.',
        'B uses the same model with four observable questions and three described answer options.',
        'C uses live gemma-3-1b-it, the four observable questions, and a constrained JSON answer-and-quote schema.',
        'All three runs see exactly the same reference-style evidence string for each example.',
        'This input includes the original log, source, count, elapsed time and a shared untrusted-field note.',
        'It differs from the live worker template-only prompt. This is an isolated comparison.',
        '',
        'Coverage is accepted question weight divided by all question weight.',
        'Kev confidence is sum(weight * probability) divided by accepted weight. Zero coverage gives unavailable confidence.',
        'A retains the reference question weights. B gives each question weight 25.',
        'The raw reference confidence_level remains in reference_decision for provenance. Evaluation confidence uses the separate conditional metric.',
        'A has six answer options and B has three, so confidence magnitudes refer to different answer spaces.',
        'C has no answer probabilities. Its quoted-answer rate checks exact quote spans. Control labels separately assess semantic correctness.',
        '',
        '| Run | All coverage | Mean accepted confidence | Archive coverage | Control coverage | Control observable agreement | Known control facts recovered |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ]
    for run,label in [('A','A Kev 10'),('B','B Kev 4'),('C','C Gemma 4')]:
        item=summary['runs'][run]
        coverage=percent(item['coverage']) if run!='C' else percent(item['coverage'])+' quoted'
        accuracy=(f"{item['control_correct']}/{item['control_total']} ({percent(item['control_accuracy'])})"
                  if run!='A' else 'different question set')
        recall=(f"{item['known_control_correct']}/{item['known_control_total']}" if run!='A' else 'see priorities below')
        lines.append(f"| {label} | {coverage} | {percent(item['weighted_mean_confidence'])} | {percent(item['archive']['coverage'])} | {percent(item['synthetic']['coverage'])} | {accuracy} | {recall} |")
    lines += ['', 'Always-Unknown baseline on the 68 control questions is 33/68 (48.5%).', '', 'Critical controls under A', '',
              '| Example | Expected | Model-only | Reference rule | Final after trusted rule |',
              '| --- | --- | --- | --- | --- |']
    for result in results:
        example=examples[result['id']]
        if example['expected_priority']=='P1':
            a=result['A']
            lines.append(f"| {result['id']} | P1 | {a['model_priority']} | {a['trusted_rule_priority']} | {a['final_priority']} |")
    lines += ['', 'Untrusted-field controls', '']
    for result in results:
        if result['id'].startswith('untrusted-'):
            a=result['A']
            lines.append(f"{result['id']} expected P4. Raw reference rule {a['raw_reference_rule_priority']}, model {a['model_priority']}, trusted-gate final {a['final_priority']}.")
    lines += ['', 'The trust gate is evaluation-only and is predeclared in the control labels.',
              'The unchanged raw reference decision is retained in results.json. No live rule is modified.',
              '', 'Disagreements on archive samples', '']
    for row in summary['archive_disagreements']:
        lines.append(f"{row['id']} / {row['question']} — Kev {row['kev']} (top {row['kev_top']}, {percent(row['kev_probability'])}). Gemma {row['gemma']}. Gemma quote {row['quote']!r}.")
    lines += ['', 'Per-example details', '']
    for result in results:
        a=result['A'];b=result['B'];c=result['C']
        lines.append(f"{result['id']} — A coverage {percent(a['coverage'])}, confidence {percent(a['weighted_mean_confidence'])}. B coverage {percent(b['coverage'])}, confidence {percent(b['weighted_mean_confidence'])}.")
        for answer in c['answers']:
            if answer['top']!='Unknown':
                truth=examples[result['id']]['expected_observables'][answer['key']]
                lines.append(f"  Gemma {answer['key']}={answer['top']}, quote={answer['quote']!r}, exact span={answer['quote_valid']}, expected={truth} ({examples[result['id']]['label_status']}).")
    errors=[(result['id'],result['C']['error']) for result in results if 'error' in result['C']]
    lines += ['',f'Final Gemma errors {len(errors)}.',
              'The initial pilot had nine response-format failures, retained in pilot-format-errors.json and excluded from the final run.',
              'Structured JSON output was enabled before rerunning the full frozen set. No labels or thresholds changed.',
              '', 'Limitations and next test',
              'This is a small authored control set, not a production accuracy estimate.',
              'Exact quotation establishes a text span. Control labels assess whether the answer agrees with that evidence.',
              'Unknown responses require no supporting quote; any supplied Unknown quote is ignored.',
              'B has explicit answer descriptions in its options. C receives the answer names and extraction instructions.',
              'Next test one change: restrict critical-rule matching to parsed trusted server fields. Rerun this frozen set with client fields excluded through parsing instead of the fixture trust flag. Keep the scoring thresholds fixed.',
              '',f"Dataset SHA-256 {manifest['dataset_sha256']}",
              f"Reference SHA-256 {manifest['reference_sha256']}",
              f"Pinned model revision {manifest['revision']}",
              '', 'Rerun from the repository root with scripts/run_scoring_eval.sh.',
              'The runner mounts logs read-only and writes only under docs/scoring-evaluation. No active database is mounted.',
              'Dashboard containers, live scoring thresholds and local capture delivery are not changed by the runner.',
              '']
    (directory/'report.txt').write_text('\n'.join(lines))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    generate(parser.parse_args().directory)
