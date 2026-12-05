from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import pyarrow.parquet as parquet

from backend.application.import_batch import Batch, Manifest
from backend.domain.logs import Source, normalized_pattern


def string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or empty {field}")
    return value


def integer(value, field):
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid nonnegative integer for {field}")
    return value


@dataclass
class CompletedArchive:
    manifest: Manifest
    directory: Path
    format_name: str
    expected_rows: dict

    def decode(self) -> Batch:
        def rows(name, columns):
            path = self.directory / name
            if path.resolve().parent != self.directory:
                raise ValueError(f"Unexpected Parquet location: {name}")
            table = parquet.ParquetFile(path).read(columns=columns)
            if table.column_names != columns or len(table) != integer(self.expected_rows[name], name):
                raise ValueError(f"Parquet schema or row count mismatch: {name}")
            return table.to_pylist()

        patterns, expected = {}, {}
        for row in rows("templates.parquet", ["template_id", "template", "occurrence_count"]):
            key = integer(row["template_id"], "template_id")
            if key in patterns:
                raise ValueError("Duplicate local template ID")
            pattern = normalized_pattern(self.format_name, string(row["template"], "template"))
            patterns[key] = string(pattern, "normalized pattern")
            expected[key] = integer(row["occurrence_count"], "occurrence_count")

        events, seen, counts = [], set(), Counter()
        columns = ["template_id", "entry_id", "timestamp", "file_source", "original_text"]
        for row in rows("log_entries.parquet", columns):
            key = integer(row["template_id"], "template_id")
            entry = integer(row["entry_id"], "entry_id")
            if key not in patterns or entry in seen:
                raise ValueError("Invalid template reference or duplicate entry ID")
            timestamp = integer(row["timestamp"], "timestamp")
            if not isinstance(row["original_text"], str) or not isinstance(row["file_source"], (str, type(None))):
                raise ValueError("Invalid event text or file source")
            seen.add(entry)
            counts[key] += 1
            events.append((key, entry, timestamp, row["file_source"], row["original_text"]))
        if counts != Counter(expected):
            raise ValueError("Template occurrence counts disagree with entries")
        return Batch(patterns, events)


def completed_archive(data, key: str, directory: Path, immutable_inputs: bool = False) -> CompletedArchive:
    bucket = string(data["bucket"], "bucket")
    format_name = string(data["source"], "source")
    source = Source(string(data.get("service", format_name), "service"),
                    string(data.get("log_stream", "unknown"), "log_stream"),
                    *(string(data[key], key) for key in ("cluster", "namespace", "node", "pod", "container")))
    inputs = []
    for item in data["inputs"]:
        if version := item.get("version_id") or item.get("versionId"):
            revision = "version:" + string(version, "version_id")
        elif etag := item.get("etag"):
            revision = "etag:" + string(etag.strip('"'), "etag")
        elif immutable_inputs:
            revision = "immutable-key"
        else:
            raise ValueError("Missing raw object revision")
        inputs.append((string(item.get("bucket", bucket), "bucket"), string(item["key"], "key"), revision))
    if not inputs or len(set(inputs)) != len(inputs):
        raise ValueError("Expected distinct raw inputs")
    manifest = Manifest(bucket, key, string(data["run"], "run"),
                        string(Path(key).parent.name[6:], "batch"), source, tuple(inputs))
    return CompletedArchive(manifest, directory.resolve(), format_name, data["parquet_rows"])


def discover(root: Path, immutable_inputs: bool = False) -> list[CompletedArchive]:
    root = root.resolve()
    archives = []
    for path in (root / "processed").rglob("_SUCCESS.json"):
        if not path.resolve().is_relative_to(root) or not path.parent.name.startswith("batch="):
            raise ValueError("Invalid manifest location")
        data = json.loads(path.read_text())
        archives.append(completed_archive(data, path.relative_to(root).as_posix(), path.parent, immutable_inputs))
    if not archives:
        raise ValueError(f"No completed batches under {root}/processed")
    return sorted(archives, key=lambda a: (a.manifest.run, a.manifest.key))
