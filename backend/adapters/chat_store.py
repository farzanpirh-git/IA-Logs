import json
from datetime import datetime

from backend.adapters.incidents import SQLiteIncidents
from backend.adapters.reports import SQLiteReports
from backend.adapters.settings import SQLiteSettings
from backend.application.chat import DEFAULT_PROMPT, investigation_title
from backend.application.reports import Report, utc


class SQLiteChat:
    def __init__(self, db):
        self.db = db

    def thread(self, identifier, user):
        row = self.db.execute("""SELECT t.*,p.version,p.instructions FROM chat_threads t
            JOIN chat_prompts p ON p.id=t.prompt_id WHERE CAST(t.id AS TEXT)=? AND t.user_id=?""",
            (identifier, user)).fetchone()
        if row is None:
            return None
        scope = json.loads(row["scope_filters_json"])
        title = row["title"]
        if not row["title_custom"] and title == "Dashboard investigation" and scope.get("kind") == "dashboard":
            values = scope["report"]
            report = Report(datetime.fromisoformat(values["from"]).timestamp(),
                            datetime.fromisoformat(values["to"]).timestamp(),
                            {k:v for k,v in values.items() if k not in ("from","to") and v is not None},1,25)
            title = self.title(report, scope.get("templateIds", []))
        return dict(id=str(row["id"]), title=title, createdAt=utc(row["created_at"]),
                    scope=scope,
                    prompt=dict(id=str(row["prompt_id"]), version=row["version"], instructions=row["instructions"]))

    def messages(self, identifier):
        items = []
        for row in self.db.execute("SELECT * FROM chat_messages WHERE thread_id=? ORDER BY id", (identifier,)):
            links = self.db.execute("""SELECT e.id,a.group_id FROM chat_evidence v JOIN log_events e ON e.id=v.event_id
                JOIN batch_templates t USING(batch_id,logan_template_id)
                JOIN assessments a ON a.id=t.assessment_id WHERE v.message_id=? ORDER BY e.id""", (row["id"],))
            items.append(dict(id=str(row["id"]), role=row["role"], content=row["content"], createdAt=utc(row["created_at"]),
                              evidence=[dict(templateId=str(e["group_id"]), eventId=str(e["id"])) for e in links],
                              generation=json.loads(row["generation_json"]) if row["generation_json"] else None))
        return items

    def create(self, user, scope, report, template_ids):
        setting = SQLiteSettings(self.db).chat_prompt()
        instructions = setting["instructions"] if setting and setting["instructions"].strip() else DEFAULT_PROMPT
        existing = self.db.execute("SELECT id FROM chat_prompts WHERE instructions=? AND kind != 'admin' ORDER BY id LIMIT 1",
                                   (instructions,)).fetchone()
        if existing:
            prompt = existing["id"]
        else:
            prompt = self.db.execute("""INSERT INTO chat_prompts(version,instructions,kind)
                SELECT coalesce(max(version),0)+1,?,'effective' FROM chat_prompts""", (instructions,)).lastrowid
        issue = scope.get("incidentId")
        title = self.title(report, template_ids)
        identifier = self.db.execute("""INSERT INTO chat_threads
            (user_id,incident_id,prompt_id,title,from_time,to_time,scope_filters_json) VALUES (?,?,?,?,?,?,?)""",
            (user, issue, prompt, title, int(report.start), int(report.end), json.dumps(scope))).lastrowid
        self.db.executemany("INSERT INTO chat_thread_groups VALUES (?,?)", ((identifier, group) for group in template_ids))
        return self.thread(str(identifier), user)

    def title(self, report, template_ids):
        repo = SQLiteReports(self.db)
        templates = ([template for identifier in template_ids if (template := repo.template(identifier))]
                     if template_ids else [row["template"] for row in repo.ranked(report)])
        return investigation_title(templates, utc(report.start), utc(report.end), report.filters.get("service"))

    def rename(self, identifier, user, title):
        self.db.execute("UPDATE chat_threads SET title=?,title_custom=1 WHERE CAST(id AS TEXT)=? AND user_id=?",
                        (title, identifier, user))
        return self.thread(identifier, user)

    def evidence(self, report, template_ids):
        repo = SQLiteReports(self.db)
        groups = repo.ranked(report)
        lines, links = [], []
        for group in groups:
            identifier = group["template"]["id"]
            if template_ids and identifier not in template_ids[:2]:
                continue
            events, assessments = repo.events(report, identifier)
            by_id = {a["id"]: a for a in assessments}
            for event in events[:1]:
                if "finalPriority" in event:
                    priority = {"priority": event["finalPriority"]}
                else:
                    assessment = by_id[event["assessmentId"]]
                    priority = {"priority": assessment["priority"], "provisional": assessment.get("provisional", False)}
                run = self.db.execute("SELECT b.run_name FROM log_batches b JOIN log_events e ON e.batch_id=b.id WHERE e.id=?", (event["id"],)).fetchone()[0]
                provenance = dict(run=run)
                if run.startswith(("logsynth-", "local-pilot-")) and event["source"]["pod"].startswith("logsynth-"):
                    provenance["synthetic"] = True
                lines.append(dict(provenance=provenance, templateId=identifier, eventId=event["id"], **priority,
                                  normalizedPattern=group["template"]["normalizedPattern"][:300],
                                  matchingEvents=group["eventCount"], timestamp=event["timestamp"],
                                  source=event["source"], text=event["originalText"][:180]))
                links.append(dict(templateId=identifier, eventId=event["id"]))
            if len(links) == 2:
                break
        # The same bounded evidence is linked to the reply.
        if len(json.dumps(lines)) > 2400:
            for line in lines:
                line["text"] = line["text"][:80]
                line["normalizedPattern"] = line["normalizedPattern"][:120]
        if len(json.dumps(lines)) > 2400:
            raise ValueError("Selected log metadata exceeds the chat evidence budget; narrow the selection.")
        return json.dumps(lines), links

    def append_turn(self, identifier, content, reply, links, generation=None):
        ids = []
        for role, text in (("user", content), ("assistant", reply)):
            ids.append(self.db.execute("INSERT INTO chat_messages(thread_id,role,content,generation_json) VALUES (?,?,?,?)",
                                       (identifier, role, text, json.dumps(generation) if role == "assistant" and generation else None)).lastrowid)
        self.db.executemany("INSERT INTO chat_evidence VALUES (?,?)", ((ids[1], link["eventId"]) for link in links))
        messages = self.messages(identifier)
        return dict(userMessage=messages[-2], assistantMessage=messages[-1])

    def listing(self, user, page, size, incident_id=None, template_ids=None):
        rows = self.db.execute("SELECT id FROM chat_threads WHERE user_id=? ORDER BY created_at DESC,id DESC", (user,))
        items = []
        for row in rows:
            item = self.thread(str(row["id"]), user)
            scope = item["scope"]
            incident = SQLiteIncidents(self.db).get(scope["incidentId"]) if scope["kind"] == "incident" else None
            if incident_id and (not incident or incident["id"] != incident_id):
                continue
            groups = [incident["templateId"]] if incident else scope["templateIds"]
            if not incident_id and template_ids and not set(template_ids).intersection(groups):
                continue
            item["incident"] = ({key: incident[key] for key in ("id", "status", "rootCause", "resolution")}
                                if incident else None)
            items.append(item)
        offset = (page-1)*size
        return dict(items=items[offset:offset+size], total=len(items), page=page, pageSize=size)
