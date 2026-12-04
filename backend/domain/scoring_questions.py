"""Stable question identities and backward-compatible scoring-set decoding."""
import math

DEFAULT_QUESTIONS = [
 ('data_loss',20,'Does the evidence indicate data loss or corruption?'),
 ('irreversibility',15,'Could delaying intervention cause irreversible damage?'),
 ('availability',10,'Is service availability currently impaired?'),
 ('blast_radius',5,'Are many users or components affected?'),
 ('security',15,'Does the evidence indicate an actual or imminent security breach?'),
 ('recovery_failure',5,'Has automatic recovery failed or become unavailable?'),
 ('escalation',5,'Is the problem worsening over time, rather than merely recurring?'),
 ('cascade',5,'Is there evidence of failure spreading to dependencies?'),
 ('business_impact',10,'Is there evidence of serious business impact or SLO violation?'),
 ('urgency',10,'Is immediate human intervention needed to prevent serious harm?'),
]

BOOTSTRAP_QUESTION = "What is the operational priority of this log pattern?"


def default_definitions():
    return [dict(id=key, weight=weight, question=question) for key, weight, question in DEFAULT_QUESTIONS]


def definitions(items):
    if not isinstance(items, list) or not items:
        raise ValueError("Scoring questions must be a nonempty list")
    if all(isinstance(item, str) and item.strip() for item in items):
        defaults = [question for _, _, question in DEFAULT_QUESTIONS]
        weights = [weight for _, weight, _ in DEFAULT_QUESTIONS] if items == defaults else [100 / len(items)] * len(items)
        ids = [key for key, _, _ in DEFAULT_QUESTIONS] if len(items) == len(defaults) else [
            f"legacy-{index+1}" for index in range(len(items))]
        return [dict(id=key, question=wording, weight=weight)
                for key, wording, weight in zip(ids, items, weights)]
    if not all(isinstance(item, dict) for item in items):
        raise ValueError("Invalid scoring question definitions")
    ids = [item.get("id") for item in items]
    if any(not isinstance(key, str) or not key for key in ids) or len(set(ids)) != len(ids):
        raise ValueError("Question IDs must be unique nonempty strings")
    for item in items:
        if not isinstance(item.get("question"), str) or not item["question"].strip():
            raise ValueError("Each scoring question needs nonblank wording")
        weight = item.get("weight")
        if type(weight) not in (int, float) or not math.isfinite(weight) or weight <= 0:
            raise ValueError("Question weights must be positive finite numbers")
    if not math.isclose(sum(item["weight"] for item in items), 100):
        raise ValueError("Question weights must total 100")
    return [dict(id=item["id"], question=item["question"], weight=item["weight"]) for item in items]
