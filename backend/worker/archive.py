import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path

from backend.adapters.archive import discover
from backend.adapters.database import connect
from backend.adapters.import_store import SQLiteImportStore
from backend.adapters.test_scorer import DeterministicScorer
from backend.application.import_batch import import_batch


def main():
    parser = argparse.ArgumentParser(description="Import completed LogAn batches in run order.")
    parser.add_argument("root", type=Path)
    parser.add_argument("--immutable-inputs", action="store_true", help="Allow raw keys without object revisions")
    args = parser.parse_args()
    scorer = DeterministicScorer()
    outcomes = Counter()
    with closing(connect()) as db:
        store = SQLiteImportStore(db)
        for archive in discover(args.root, args.immutable_inputs):
            outcome = import_batch(archive.manifest, archive.decode, store, scorer)
            outcomes[outcome] += 1
        print(json.dumps(dict(**store.totals(), model_version=scorer.model_version,
                              scorer_calls_this_run=scorer.calls, outcomes=outcomes)))


if __name__ == "__main__":
    main()
