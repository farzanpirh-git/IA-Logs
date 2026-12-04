"""Explicit synthetic imports for an isolated Compose alert review volume."""
import argparse
from contextlib import closing

from backend.adapters.database import connect
from backend.adapters.import_store import SQLiteImportStore
from backend.application.import_batch import Batch, Manifest, import_batch
from backend.application.scoring import Assessment
from backend.domain.logs import Source


class FixtureScorer:
    model_version = "alert-fixture-v1"
    calls = 0

    def score(self, *args):
        self.calls += 1
        return Assessment("P2", "Synthetic alert fixture", 50, .8)


def run(stage):
    count = 1 if stage == "initial" else 5
    manifest = Manifest("synthetic", f"alert-fixture/{stage}", "fixture", stage,
                        Source("fixture", "stderr", "test", "alerts", "node", "pod", "container"),
                        (("synthetic", stage, "immutable-key"),))
    batch = Batch({1:"qualifying template fixture",2:"muted template fixture"},
                  [(key,key*100+index,60+index,None,pattern) for key,pattern in
                   {1:"qualifying event",2:"muted event"}.items() for index in range(count)])
    scorer = FixtureScorer()
    with closing(connect()) as db:
        # This fixture is isolated from the downloaded archive by design.
        if db.execute("SELECT 1 FROM log_batches WHERE manifest_bucket <> 'synthetic'").fetchone():
            raise RuntimeError("Use a separate fixture volume")
        outcome = import_batch(manifest,lambda:batch,SQLiteImportStore(db),scorer)
        print(dict(outcome=outcome, scorer_calls=scorer.calls,
                   incidents=db.execute("SELECT count(*) FROM incidents").fetchone()[0],
                   digests=db.execute("SELECT count(*) FROM alert_emails").fetchone()[0]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("initial","qualifying","repeat"))
    run(parser.parse_args().stage)
