from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Callable, Protocol

from backend.domain.logs import Source
from backend.application.scoring import Assessment


@dataclass(frozen=True)
class Manifest:
    bucket: str
    key: str
    run: str
    producer_id: str
    source: Source
    inputs: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class Batch:
    patterns: dict[int, str]
    # Local template ID, entry ID, event time, file source and original text.
    events: list[tuple[int, int, int, str | None, str]]


class Scorer(Protocol):
    model_version: str

    def score(self, service: str, stream: str, pattern: str, questions: list[str], weights: list[float] | None = None) -> Assessment: ...


class ImportStore(Protocol):
    def prepare(self, batch: Batch, source: Source, scorer: Scorer) -> None: ...
    def transaction(self) -> AbstractContextManager: ...
    def checkpoint(self, manifest: Manifest) -> str | None: ...
    def claimed(self, manifest: Manifest) -> int: ...
    def record(self, manifest: Manifest, status: str, count: int) -> int: ...
    def assessment(self, source: Source, pattern: str, scorer: Scorer) -> int: ...
    def save(self, batch_id: int, manifest: Manifest, batch: Batch, assessments: dict[int, int]) -> None: ...


def import_batch(manifest: Manifest, decode: Callable[[], Batch], store: ImportStore, scorer: Scorer) -> str:
    if store.checkpoint(manifest):
        return "checkpoint"
    batch = decode()
    if not store.claimed(manifest):
        store.prepare(batch, manifest.source, scorer)
    with store.transaction():
        if store.checkpoint(manifest):
            return "checkpoint"
        claimed = store.claimed(manifest)
        if claimed:
            outcome = "skipped" if claimed == len(manifest.inputs) else "held"
            store.record(manifest, outcome, 0)
            return outcome
        batch_id = store.record(manifest, "imported", len(batch.events))
        assessments = {
            local_id: store.assessment(manifest.source, pattern, scorer)
            for local_id, pattern in batch.patterns.items()
        }
        store.save(batch_id, manifest, batch, assessments)
        return "imported"
