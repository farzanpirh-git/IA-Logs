"""S3 notification validation and temporary downloads for the shared LogAn decoder."""
from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from urllib.parse import unquote_plus

from backend.adapters.archive import completed_archive


@dataclass(frozen=True)
class ArchiveLocation:
    bucket: str
    processed_prefix: str
    raw_prefix: str

    def __post_init__(self):
        if not self.bucket or any(not prefix or not prefix.endswith("/") or prefix.startswith("/")
                                  for prefix in (self.processed_prefix, self.raw_prefix)):
            raise ValueError("Archive bucket and nonempty relative prefixes ending in / are required")

    def manifest_key(self, bucket, key):
        path = PurePosixPath(key)
        if (bucket != self.bucket or not key.startswith(self.processed_prefix)
                or path.name != "_SUCCESS.json" or not path.parent.name.startswith("batch=")
                or not path.parent.name[6:] or ".." in path.parts or "//" in key):
            raise ValueError("Completion reference is outside the configured archive location")


def notification(body, location):
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("Expected S3 notification object")
    if data.get("Event") == "s3:TestEvent":
        if data.get("Bucket") != location.bucket:
            raise ValueError("S3 test event bucket does not match configuration")
        return []
    records = data.get("Records")
    if not isinstance(records, list) or not records:
        raise ValueError("Expected nonempty S3 notification Records")
    references = []
    for record in records:
        if record.get("eventSource") != "aws:s3" or not record.get("eventName", "").startswith("ObjectCreated:"):
            raise ValueError("Expected S3 ObjectCreated notification")
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])
        location.manifest_key(bucket, key)
        if (bucket, key) not in references:
            references.append((bucket, key))
    return references


class S3Archive:
    def __init__(self, client, location):
        self.client = client
        self.location = location

    @contextmanager
    def open(self, bucket, key):
        self.location.manifest_key(bucket, key)
        with TemporaryDirectory(prefix="ia-logs-s3-") as root:
            directory = Path(root)
            self.client.download_file(bucket, key, str(directory / "_SUCCESS.json"))
            data = json.loads((directory / "_SUCCESS.json").read_text())
            if data.get("bucket") != bucket:
                raise ValueError("Manifest bucket disagrees with notification")
            archive = completed_archive(data, key, directory)
            for raw_bucket, raw_key, _ in archive.manifest.inputs:
                if raw_bucket != bucket or not raw_key.startswith(self.location.raw_prefix):
                    raise ValueError("Raw input is outside the configured archive location")
            # Downloads remain lazy so a completed checkpoint requires no Parquet reads.
            def decode():
                for name in ("templates.parquet", "log_entries.parquet"):
                    self.client.download_file(bucket, key.rsplit("/", 1)[0] + "/" + name, str(directory / name))
                return archive.decode()
            yield archive.manifest, decode
