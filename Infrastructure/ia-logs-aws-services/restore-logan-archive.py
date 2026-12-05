#!/usr/bin/env python3
"""Restore a Cloud Incident Lab sample ZIP. Uses the AWS CLI v2 credentials."""
import argparse
import json
import subprocess
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def archive_plan(archive):
    raw, parquet, manifests = {}, {}, {}
    for item in archive.infolist():
        if item.is_dir() or item.filename.startswith("__MACOSX/"):
            continue
        parts = PurePosixPath(item.filename).parts
        if parts[0] not in ("raw", "processed"):
            parts = parts[1:]  # Strip the export's top-level backup directory.
        key = "/".join(parts)
        if ".." in parts:
            raise ValueError(f"Unexpected archive path: {item.filename}")
        if key.startswith("raw/logsynth/") and key.endswith(".log"):
            target = raw
        elif key.startswith("processed/logan/") and (key.endswith(".parquet") or key.endswith("/_SUCCESS.json")):
            target = manifests if key.endswith(".json") else parquet
        else:
            continue
        if key in target:
            raise ValueError(f"Duplicate object key in archive: {key}")
        target[key] = item

    if not all((raw, parquet, manifests)):
        raise ValueError("Expected raw logs, Parquet data, and LogAn completion manifests.")
    parsed = {}
    for key, item in manifests.items():
        manifest = json.loads(archive.read(item))
        directory = key.rsplit("/", 1)[0]
        if any(f"{directory}/{name}" not in parquet for name in ("templates.parquet", "log_entries.parquet")):
            raise ValueError(f"Missing Parquet pair for {key}")
        for source in manifest["inputs"]:
            input_key = source["key"]
            if input_key not in raw or raw[input_key].file_size != source["bytes"]:
                raise ValueError(f"Missing raw file or size mismatch for {input_key}")
        parsed[key] = manifest
    return raw, parquet, parsed


def aws(region, *args):
    return subprocess.run(
        ["aws", *args, "--region", region, "--output", "json", "--no-cli-pager"],
        capture_output=True, text=True, check=False,
    )


def response(result):
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "AWS CLI command failed.")
    return json.loads(result.stdout)


def put_object(region, bucket, owner, key, data, path):
    path.write_bytes(data)
    options = ("--bucket", bucket, "--key", key, "--expected-bucket-owner", owner)
    result = aws(region, "s3api", "put-object", *options, "--body", str(path),
                 "--if-none-match", "*")
    if not result.returncode:
        print(f"Uploaded {key}", flush=True)
        return response(result)
    if "(PreconditionFailed)" not in result.stderr and "(412)" not in result.stderr:
        return response(result)
    # An earlier attempt may have uploaded this key. Resume only if the bytes match.
    remote = path.with_name("existing")
    metadata = response(aws(region, "s3api", "get-object", *options, str(remote)))
    if remote.read_bytes() != data:
        raise RuntimeError(f"Different content already exists at s3://{bucket}/{key}. Use a fresh archive bucket.")
    print(f"Already present {key}", flush=True)
    return metadata


def restore(archive, plan, region, bucket):
    raw, parquet, manifests = plan
    owner = response(aws(region, "sts", "get-caller-identity"))["Account"]
    with TemporaryDirectory(prefix="restore-logan-") as temp:
        path = Path(temp) / "upload"
        raw_metadata = {}
        for key, item in sorted(raw.items()):
            raw_metadata[key] = put_object(region, bucket, owner, key, archive.read(item), path)
        for key, item in sorted(parquet.items()):
            put_object(region, bucket, owner, key, archive.read(item), path)
        for key, manifest in sorted(manifests.items()):
            manifest["bucket"] = bucket
            for source in manifest["inputs"]:
                metadata = raw_metadata[source["key"]]
                source["etag"] = metadata["ETag"]
                source.pop("version_id", None)
                if metadata.get("VersionId") not in (None, "", "null"):
                    source["version_id"] = metadata["VersionId"]
            encoded = (json.dumps(manifest, indent=2) + "\n").encode()
            put_object(region, bucket, owner, key, encoded, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--apply", action="store_true", help="Upload. The default only inspects the ZIP.")
    args = parser.parse_args()
    try:
        with ZipFile(args.archive) as archive:
            plan = archive_plan(archive)
            raw, parquet, manifests = plan
            print(f"Target: s3://{args.bucket} ({args.region})")
            print(f"{len(raw)} raw objects, {len(parquet)} Parquet objects, {len(manifests)} manifests.")
            if args.apply:
                restore(archive, plan, args.region, args.bucket)
            else:
                print("Dry run. Add --apply to upload.")
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        parser.exit(1, f"Restore failed: {error}\n")


if __name__ == "__main__":
    main()
