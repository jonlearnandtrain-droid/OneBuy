"""Security event log (NCSC principle 4.1: collect security events).

Writes one line of JSON per event to a log file next to the database, e.g.
onebuy-security.log. JSON keeps each event on one line, so nobody can forge
extra log lines by typing a line break into a form.

Never log passwords, session tokens or CSRF tokens.
"""
import json
from datetime import datetime

from app import db

MAX_TEXT = 200  # characters kept from anything a user typed

# Event names, so they're spelled the same everywhere
SIGN_IN = "sign_in"
SIGN_IN_FAILED = "sign_in_failed"
SIGN_IN_LOCKED = "sign_in_locked"
SIGN_IN_DEMO = "sign_in_demo"
SIGN_OUT = "sign_out"
SIGNED_OUT_IDLE = "signed_out_idle"
CSRF_FAILED = "csrf_failed"
ACCESS_DENIED = "access_denied"
PASSWORD_SET = "password_set"


def log_path():
    return db.DB_PATH.with_name(db.DB_PATH.stem + "-security.log")


def _short(value):
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + "..."
    return value


def log(event, request=None, user=None, **details):
    """Record a security event: what, when, who and from where."""
    entry = {"time": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event}
    if user is not None:
        entry["user_id"] = user["id"]
        entry["user"] = user["email"]
    if request is not None:
        entry["ip"] = request.client.host if request.client else None
        entry["method"] = request.method
        entry["path"] = _short(request.url.path)
    entry.update({k: _short(v) for k, v in details.items()})
    with open(str(log_path()), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_events():
    """All events so far (for tests and checks)."""
    path = log_path()
    if not path.exists():
        return []
    with open(str(path), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
