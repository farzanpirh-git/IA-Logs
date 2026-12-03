"""Small real-SQLite regression cases for the local importer."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

from backend.adapters.archive import CompletedArchive
from backend.adapters.database import connect, initialize
from backend.adapters.import_store import SQLiteImportStore
from backend.adapters.reports import SQLiteReports
from backend.adapters.test_scorer import DeterministicScorer
from backend.application.import_batch import Batch, Manifest, import_batch
from backend.application.reports import Report, detail
from backend.domain.logs import Source, normalized_pattern


class ImportCases(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", IA_LOGS_PROFILE="local", SQLITE_PATH=str(self.directory/"db")))
        initialize()
        self.db = self.enterContext(closing(connect()))
        self.store = SQLiteImportStore(self.db)
        self.scorer = DeterministicScorer()
        self.base = Manifest("test", "m1", "run", "batch", Source("web", "stderr", "prod", "api", "node", "pod-a", "web"),
                             (("test", "A", "etag:1"),))
        self.batch = Batch({7: "HTTP 503"}, [(7, 1, 60, None, "HTTP 503"), (7, 2, 61, None, "HTTP 503")])

    def ingest(self, key, *inputs):
        manifest = replace(self.base, key=key, inputs=tuple(("test", name, "etag:1") for name in inputs))
        return import_batch(manifest, lambda: self.batch, self.store, self.scorer)

    def test_overlapping_inputs_APP_01(self):
        self.assertEqual([self.ingest("m1", "A"), self.ingest("m2", "A"), self.ingest("m3", "A", "B"),
                          self.ingest("m4", "B")], ["imported", "skipped", "held", "imported"])
        totals = self.store.totals()
        self.assertEqual((totals["events"], totals["raw_inputs"], self.scorer.calls), (4, 2, 1))

    def test_assessment_versions_APP_02(self):
        self.ingest("m1", "A")
        self.ingest("m2", "B")
        self.assertEqual(self.scorer.calls, 1)
        self.db.execute("""INSERT INTO scoring_sets(version,questions_json) VALUES (2,'["new question"]')""")
        self.db.execute("UPDATE app_settings SET active_scoring_set_id=(SELECT id FROM scoring_sets WHERE version=2)")
        self.ingest("m3", "C")
        class OtherScorer(DeterministicScorer):
            model_version = "independent-test-version"

        other = OtherScorer()
        self.assertEqual(self.scorer.calls, 2)
        self.scorer = other
        self.ingest("m4", "D")
        self.assertEqual(other.calls, 1)
        response = detail(Report(60, 62, {}, 1, 25), SQLiteReports(self.db), "1")
        self.assertEqual({(a["scoringSetVersion"], a["modelVersion"]) for a in response["assessments"]},
                         {(1, "test-stub-v1"), (2, "test-stub-v1"), (2, other.model_version)})
        by_id = {a["id"]: a for a in response["assessments"]}
        for event in response["events"]["items"]:
            version = by_id[event["assessmentId"]]
            expected = 1 if int(event["id"]) <= 4 else 2
            self.assertEqual(version["scoringSetVersion"], expected)
            self.assertEqual(version["modelVersion"], "test-stub-v1" if int(event["id"]) <= 6 else other.model_version)

    def test_atomic_bad_input_LOGAN_01(self):
        archive = CompletedArchive(self.base, self.directory, "web", {"templates.parquet": 1, "log_entries.parquet": 1})
        pq.write_table(pa.table(dict(template_id=[7], template=["HTTP 503"], occurrence_count=[1])),
                       self.directory/"templates.parquet")
        def run():
            return import_batch(self.base, archive.decode, self.store, self.scorer)
        with self.assertRaises(FileNotFoundError):
            run()
        for template in (8, 7):
            pq.write_table(pa.table(dict(template_id=[template], entry_id=[1], timestamp=[60],
                                         file_source=["pod-a.log"], original_text=["timeout"])),
                           self.directory/"log_entries.parquet")
            if template == 8:
                with self.assertRaises(ValueError):
                    run()
                self.assertEqual(self.store.totals()["raw_inputs"], 0)
                self.assertEqual(self.scorer.calls, 0)
            else:
                self.assertEqual(run(), "imported")
        event = detail(Report(60, 61, {}, 1, 25), SQLiteReports(self.db), "1")["events"]["items"][0]
        self.assertEqual((event["originalText"], event["source"]["pod"], event["timestamp"]),
                         ("timeout", "pod-a", "1970-01-01T00:01:00Z"))

    def test_literal_preservation_DOMAIN_01(self):
        prefix = "[Tue Dec <:NUM:> <:NUM:>:<:NUM:>:<:NUM:>.<:NUM:> <:NUM:>] "
        for literal in ("HTTP 503", "HTTP 403"):
            self.assertEqual(normalized_pattern("apache", prefix + literal), literal)
        self.ingest("m1", "A")
        self.base = replace(self.base, source=replace(self.base.source, pod="pod-b"))
        self.ingest("m2", "B")
        self.assertEqual(self.scorer.calls, 1)
