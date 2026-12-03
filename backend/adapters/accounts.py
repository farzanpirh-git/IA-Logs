import hashlib
import secrets
import time

from argon2.exceptions import VerifyMismatchError
from backend.adapters.database import passwords


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def matches(stored_hash, password):
    try:
        return passwords.verify(stored_hash, password)
    except VerifyMismatchError:
        return False


class Accounts:
    def __init__(self, db):
        self.db = db

    def login(self, username, password):
        user = self.db.execute("SELECT * FROM users WHERE username=?", (username.strip(),)).fetchone()
        if user and matches(user["password_hash"], password):
            return self.issue(user["id"])

    def issue(self, user_id):
        token = secrets.token_urlsafe(32)
        self.db.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES (?,?,?)",
                        (digest(token), user_id, int(time.time()) + 8*3600))
        return token, self.session(token)

    def session(self, token):
        return self.db.execute("""SELECT u.*, s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id
                                  WHERE s.token_hash=? AND s.expires_at>unixepoch()""", (digest(token),)).fetchone()

    def update(self, user, username, email, new_password):
        password_hash = passwords.hash(new_password) if new_password else user["password_hash"]
        self.db.execute("""UPDATE users SET username=?,email=?,password_hash=?,must_change_password=0,
                        updated_at=unixepoch() WHERE id=?""", (username, email, password_hash, user["id"]))
        self.db.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
        return self.issue(user["id"])

    def logout(self, token):
        self.db.execute("DELETE FROM sessions WHERE token_hash=?", (digest(token),))
