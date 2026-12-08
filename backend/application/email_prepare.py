"""Optional advisory enrichment. Facts and delivery survive any model failure."""
from copy import deepcopy
from typing import Protocol

from backend.application.email_format import format_email


class SuggestedChecks(Protocol):
    def suggest(self, incidents: list[dict]) -> dict: ...


def prepare_email(facts: dict, checker: SuggestedChecks):
    incidents = deepcopy(facts['incidents'])
    try:
        result = checker.suggest(incidents)
        if result.get('status') == 'available':
            for incident in incidents:
                incident['suggested_checks'] = result.get('checks',{}).get(str(incident['id']),[])[:3]
    except Exception:
        # Advisory integration failures must never suppress factual incident delivery.
        result = dict(status='unavailable',checks={})
    return format_email(incidents,facts.get('dashboard_url')), result
