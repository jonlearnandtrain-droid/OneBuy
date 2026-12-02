"""Database setup: creates the SQLite tables and the demo users."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "onebuy.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    role_title      TEXT NOT NULL,
    line_manager_id INTEGER REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS requests (
    id               INTEGER PRIMARY KEY,
    reference        TEXT UNIQUE,
    requester_id     INTEGER NOT NULL REFERENCES users(id),
    item_name        TEXT NOT NULL,
    sku              TEXT,
    description      TEXT,
    unit_price_pence INTEGER NOT NULL,
    quantity         INTEGER NOT NULL,
    total_pence      INTEGER NOT NULL,
    cost_centre      TEXT NOT NULL,
    justification    TEXT NOT NULL,
    route            TEXT NOT NULL,        -- 'procurement' or 'self'
    status           TEXT NOT NULL,
    supplier_ref     TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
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

# Demo users: (name, role title, line manager's name)
DEMO_USERS = [
    ("Sam Senior", "Senior Engineer", None),
    ("Alex Engineer", "Engineer", "Sam Senior"),
    ("Lee Lead", "Lead Engineer", None),
    ("Pat Principal", "Principal Engineer", None),
    ("Chris Chief", "Chief/Head Engineer", None),
    ("Dana Deputy", "Deputy Director", None),
    ("Drew Director", "Director", None),
    ("Sian Finance", "Senior Finance Partner", None),
    ("Leo Finance", "Lead Finance Partner", None),
    ("Dee Finance", "Deputy Director (Finance)", None),
    ("Priya Procurement", "Procurement", None),
    ("Gus Goods-in", "Goods-in", None),
]


def get_conn():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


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


def init_db():
    """Create tables and demo users if they don't exist yet."""
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        seed_users(conn)


def reset_demo_data():
    """Delete all requests, approvals, timeline and notifications (keeps users).

    Reference numbers start again at OB-0001.
    """
    with get_conn() as conn:
        for table in ("notifications", "events", "approvals", "requests"):
            conn.execute("DELETE FROM {}".format(table))


def list_users():
    with get_conn() as conn:
        return conn.execute(
            """SELECT u.id, u.name, u.role_title, m.name AS line_manager
               FROM users u LEFT JOIN users m ON m.id = u.line_manager_id
               ORDER BY u.id"""
        ).fetchall()
