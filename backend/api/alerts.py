from typing import Annotated, Literal
import sqlite3
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import model_validator, StringConstraints

from backend.adapters.alerts import SQLiteAlerts
from backend.adapters.reports import SQLiteReports
from backend.api.workspace import Body, Days, Email, workspace
from backend.api.sessions import BASE

router = APIRouter(prefix=BASE)


class Policy(Body):
    policy: Literal["default", "always_eligible", "muted"]
    threshold: Days | None = None
    windowMinutes: Days | None = None

    @model_validator(mode="after")
    def validate_window(self):
        if self.policy == "always_eligible" and (self.threshold is None or self.windowMinutes is None):
            raise ValueError("Always eligible requires threshold and windowMinutes")
        if self.policy != "always_eligible" and (self.threshold is not None or self.windowMinutes is not None):
            raise ValueError("Threshold and window apply to always eligible policies")
        return self


class Recipient(Body):
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]


def known(db, identifier):
    if SQLiteReports(db).template(identifier) is None:
        raise HTTPException(404, "Unknown log template.")


@router.get("/alerts/rules")
def rules(request: Request):
    with workspace(request) as (db, _):
        return SQLiteAlerts(db).rules()


@router.put("/alerts/rules/{identifier}")
def save_rule(request: Request, identifier: str, body: Policy):
    with workspace(request, write=True) as (db, _):
        known(db, identifier)
        SQLiteAlerts(db).save_rule(identifier, body.policy, body.threshold, body.windowMinutes)
    return dict(templateId=identifier, **body.model_dump(exclude_none=True))


@router.post("/alerts/rules/{identifier}/preview")
def preview(request: Request, identifier: str, body: Policy):
    with workspace(request, mutation=True) as (db, _):
        known(db, identifier)
        return SQLiteAlerts(db).preview(identifier, body.policy, body.threshold or 1, body.windowMinutes or 1)


@router.get("/alerts/recipients")
def recipients(request: Request):
    with workspace(request) as (db, _):
        return SQLiteAlerts(db).recipients()


@router.post("/alerts/recipients")
def add_recipient(request: Request, body: Recipient):
    with workspace(request, write=True) as (db, _):
        try:
            identifier = db.execute("INSERT INTO alert_recipients(email) VALUES (?)", (body.email.strip().lower(),)).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Recipient already exists.") from None
        return dict(id=str(identifier), email=body.email.strip().lower())


@router.delete("/alerts/recipients/{identifier}", status_code=204)
def delete_recipient(request: Request, identifier: str):
    with workspace(request, write=True) as (db, _):
        db.execute("DELETE FROM alert_recipients WHERE CAST(id AS TEXT)=?", (identifier,))


@router.get("/alerts/digests")
def digests(request: Request, page: Annotated[int, Query(ge=1)] = 1,
            pageSize: Annotated[int, Query(ge=1, le=100)] = 25):
    with workspace(request) as (db, _):
        return SQLiteAlerts(db).digests(page, pageSize)
