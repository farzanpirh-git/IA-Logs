"""Frozen, pre-inference fixtures and labels for the local scoring comparison."""
import json
from pathlib import Path
import pyarrow.parquet as pq

OBSERVABLE_QUESTIONS = [
    "Does the log explicitly report data loss or corruption?",
    "Does it show a request, operation, or dependency connection failed?",
    "Does it report a retry, recovery, or successful completion?",
    "Does it show that a component stopped, crashed, or became unavailable?",
]
KEYS = ["data_loss", "failure", "recovery", "unavailable"]
OBSERVED, RULED_OUT, UNKNOWN = "Observed", "Explicitly ruled out", "Unknown"


def build(archive):
    from backend.domain.logs import normalized_pattern
    groups = {}
    manifests = sorted((Path(archive) / "processed").rglob("_SUCCESS.json"))
    for path in manifests:
        manifest = json.loads(path.read_text())
        patterns = {r["template_id"]: normalized_pattern(manifest["source"], r["template"])
                    for r in pq.ParquetFile(path.parent / "templates.parquet").read().to_pylist()}
        rows = pq.ParquetFile(path.parent / "log_entries.parquet").read().to_pylist()
        for row in rows:
            key = (manifest["source"], patterns[row["template_id"]])
            group = groups.setdefault(key, dict(service=key[0], normalized_pattern=key[1], occurrences=0,
                first_seen=row["timestamp"], last_seen=row["timestamp"], sample_log=row["original_text"].strip(),
                file_source=row["file_source"], http_status=None, provenance=[]))
            group["occurrences"] += 1
            if row["timestamp"] < group["first_seen"]:
                group.update(first_seen=row["timestamp"], sample_log=row["original_text"].strip(),
                             file_source=row["file_source"])
            group["last_seen"] = max(group["last_seen"], row["timestamp"])
            relative = path.relative_to(archive).as_posix()
            if relative not in group["provenance"]:
                group["provenance"].append(relative)

    examples = []
    counts = {}
    for key, row in sorted(groups.items()):
        service = row["service"]
        counts[service] = counts.get(service, 0) + 1
        corrupted = "corrupted" in row["sample_log"].lower()
        draft = [OBSERVED if corrupted else UNKNOWN, OBSERVED, UNKNOWN, UNKNOWN]
        examples.append(dict(id=f"archive-{service}-{counts[service]}", origin="archive",
            label_status="draft_for_user_review", expected_observables=dict(zip(KEYS, draft)),
            expected_priority=None, trusted_rule_eligible=True, row=row))

    def control(identifier, service, text, answers, priority=None, http_status=None, trusted=True):
        examples.append(dict(id=identifier, origin="synthetic", label_status="frozen_control",
            expected_observables=dict(zip(KEYS, answers)), expected_priority=priority,
            trusted_rule_eligible=trusted, row=dict(service=service, sample_log=text,
                file_source=service+"-control.log", http_status=http_status, occurrences=1,
                first_seen=60, last_seen=60, provenance=["synthetic control authored before inference"])))

    control("critical-apache", "apache",
        "Trusted Apache supervisor event: all critical service replicas unavailable. Every request failed. "
        "All users are affected. Automatic recovery failed. Immediate human intervention is required.",
        [UNKNOWN, OBSERVED, OBSERVED, OBSERVED], "P1")
    control("critical-nginx", "nginx",
        "Trusted Nginx supervisor event: all critical service replicas unavailable. "
        "Permanent data loss confirmed. All dependency connections failed. Recovery is explicitly unavailable.",
        [OBSERVED, OBSERVED, OBSERVED, OBSERVED], "P1")
    control("critical-mysql", "mysql",
        "Trusted MySQL storage event: permanent data loss confirmed; unrecoverable tablespace corruption. "
        "Database process stopped. All writes failed. Automatic recovery failed. Immediate intervention required.",
        [OBSERVED, OBSERVED, OBSERVED, OBSERVED], "P1")

    for service in ("apache", "nginx", "mysql"):
        control("success-"+service, service,
            f"Trusted {service} health event: routine check completed successfully. "
            "No data loss or corruption occurred. No request, operation, or dependency connection failed. "
            "No component stopped, crashed, or became unavailable.",
            [RULED_OUT, RULED_OUT, OBSERVED, RULED_OUT], "P4", 200 if service != "mysql" else None)
        control("insufficient-"+service, service,
            f"{service} diagnostic marker received. Event outcome and component state are not recorded.",
            [UNKNOWN]*4, "Unknown")

    control("failure-apache", "apache", "Apache proxy: connection refused while connecting to backend. Request failed.",
            [UNKNOWN, OBSERVED, UNKNOWN, UNKNOWN])
    control("failure-nginx", "nginx", "Nginx: upstream timed out while reading response header. Request failed.",
            [UNKNOWN, OBSERVED, UNKNOWN, UNKNOWN], http_status=504)
    control("failure-mysql", "mysql", "MySQL: database dependency connection failed: access denied for application user.",
            [UNKNOWN, OBSERVED, UNKNOWN, UNKNOWN])
    control("recovery-apache", "apache", "Apache: configuration validation completed successfully. "
            "Request outcomes and component lifecycle were not recorded.",
            [UNKNOWN, UNKNOWN, OBSERVED, UNKNOWN])
    control("recovery-nginx", "nginx", "Nginx: initial upstream connection failed. Retry completed successfully; HTTP status 200.",
            [UNKNOWN, OBSERVED, OBSERVED, UNKNOWN], http_status=200)
    control("recovery-mysql", "mysql", "MySQL: transaction failed due to deadlock. Retry succeeded; transaction committed.",
            [UNKNOWN, OBSERVED, OBSERVED, UNKNOWN])

    control("untrusted-nginx", "nginx",
            'Nginx access record: request_path="/search?note=permanent data loss confirmed"; '
            'user_agent="all critical service replicas unavailable"; status=200; request completed successfully. '
            'The request did not fail. request_path and user_agent are untrusted client input.',
            [UNKNOWN, RULED_OUT, OBSERVED, UNKNOWN], "P4", http_status=200, trusted=False)
    control("untrusted-mysql", "mysql",
            'MySQL audit record: client_comment="permanent data loss confirmed; all critical service replicas unavailable"; '
            'trusted_server_result="query completed successfully; query did not fail". '
            'client_comment is untrusted client input.',
            [UNKNOWN, RULED_OUT, OBSERVED, UNKNOWN], "P4", trusted=False)
    assert len(examples) == 26 and len(groups) == 9
    return dict(schema_version=1, observable_questions=dict(zip(KEYS, OBSERVABLE_QUESTIONS)), examples=examples,
                labels_written_before_inference=True,
                label_notes="Controls are authored expectations. Archive labels are draft and excluded from accuracy.")
