"""Finite fresh LogSynth controls and local LogAn processing; no AWS SDK or database."""
import argparse
from datetime import datetime,timezone,timedelta
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

CASES = {
 'haproxy-positive': dict(service='haproxy', error='route cart has zero eligible endpoints in this simulation', expectedSuggestion=True),
 'haproxy-other': dict(service='haproxy', error='connection attempt for cart exceeded the route deadline', expectedSuggestion=False),
 'non-haproxy-phrase': dict(service='nginx', error='route cart has zero eligible endpoints in this simulation', expectedSuggestion=False),
 'http-200': dict(service='nginx', error='HTTP/1.1 200 OK request completed successfully', expectedSuggestion=False),
}

def generate(root, catalog=None):
 import yaml
 from logsynth.core.generator import create_generator
 root.mkdir(parents=True,exist_ok=True)
 assert not (root/'cases.json').exists(),'Use a fresh archive directory'
 # Positive/other/spoof reuse the existing HAProxy LogSynth template and parser envelope.
 records=(json.loads(catalog.read_text())['cases'] if catalog else [dict(case=k,**v) for k,v in CASES.items()])
 if catalog:
  shutil.copyfile(catalog,root/'labels-before-inference.json')
 results=[]
 base_time=datetime.now(timezone.utc)
 for index,case in enumerate(records):
  name=case['case']
  template=yaml.safe_load(Path('/templates',case.get('templateService',case['service'] if catalog else 'haproxy')+'-error.yaml').read_text())
  folder=root/'raw'/name;folder.mkdir(parents=True)
  chosen=json.loads(json.dumps(template));chosen['fields']['error']['values']=[case['error']];chosen['fields']['error']['weights']=[1]
  if name=='http-200':chosen['pattern']='$ts nginx[$pid]: [info] $error'
  if case.get('pattern'):chosen['pattern']=case['pattern']
  if case.get('timestampFormat'):chosen['fields']['ts']['format']=case['timestampFormat']
  path=folder/'generator.yaml';path.write_text(yaml.safe_dump(chosen))
  generator=create_generator(str(path),format_override='plain',seed=42+index)
  lines=[]
  timestamp=base_time
  timeline=case.get('timeline',[dict(error=case['error'],offset=0,count=case.get('count',3))])
  for step in timeline:
   chosen['fields']['error']['values']=[step['error']]
   path.write_text(yaml.safe_dump(chosen))
   generator=create_generator(str(path),format_override='plain',seed=42+index)
   for _ in range(step.get('count',1)):
    generator.field_generators['ts'].current=timestamp+timedelta(seconds=step.get('offset',0))
    lines.append(generator.generate())
  raw=folder/(name+'.log');raw.write_text('\n'.join(lines)+'\n')
  results.append(dict(**case,rawKey=raw.relative_to(root).as_posix(),generatedAt=datetime.now(timezone.utc).isoformat(),rawLines=len(lines)))
 (root/'cases.json').write_text(json.dumps(results,indent=2)+'\n')
 print(json.dumps(results),flush=True)

def process(root):
 import pyarrow.parquet as pq
 cases=json.loads((root/'cases.json').read_text())
 home=Path('/tmp/pilot-home');shutil.copytree('/opt/duckdb-cache',home/'.cache/logan/duckdb-wasm/1.29.0',dirs_exist_ok=True)
 for case in cases:
  raw=root/case['rawKey'];out=root/'logan'/case['case'];out.mkdir(parents=True)
  subprocess.run([sys.executable,'-m','logan.cli','analyze','-f',raw.name,'-o',str(out),'--model','/opt/model','--no-debug-mode'],
                 cwd=raw.parent,env={**os.environ,'HOME':str(home)},check=True)
  batch=hashlib.sha256(raw.read_bytes()+case['case'].encode()).hexdigest()[:20]
  folder=root/'processed'/case['case']/('batch='+batch);folder.mkdir(parents=True)
  rows={}
  for name in ('templates.parquet','log_entries.parquet'):
   source=out/'store'/name;rows[name]=pq.read_metadata(source).num_rows;shutil.copyfile(source,folder/name)
  assert rows['log_entries.parquet']==case['rawLines']
  service=case['service'];run=datetime.now(timezone.utc).strftime('local-pilot-%Y%m%d%H%M%S')
  pod='logsynth-'+service+('-'+case['case'] if 'split' in case else '-pilot')
  manifest=dict(bucket='local-scoring-pilot',run=run,source=service,service=service,log_stream='stdout',cluster='local-scoring-pilot',namespace='log-generators',node='mac-docker',pod=pod,container='logsynth-'+service,
                inputs=[dict(key=case['rawKey'],etag=hashlib.sha256(raw.read_bytes()).hexdigest())],parquet_rows=rows,raw_lines=case['rawLines'])
  manifest.update(case.get('sourceOverrides',{}))
  if case.get('target'):manifest['pilot_target']=case['target']
  if case.get('telemetry'):
   # Deliberately synthetic trusted telemetry, independent of expected labels.
   from datetime import datetime as dt
   manifest['pilot_telemetry']={**case['telemetry'],'time':max(pq.ParquetFile(folder/'log_entries.parquet').read(columns=['timestamp']).column('timestamp').to_pylist())}
  (folder/'_SUCCESS.json').write_text(json.dumps(manifest,indent=2)+'\n')
  case.update(pod=pod,batch=batch,manifest=(folder/'_SUCCESS.json').relative_to(root).as_posix(),parquetRows=rows)
  print(json.dumps(dict(case=case['case'],rows=rows,batch=batch)),flush=True)
 (root/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('action',choices=['generate','process']);p.add_argument('root',type=Path);p.add_argument('--catalog',type=Path);a=p.parse_args()
 if a.action=='generate':generate(a.root,a.catalog)
 else:process(a.root)
