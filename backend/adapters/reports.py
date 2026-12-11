from backend.adapters.candidate_config import enabled
import os
from backend.domain.assessment_display import is_unassessed, haproxy_suggestion, mysql_page_suggestion, ZERO_EVIDENCE_REASON
from backend.application.reports import utc


SOURCE_FIELDS = ("cluster", "namespace", "node", "pod", "container")
JOINS = """ FROM log_events e
    JOIN batch_templates t USING(batch_id,logan_template_id)
    JOIN assessments a ON a.id=t.assessment_id
    JOIN log_groups g ON g.id=a.group_id
    JOIN log_batches b ON b.id=e.batch_id
    JOIN log_sources s ON s.id=b.source_id """
# Same legacy-field predicate as domain interpretation; no assessment migration.
UNASSESSED = "(a.model_version LIKE 'kev-%' AND a.score IS NULL AND coalesce(a.confidence,-1)=0 AND instr(coalesce(a.reason,''),'" + ZERO_EVIDENCE_REASON + "')>0)"
TEMPLATE = "g.id, g.service, g.log_stream AS logStream, g.normalized_pattern AS normalizedPattern"


def scope(request, template_id=None):
    clauses = ["e.event_time >= :start", "e.event_time < :end"]
    params = dict(start=request.start, end=request.end, minutes=request.minutes, rate=0)
    for field in (*SOURCE_FIELDS, "service"):
        if field in request.filters:
            prefix = "a" if field == "priority" else "s"
            clauses.append(f"{prefix}.{field}=:{field}")
            params[field] = request.filters[field]
    if enabled():
        priority=request.filters.get("priority")
        if priority=="unassessed":priority="P4"
        if priority:
            clauses.append("f.priority=:priority");params["priority"]=priority
    elif priority := request.filters.get("priority"):
        if priority == 'unassessed':
            clauses.append(UNASSESSED)
        else:
            clauses.extend(["NOT " + UNASSESSED, "a.priority=:priority"])
            params['priority'] = priority
    if "search" in request.filters:
        clauses.append("(instr(lower(g.normalized_pattern),lower(:search)) OR instr(lower(e.original_text),lower(:search)))")
        params["search"] = request.filters["search"].strip()
    if template_id is not None:
        clauses.append("g.id=:template")
        params["template"] = template_id
    params["rate"] = request.filters.get("minEventsPerMinute", 0)
    return (JOINS + " JOIN candidate_final f ON f.event_id=e.id " if enabled() else JOINS) + " WHERE " + " AND ".join(clauses), params


def template_dto(row):
    return dict(id=str(row["id"]), service=row["service"], logStream=row["logStream"],
                normalizedPattern=row["normalizedPattern"])


class SQLiteReports:
    def __init__(self, db):
        self.db = db
        self.final_only = enabled()

    def template(self, template_id):
        row = self.db.execute(f"SELECT {TEMPLATE} FROM log_groups g WHERE CAST(g.id AS TEXT)=?",
                              (template_id,)).fetchone()
        return template_dto(row) if row else None

    def ranked(self, request, template_id=None):
        match, params = scope(request, template_id)
        if enabled():
            sql=f"""SELECT {TEMPLATE},min(f.priority) priority,
                count(*) n,min(e.event_time) first_seen,max(e.event_time) last_seen {match}
                GROUP BY g.id HAVING count(*)/:minutes >= :rate ORDER BY priority,n DESC,g.id"""
            return [dict(template=template_dto(r),priority=r['priority'],eventCount=r['n'],
                eventsPerMinute=r['n']/request.minutes,firstObservedAt=utc(r['first_seen']),lastObservedAt=utc(r['last_seen']))
                for r in self.db.execute(sql,params)]
        sql = f"""SELECT {TEMPLATE}, coalesce(min(CASE WHEN NOT {UNASSESSED} THEN a.priority END),min(a.priority)) priority, count(*) n,
            sum(CASE WHEN {UNASSESSED} THEN 1 ELSE 0 END) unassessed_n,
            min(e.event_time) first_seen, max(e.event_time) last_seen,
            max(CASE WHEN NOT {UNASSESSED} AND a.priority='P4' AND instr(coalesce(a.reason,''),'Provisional priority')>0
                THEN 1 ELSE 0 END) provisional {match}
            GROUP BY g.id HAVING count(*)/:minutes >= :rate
            ORDER BY priority, n DESC, CAST(g.id AS TEXT)"""
        return [dict(template=template_dto(r), priority=r["priority"],
                     provisional=r["priority"] == "P4" and bool(r["provisional"]),
                     assessmentState='unassessed' if r['unassessed_n']==r['n'] else 'mixed' if r['unassessed_n'] else 'assessed',
                     unassessedEventCount=r['unassessed_n'],
                     investigationSuggestion=self.suggestion(request, str(r['id'])), eventCount=r["n"],
                     eventsPerMinute=r["n"]/request.minutes, firstObservedAt=utc(r["first_seen"]),
                     lastObservedAt=utc(r["last_seen"])) for r in self.db.execute(sql, params)]

    def volume(self, request, interval, bucket_start):
        match, params = scope(request)
        priority = "f.priority" if enabled() else f"CASE WHEN {UNASSESSED} THEN 'unassessed' ELSE a.priority END"
        return self.db.execute(f"""WITH matches AS (
            SELECT g.id, {priority} priority, CAST((e.event_time-:bucket_start)/:interval AS INTEGER) slot {match}
        ), eligible AS (
            SELECT id FROM matches GROUP BY id HAVING count(*)/:minutes >= :rate
        ) SELECT slot, priority, count(*) FROM matches JOIN eligible USING(id) GROUP BY slot, priority""",
                               dict(**params, interval=interval, bucket_start=bucket_start)).fetchall()

    def local_suggestion(self, source, text):
        if os.environ.get('IA_LOGS_PROFILE') != 'local':
            return None
        if os.environ.get('LOCAL_HAPROXY_PILOT') == '1':
            if value := haproxy_suggestion(source, text):
                return value
        if os.environ.get('LOCAL_MYSQL_PILOT') == '1':
            return mysql_page_suggestion(source, text)
        return None

    def suggestion(self, request, template_id):
        if os.environ.get('IA_LOGS_PROFILE') != 'local' or not any(os.environ.get(k)=='1' for k in ('LOCAL_HAPROXY_PILOT','LOCAL_MYSQL_PILOT')):
            return None
        match, params = scope(request, template_id)
        for row in self.db.execute("SELECT DISTINCT s.*,e.original_text " + match, params):
            if suggestion := self.local_suggestion(row, row['original_text']):
                return suggestion
        return None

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
        if enabled():
            rows=self.db.execute(f"""SELECT e.id,e.event_time,e.original_text,f.priority,s.* {match}
                ORDER BY e.event_time,e.id LIMIT :size OFFSET :offset""",dict(**params,size=request.size,offset=request.offset))
            return [dict(id=str(r['id']),templateId=template_id,timestamp=utc(r['event_time']),originalText=r['original_text'],
                finalPriority=r['priority'],source=dict(**{k:r[k] for k in SOURCE_FIELDS},service=r['service'],logStream=r['log_stream'])) for r in rows],[]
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
            suggestion = self.local_suggestion(r, r['original_text'])
            events.append(dict(investigationSuggestion=suggestion, id=str(r["id"]), templateId=template_id, assessmentId=aid,
                               timestamp=utc(r["event_time"]), originalText=r["original_text"], source=source))
            assessments[aid] = dict(id=aid, templateId=template_id, priority=r["priority"], reason=r["reason"],
                                    modelVersion=r["model_version"], scoringSetVersion=r["scoring_version"],
                                    provisional=r["priority"] == "P4" and "Provisional priority" in (r["reason"] or ""),
                                    assessmentState='unassessed' if is_unassessed(r['model_version'],r['score'],r['confidence'],r['reason']) else 'assessed',
                                    score=r["score"], confidence=r["confidence"])
        return events, list(assessments.values())
