"""Consume S3 completion notifications locally; acknowledge only durable outcomes."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
import threading

from backend.adapters.aws_ingestion import ArchiveLocation, S3Archive, notification
from backend.adapters.database import connect
from backend.adapters.import_store import SQLiteImportStore
from backend.application.import_batch import import_batch


class VisibilityLease:
    def __init__(self, client, queue_url, receipt, seconds):
        self.client, self.queue_url, self.receipt, self.seconds = client, queue_url, receipt, seconds
        self.stop = threading.Event()
        self.error = None

    def renew(self):
        while not self.stop.wait(self.seconds / 3):
            try:
                self.client.change_message_visibility(QueueUrl=self.queue_url, ReceiptHandle=self.receipt,
                                                      VisibilityTimeout=self.seconds)
            except Exception as error:
                self.error = error
                return

    def __enter__(self):
        self.thread = threading.Thread(target=self.renew, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()


def process_delivery(message, queue, queue_url, archive, store, scorer, visibility=300):
    references = notification(message["Body"], archive.location)
    outcomes = []
    with VisibilityLease(queue, queue_url, message["ReceiptHandle"], visibility) as lease:
        for bucket, key in references:
            calls_before = scorer.calls
            with archive.open(bucket, key) as (manifest, decode):
                outcome = import_batch(manifest, decode, store, scorer)
            outcomes.append(dict(bucket=bucket, key=key, outcome=outcome,
                                 scorer_calls=scorer.calls - calls_before))
    if lease.error:
        raise RuntimeError("SQS visibility renewal failed; delivery left unacknowledged") from lease.error
    # import_batch has exited its transaction, including commit, before this call.
    queue.delete_message(QueueUrl=queue_url, ReceiptHandle=message["ReceiptHandle"])
    return dict(message_id=message["MessageId"], status="acknowledged",
                test_event=not references, batches=outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-messages", type=int, default=0, help="Stop after N deliveries; 0 runs continuously")
    parser.add_argument("--idle-polls", type=int, default=0, help="Stop after N empty polls; 0 keeps polling")
    parser.add_argument("--wait-seconds", type=int, default=20)
    parser.add_argument("--visibility-seconds", type=int, default=300)
    parser.add_argument("--scorer", choices=("test", "kev"), default=os.environ.get("SCORER", "test"))
    args = parser.parse_args()
    if not 0 <= args.wait_seconds <= 20 or not 30 <= args.visibility_seconds <= 43200 or min(args.max_messages,args.idle_polls) < 0:
        parser.error("Invalid poll/visibility/delivery bounds")
    import boto3
    from botocore.config import Config
    config = Config(connect_timeout=5, read_timeout=30, retries={"max_attempts":3, "mode":"standard"})
    region = os.environ["AWS_REGION"]
    location = ArchiveLocation(os.environ["ARCHIVE_BUCKET"], os.environ["PROCESSED_PREFIX"], os.environ["RAW_PREFIX"])
    queue_url = os.environ["SQS_QUEUE_URL"]
    queue = boto3.client("sqs", region_name=region, config=config)
    archive = S3Archive(boto3.client("s3", region_name=region, config=config), location)
    if args.scorer == "kev":
        from backend.adapters.kev import KevScorer
        scorer = KevScorer()
    else:
        from backend.adapters.test_scorer import DeterministicScorer
        scorer = DeterministicScorer()
    deliveries = idle = failures = 0
    outcomes = Counter()
    with closing(connect()) as db:
        store = SQLiteImportStore(db)
        while not args.max_messages or deliveries < args.max_messages:
            messages = queue.receive_message(QueueUrl=queue_url, MaxNumberOfMessages=1,
                WaitTimeSeconds=args.wait_seconds, VisibilityTimeout=args.visibility_seconds).get("Messages", [])
            if not messages:
                idle += 1
                if args.idle_polls and idle >= args.idle_polls:
                    break
                continue
            idle = 0
            for message in messages:
                deliveries += 1
                try:
                    result = process_delivery(message, queue, queue_url, archive, store, scorer, args.visibility_seconds)
                    outcomes.update(item["outcome"] for item in result["batches"])
                    print(json.dumps(result), flush=True)
                except Exception as error:
                    failures += 1
                    print(json.dumps(dict(message_id=message["MessageId"], status="failed", acknowledged=False,
                                          error=str(error))), flush=True)
        print(json.dumps(dict(**store.totals(), templates=db.execute("SELECT count(*) FROM log_groups").fetchone()[0],
            assessments=db.execute("SELECT count(*) FROM assessments").fetchone()[0], model_version=scorer.model_version,
            scorer_calls_this_run=scorer.calls, deliveries=deliveries, failures=failures, outcomes=outcomes)), flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
