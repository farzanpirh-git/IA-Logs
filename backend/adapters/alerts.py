from backend.adapters.candidate_config import enabled
import json
import os

from backend.domain.alerts import eligible, peak_window
from backend.application.reports import utc
from backend.application.email_format import format_email
from backend.adapters.reports import template_dto, TEMPLATE


class SQLiteAlerts:
    def __init__(self, db):
        self.db = db

    def policy(self, group):
        row = self.db.execute("SELECT * FROM alert_rules WHERE group_id=?", (group,)).fetchone()
        defaults = self.db.execute("SELECT default_alert_threshold,default_alert_window_minutes FROM app_settings").fetchone()
        return (row["policy"], row["threshold"] or defaults[0], row["window_minutes"] or defaults[1]) if row else ("default", *defaults)

    def rules(self):
        defaults = self.db.execute("SELECT default_alert_threshold,default_alert_window_minutes FROM app_settings").fetchone()
        items = []
        for row in self.db.execute(f"""SELECT {TEMPLATE},
            coalesce((SELECT priority FROM assessments WHERE group_id=g.id ORDER BY assessed_at DESC,id DESC LIMIT 1),'P4') priority
            FROM log_groups g ORDER BY g.id"""):
            priority=row['priority']
            if enabled():
                priority=self.db.execute("""SELECT coalesce(min(CASE WHEN f.priority!='unassessed' THEN f.priority END),'unassessed')
                  FROM candidate_final f JOIN log_events e ON e.id=f.event_id JOIN batch_templates t USING(batch_id,logan_template_id)
                  JOIN assessments a ON a.id=t.assessment_id WHERE a.group_id=?""",(row['id'],)).fetchone()[0]
            policy, threshold, window = self.policy(row["id"])
            rule = dict(templateId=str(row["id"]), policy=policy)
            if policy == "always_eligible":
                rule.update(threshold=threshold, windowMinutes=window)
            items.append(dict(template=template_dto(row), priority=priority, rule=rule))
        return dict(defaults=dict(priority="P1", threshold=defaults[0], windowMinutes=defaults[1]), templates=items)

    def save_rule(self, group, policy, threshold, window):
        if policy == "default":
            self.db.execute("DELETE FROM alert_rules WHERE group_id=?", (group,))
        else:
            self.db.execute("""INSERT INTO alert_rules(group_id,policy,threshold,window_minutes) VALUES (?,?,?,?)
                ON CONFLICT(group_id) DO UPDATE SET policy=excluded.policy,threshold=excluded.threshold,
                window_minutes=excluded.window_minutes,updated_at=unixepoch()""",
                (group, policy, threshold, window))

    def matching_scopes(self, group, priority_only=False):
        sql = """SELECT e.event_time,s.cluster,s.namespace,a.priority FROM log_events e
            JOIN batch_templates t USING(batch_id,logan_template_id) JOIN assessments a ON a.id=t.assessment_id
            JOIN log_batches b ON b.id=e.batch_id JOIN log_sources s ON s.id=b.source_id
            WHERE a.group_id=?"""
        if enabled():
            sql=sql.replace('a.priority FROM','f.priority FROM').replace('WHERE a.group_id=?','JOIN candidate_final f ON f.event_id=e.id WHERE a.group_id=?')
        if priority_only:
            sql += " AND "+("f.priority" if enabled() else "a.priority")+"='P1'"
        scopes = {}
        for row in self.db.execute(sql + " ORDER BY e.event_time,e.id", (group,)):
            scopes.setdefault((row["cluster"], row["namespace"]), []).append(row["event_time"])
        return scopes

    def preview(self, group, policy, threshold, window):
        if policy == "default":
            _, threshold, window = self.policy_defaults()
        scopes = self.matching_scopes(group, priority_only=policy == "default")
        peak = max((peak_window(times, window) for times in scopes.values()), default=0)
        return dict(qualifies=eligible("P1", policy) and peak >= threshold, peakMatchingEvents=peak,
                    recipients=[r["email"] for r in self.recipients()])

    def policy_defaults(self):
        row = self.db.execute("SELECT default_alert_threshold,default_alert_window_minutes FROM app_settings").fetchone()
        return "default", *row

    def recipients(self):
        return [dict(id=str(r["id"]), email=r["email"]) for r in self.db.execute("SELECT * FROM alert_recipients ORDER BY id")]

    def evaluate(self, batch_id):
        groups = self.db.execute("""SELECT DISTINCT a.group_id,s.cluster,s.namespace FROM batch_templates t
            JOIN assessments a ON a.id=t.assessment_id JOIN log_batches b ON b.id=t.batch_id
            JOIN log_sources s ON s.id=b.source_id WHERE t.batch_id=?""", (batch_id,)).fetchall()
        opened = []
        windows = {}
        for group, cluster, namespace in groups:
            policy, threshold, window = self.policy(group)
            if not eligible("P1", policy):
                continue
            if enabled() and policy=='default' and not self.db.execute("""SELECT 1 FROM candidate_final f
                JOIN log_events e ON e.id=f.event_id JOIN batch_templates t USING(batch_id,logan_template_id)
                JOIN assessments a ON a.id=t.assessment_id WHERE e.batch_id=? AND a.group_id=? AND f.priority='P1' LIMIT 1""",(batch_id,group)).fetchone():
                continue
            times = self.matching_scopes(group, priority_only=policy == "default").get((cluster, namespace), [])
            if not times:
                continue
            current = self.db.execute("""SELECT id FROM incidents
                WHERE group_id=? AND cluster=? AND namespace=? AND resolved_at IS NULL""", (group, cluster, namespace)).fetchone()
            if current:
                self.db.execute("UPDATE incidents SET last_seen_at=max(last_seen_at,?) WHERE id=?", (times[-1], current[0]))
                continue
            # Resolved incidents delimit the evidence for a later reopening.
            resolved = self.db.execute("""SELECT max(resolved_at) FROM incidents
                WHERE group_id=? AND cluster=? AND namespace=?""", (group, cluster, namespace)).fetchone()[0]
            recent = [time for time in times if resolved is None or time > resolved]
            if peak_window(recent, window) < threshold:
                continue
            issue = self.db.execute("""INSERT INTO incidents(group_id,cluster,namespace,opened_at,last_seen_at)
                VALUES (?,?,?,?,?)""", (group, cluster, namespace, recent[0], recent[-1])).lastrowid
            opened.append(issue)
            # Record the earliest maximum witness of the existing rule; no policy change.
            peak = peak_window(recent, window)
            left = 0
            for right, end in enumerate(recent):
                while recent[left] <= end - window * 60:
                    left += 1
                if right - left + 1 == peak:
                    windows[issue] = dict(window_start=end-window*60, window_end=end, matching_events=peak)
                    break
        recipients = [r["email"] for r in self.recipients()]
        if opened and recipients:
            details = []
            for issue in opened:
                row = self.db.execute("""
                    SELECT i.id,i.group_id,g.normalized_pattern title,g.service,i.cluster,i.namespace,i.opened_at,i.last_seen_at,
                        (SELECT min(a.priority) FROM assessments a JOIN batch_templates t ON t.assessment_id=a.id
                         WHERE t.batch_id=? AND a.group_id=i.group_id) priority
                    FROM incidents i JOIN log_groups g ON g.id=i.group_id WHERE i.id=?""", (batch_id, issue)).fetchone()
                fact = dict(row)
                if enabled():
                    fact['priority']=self.db.execute("""SELECT min(f.priority) FROM candidate_final f JOIN log_events e ON e.id=f.event_id
                        JOIN batch_templates t USING(batch_id,logan_template_id) JOIN assessments a ON a.id=t.assessment_id
                        WHERE e.batch_id=? AND a.group_id=? AND f.priority!='unassessed'""",(batch_id,fact['group_id'])).fetchone()[0]
                fact.update(windows[issue])
                assessment = self.db.execute("""SELECT a.reason FROM assessments a
                    JOIN batch_templates t ON t.assessment_id=a.id WHERE t.batch_id=? AND a.group_id=?
                    ORDER BY a.priority,a.id LIMIT 1""", (batch_id,fact['group_id'])).fetchone()
                fact['provisional'] = not enabled() and fact['priority']=='P4' and 'Provisional priority' in (assessment['reason'] or '')
                source_sql="""SELECT DISTINCT s.pod,s.container FROM log_events e
                    JOIN batch_templates t USING(batch_id,logan_template_id) JOIN assessments a ON a.id=t.assessment_id
                    JOIN log_batches b ON b.id=e.batch_id JOIN log_sources s ON s.id=b.source_id
                    WHERE a.group_id=? AND s.cluster=? AND s.namespace=? AND e.event_time>? AND e.event_time<=?
                    AND (? != 'default' OR a.priority='P1')"""
                if enabled():source_sql=source_sql.replace("a.priority='P1'","e.id IN (SELECT event_id FROM candidate_final WHERE priority='P1')")
                sources = self.db.execute(source_sql,
                    (fact['group_id'],fact['cluster'],fact['namespace'],fact['window_start'],fact['window_end'],self.policy(fact['group_id'])[0])).fetchall()
                if len(sources)==1:
                    fact.update(pod=sources[0]['pod'],container=sources[0]['container'])
                details.append(fact)
            message = format_email(details, os.environ.get("DASHBOARD_BASE_URL"))
            email = self.db.execute("""INSERT INTO alert_emails(batch_id,recipient_snapshot_json,subject,body,html_body,facts_json)
                VALUES (?,?,?,?,?,?)""", (batch_id, json.dumps(recipients), message["subject"],
                                     message["body"],message["html"],json.dumps(dict(version=1,
                                         dashboard_url=os.environ.get('DASHBOARD_BASE_URL'),incidents=details)))).lastrowid
            self.db.executemany("INSERT INTO alert_email_incidents VALUES (?,?)", ((email, issue) for issue in opened))

    def digests(self, page, size):
        total = self.db.execute("SELECT count(*) FROM alert_emails").fetchone()[0]
        rows = self.db.execute("SELECT * FROM alert_emails ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?",
                               (size, min((page-1)*size, total))).fetchall()
        items = []
        for row in rows:
            issues = self.db.execute("""SELECT i.id,g.normalized_pattern title FROM alert_email_incidents x
                JOIN incidents i ON i.id=x.incident_id JOIN log_groups g ON g.id=i.group_id WHERE x.email_id=?""", (row["id"],))
            priority = self.db.execute("""SELECT min(a.priority) FROM alert_email_incidents x
                JOIN incidents i ON i.id=x.incident_id JOIN assessments a ON a.group_id=i.group_id
                JOIN batch_templates t ON t.assessment_id=a.id WHERE x.email_id=? AND t.batch_id=?""",
                (row["id"], row["batch_id"])).fetchone()[0]
            if enabled() and row['facts_json']:
                priority=min((i['priority'] for i in json.loads(row['facts_json'])['incidents']),default='unassessed')
            items.append(dict(id=str(row["id"]), incidents=[dict(id=str(i["id"]), title=i["title"]) for i in issues],
                              priority=priority or "P4", recipientSnapshot=json.loads(row["recipient_snapshot_json"]),
                              status=row["status"], createdAt=utc(row["created_at"]),
                              sentAt=utc(row["sent_at"]) if row["sent_at"] else None, lastError=row["last_error"]))
        return dict(items=items, page=page, pageSize=size, total=total)
