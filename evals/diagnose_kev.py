"""Read-only model diagnostic. Run in exact deployed image, without DB mounts/network."""
import argparse
from dataclasses import asdict
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import re
import time
import numpy as np
from backend.adapters.kev import Kev, KevScorer, OPTIONS, LEVELS


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True);args=p.parse_args();args.output.mkdir(exist_ok=True)
    def save(name,value):(args.output/name).write_text(json.dumps(value,indent=2)+'\n')
    live=json.loads((args.evidence/'eks-readonly.json').read_text());definitions=json.loads(live['sets'][0]['questions_json'])
    questions=[d['question'] for d in definitions];weights=[d['weight'] for d in definitions]
    spec=importlib.util.spec_from_file_location('provided_reference',args.reference);refmod=importlib.util.module_from_spec(spec);spec.loader.exec_module(refmod)
    assert questions==[q for _,_,q in refmod.QUESTIONS] and OPTIONS==refmod.OPTIONS
    # Bound diagnostic CPU threads; model assets, inputs and scoring stay identical.
    import onnxruntime as ort
    session_factory=ort.InferenceSession
    def bounded_session(*a,**kw):
        options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
        return session_factory(*a,sess_options=options,**kw)
    ort.InferenceSession=bounded_session
    model=Kev();base=model.session
    class Recorder:
        def run(self,names,feed):
            self.feed={k:v.copy() for k,v in feed.items()};self.raw=base.run(names,feed);return self.raw
    recorder=Recorder();model.session=recorder
    scorer=KevScorer();scorer.model=model
    reference=refmod.Kev.__new__(refmod.Kev);reference.__dict__.update(model.__dict__)
    root=Path('/opt/ia-logs/models/kev');assets=json.loads((root/'assets.json').read_text());hub=json.loads((args.evidence/'hub-metadata.json').read_text())
    for name,metadata in assets['files'].items():
        actual=digest(root/name);assert actual==metadata['sha256']
        remote=next(x for x in hub['siblings'] if x['rfilename']==name)
        if 'lfs' in remote:assert actual==remote['lfs']['sha256']
        else:
            content=(root/name).read_bytes();assert hashlib.sha1(b'blob '+str(len(content)).encode()+b'\0'+content).hexdigest()==remote['blobId']
    config=json.loads((root/'config.json').read_text())
    delimiter_checks={k:dict(text=s,id=model.ids[k],tokenizer_id=model.tokenizer.token_to_id(s)) for k,s in config['kev']['delimiters'].items()}
    assert all(x['id']==x['tokenizer_id'] for x in delimiter_checks.values())
    save('assets-and-runtime.json',dict(assets=assets,pinned_hub_hashes_match=True,delimiters=delimiter_checks,padding=model.tokenizer.padding,
         truncation=model.tokenizer.truncation,onnx_inputs=[dict(name=x.name,type=x.type,shape=x.shape) for x in base.get_inputs()],
         onnx_outputs=[dict(name=x.name,type=x.type,shape=x.shape) for x in base.get_outputs()],runtime=__import__('onnxruntime').__version__,diagnostic_intra_threads=2,diagnostic_inter_threads=1,
         platform=platform.machine(),reference_sha256=digest(args.reference),scorer_sha256=digest(Path('/app/backend/adapters/kev.py'))))
    apache=next(r for r in live['rows'] if r['service']=='apache');haproxy=next(r for r in live['rows'] if 'has no server available' in r['normalized_pattern'])
    cases=[dict(key='approved-apache',row=apache,n=21000),dict(key='fresh-haproxy',row=haproxy,n=22),
           dict(key='benign-control',row=dict(service='nginx',log_stream='stdout',normalized_pattern='HTTP/1.1 200 OK; request completed successfully.',sample='HTTP/1.1 200 OK; request completed successfully.'),n=1)]
    def pack(state,qs):
        # Independently follows published ONNX branch/cursor algorithm, using config IDs.
        escape=lambda s:re.sub(r'<\|([A-Za-z0-9_]+)\|>',r'<¦\1¦>',s)
        enc=lambda s:model.tokenizer.encode(escape(s),add_special_tokens=False).ids
        d=model.ids;tokens=[d['state'],*enc(state)];groups=[];branches=[]
        for q in qs:
            spans=[[d['option_start'],*enc(o),d['option_end']] for o in OPTIONS]
            branch=[d['question'],*enc(q),*[t for span in spans for t in span],d['decide']]
            offset=len(tokens);cursor=1+len(enc(q));ends=[]
            for span in spans:cursor+=len(span);ends.append(offset+cursor-1)
            tokens.extend(branch);groups.append(ends);branches.append(len(branch))
        a=np.asarray([tokens],dtype=np.int64)
        return dict(input_ids=a,attention_mask=np.ones_like(a)),groups,branches
    def run(feed,positions):
        raw=np.asarray(base.run(['logits'],feed)[0],dtype=np.float64)
        logits=raw[0];out=[]
        for ends in positions:
            x=logits[ends];prob=np.exp(x-x.max());prob/=prob.sum();out.append((x,prob))
        return raw,out
    for case in cases:
        row=case['row'];started=time.monotonic();actual_state=[];orig=model.assess
        def capture(state,qs):actual_state.append(state);return orig(state,qs)
        model.assess=capture
        fresh=scorer.score(row['service'],row['log_stream'],row['normalized_pattern'],questions,weights)
        model.assess=orig;state=actual_state[0];actual_feed=recorder.feed;actual_raw=recorder.raw[0].copy()
        feed,positions,branches=pack(state,questions)
        assert all(np.array_equal(feed[k],actual_feed[k]) for k in feed)
        raw,answers=run(feed,positions)
        refanswers=reference.assess(state)
        assert all(np.array_equal(actual_feed[k],recorder.feed[k]) for k in actual_feed)
        details=[]
        for d,ends,(logits,prob) in zip(definitions,positions,answers):
            idx=int(prob.argmax());top=LEVELS[idx];accepted=top!='unknown' and prob[idx]>=.65
            why=('accepted: non-unknown top answer at or above 0.65' if accepted else
                 'unknown: top answer is unknown' if top=='unknown' else 'unknown: top answer probability below 0.65')
            details.append(dict(**d,sanitized_question=re.sub(r'<\|([A-Za-z0-9_]+)\|>',r'<¦\1¦>',d['question']),
                option_end_positions=ends,positions_are_end_delimiter=all(feed['input_ids'][0,i]==model.ids['option_end'] for i in ends),
                option_logits=dict(zip(LEVELS,map(float,logits))),probabilities=dict(zip(LEVELS,map(float,prob))),
                top=top,top_probability=float(prob[idx]),accepted=accepted,effective_answer=top if accepted else 'unknown',reason=why,
                evidence_weight=d['weight'] if accepted else 0,
                supplied_reference_max_probability_delta=max(abs(float(v)-refanswers[d['id']][k]) for k,v in zip(LEVELS,prob))))
        reference_row=dict(sample_log=row.get('sample',row['normalized_pattern']),file_source=row['service']+'.log',http_status=200 if case['key']=='benign-control' else None,
                           occurrences=case['n'],first_seen=0,last_seen=300 if case['n']>1 else 0)
        recorded_rows=args.evidence/'reference-rows.json'
        if recorded_rows.exists():reference_row=json.loads(recorded_rows.read_text()).get(case['key'],reference_row)
        refstate=refmod.state_for(reference_row);refstateanswers=reference.assess(refstate)
        ref_feed,ref_positions,_=pack(refstate,questions)
        ref_logits=np.asarray(recorder.raw[0],dtype=np.float64).reshape(-1)
        reference_option_logits=[dict(zip(LEVELS,map(float,ref_logits[pos]))) for pos in ref_positions]
        additional={}
        if case['key']=='fresh-haproxy':
            delta=[];single_details=[]
            for question,(_,packed_prob) in zip(questions,answers):
                single,ends,_=pack(state,[question]);_,answer=run(single,ends)
                delta.append(float(np.max(np.abs(packed_prob-answer[0][1]))))
                single_details.append(dict(question=question,option_logits=dict(zip(LEVELS,map(float,answer[0][0]))),probabilities=dict(zip(LEVELS,map(float,answer[0][1])))))
            pad_token=config['pad_token_id'];padding=17
            padded={k:np.pad(v,((0,0),(0,padding)),constant_values=pad_token if k=='input_ids' else 0) for k,v in feed.items()}
            _,padded_answers=run(padded,positions)
            additional=dict(single_question_answers=single_details,packed_vs_single_question_probability_deltas=delta,right_padding_tokens=padding,pad_token_id=pad_token,
                            padded_probability_max_delta=max(float(np.max(np.abs(a[1]-b[1]))) for a,b in zip(answers,padded_answers)))
        result=dict(case=case['key'],sanitized_state=state,state_tokens=len(model.encode(state)),definitions=definitions,options=OPTIONS,
                    input_ids=feed['input_ids'].tolist(),attention_mask=feed['attention_mask'].tolist(),branch_lengths=branches,
                    raw_output_shape=list(raw.shape),official_layout_feed_equal=True,official_raw_max_delta=float(np.max(np.abs(raw-actual_raw))),
                    questions=details,fresh_assessment=asdict(fresh),known_evidence_weight=sum(d['evidence_weight'] for d in details),
                    persisted=row if case['key']!='benign-control' else None,
                    reference_row=reference_row,reference_style_state=refstate,reference_style_answers=refstateanswers,reference_style_option_logits=reference_option_logits,reference_style_input_ids=ref_feed["input_ids"].tolist(),reference_decision=refmod.decide(reference_row,refstateanswers),
                    diagnostic_checks=additional,seconds=round(time.monotonic()-started,2))
        save(case['key']+'.json',result)
        print(json.dumps({k:result[k] for k in ('case','fresh_assessment','known_evidence_weight','official_raw_max_delta','diagnostic_checks','seconds')}),flush=True)


if __name__=='__main__':main()
