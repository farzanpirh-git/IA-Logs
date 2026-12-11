"""Observe the normal archive worker's A inference, without changing its policy."""
from dataclasses import asdict
import json
from pathlib import Path
import sys
from unittest.mock import patch
from backend.adapters.kev import KevScorer, Kev
from backend.worker.archive import main as archive_main


def main():
    archive, output = map(Path,sys.argv[1:])
    class Observed(KevScorer):
        def score(self,service,stream,pattern,questions,weights=None):
            if self.model is None:self.model=Kev()
            original=self.model.assess;captured={}
            def observe(state,qs):
                answers=original(state,qs);captured.update(state=state,questions=qs,answers=answers);return answers
            self.model.assess=observe
            try:result=super().score(service,stream,pattern,questions,weights)
            finally:self.model.assess=original
            record=dict(service=service,stream=stream,pattern=pattern,model_version=self.model_version,weights=weights,
                        assessment=asdict(result),**captured)
            with (output/'import-a-inference.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
            return result
    # Only the disposable command is instrumented; normal importer, transaction,
    # scoring math/cache version and retry path are unchanged.
    with patch('backend.adapters.kev.KevScorer',Observed),patch.object(sys,'argv',['archive',str(archive),'--scorer','kev']):
        archive_main()

if __name__=='__main__':main()
