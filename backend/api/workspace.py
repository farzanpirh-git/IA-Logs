from contextlib import closing, contextmanager
import os
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.adapters.accounts import Accounts
from backend.adapters.chat_connection import configured_endpoint, test_connection
from backend.adapters.database import connect, transaction
from backend.adapters.incidents import SQLiteIncidents
from backend.adapters.settings import SQLiteSettings
from backend.api.sessions import BASE, signed_in
from backend.application.settings import workspace_settings
from backend.application.investigation_prompt import MAX_CHAT_INSTRUCTIONS

router = APIRouter(prefix=BASE)
Days = Annotated[int, Field(strict=True, ge=1, le=2**63-1)]
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Retention(Body):
    rawDays: Days | None
    parquetDays: Days | None
    sqliteDays: Days | None


class Email(Body):
    region: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z]{2}(-[a-z]+)+-[0-9]+$")]
    sender: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]


class Endpoint(Body):
    baseUrl: NonBlank


class ScoringQuestions(Body):
    questions: list[str]


class ChatInstructions(Body):
    instructions: str = Field(max_length=MAX_CHAT_INSTRUCTIONS)


class Resolution(Body):
    status: Literal["resolved"]
    resolution: NonBlank
    rootCause: str | None = None


@contextmanager
def workspace(request, *, mutation=False, write=False):
    with closing(connect()) as db, transaction(db, write=write):
        _, user = signed_in(request, Accounts(db), workspace=True, write=mutation or write)
        yield db, user


def approved(value):
    endpoint = configured_endpoint()
    if not endpoint.approves(value):
        raise HTTPException(422, "Choose a deployment-approved chat base URL.")
    return endpoint


@router.get("/settings")
def settings(request: Request):
    with workspace(request) as (db, _):
        store = SQLiteSettings(db)
        storage = dict(bucket=os.environ["ARCHIVE_BUCKET"] or store.imported_bucket(),
                       rawPrefix=os.environ["RAW_PREFIX"], processedPrefix=os.environ["PROCESSED_PREFIX"])
        return workspace_settings(store, storage, configured_endpoint())


@router.put("/settings/retention")
def set_retention(request: Request, body: Retention):
    with workspace(request, write=True) as (db, _):
        SQLiteSettings(db).save_retention(body.rawDays, body.parquetDays, body.sqliteDays)
    return body


@router.put("/settings/email")
def set_email(request: Request, body: Email):
    with workspace(request, write=True) as (db, _):
        sender = body.sender.lower()
        SQLiteSettings(db).save_email(body.region, sender)
    return dict(region=body.region, sender=sender)


@router.put("/settings/scoring-questions")
def set_questions(request: Request, body: ScoringQuestions):
    with workspace(request, write=True) as (db, _):
        try:
            return SQLiteSettings(db).save_questions(body.questions)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None


@router.put("/settings/chat-prompt")
def set_chat_instructions(request: Request, body: ChatInstructions):
    with workspace(request, write=True) as (db, _):
        return SQLiteSettings(db).save_chat_prompt(body.instructions)


@router.put("/settings/chat-endpoint")
def set_endpoint(request: Request, body: Endpoint):
    with workspace(request, write=True) as (db, _):
        endpoint = approved(body.baseUrl)
        SQLiteSettings(db).save_endpoint(endpoint.key)
    return dict(baseUrl=endpoint.base_url)


@router.post("/settings/chat-endpoint/test")
def probe(request: Request, body: Endpoint):
    with workspace(request, mutation=True):
        endpoint = approved(body.baseUrl)
    return test_connection(endpoint)


@router.get("/incidents")
def incidents(request: Request, page: Annotated[int, Query(ge=1)] = 1,
              pageSize: Annotated[int, Query(ge=1, le=100)] = 25):
    with workspace(request) as (db, _):
        return SQLiteIncidents(db).page(page, pageSize)


@router.get("/incidents/{identifier}")
def get_incident(request: Request, identifier: str):
    with workspace(request) as (db, _):
        issue = SQLiteIncidents(db).get(identifier)
        if issue is None:
            raise HTTPException(404, "Unknown incident.")
        return issue


@router.patch("/incidents/{identifier}")
def resolve_incident(request: Request, identifier: str, body: Resolution):
    with workspace(request, write=True) as (db, user):
        store = SQLiteIncidents(db)
        changed = store.resolve(identifier, user["id"], body.resolution, (body.rootCause or "").strip() or None)
        issue = store.get(identifier)
        if issue is None:
            raise HTTPException(404, "Unknown incident.")
        if not changed:
            raise HTTPException(409, "The incident has already been resolved.")
        return issue
