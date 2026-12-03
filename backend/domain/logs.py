"""Stable LogAn template identity. Kubernetes placement belongs to the event."""
from dataclasses import dataclass
import re

_NUMBER = r"(?:<:NUM:>|[0-9]+)"
_APACHE_TIME = re.compile(
    rf"^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
    rf" +{_NUMBER} {_NUMBER}:{_NUMBER}:{_NUMBER}(?:\.{_NUMBER})? {_NUMBER}\]\s+"
)
_MYSQL_TIME = re.compile(
    rf"^(?:(?:<:NUM:>){{2}}|{_NUMBER}-{_NUMBER})-{_NUMBER}T{_NUMBER}:{_NUMBER}:{_NUMBER}(?:\.{_NUMBER})?Z\s+"
)


@dataclass(frozen=True)
class Source:
    service: str
    log_stream: str
    cluster: str
    namespace: str
    node: str
    pod: str
    container: str


def normalized_pattern(source: str, pattern: str) -> str:
    prefix = {"apache": _APACHE_TIME, "mysql": _MYSQL_TIME}.get(source)
    return prefix.sub("", pattern, count=1) if prefix else pattern
