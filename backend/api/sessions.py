import hmac
from fastapi import HTTPException
from backend.adapters.accounts import digest

BASE = "/api/v1"
COOKIE = "ia_session"


def csrf(token):
    return digest("csrf:" + token)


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
