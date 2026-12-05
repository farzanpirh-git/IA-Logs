"""Run logAN against one completed LogSynth source per invocation."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
import shutil
import subprocess
import sys

import boto3
import pyarrow.parquet as parquet

SOURCES = ("nginx", "apache", "mysql")
RUN_PATTERN = re.compile(r"logsynth-[0-9]{14}")
OBJECT_PATTERN = re.compile(
    r"node=(?P<node>[a-z0-9.-]+)/namespace=log-generators/"
    r"pod=(?P<pod>[a-z0-9.-]+)/container=logsynth-(?P<source>nginx|apache|mysql)/"
    r"date=[0-9]{4}-[0-9]{2}-[0-9]{2}/hour=[0-9]{2}/[0-9A-Za-z-]+\.log"
)
MAX_INPUT_BYTES = 64 * 1024 * 1024
ARTIFACTS = ("templates.parquet", "log_entries.parquet")


def select_objects(s3, bucket, prefix, run, source):
    """Find the log fragments written for the requested generator Job."""
    objects = []
    producers = set()
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = item["Key"]
            match = OBJECT_PATTERN.fullmatch(key.removeprefix(prefix))
            if match and match["source"] == source and match["pod"].startswith(f"{run}-{source}-"):
                producers.add((match["node"], match["pod"]))
                objects.append({"key": key, "etag": item["ETag"], "bytes": item["Size"]})
    if len(producers) != 1:
        raise ValueError(f"Expected one pod for {run}/{source}, found {len(producers)}")
    if sum(item["bytes"] for item in objects) > MAX_INPUT_BYTES:
        raise ValueError(f"Batch exceeds {MAX_INPUT_BYTES} bytes")
    objects.sort(key=lambda item: item["key"].split("/date=")[1])
    return objects, producers.pop()


def write_input(s3, bucket, objects, destination):
    count = 0
    with destination.open("wb") as output:
        for item in objects:
            response = s3.get_object(Bucket=bucket, Key=item["key"], IfMatch=item["etag"])
            stream = response["Body"]
            try:
                for line in stream.iter_lines():
                    output.write(line + b"\n")
                    count += 1
            finally:
                stream.close()
    return count


def lambda_handler(event, context):
    run = event.get("run")
    source = event.get("source")
    expected = event.get("expected_lines")
    if not isinstance(run, str) or not RUN_PATTERN.fullmatch(run):
        raise ValueError("run must match a Helm release such as logsynth-20261130120000")
    if source not in SOURCES:
        raise ValueError(f"source must be one of {', '.join(SOURCES)}")
    if type(expected) is not int or expected <= 0:
        raise ValueError("expected_lines must be a positive integer")

    bucket = os.environ["ARCHIVE_BUCKET"]
    cluster = os.environ["CLUSTER_NAME"]
    s3 = boto3.client("s3")
    objects, (node, pod) = select_objects(s3, bucket, f"raw/logsynth/cluster={cluster}/", run, source)
    build = os.environ["LOGAN_IMAGE_DIGEST"]
    batch = sha256(json.dumps([build, objects], sort_keys=True).encode()).hexdigest()[:20]
    prefix = (
        f"processed/logan/cluster={cluster}/run={run}/node={node}/"
        f"namespace=log-generators/pod={pod}/container=logsynth-{source}/batch={batch}/"
    )

    with TemporaryDirectory(prefix="logan-", dir="/tmp") as workspace:
        work = Path(workspace)
        log = work / f"{pod}.log"
        output = work / "output"
        raw_count = write_input(s3, bucket, objects, log)
        if raw_count != expected:
            raise ValueError(f"Found {raw_count} raw lines for {source}, expected {expected}. Check S3 uploads.")

        # Default logAN code looks for these static assets under Path.home().
        home = work / "home"
        cache = home / ".cache/logan/duckdb-wasm/1.29.0"
        shutil.copytree("/opt/duckdb-cache", cache)
        remaining = context.get_remaining_time_in_millis() / 1000
        subprocess.run(
            [
                sys.executable, "-m", "logan.cli", "analyze",
                "-f", log.name, "-o", str(output),
                "--model", "/opt/model", "--no-debug-mode",
            ],
            cwd=work,
            env={**os.environ, "HOME": str(home)},
            check=True,
            timeout=max(1, remaining - 30),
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
        "container": f"logsynth-{source}",
        "inputs": objects,
        "raw_lines": raw_count,
        "parquet_rows": rows,
        "image_digest": build,
    }
    s3.put_object(
        Bucket=bucket,
        Key=prefix + "_SUCCESS.json",
        Body=json.dumps(manifest).encode(),
        ContentType="application/json",
    )
    return {"s3_uri": f"s3://{bucket}/{prefix}", **manifest}
