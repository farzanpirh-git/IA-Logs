from backend.application.reports import utc


SOURCE_FIELDS = ("cluster", "namespace", "node", "pod", "container")
JOINS = """ FROM log_events e
    JOIN batch_templates t USING(batch_id,logan_template_id)
    JOIN assessments a ON a.id=t.assessment_id
    JOIN log_groups g ON g.id=a.group_id
    JOIN log_batches b ON b.id=e.batch_id
    JOIN log_sources s ON s.id=b.source_id """
TEMPLATE = "g.id, g.service, g.log_stream AS logStream, g.normalized_pattern AS normalizedPattern"


def scope(request, template_id=None):
    clauses = ["e.event_time >= :start", "e.event_time < :end"]
    params = dict(start=request.start, end=request.end, minutes=request.minutes, rate=0)
    for field in (*SOURCE_FIELDS, "service", "priority"):
        if field in request.filters:
            prefix = "a" if field == "priority" else "s"
            clauses.append(f"{prefix}.{field}=:{field}")
            params[field] = request.filters[field]
    if "search" in request.filters:
        clauses.append("(instr(lower(g.normalized_pattern),lower(:search)) OR instr(lower(e.original_text),lower(:search)))")
        params["search"] = request.filters["search"].strip()
    if template_id is not None:
        clauses.append("g.id=:template")
        params["template"] = template_id
    params["rate"] = request.filters.get("minEventsPerMinute", 0)
    return JOINS + " WHERE " + " AND ".join(clauses), params


def template_dto(row):
    return dict(id=str(row["id"]), service=row["service"], logStream=row["logStream"],
                normalizedPattern=row["normalizedPattern"])


class SQLiteReports:
    def __init__(self, db):
        self.db = db

    def template(self, template_id):
        row = self.db.execute(f"SELECT {TEMPLATE} FROM log_groups g WHERE CAST(g.id AS TEXT)=?",
                              (template_id,)).fetchone()
        return template_dto(row) if row else None

    def ranked(self, request, template_id=None):
        match, params = scope(request, template_id)
        sql = f"""SELECT {TEMPLATE}, min(a.priority) priority, count(*) n,
            min(e.event_time) first_seen, max(e.event_time) last_seen,
            max(CASE WHEN a.priority='P4' AND instr(coalesce(a.reason,''),'Provisional priority')>0
                THEN 1 ELSE 0 END) provisional {match}
            GROUP BY g.id HAVING count(*)/:minutes >= :rate
            ORDER BY priority, n DESC, CAST(g.id AS TEXT)"""
        return [dict(template=template_dto(r), priority=r["priority"],
                     provisional=r["priority"] == "P4" and bool(r["provisional"]), eventCount=r["n"],
                     eventsPerMinute=r["n"]/request.minutes, firstObservedAt=utc(r["first_seen"]),
                     lastObservedAt=utc(r["last_seen"])) for r in self.db.execute(sql, params)]

    def volume(self, request, interval, bucket_start):
        match, params = scope(request)
        return self.db.execute(f"""WITH matches AS (
            SELECT g.id, a.priority, CAST((e.event_time-:bucket_start)/:interval AS INTEGER) slot {match}
        ), eligible AS (
            SELECT id FROM matches GROUP BY id HAVING count(*)/:minutes >= :rate
        ) SELECT slot, priority, count(*) FROM matches JOIN eligible USING(id) GROUP BY slot, priority""",
                               dict(**params, interval=interval, bucket_start=bucket_start)).fetchall()

    def options(self, request):
        rows = self.db.execute("SELECT * FROM log_sources WHERE id IN (SELECT source_id FROM log_batches WHERE status='imported')").fetchall()
        options = {"services": sorted({r["service"] for r in rows})}
        for field in SOURCE_FIELDS:
            options[field + "s"] = sorted({r[field] for r in rows})
            if field in request.filters:
                rows = [r for r in rows if r[field] == request.filters[field]]
        return options

    def events(self, request, template_id):
        match, params = scope(request, template_id)
        rows = self.db.execute(f"""SELECT e.id, e.event_time, e.original_text, a.id assessment_id,
            a.priority, a.model_version, a.reason, a.score, a.confidence,
            (SELECT version FROM scoring_sets WHERE id=a.scoring_set_id) scoring_version,
            s.service, s.log_stream, s.cluster, s.namespace, s.node, s.pod, s.container {match}
            ORDER BY e.event_time,e.id LIMIT :size OFFSET :offset""",
                               dict(**params, size=request.size, offset=request.offset))
        events, assessments = [], {}
        for r in rows:
            source = {field: r[field] for field in SOURCE_FIELDS}
            source.update(service=r["service"], logStream=r["log_stream"])
            aid = str(r["assessment_id"])
            events.append(dict(id=str(r["id"]), templateId=template_id, assessmentId=aid,
                               timestamp=utc(r["event_time"]), originalText=r["original_text"], source=source))
            assessments[aid] = dict(id=aid, templateId=template_id, priority=r["priority"], reason=r["reason"],
                                    modelVersion=r["model_version"], scoringSetVersion=r["scoring_version"],
                                    provisional=r["priority"] == "P4" and "Provisional priority" in (r["reason"] or ""),
                                    score=r["score"], confidence=r["confidence"])
        return events, list(assessments.values())
