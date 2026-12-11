"""Offline release-image check: packaged scoring and normal import/cache/replay path."""
from contextlib import closing
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
from unittest.mock import patch

from backend.adapters.database import connect,initialize
from backend.adapters.import_store import SQLiteImportStore
from backend.adapters.kev import KevScorer
from backend.application.import_batch import Batch,Manifest,import_batch
from backend.domain.logs import Source
from backend.worker.queue import process_delivery


def main():
    assert platform.machine()=='x86_64' and os.getuid()==10001
    root=Path(os.environ['KEV_MODEL_DIR'])
    metadata=json.loads((root/'assets.json').read_text())
    assert metadata['revision']=='5a827091b3d58fe4fdfc02a5a5b2ce364047d678'
    for name,expected in metadata['files'].items():
        with (root/name).open('rb') as handle:
            assert hashlib.file_digest(handle,'sha256').hexdigest()==expected['sha256'],name
    with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,IA_LOGS_PROFILE='eks',SQLITE_PATH=folder+'/test.sqlite',
            BOOTSTRAP_ADMIN_PASSWORD='verification-only-private-password',BOOTSTRAP_ADMIN_PASSWORD_FILE='',
            EMAIL_DELIVERY_MODE='capture',CAPTURE_DIR=folder+'/capture'):
        initialize()
        with closing(connect()) as db:
            store=SQLiteImportStore(db);scorer=KevScorer()
            source=Source('apache','stderr','eks-log-test','log-generators','fixture-node','fixture-pod','apache')
            manifest=Manifest('fixture','image-verification','fixture','one',source,(('fixture','A','etag:1'),))
            batch=Batch({1:'[proxy_http:error] AH01102: error reading status line from remote server orders.example.test'},
                        [(1,1,60,None,'AH01102: error reading status line from remote server orders.example.test')])
            first=import_batch(manifest,lambda:batch,store,scorer)
            assert scorer.calls==1
            second=import_batch(replace(manifest,key='image-second',inputs=(('fixture','B','etag:1'),)),lambda:batch,store,scorer)
            replay=import_batch(manifest,lambda:batch,store,scorer)
            assert scorer.calls==1
            assert db.execute('SELECT count(*) FROM assessments').fetchone()[0]==1
            assert db.execute('SELECT count(*) FROM log_events').fetchone()[0]==2
            assessment=dict(db.execute('SELECT priority,model_version,confidence FROM assessments').fetchone())
            assert assessment['model_version']==scorer.model_version
            assert 0<=assessment['confidence']<=1
        capture=subprocess.run(['python','-m','backend.worker.dispatch'],text=True,capture_output=True,check=True)
        assert json.loads(capture.stdout)['captured']==0
        print(json.dumps(dict(passed=True,architecture=platform.machine(),uid=os.getuid(),offline=True,
            bundled_revision=metadata['revision'],asset_files=len(metadata['files']),asset_bytes=sum(v['bytes'] for v in metadata['files'].values()),
            ingestion_worker_included=callable(process_delivery),first=first,second=second,replay=replay,
            first_scoring_calls=1,additional_scoring_calls=0,assessment=assessment,local_capture=True)))


if __name__=='__main__':main()
