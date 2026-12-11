from dataclasses import replace
from datetime import datetime
from typing import Annotated, Literal
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field, model_validator

from backend.adapters.chat_store import SQLiteChat
from backend.adapters.chat_connection import complete, configured_endpoint
from backend.adapters.settings import SQLiteSettings
from backend.adapters.incidents import SQLiteIncidents
from backend.adapters.reports import SQLiteReports
from backend.api.sessions import BASE
from backend.api.workspace import Body, NonBlank, workspace
from backend.application.chat import Completion, conversation_messages

router = APIRouter(prefix=BASE)


class ScopeReport(Body):
    start: str = Field(alias="from")
    to: str
    cluster: str | None = None
    namespace: str | None = None
    node: str | None = None
    pod: str | None = None
    container: str | None = None
    service: str | None = None
    priority: Literal["P1", "P2", "P3", "P4", "unassessed"] | None = None
    search: str | None = None
    minEventsPerMinute: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class DashboardScope(Body):
    kind: Literal["dashboard"]
    report: ScopeReport
    templateIds: list[str] = Field(max_length=2)

    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.templateIds)) != len(self.templateIds):
            raise ValueError("Choose at most two distinct log patterns")
        return self


class IncidentScope(Body):
    kind: Literal["incident"]
    incidentId: str


class Create(Body):
    scope: Annotated[DashboardScope | IncidentScope, Field(discriminator="kind")]


class Message(Body):
    content: Annotated[NonBlank, Field(max_length=500)]


class Rename(Body):
    title: Annotated[NonBlank, Field(max_length=120)]


def resolve_scope(db, scope):
    from backend.api.main import report_query
    from backend.application.reports import utc
    if scope["kind"] == "incident":
        issue = SQLiteIncidents(db).get(scope["incidentId"])
        if issue is None:
            raise HTTPException(404, "Unknown incident.")
        report = report_query(start=issue["openedAt"], to=utc(datetime.fromisoformat(issue["lastSeenAt"]).timestamp()+1),
                              cluster=issue["cluster"], namespace=issue["namespace"])
        return report, [issue["templateId"]]
    values = ScopeReport.model_validate(scope["report"]).model_dump(exclude_none=True)
    report = report_query(**values)
    ids = scope["templateIds"]
    if any(SQLiteReports(db).template(identifier) is None for identifier in ids):
        raise HTTPException(404, "Unknown scoped template.")
    return report, ids


@router.post("/chat/threads")
def create(request: Request, body: Create):
    scope = body.scope.model_dump(by_alias=True, exclude_none=True)
    with workspace(request, write=True) as (db, user):
        report, ids = resolve_scope(db, scope)
        thread = SQLiteChat(db).create(user["id"], scope, report, ids)
        return dict(thread=thread, messages=[])


@router.get("/chat/threads")
def listing(request: Request, page: Annotated[int, Query(ge=1)] = 1,
            pageSize: Annotated[int, Query(ge=1, le=100)] = 25,
            incidentId: str | None = None, templateIds: str | None = None):
    with workspace(request) as (db, user):
        return SQLiteChat(db).listing(user["id"], page, pageSize, incidentId, templateIds.split(",") if templateIds else None)


@router.get("/chat/threads/{identifier}")
def get_thread(request: Request, identifier: str):
    with workspace(request) as (db, user):
        store = SQLiteChat(db)
        thread = store.thread(identifier, user["id"])
        if thread is None:
            raise HTTPException(404, "Unknown investigation.")
        return dict(thread=thread, messages=store.messages(identifier))


@router.post("/chat/threads/{identifier}/messages")
def send(request: Request, identifier: str, body: Message):
    with workspace(request, mutation=True) as (db, user):
        store = SQLiteChat(db)
        thread = store.thread(identifier, user["id"])
        if thread is None:
            raise HTTPException(404, "Unknown investigation.")
        if SQLiteSettings(db).endpoint_key() != configured_endpoint().key:
            raise HTTPException(422, "Save an approved chat base URL in Settings.")
        report, ids = resolve_scope(db, thread["scope"])
        if thread["scope"]["kind"] == "incident":
            bounds = db.execute("SELECT from_time,to_time FROM chat_threads WHERE id=?", (identifier,)).fetchone()
            report = replace(report, start=bounds["from_time"], end=bounds["to_time"])
        try:
            evidence, links = store.evidence(report, ids)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        history = store.messages(identifier)
        last_id = history[-1]["id"] if history else None
        messages = conversation_messages(thread["prompt"]["instructions"], evidence, history, body.content)
    try:
        reply = complete(messages)
    except ValueError as error:
        raise HTTPException(502, str(error)) from None
    if isinstance(reply, str):
        reply = Completion(reply)
    with workspace(request, write=True) as (db, user):
        store = SQLiteChat(db)
        if store.thread(identifier, user["id"]) is None:
            raise HTTPException(404, "Unknown investigation.")
        current = store.messages(identifier)
        if (current[-1]["id"] if current else None) != last_id:
            raise HTTPException(409, "Conversation changed during the reply. Reload and retry.")
        return store.append_turn(identifier, body.content, reply.content, links, reply.generation)


@router.patch("/chat/threads/{identifier}")
def rename_thread(request: Request, identifier: str, body: Rename):
    with workspace(request, write=True) as (db, user):
        store = SQLiteChat(db)
        thread = store.rename(identifier, user["id"], body.title)
        if thread is None:
            raise HTTPException(404, "Unknown investigation.")
        return dict(thread=thread, messages=store.messages(identifier))
