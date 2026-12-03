from contextlib import closing
from datetime import datetime
import hmac
import re
import sqlite3
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.adapters.accounts import Accounts, digest, matches
from backend.adapters.database import connect, transaction
from backend.adapters.reports import SQLiteReports
from backend.application.reports import Report, dashboard, detail, utc

app = FastAPI()
BASE = "/api/v1"
COOKIE = "ia_session"


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return JSONResponse({"code": f"HTTP_{exc.status_code}", "message": exc.detail}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    details = [dict(path=e["loc"], message=e["msg"]) for e in exc.errors()]
    return JSONResponse(dict(code="INVALID_INPUT", message="Check the request fields.", details=details), status_code=422)


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=1, max_length=1024)


class AccountChange(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=1024)
    newPassword: str | None = Field(default=None, min_length=8, max_length=1024)
    username: str | None = Field(default=None, min_length=1, max_length=256)
    email: str | None = Field(default=None, max_length=320)


def account(row):
    return dict(id=str(row["id"]), username=row["username"], email=row["email"],
                mustChangePassword=bool(row["must_change_password"]))


def csrf(token):
    return digest("csrf:" + token)


def session_response(token, row):
    return dict(account=account(row), csrfToken=csrf(token), expiresAt=utc(row["expires_at"]))


def signed_in(request, store, *, write=False, workspace=False):
    token = request.cookies.get(COOKIE, "")
    row = store.session(token)
    if not row:
        raise HTTPException(401, "Sign in to continue.")
    if write and not hmac.compare_digest(csrf(token).encode(), request.headers.get("X-CSRF-Token", "").encode()):
        raise HTTPException(403, "Invalid CSRF token.")
    if workspace and row["must_change_password"]:
        raise HTTPException(403, "Change your password to open the workspace.")
    return token, row


def issue_response(request, response, session):
    token, row = session
    response.set_cookie(COOKIE, token, max_age=8*3600, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path=BASE)
    response.headers["Cache-Control"] = "no-store"
    return session_response(token, row)


@app.post(BASE + "/auth/login")
def login(payload: Login, request: Request, response: Response):
    with closing(connect()) as db, transaction(db, write=True):
        session = Accounts(db).login(payload.username, payload.password)
        if session is None:
            raise HTTPException(401, "Incorrect username or password.")
        return issue_response(request, response, session)


@app.get(BASE + "/auth/session")
def get_session(request: Request, response: Response):
    with closing(connect()) as db:
        response.headers["Cache-Control"] = "no-store"
        return session_response(*signed_in(request, Accounts(db)))


@app.post(BASE + "/auth/logout", status_code=204)
def logout(request: Request):
    with closing(connect()) as db, transaction(db, write=True):
        store = Accounts(db)
        token, _ = signed_in(request, store, write=True)
        store.logout(token)
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path=BASE)
    return response


@app.get(BASE + "/account")
def get_account(request: Request):
    with closing(connect()) as db:
        _, row = signed_in(request, Accounts(db))
        return account(row)


@app.patch(BASE + "/account")
def update_account(payload: AccountChange, request: Request, response: Response):
    with closing(connect()) as db, transaction(db, write=True):
        store = Accounts(db)
        _, row = signed_in(request, store, write=True)
        if not matches(row["password_hash"], payload.currentPassword):
            raise HTTPException(403, "Incorrect current password.")
        username = payload.username.strip() if payload.username is not None else row["username"]
        email = row["email"] if payload.email is None else payload.email.strip() or None
        if not username or (email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
            raise HTTPException(422, "Enter a valid username and email address.")
        if payload.newPassword == payload.currentPassword or (row["must_change_password"] and not payload.newPassword):
            raise HTTPException(422, "Choose a different password.")
        if not payload.newPassword and (username, email) == (row["username"], row["email"]):
            raise HTTPException(422, "Choose at least one account change.")
        try:
            session = store.update(row, username, email, payload.newPassword)
        except sqlite3.IntegrityError:
            raise HTTPException(409, "That username is already in use.") from None
        return issue_response(request, response, session)


def utc_bound(value):
    try:
        if not value.endswith("Z") or "T" not in value:
            raise ValueError
        return datetime.fromisoformat(value).timestamp()
    except (ValueError, OverflowError):
        raise HTTPException(422, "Use an ISO 8601 UTC datetime ending in Z.") from None


def report_query(
    start: Annotated[str, Query(alias="from")], to: str,
    page: Annotated[int, Query(ge=1)] = 1, pageSize: Annotated[int, Query(ge=1, le=100)] = 25,
    cluster: str | None = None, namespace: str | None = None, node: str | None = None,
    pod: str | None = None, container: str | None = None, service: str | None = None,
    priority: Literal["P1", "P2", "P3", "P4"] | None = None, search: str | None = None,
    minEventsPerMinute: Annotated[float | None, Query(ge=0, allow_inf_nan=False)] = None,
):
    since, until = utc_bound(start), utc_bound(to)
    if since >= until:
        raise HTTPException(422, "From must precede To.")
    filters = dict(cluster=cluster, namespace=namespace, node=node, pod=pod, container=container,
                   service=service, priority=priority, search=search, minEventsPerMinute=minEventsPerMinute)
    return Report(since, until, {k: v for k, v in filters.items() if v is not None}, page, pageSize)


@app.get(BASE + "/dashboard")
def get_dashboard(request: Request, report: Annotated[Report, Depends(report_query)]):
    with closing(connect()) as db, transaction(db):
        signed_in(request, Accounts(db), workspace=True)
        return dashboard(report, SQLiteReports(db))


@app.get(BASE + "/templates/{template_id}")
def get_detail(template_id: str, request: Request, report: Annotated[Report, Depends(report_query)]):
    with closing(connect()) as db, transaction(db):
        signed_in(request, Accounts(db), workspace=True)
        try:
            return detail(report, SQLiteReports(db), template_id)
        except KeyError:
            raise HTTPException(404, "Unknown log template.") from None
