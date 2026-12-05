"""Queue one digest through the normal evaluator; restore only temporary configuration."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path

from backend.adapters.alerts import SQLiteAlerts
from backend.adapters.database import connect, transaction


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','restore'))
    parser.add_argument('--address',default='operator@example.test')
    args=parser.parse_args()
    marker=Path(os.environ['SQLITE_PATH']).parent/'ses-smoke-config.json'
    with closing(connect()) as db:
        if args.stage=='restore':
            previous=json.loads(marker.read_text())
            with transaction(db,write=True):
                db.execute('UPDATE app_settings SET ses_region=?,ses_sender=? WHERE id=1',previous['email'])
                db.execute('DELETE FROM alert_recipients')
                for row in previous['recipients']:
                    db.execute('INSERT INTO alert_recipients(id,email,created_at) VALUES (?,?,?)',(row['id'],row['email'],row['created_at']))
                db.execute('DELETE FROM alert_rules WHERE group_id=?',(previous['group'],))
                if previous['rule']:
                    row=previous['rule']
                    db.execute('INSERT INTO alert_rules VALUES (?,?,?,?,?)',(row['group_id'],row['policy'],row['threshold'],row['window_minutes'],row['updated_at']))
            print(json.dumps({'restored':True,'delivery_mode':os.environ.get('EMAIL_DELIVERY_MODE','capture')}))
            return
        if marker.exists():
            raise RuntimeError('Smoke fixture already prepared; inspect its existing digest, do not create another')
        if db.execute("SELECT count(*) FROM log_events").fetchone()[0] != 63000:
            raise RuntimeError('Use the existing isolated M4A database')
        if db.execute("SELECT count(*) FROM assessments WHERE model_version='kev-q4-5a827091-template-v1'").fetchone()[0] != 9:
            raise RuntimeError('Expected isolated real-Kev database, never the main approved-priority database')
        if db.execute('SELECT count(*) FROM alert_emails').fetchone()[0] != 0:
            raise RuntimeError('Expected no previous digests; inspect before another smoke test')
        group=db.execute("SELECT id FROM log_groups WHERE service='apache' AND normalized_pattern LIKE '%AH01102%'").fetchone()[0]
        batch=db.execute('SELECT min(batch_id) FROM batch_templates JOIN assessments a ON a.id=assessment_id WHERE a.group_id=?',(group,)).fetchone()[0]
        rule=db.execute('SELECT * FROM alert_rules WHERE group_id=?',(group,)).fetchone()
        previous=dict(group=group,rule=dict(rule) if rule else None,
            recipients=[dict(r) for r in db.execute('SELECT * FROM alert_recipients')],
            email=list(db.execute('SELECT ses_region,ses_sender FROM app_settings WHERE id=1').fetchone()))
        marker.write_text(json.dumps(previous,indent=2))
        with transaction(db,write=True):
            db.execute("UPDATE app_settings SET ses_region='us-east-1',ses_sender=? WHERE id=1",(args.address,))
            db.execute('DELETE FROM alert_recipients')
            db.execute('INSERT INTO alert_recipients(email) VALUES (?)',(args.address,))
            alerts=SQLiteAlerts(db)
            alerts.save_rule(group,'always_eligible',5,5)
            preview=alerts.preview(group,'always_eligible',5,5)
            if not preview['qualifies']:
                raise RuntimeError('Expected qualifying archive template')
            alerts.evaluate(batch)
        rows=db.execute('SELECT * FROM alert_emails').fetchall()
        if len(rows)!=1:
            raise RuntimeError(f'Expected exactly one pending digest, found {len(rows)}')
        print(json.dumps(dict(digest=dict(rows[0]),preview=preview,group=group,batch=batch)))


if __name__=='__main__':
    main()
