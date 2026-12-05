"""Explicit one-digest SES smoke test. Never a general or periodic mail dispatcher."""
import argparse
from contextlib import closing
import json
import os

from backend.adapters.database import connect
from backend.adapters.email_delivery import SES, SQLiteDelivery
from backend.application.delivery import smoke_delivery


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--digest", type=int, required=True)
    parser.add_argument("--address", required=True)
    args = parser.parse_args()
    if os.environ.get("EMAIL_DELIVERY_MODE", "capture") != "ses-smoke" or os.environ.get("AWS_REGION") != "us-east-1":
        parser.error("Requires explicit one-shot EMAIL_DELIVERY_MODE=ses-smoke in us-east-1")
    import boto3
    from botocore.config import Config
    client = boto3.client("sesv2", region_name="us-east-1", config=Config(
        connect_timeout=5, read_timeout=30, retries={"total_max_attempts":1, "mode":"standard"}))
    with closing(connect()) as db:
        print(json.dumps(smoke_delivery(SQLiteDelivery(db), SES(client), args.digest, args.address)), flush=True)


if __name__ == "__main__":
    main()
