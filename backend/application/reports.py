from dataclasses import dataclass
from datetime import datetime, timezone
from math import ceil, floor
from typing import Protocol


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Report:
    start: float
    end: float
    filters: dict
    page: int
    size: int

    @property
    def minutes(self):
        return (self.end - self.start) / 60

    def paginate(self, items, total):
        return dict(items=items, total=total, page=self.page, pageSize=self.size)

    @property
    def offset(self):
        return (self.page - 1) * self.size


class Reports(Protocol):
    def ranked(self, request: Report, template_id: str | None = None) -> list[dict]: ...
    def volume(self, request: Report, interval: int, bucket_start: float) -> list: ...
    def options(self, request: Report) -> dict: ...
    def template(self, template_id: str) -> dict | None: ...
    def events(self, request: Report, template_id: str) -> tuple[list, list]: ...


def dashboard(request: Report, repo: Reports):
    rows = repo.ranked(request)
    target = request.minutes * 60 / 24
    intervals = (60, 300, 900, 1800, 3600, 10800, 21600, 43200, 86400, 259200, 604800, 2592000)
    interval = next((value for value in intervals if value >= target), ceil(target / 86400) * 86400)
    duration = request.end - request.start
    if 7 * 86400 <= duration <= 31 * 86400:
        interval = 86400
    bucket_start = floor(request.start / 86400) * 86400 if interval == 86400 else request.start
    final_only=getattr(repo,'final_only',False)
    priorities=('P1','P2','P3','P4') if final_only else ('P1','P2','P3','P4','unassessed')
    buckets = [dict(startAt=utc(bucket_start + i * interval), counts=dict.fromkeys(priorities,0))
               for i in range(ceil((request.end - bucket_start) / interval))]
    for slot, priority, count in repo.volume(request, interval, bucket_start):
        buckets[slot]["counts"][priority] = count
    metrics = dict(matchingEvents=sum(r["eventCount"] for r in rows),
                   criticalPatterns=sum(r["priority"] == "P1" for r in rows),
                   highPriorityPatterns=sum(r["priority"] == "P2" for r in rows),
                   unassessedEvents=sum(r.get('unassessedEventCount',0) for r in rows),
                   unassessedPatterns=sum(r.get('unassessedEventCount',0)>0 for r in rows),
                   investigationSuggestions=sum(r.get('investigationSuggestion') is not None for r in rows),
                   reportingServices=len({r["template"]["service"] for r in rows}))
    filters=dict(request.filters)
    if final_only:
        for field in ('investigationSuggestions','unassessedEvents','unassessedPatterns'):metrics.pop(field,None)
        if filters.get('priority')=='unassessed':filters['priority']='P4'
    return dict(scope={"from": utc(request.start), "to": utc(request.end), **filters},
                metrics=metrics, intervalSeconds=interval, buckets=buckets, sourceOptions=repo.options(request),
                ranked=request.paginate(rows[request.offset:request.offset + request.size], len(rows)))


def detail(request: Report, repo: Reports, template_id: str):
    template = repo.template(template_id)
    if template is None:
        raise KeyError(template_id)
    rows = repo.ranked(request, template_id)
    row = rows[0] if rows else None
    total = row["eventCount"] if row else 0
    events, assessments = repo.events(request, template_id) if request.offset < total else ([], [])
    return dict(template=template, row=row, assessments=assessments, events=request.paginate(events, total))
