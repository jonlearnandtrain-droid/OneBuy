"""Database setup: creates the SQLite tables and the demo users."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "onebuy.db"
UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"  # R7: attached files

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    role_title      TEXT NOT NULL,
    line_manager_id INTEGER REFERENCES users(id),
    email           TEXT,          -- sign-in name
    password_hash   TEXT           -- never the password itself (see auth.py)
);

-- Signed-in sessions. Only a hash of the session token is stored, so a copy
-- of the database can't be used to sign in as someone.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash  TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    csrf_token  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at  TEXT NOT NULL,
    last_seen_at TEXT NOT NULL DEFAULT (datetime('now'))  -- for the inactivity timeout
);

CREATE TABLE IF NOT EXISTS login_failures (
    id          INTEGER PRIMARY KEY,
    email       TEXT NOT NULL,             -- stored lower case
    failed_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS requests (
    id                INTEGER PRIMARY KEY,
    reference         TEXT UNIQUE,
    requester_id      INTEGER NOT NULL REFERENCES users(id),
    title             TEXT NOT NULL,
    cost_centre       TEXT NOT NULL,
    justification     TEXT NOT NULL,
    subtotal_pence    INTEGER NOT NULL,     -- sum of line totals, ex VAT
    vat_pence         INTEGER NOT NULL,     -- VAT on the subtotal
    total_pence       INTEGER NOT NULL,     -- subtotal + VAT (used for approvals)
    route             TEXT NOT NULL,        -- 'procurement' or 'self'
    status            TEXT NOT NULL,
    po_number         TEXT,                 -- entered by procurement
    supplier_name     TEXT,
    expected_delivery TEXT,                 -- YYYY-MM-DD
    created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS request_lines (
    id               INTEGER PRIMARY KEY,
    request_id       INTEGER NOT NULL REFERENCES requests(id),
    line_no          INTEGER NOT NULL,
    line_type        TEXT NOT NULL,
    item_name        TEXT NOT NULL,
    sku              TEXT,
    description      TEXT,
    unit_price_pence INTEGER NOT NULL,      -- ex VAT
    quantity         INTEGER NOT NULL,
    line_total_pence INTEGER NOT NULL       -- ex VAT
);

CREATE TABLE IF NOT EXISTS approvals (
    id                   INTEGER PRIMARY KEY,
    request_id           INTEGER NOT NULL REFERENCES requests(id),
    step_order           INTEGER NOT NULL,
    step_type            TEXT NOT NULL,    -- 'line_manager', 'business_unit', 'finance'
    approver_id          INTEGER NOT NULL REFERENCES users(id),
    approver_role        TEXT NOT NULL,
    approver_limit_pence INTEGER,          -- NULL = no upper limit
    decision             TEXT NOT NULL DEFAULT 'pending',  -- pending/approved/rejected
    comment              TEXT,
    decided_at           TEXT
);

CREATE TABLE IF NOT EXISTS attachments (
    id            INTEGER PRIMARY KEY,
    request_id    INTEGER NOT NULL REFERENCES requests(id),
    kind          TEXT NOT NULL,          -- 'quote' (R7)
    original_name TEXT NOT NULL,          -- shown to people
    stored_name   TEXT NOT NULL UNIQUE,   -- random name in the uploads folder
    size_bytes    INTEGER NOT NULL,
    uploaded_by   INTEGER NOT NULL REFERENCES users(id),
    uploaded_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS flags (
    id         INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES requests(id),
    rule       TEXT NOT NULL,             -- R14: which fraud rule matched
    reason     TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY,
    request_id  INTEGER NOT NULL REFERENCES requests(id),
    user_id     INTEGER REFERENCES users(id),
    action      TEXT NOT NULL,
    from_status TEXT,
    to_status   TEXT,
    note        TEXT,
    at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY,
    request_id INTEGER REFERENCES requests(id),
    to_user_id INTEGER NOT NULL REFERENCES users(id),
    message    TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    read       INTEGER NOT NULL DEFAULT 0
);
"""

# Demo users: (name, role title, line manager's name).
# Everyone has a line manager so anyone can raise a request.
DEMO_USERS = [
    ("Sam Senior", "Senior Engineer", "Lee Lead"),
    ("Alex Engineer", "Engineer", "Sam Senior"),
    ("Lee Lead", "Lead Engineer", "Pat Principal"),
    ("Pat Principal", "Principal Engineer", "Chris Chief"),
    ("Chris Chief", "Chief/Head Engineer", "Dana Deputy"),
    ("Dana Deputy", "Deputy Director", "Drew Director"),
    ("Drew Director", "Director", None),
    ("Sian Finance", "Senior Finance Partner", "Lee Lead"),
    ("Leo Finance", "Lead Finance Partner", "Pat Principal"),
    ("Dee Finance", "Deputy Director (Finance)", "Dana Deputy"),
    ("Priya Procurement", "Procurement", "Sam Senior"),
    ("Gus Goods-in", "Goods-in", "Sam Senior"),
]

ALL_TABLES = ["flags", "attachments", "notifications", "events", "approvals", "request_lines",
              "requests", "users"]


def get_conn():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def demo_email(name):
    """e.g. 'Sam Senior' -> 'sam.senior@onebuy.test'."""
    from app import config
    return "{}@{}".format(".".join(name.lower().replace("-", "").split()), config.EMAIL_DOMAIN)


def seed_users(conn):
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return  # already seeded
    ids = {}
    for name, role, _ in DEMO_USERS:
        cur = conn.execute(
            "INSERT INTO users (name, role_title) VALUES (?, ?)", (name, role)
        )
        ids[name] = cur.lastrowid
    for name, _, manager in DEMO_USERS:
        if manager:
            conn.execute(
                "UPDATE users SET line_manager_id = ? WHERE id = ?",
                (ids[manager], ids[name]),
            )


def _is_old_schema(conn):
    """True if the database was made by an older version of the app
    (before multi-line requests or before VAT)."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(requests)")]
    return bool(cols) and ("title" not in cols or "vat_pence" not in cols)


def init_db():
    """Create tables and demo users if they don't exist yet.

    A version 1 database is wiped and rebuilt (demo data only).
    """
    with get_conn() as conn:
        if _is_old_schema(conn):
            conn.execute("PRAGMA foreign_keys = OFF")
            for table in ["sessions"] + ALL_TABLES:
                conn.execute("DROP TABLE IF EXISTS {}".format(table))
            conn.execute("PRAGMA foreign_keys = ON")
            clear_uploads()
        conn.executescript(SCHEMA)
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)")]
        for col in ("email", "password_hash"):  # databases from before logins
            if col not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN {} TEXT".format(col))
        session_cols = [r["name"] for r in conn.execute("PRAGMA table_info(sessions)")]
        if "last_seen_at" not in session_cols:  # databases from before the inactivity timeout
            conn.execute("DELETE FROM sessions")  # everyone signs in again once
            conn.execute("ALTER TABLE sessions ADD COLUMN last_seen_at TEXT NOT NULL "
                         "DEFAULT '2000-01-01 00:00:00'")
        seed_users(conn)
        for row in conn.execute("SELECT id, name FROM users WHERE email IS NULL").fetchall():
            conn.execute("UPDATE users SET email = ? WHERE id = ?",
                         (demo_email(row["name"]), row["id"]))
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users (lower(email))")


def clear_uploads():
    """Delete every attached file (demo resets only)."""
    if UPLOAD_DIR.is_dir():
        for f in UPLOAD_DIR.iterdir():
            if f.is_file():
                f.unlink()


def reset_demo_data():
    """Delete all requests, approvals, files, timeline and notifications (keeps users).

    Reference numbers start again at OB-0001.
    """
    with get_conn() as conn:
        for table in ALL_TABLES[:-1]:  # everything except users
            conn.execute("DELETE FROM {}".format(table))
    clear_uploads()


def list_users():
    with get_conn() as conn:
        return conn.execute(
            """SELECT u.id, u.name, u.role_title, u.email,
                      u.password_hash IS NOT NULL AS has_password, m.name AS line_manager
               FROM users u LEFT JOIN users m ON m.id = u.line_manager_id
               ORDER BY u.id"""
        ).fetchall()
