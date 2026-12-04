from hashlib import sha256
import json
from backend.application.scoring import Assessment


class DeterministicScorer:
    model_version = "test-stub-v1"

    def __init__(self):
        self.calls = 0

    def score(self, service: str, stream: str, pattern: str, questions: list[str], weights: list[float] | None = None) -> Assessment:
        self.calls += 1
        data = json.dumps([service, stream, pattern, questions], ensure_ascii=False).encode()
        rank = 1 + sha256(data).digest()[0] % 4
        return Assessment(f"P{rank}", "Deterministic test assessment.")
