"""Inspect the separate AWS test database or explicitly publish sample replay notifications."""
import argparse
from contextlib import closing
import json
import os
from urllib.parse import quote_plus

from backend.adapters.database import connect
from backend.adapters.import_store import SQLiteImportStore


def snapshot(db):
    return dict(**SQLiteImportStore(db).totals(),
        templates=db.execute("SELECT count(*) FROM log_groups").fetchone()[0],
        assessments=[dict(row) for row in db.execute("""SELECT a.id,a.group_id,a.priority,a.confidence,
            a.model_version,s.version scoring_set_version,count(DISTINCT t.batch_id) batch_count
            FROM assessments a JOIN scoring_sets s ON s.id=a.scoring_set_id
            JOIN batch_templates t ON t.assessment_id=a.id GROUP BY a.id ORDER BY a.id""")],
        cross_batch_reuse=[dict(row) for row in db.execute("""SELECT g.service,g.normalized_pattern,
            count(DISTINCT t.batch_id) batches,count(DISTINCT t.assessment_id) assessments
            FROM batch_templates t JOIN assessments a ON a.id=t.assessment_id JOIN log_groups g ON g.id=a.group_id
            GROUP BY g.id ORDER BY g.id""")])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish",choices=("one","all"),help="Explicitly send restored sample notifications to SQS")
    args=parser.parse_args()
    import boto3
    region=os.environ["AWS_REGION"]
    if args.publish:
        if not os.environ.get("AWS_PROFILE"):
            parser.error("Replay publishing requires an explicit operator AWS_PROFILE")
        session=boto3.Session(region_name=region)
        bucket=os.environ["ARCHIVE_BUCKET"]
        keys=[]
        for page in session.client('s3').get_paginator('list_objects_v2').paginate(Bucket=bucket,Prefix=os.environ['PROCESSED_PREFIX']):
            keys.extend(item['Key'] for item in page.get('Contents',[]) if item['Key'].endswith('/_SUCCESS.json'))
        keys.sort()
        if len(keys) != 6:
            raise ValueError(f"Expected exactly six restored sample manifests, found {len(keys)}")
        queue=session.client('sqs')
        for key in (keys[:1] if args.publish=='one' else keys):
            body=dict(Records=[dict(eventSource='aws:s3',eventName='ObjectCreated:Put',
                s3=dict(bucket=dict(name=bucket),object=dict(key=quote_plus(key))))])
            sent=queue.send_message(QueueUrl=os.environ['SQS_QUEUE_URL'],MessageBody=json.dumps(body))
            print(json.dumps(dict(published_key=key,message_id=sent['MessageId'])))
    else:
        with closing(connect()) as db:
            result=snapshot(db)
        expected=(result['batches'],result['events'],result['raw_inputs'],result['templates'],len(result['assessments']))
        if expected != (6,63000,16,9,9):
            raise ValueError(f"Unexpected sample totals: {expected}")
        if any(row['batches'] != 2 or row['assessments'] != 1 for row in result['cross_batch_reuse']):
            raise ValueError('Expected every normalized template to reuse one assessment across two batches')
        print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
