"""Convert each immutable Fluent Bit object into a LogAn completion batch."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote_plus
import json
import os
import re
import shutil
import subprocess
import sys

import boto3
import pyarrow.parquet as parquet

OBJECT_PATTERN = re.compile(
    r"node=(?P<node>[a-z0-9.-]+)/namespace=log-generators/"
    r"pod=(?P<pod>[a-z0-9.-]+)/container=logsynth-"
    r"(?P<source>nginx|apache|mysql|haproxy|redis|postgres|mongodb)/"
    r"date=(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})/hour=(?P<hour>[0-9]{2})/"
    r"[0-9A-Za-z-]+\.log"
)
MAX_INPUT_BYTES = 10 * 1024 * 1024
ARTIFACTS = ("templates.parquet", "log_entries.parquet")


def process_object(s3, bucket, key, etag, size, cluster, context):
    raw_prefix = f"raw/logsynth/cluster={cluster}/"
    if not key.startswith(raw_prefix):
        raise ValueError(f"Unexpected raw prefix for {key}")
    match = OBJECT_PATTERN.fullmatch(key.removeprefix(raw_prefix))
    if not match or not etag or not 0 < size <= MAX_INPUT_BYTES:
        raise ValueError(f"Invalid raw object metadata for {key}")

    source = match["source"]
    node = match["node"]
    pod = match["pod"]
    container = f"logsynth-{source}"
    run = f"logsynth-{match['day'].replace('-', '')}{match['hour']}0000"
    batch = sha256(json.dumps([bucket, key, etag]).encode()).hexdigest()[:20]
    prefix = (
        f"processed/logan/cluster={cluster}/run={run}/node={node}/"
        f"namespace=log-generators/pod={pod}/container={container}/batch={batch}/"
    )
    marker = prefix + "_SUCCESS.json"
    existing = s3.list_objects_v2(Bucket=bucket, Prefix=marker, MaxKeys=1)
    if any(item["Key"] == marker for item in existing.get("Contents", [])):
        return {"marker": marker, "status": "already_complete"}

    with TemporaryDirectory(prefix="logan-", dir="/tmp") as workspace:
        work = Path(workspace)
        log = work / f"{pod}.log"
        output = work / "output"
        response = s3.get_object(Bucket=bucket, Key=key, IfMatch=etag)
        stream = response["Body"]
        try:
            if response["ContentLength"] != size:
                raise ValueError(f"Unexpected object size for {key}")
            raw_count = 0
            with log.open("wb") as destination:
                for line in stream.iter_lines():
                    if line.strip():
                        destination.write(line + b"\n")
                        raw_count += 1
        finally:
            stream.close()
        if raw_count == 0:
            raise ValueError(f"No nonempty lines in {key}")

        home = work / "home"
        shutil.copytree("/opt/duckdb-cache", home / ".cache/logan/duckdb-wasm/1.29.0")
        subprocess.run(
            [
                sys.executable, "-m", "logan.cli", "analyze",
                "-f", log.name, "-o", str(output),
                "--model", "/opt/model", "--no-debug-mode",
            ],
            cwd=work,
            env={**os.environ, "HOME": str(home)},
            check=True,
            timeout=max(1, context.get_remaining_time_in_millis() / 1000 - 30),
        )
        files = {name: output / "store" / name for name in ARTIFACTS}
        rows = {name: parquet.read_metadata(path).num_rows for name, path in files.items()}
        if rows["log_entries.parquet"] != raw_count or rows["templates.parquet"] == 0:
            raise ValueError(f"logAN produced {rows} from {raw_count} raw lines")
        for name, path in files.items():
            with path.open("rb") as artifact:
                s3.put_object(Bucket=bucket, Key=prefix + name, Body=artifact)

    manifest = {
        "run": run,
        "source": source,
        "bucket": bucket,
        "cluster": cluster,
        "node": node,
        "namespace": "log-generators",
        "pod": pod,
        "container": container,
        "inputs": [{"key": key, "etag": etag, "bytes": size}],
        "raw_lines": raw_count,
        "parquet_rows": rows,
        "image_digest": os.environ["LOGAN_IMAGE_DIGEST"],
    }
    s3.put_object(
        Bucket=bucket, Key=marker, Body=json.dumps(manifest).encode(),
        ContentType="application/json",
    )
    print(json.dumps({"marker": marker, "raw_lines": raw_count}))
    return {"marker": marker, "status": "complete"}


def lambda_handler(event, context):
    if event.get("Event") == "s3:TestEvent":
        return {"batches": []}
    bucket = os.environ["ARCHIVE_BUCKET"]
    cluster = os.environ["CLUSTER_NAME"]
    s3 = boto3.client("s3")
    batches = []
    for record in event["Records"]:
        if record["eventSource"] != "aws:s3" or not record["eventName"].startswith("ObjectCreated:"):
            raise ValueError("Expected an S3 object-created event")
        source = record["s3"]
        if source["bucket"]["name"] != bucket:
            raise ValueError("Unexpected source bucket")
        obj = source["object"]
        etag = '"' + obj["eTag"].strip('"') + '"'
        if context.get_remaining_time_in_millis() < 45_000:
            raise TimeoutError("Insufficient time for the next object")
        batches.append(process_object(
            s3, bucket, unquote_plus(obj["key"]), etag, obj["size"], cluster, context,
        ))
    return {"batches": batches}
