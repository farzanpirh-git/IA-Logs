import argparse
from collections import Counter
from contextlib import closing
import json
import os
import sys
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
    parser.add_argument("--scorer", choices=("test", "kev"), default=os.environ.get("SCORER", "test"))
    parser.add_argument("--reference-questions", action="store_true", help="Activate the reference Kev questions")
    args = parser.parse_args()
    if args.scorer == "kev":
        from backend.adapters.kev import KevScorer
        scorer = KevScorer()
    else:
        scorer = DeterministicScorer()
    outcomes = Counter()
    with closing(connect()) as db:
        if args.reference_questions:
            from backend.adapters.settings import SQLiteSettings
            from backend.adapters.database import transaction
            with transaction(db, write=True):
                SQLiteSettings(db).activate_defaults()
        store = SQLiteImportStore(db)
        for archive in discover(args.root, args.immutable_inputs):
            try:
                outcome = import_batch(archive.manifest, archive.decode, store, scorer)
            except Exception as error:
                print(json.dumps(dict(status="failed", manifest=archive.manifest.key,
                                      error=str(error), scorer_calls_this_run=scorer.calls)), file=sys.stderr)
                raise
            outcomes[outcome] += 1
        print(json.dumps(dict(**store.totals(), model_version=scorer.model_version,
                              assessments=db.execute("SELECT count(*) FROM assessments WHERE model_version=?", (scorer.model_version,)).fetchone()[0],
                              scorer_calls_this_run=scorer.calls, outcomes=outcomes)))


if __name__ == "__main__":
    main()
