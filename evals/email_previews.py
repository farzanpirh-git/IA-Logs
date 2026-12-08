"""Generate email review artifacts via normal imports and local capture, never SES."""
from contextlib import closing
from datetime import datetime
import json
import re
from pathlib import Path
import tempfile
import shutil
import subprocess

from backend.adapters.email_checks import LLMEmailChecks
from unittest.mock import patch

from backend.adapters.database import connect, initialize
from backend.adapters.import_store import SQLiteImportStore
from backend.application.import_batch import Batch, Manifest, import_batch
from backend.application.scoring import Assessment
from backend.domain.logs import Source
from backend.worker.dispatch import dispatch

PATTERNS = {
    1:'[proxy http:error] [pid <:NUM:>] [client <:IP:>] AH01102: error reading status line from remote server orders.example.test:<:NUM:>',
    2:'[proxy:error] AH01079: failed to make connection to backend: payments.example.test',
    3:'[proxy:error] AH00957: attempt to connect to 10.0.0.9:8080 (catalog.example.test) failed (Connection refused)',
}


class PreviewScorer:
    model_version='email-preview-fixture-v1'
    calls=0

    def score(self,*args):
        self.calls+=1
        return Assessment('P1','Synthetic email formatting fixture',90,.8)


def capture_preview(count, dashboard_url='http://127.0.0.1:3100/', checker=None, live_llm=False, missing_metrics=False):
    with tempfile.TemporaryDirectory() as root, patch.dict('os.environ',
            IA_LOGS_PROFILE='local',SQLITE_PATH=str(Path(root)/'db'),DASHBOARD_BASE_URL=dashboard_url):
        initialize()
        with closing(connect()) as db:
            db.execute("INSERT INTO alert_recipients(email) VALUES ('ops@example.test')")
            if live_llm:
                db.execute("UPDATE app_settings SET llm_endpoint_key='deployment-chat'")
            patterns={key:value for key,value in PATTERNS.items() if key<=count}
            start=int(datetime.fromisoformat('2026-11-30T12:14:20+00:00').timestamp())
            end=int(datetime.fromisoformat('2026-12-01T08:26:49+00:00').timestamp())
            times=[start+i for i in range(5)]+[end-4+i for i in range(5)]
            batch=Batch(patterns,[(key,key*100+i,time,None,pattern) for key,pattern in patterns.items()
                                 for i,time in enumerate(times)])
            manifest=Manifest('fixture','email-preview','fixture','batch',
                Source('apache','stderr','eks-log-test','log-generators','fixture-node','fixture-pod','apache'),
                (('fixture','raw','etag:1'),))
            scorer=PreviewScorer()
            import_batch(manifest,lambda:batch,SQLiteImportStore(db),scorer)
            row=dict(db.execute('SELECT * FROM alert_emails').fetchone())
            if missing_metrics:
                # Compatibility fixture: an older snapshot lacks a recorded window count.
                facts=json.loads(row['facts_json'])
                for incident in facts['incidents']:
                    incident.pop('matching_events',None)
                db.execute('UPDATE alert_emails SET facts_json=?',(json.dumps(facts),))
            assert db.execute('SELECT count(*) FROM incidents').fetchone()[0]==count
            assert dispatch(db,Path(root)/'capture',checker)==1
            assert dispatch(db,Path(root)/'capture',checker)==0
            message=json.loads((Path(root)/'capture/digest-1.json').read_text())
            row=dict(db.execute('SELECT * FROM alert_emails').fetchone())
            assert message['subject']==row['subject'] and message['body']==row['body']
            assert json.loads(row['recipient_snapshot_json'])==message['recipients']
            message['preview_metadata']=dict(facts=json.loads(row['facts_json']),enrichment=json.loads(row['enrichment_json']),scorer='synthetic P1 fixture; no production assessments changed',missing_metrics_fixture=missing_metrics)
            return message


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--live-llm',action='store_true',help='Use deployment-approved local chat model for optional checks')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)

    for label,count in (('single',1),('multi',3),('missing-metrics',1),('timeout',1)):
        if label=='timeout':
            with patch.dict('os.environ',CHAT_BASE_URL='http://fixture/v1',CHAT_MODEL_ID='timeout-fixture'):
                with patch('backend.adapters.email_checks.subprocess.run',side_effect=subprocess.TimeoutExpired('fixture',5)):
                    message=capture_preview(count,checker=LLMEmailChecks())
        else:
            message=capture_preview(count,live_llm=args.live_llm,missing_metrics=label=='missing-metrics')
        (args.output/(label+'.json')).write_text(json.dumps(message,indent=2)+'\n')
        (args.output/(label+'.txt')).write_text('Subject: '+message['subject']+'\nTo: '+', '.join(message['recipients'])+'\n\n'+message['body'])
        (args.output/(label+'.html')).write_text(message['html'])
        if label=='single':
            (args.output/'single-no-images.html').write_text(re.sub(r'<img\b[^>]*>','',message['html']))
        print(json.dumps(dict(enrichment=message['preview_metadata']['enrichment'],preview=label,incidents=count,subject=message['subject'],delivery='local capture only')))


if __name__=='__main__':
    main()
