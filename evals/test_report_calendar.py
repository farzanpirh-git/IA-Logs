from contextlib import closing
from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.adapters.database import connect, initialize
from backend.adapters.import_store import SQLiteImportStore
from backend.adapters.reports import SQLiteReports
from backend.adapters.test_scorer import DeterministicScorer
from backend.application.import_batch import Batch, Manifest, import_batch
from backend.application.reports import Report, dashboard, detail
from backend.domain.logs import Source


def timestamp(value):
    return datetime.fromisoformat(value).timestamp()


class CalendarReport(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", IA_LOGS_PROFILE="local", SQLITE_PATH=str(root/"db")))
        initialize()
        self.db = self.enterContext(closing(connect()))
        times = [timestamp(value) for value in (
            "2026-11-30T23:59:59Z", "2026-12-01T00:00:00Z", "2026-12-01T08:00:00Z")]
        batch = Batch({1:"calendar fixture"},[(1,index,int(time),None,"fixture") for index,time in enumerate(times)])
        source = Source("fixture","stderr","prod","api","node","pod","container")
        manifest = Manifest("test","calendar","run","batch",source,(("test","A","etag:1"),))
        import_batch(manifest,lambda:batch,SQLiteImportStore(self.db),DeterministicScorer())

    def test_daily_buckets_align_to_utc_midnight(self):
        report = Report(timestamp("2026-11-04T11:35:00Z"),timestamp("2026-12-04T11:35:00Z"),{},1,25)
        result = dashboard(report,SQLiteReports(self.db))
        self.assertEqual(result["intervalSeconds"],86400)
        self.assertEqual(result["buckets"][0]["startAt"],"2026-11-04T00:00:00Z")
        self.assertTrue(all(bucket["startAt"].endswith("T00:00:00Z") for bucket in result["buckets"]))
        nonempty = {bucket["startAt"]:sum(bucket["counts"].values()) for bucket in result["buckets"]
                    if sum(bucket["counts"].values())}
        self.assertEqual(nonempty,{"2026-11-30T00:00:00Z":1,"2026-12-01T00:00:00Z":2})
        self.assertEqual(sum(nonempty.values()),result["metrics"]["matchingEvents"])

    def test_partial_day_bounds_and_year(self):
        report = Report(timestamp("2026-12-01T00:00:00Z"),timestamp("2026-12-01T08:00:00Z"),{},1,25)
        result = dashboard(report,SQLiteReports(self.db))
        self.assertEqual(result["metrics"]["matchingEvents"],1)
        self.assertEqual(sum(sum(bucket["counts"].values()) for bucket in result["buckets"]),1)
        self.assertEqual(detail(report,SQLiteReports(self.db),"1")["events"]["total"],1)
        later = Report(timestamp("2027-11-04T11:35:00Z"),timestamp("2027-12-04T11:35:00Z"),{},1,25)
        self.assertEqual(dashboard(later,SQLiteReports(self.db))["metrics"]["matchingEvents"],0)

    def test_seven_day_scope_uses_calendar_days(self):
        report = Report(timestamp("2026-11-27T11:35:00Z"),timestamp("2026-12-04T11:35:00Z"),{},1,25)
        result = dashboard(report,SQLiteReports(self.db))
        self.assertEqual(result["intervalSeconds"],86400)
        nonempty = {bucket["startAt"]:sum(bucket["counts"].values()) for bucket in result["buckets"]
                    if sum(bucket["counts"].values())}
        self.assertEqual(nonempty,{"2026-11-30T00:00:00Z":1,"2026-12-01T00:00:00Z":2})
        self.assertEqual(sum(nonempty.values()),result["metrics"]["matchingEvents"])
