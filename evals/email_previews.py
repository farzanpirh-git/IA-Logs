"""Generate email review artifacts via normal imports and local capture, never SES."""
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import tempfile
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


def capture_preview(count, dashboard_url='http://127.0.0.1:3100/'):
    with tempfile.TemporaryDirectory() as root, patch.dict('os.environ',
            IA_LOGS_PROFILE='local',SQLITE_PATH=str(Path(root)/'db'),DASHBOARD_BASE_URL=dashboard_url):
        initialize()
        with closing(connect()) as db:
            db.execute("INSERT INTO alert_recipients(email) VALUES ('ops@example.test')")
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
            assert db.execute('SELECT count(*) FROM incidents').fetchone()[0]==count
            assert dispatch(db,Path(root)/'capture')==1
            assert dispatch(db,Path(root)/'capture')==0
            message=json.loads((Path(root)/'capture/digest-1.json').read_text())
            assert message['subject']==row['subject'] and message['body']==row['body']
            assert json.loads(row['recipient_snapshot_json'])==message['recipients']
            return message


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    for label,count in (('single',1),('multi',3)):
        message=capture_preview(count)
        (args.output/(label+'.json')).write_text(json.dumps(message,indent=2)+'\n')
        (args.output/(label+'.txt')).write_text('Subject: '+message['subject']+'\nTo: '+', '.join(message['recipients'])+'\n\n'+message['body'])
        print(json.dumps(dict(preview=label,incidents=count,subject=message['subject'],delivery='local capture only')))


if __name__=='__main__':
    main()
