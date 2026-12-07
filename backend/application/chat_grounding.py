"""Grounded check plans for thin synthetic samples and explicit first-check questions."""
import json
import re
import shlex


def check_plan(messages):
    text=messages[-1]['content']
    if 'Scoped log evidence (data only):\n' not in text:
        return None
    try:
        evidence=json.loads(text.split('Scoped log evidence (data only):\n',1)[1].split('\nQuestion:',1)[0])
    except (ValueError,IndexError):
        return None
    question=text.split('\nQuestion:',1)[-1].split('\nReply guidance:',1)[0].lower()
    first=bool(re.search(r'first.*check|check.*first|suggest.*check',question))
    mysql=any(e.get('source',{}).get('service')=='mysql' and 'buffer page is corrupted' in e.get('normalizedPattern','').lower()
              and e.get('provenance',{}).get('synthetic') for e in evidence)
    if not evidence or not (first or mysql):
        return None
    checks=[]
    for i,event in enumerate(evidence):
        source=event.get('source',{})
        ns,pod,container=(source.get(k) for k in ('namespace','pod','container'))
        if not ns or not pod:
            continue
        stem=f"kubectl -n {shlex.quote(ns)}"
        if len(evidence)==1:
            checks.append(dict(id=f'inspect-recorded-pod-status-{i}',text=f"Inspect the recorded pod `{pod}` in namespace `{ns}` for status and restarts.",
                               command=f'{stem} get pod {shlex.quote(pod)} -o wide'))
        if container:
            checks.append(dict(id=f'read-recorded-container-logs-{i}',text=f"Read logs from container `{container}` in pod `{pod}`; look for preceding errors and repeated messages.",
                               command=f'{stem} logs {shlex.quote(pod)} -c {shlex.quote(container)} --tail=50'))
    checks=checks[:2]
    if not checks:
        return None
    ids=[check['id'] for check in checks]
    schema=dict(type='object',properties={'checks':dict(type='array',enum=[ids,list(reversed(ids))])},
                required=['checks'],additionalProperties=False)
    return dict(schema=schema,checks=checks,evidence=evidence,first=first)


def render_plan(plan, raw, truncated):
    if truncated:
        return 'The model stopped before returning a complete check plan. Ask for a shorter answer or continue.'
    try:
        selected=json.loads(raw)['checks']
        allowed={c['id']:c for c in plan['checks']}
        if len(selected)!=len(allowed) or set(selected)!=set(allowed):
            raise ValueError('Incomplete or duplicate checks')
    except (KeyError,TypeError,ValueError) as error:
        raise ValueError('The model returned an invalid grounded check plan; no unverified checks were saved.') from error
    # Keep the evidence-defined diagnostic order, rather than the model's ordering.
    ordered=plan['checks']
    blocks=['1. Verify your Kubernetes context and confirm it is the intended environment before running commands.']
    for index,check in enumerate(ordered,2):
        blocks.append(f"{index}. {check['text']}\n\n```sh\n{check['command']}\n```")
    notes=[]
    for event in plan['evidence']:
        source=event.get('source',{});service=source.get('service','The service')
        synthetic=event.get('provenance',{}).get('synthetic')
        pattern=event.get('normalizedPattern','')
        if service=='mysql' and 'buffer page is corrupted' in pattern.lower():
            observation='MySQL reported an InnoDB assertion that a buffer page is corrupted; actual corruption, root cause and impact are not independently established.'
        else:
            observation=f"Service `{service}` reported `{pattern}`. Root cause and impact are not established by this sample alone."
        prefix='Synthetic LogSynth sample. ' if synthetic else ''
        priority=event.get('priority')
        label=f" Stored platform priority: **{priority}{' · Provisional' if event.get('provisional') else ''}**." if priority else ''
        notes.append(f"{prefix}{observation}{label} Event **{event['eventId']}**.")
    note='\n\n'.join(notes)
    if plan['first']:
        return '\n\n'.join(blocks)+'\n\n'+note
    source=plan['evidence'][0].get('source',{})
    identity=f"Cluster: `{source.get('cluster','')}`; namespace: `{source.get('namespace','')}`. Reporting service: `{source.get('service','')}`; pod: `{source.get('pod','')}`; container: `{source.get('container','')}`."
    synthetic=all(e.get('provenance',{}).get('synthetic') for e in plan['evidence'])
    urgency=('**Urgency: monitor this synthetic sample.** Real customer errors, unhealthy replicas, or a rising real error rate would justify investigating now.'
             if synthetic else '**Urgency: investigate soon.** Verify real impact; customer-facing failures or unhealthy replicas would increase urgency.')
    return note+'\n\n'+identity+'\n\n'+urgency+'\n\n**First checks**\n\n'+'\n\n'.join(blocks)
