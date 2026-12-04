from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Assessment:
    priority: str
    reason: str
    score: float | None = None
    confidence: float | None = None

    def __post_init__(self):
        if self.priority not in ("P1", "P2", "P3", "P4"):
            raise ValueError("Invalid scoring priority")
        for name, maximum in (("score", 100), ("confidence", 1)):
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or not 0 <= value <= maximum):
                raise ValueError(f"Invalid scoring {name}")
