"""Sign-in: passwords, sessions and protection against cross-site forms.

How it's kept safe:
- Passwords are never stored. We store a slow, salted hash (PBKDF2-SHA256,
  600,000 rounds, from Python's standard library), so a stolen database
  doesn't reveal them and they're slow to guess.
- Signing in gives a long random session token in a cookie the page's
  JavaScript can't read (HttpOnly). Only a hash of the token is stored.
- Sessions end after config.SESSION_HOURS, or when you sign out.
- Every form carries a secret CSRF token tied to your session, so another
  website can't submit forms as you.
"""
import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from app import config, db

ITERATIONS = 600_000
SESSION_COOKIE = "onebuy_session"
LOGIN_CSRF_COOKIE = "onebuy_login_csrf"  # protects the sign-in form itself

_USER_COLUMNS = "u.id, u.name, u.role_title, u.email, u.line_manager_id"


class AuthError(Exception):
    pass


# ---------- passwords ----------

def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        ITERATIONS, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password, stored):
    try:
        method, rounds, salt, digest = stored.split("$")
        assert method == "pbkdf2_sha256"
        check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                    base64.b64decode(salt), int(rounds))
    except Exception:
        return False
    return hmac.compare_digest(check, base64.b64decode(digest))


# A hash to check against when the email isn't found, so a wrong email takes
# as long as a wrong password (no clue about which emails exist).
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def check_password_rules(password):
    if len(password or "") < config.PASSWORD_MIN_LENGTH:
        raise AuthError("Passwords must be at least {} characters.".format(
            config.PASSWORD_MIN_LENGTH))


def set_password(email, password):
    check_password_rules(password)
    with db.get_conn() as conn:
        cur = conn.execute("UPDATE users SET password_hash = ? WHERE lower(email) = lower(?)",
                           (hash_password(password), email.strip()))
        if cur.rowcount != 1:
            raise AuthError("No user with that email.")
        # Changing a password signs that person out everywhere
        conn.execute("DELETE FROM sessions WHERE user_id = (SELECT id FROM users "
                     "WHERE lower(email) = lower(?))", (email.strip(),))
    clear_failures(email)


# ---------- slowing down password guessing ----------
# After LOCKOUT_ATTEMPTS wrong passwords for one email within LOCKOUT_MINUTES,
# sign-in for that email is paused. It works the same for emails that don't
# exist, so it doesn't reveal who has an account.

def _email_key(email):
    return (email or "").strip().lower()[:254]


def _window_start():
    return (datetime.utcnow() - timedelta(minutes=config.LOCKOUT_MINUTES)).strftime(
        "%Y-%m-%d %H:%M:%S")


def is_locked(email):
    with db.get_conn() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM login_failures WHERE email = ? AND failed_at > ?",
            (_email_key(email), _window_start())).fetchone()[0]
    return count >= config.LOCKOUT_ATTEMPTS


def record_failure(email):
    with db.get_conn() as conn:
        conn.execute("DELETE FROM login_failures WHERE failed_at < datetime('now', '-1 day')")
        conn.execute("INSERT INTO login_failures (email, failed_at) VALUES (?, ?)",
                     (_email_key(email), _now()))


def clear_failures(email):
    with db.get_conn() as conn:
        conn.execute("DELETE FROM login_failures WHERE email = ?", (_email_key(email),))


def authenticate(email, password):
    """The user for this email and password, or None. Same message either way."""
    with db.get_conn() as conn:
        row = conn.execute("SELECT id, password_hash FROM users WHERE lower(email) = lower(?)",
                           ((email or "").strip(),)).fetchone()
    if row is None or not row["password_hash"]:
        verify_password(password or "", _DUMMY_HASH)
        return None
    return row["id"] if verify_password(password or "", row["password_hash"]) else None


# ---------- sessions ----------

def _hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def start_session(user_id):
    """Sign a user in. Returns the token for the session cookie."""
    token = secrets.token_urlsafe(32)
    expires = (datetime.utcnow() + timedelta(hours=config.SESSION_HOURS)).strftime(
        "%Y-%m-%d %H:%M:%S")
    with db.get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (_now(),))  # tidy up
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (_hash_token(token), user_id, secrets.token_urlsafe(32), expires, _now()))
    return token


IDLE = "idle"  # why a session ended: no activity for IDLE_MINUTES


def check_session(token):
    """(user, csrf token, None) for a valid session, or (None, None, reason).

    A session ends 8 hours after sign-in (SESSION_HOURS), or sooner after
    IDLE_MINUTES with no activity. Every page or form counts as activity and
    restarts the inactivity clock. reason is IDLE (with the user who was
    signed out, so it can be logged) or None.
    """
    if not token:
        return None, None, None
    now = datetime.utcnow()
    with db.get_conn() as conn:
        row = conn.execute(
            """SELECT {}, s.csrf_token, s.last_seen_at FROM sessions s
               JOIN users u ON u.id = s.user_id
               WHERE s.token_hash = ? AND s.expires_at > ?""".format(_USER_COLUMNS),
            (_hash_token(token), _now())).fetchone()
        if row is None:
            return None, None, None
        idle_since = now - timedelta(minutes=config.IDLE_MINUTES)
        if row["last_seen_at"] <= idle_since.strftime("%Y-%m-%d %H:%M:%S"):
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))
            return row, None, IDLE
        conn.execute("UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?",
                     (now.strftime("%Y-%m-%d %H:%M:%S"), _hash_token(token)))
    return row, row["csrf_token"], None


def get_session(token):
    """(user, csrf token) for a valid, active session token, or (None, None)."""
    user, csrf, reason = check_session(token)
    return (None, None) if reason else (user, csrf)


def end_session(token):
    if token:
        with db.get_conn() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))


def tokens_match(expected, given):
    return bool(expected) and bool(given) and hmac.compare_digest(str(expected), str(given))


def safe_next(path):
    """Only send people back to a page on this site after signing in."""
    if path and path.startswith("/") and not path.startswith("//") and "\\" not in path:
        return path
    return "/"
