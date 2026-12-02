# OneBuy: Low-Level Design (LLD)

*Version 1.0 · 2 Dec 2026 · describes commit `8f9ec86` · owner: Jon*

This explains how each part of OneBuy works. Start with the
[HLD](HLD.md) for the overview. File paths are relative to `jon-mvp/`.

**Contents:**
[1. Technology](#1-technology) ·
[2. Modules](#2-modules) ·
[3. Database](#3-database) ·
[4. Request lifecycle](#4-request-lifecycle) ·
[5. Approval routing](#5-approval-routing) ·
[6. Routes and who can use them](#6-routes-and-who-can-use-them) ·
[7. Sign-in, sessions and CSRF](#7-sign-in-sessions-and-csrf) ·
[8. Need-to-know access](#8-need-to-know-access) ·
[9. Files](#9-files) ·
[10. Notifications, fraud checks and logs](#10-notifications-fraud-checks-and-logs) ·
[11. Settings](#11-settings) ·
[12. Testing](#12-testing) ·
[13. Known gaps](#13-known-gaps)

## 1. Technology

| Layer | Choice | Version | Why ([ADR](README.md#decisions-adrs)) |
|---|---|---|---|
| Language | Python | 3.7 (out of support) | Already on the Mac ([0001](adr/0001-python-fastapi-htmx-stack.md)) |
| Web framework | FastAPI (on Starlette) | 0.103.2 | Simple, well documented |
| Web server | uvicorn | 0.22.0 | Standard for FastAPI |
| Pages | Jinja2 templates, autoescaping on | 3.1.4 | Server-built pages, no separate front end |
| Live updates | htmx | 1.9.12 (served locally) | Partial page updates without writing JavaScript |
| Styling | Tailwind CSS Play build | 3.4.5 (served locally) | Quick styling ([0008](adr/0008-serve-third-party-files-locally.md)) |
| Database | SQLite | built into Python | No server to run ([0002](adr/0002-sqlite-for-storage.md)) |
| Form uploads | python-multipart | 0.0.8 | Needed by FastAPI for file uploads |

Versions are pinned in `requirements.txt`; local files are listed in
`app/static/VENDORED.md`.

## 2. Modules

```mermaid
flowchart TB
    main["main.py<br/>routes, guard, headers"]
    auth["auth.py<br/>passwords, sessions,<br/>lockout"]
    wf["workflow.py<br/>rules and queries"]
    fraud["fraud.py"]
    att["attachments.py"]
    notif["notifier.py"]
    audit["audit.py"]
    metrics["metrics.py"]
    sample["sample_data.py"]
    db["db.py<br/>schema, connection,<br/>demo users"]
    config["config.py<br/>all settings"]
    main --> auth & wf & att & audit & metrics & sample & fraud
    wf --> fraud & att & notif
    sample --> wf
    auth & wf & fraud & att & metrics & audit --> db
    auth & wf & fraud & att & main --> config
```

| Module | Owns | Main functions |
|---|---|---|
| `main.py` | Every web address, the sign-in guard, security headers, page rendering | `guard`, `render`, `check_can_view`, one function per route |
| `auth.py` | Passwords, sessions, lockout, safe redirects | `hash_password`, `authenticate`, `start_session`, `check_session`, `is_locked`, `safe_next` |
| `workflow.py` | Business rules: validation, approval route, decisions, resubmit, withdraw, comments, delivery steps, lists, search, CSV, need-to-know | `create_request`, `resolve_route`, `decide`, `resubmit`, `withdraw`, `add_comment`, `advance`, `can_view`, `list_requests`, `export_csv` |
| `fraud.py` | The four fraud rules and who sees flags | `check_and_record`, `record_self_approval`, `can_see_flags`, `without_references` |
| `attachments.py` | File checks and storage | `check_files`, `save`, `remove`, `get` |
| `notifier.py` | Telling people (the only place to change for real email) | `notify`, `send_email` |
| `audit.py` | Security event log | `log`, `read_events` |
| `metrics.py` | Figures for the Metrics page | `summary` |
| `db.py` | Schema, upgrades of older databases, demo users, resets | `init_db`, `get_conn`, `seed_users`, `reset_demo_data` |
| `config.py` | Every limit and setting | (constants only) |
| `set_password.py` | Command-line tool for administrators | `main` |

**Rule of thumb:** `main.py` handles the web (who's asking, what they
sent, what to show); `workflow.py` decides what's allowed. Most rules are
checked in both: `main.py` for "can you see it", `workflow.py` for "is it
your turn".

## 3. Database

SQLite file `onebuy.db`, created and upgraded by `db.init_db()` when the
app starts. Money is stored in **whole pence**. Times are UTC text.

```mermaid
erDiagram
    users ||--o{ users : "line manages"
    users ||--o{ requests : raises
    users ||--o{ sessions : "signed in as"
    requests ||--|{ request_lines : contains
    requests ||--|{ approvals : "approval route"
    users ||--o{ approvals : approves
    requests ||--o{ attachments : has
    requests ||--o{ events : "timeline and comments"
    requests ||--o{ flags : "fraud flags"
    requests ||--o{ notifications : about
    users ||--o{ notifications : receives

    users {
        int id PK
        text name
        text role_title
        int line_manager_id FK
        text email "unique, any case"
        text password_hash "PBKDF2"
    }
    sessions {
        text token_hash PK "SHA-256"
        int user_id FK
        text csrf_token
        text expires_at
        text last_seen_at
    }
    requests {
        int id PK
        text reference "OB-0001"
        int requester_id FK
        text title
        text cost_centre
        int total_pence "inc VAT"
        text route "procurement or self"
        text status
        text po_number
    }
    request_lines {
        int id PK
        int request_id FK
        text line_type
        text item_name
        int unit_price_pence "ex VAT"
        int quantity
    }
    approvals {
        int id PK
        int request_id FK
        int step_order
        text step_type
        int approver_id FK
        text decision "pending approved rejected returned not-needed"
        text comment
    }
    attachments {
        int id PK
        int request_id FK
        text kind "quote receipt delivery_note"
        text original_name
        text stored_name "random"
    }
    events {
        int id PK
        int request_id FK
        int user_id FK
        text action
        text note
    }
    flags {
        int id PK
        int request_id FK
        text rule
        text reason
    }
    notifications {
        int id PK
        int to_user_id FK
        text message
        int read
    }
```

Not shown: `login_failures` (email and time of each wrong password, kept a
day). Some columns are left out for space; the full schema is `SCHEMA` in
`app/db.py`.

**Notes:**
- **Comments** are stored as `events` with `action = 'Comment'`, so they sit
  in the same timeline (`workflow.COMMENT`).
- **Resubmitting** deletes the lines and approvals and builds a fresh route;
  the `events` timeline keeps the history (`workflow.resubmit`).
- **Upgrades:** `init_db` adds missing columns (e.g. `email`,
  `last_seen_at`) and rebuilds a version-1 database, which was demo data only.

## 4. Request lifecycle

The `status` column (constants at the top of `app/workflow.py`):

```mermaid
stateDiagram-v2
    [*] --> AwaitingLineManager: raised
    AwaitingLineManager --> AwaitingBusinessUnit: approved, over LM limit
    AwaitingLineManager --> AwaitingFinance: approved
    AwaitingBusinessUnit --> AwaitingFinance: approved
    AwaitingFinance --> AwaitingOrder: approved, £1,000+ inc VAT
    AwaitingFinance --> ApprovedSelfPurchase: approved, under £1,000
    AwaitingOrder --> Ordered: procurement enters PO
    Ordered --> ReceivedAtOffice: goods-in
    ReceivedAtOffice --> Delivered: requester confirms
    ApprovedSelfPurchase --> BoughtAndReceived: requester uploads receipt
    AwaitingLineManager --> Returned: sent back
    AwaitingBusinessUnit --> Returned: sent back
    AwaitingFinance --> Returned: sent back
    Returned --> AwaitingLineManager: resubmitted
    AwaitingLineManager --> Rejected
    AwaitingBusinessUnit --> Rejected
    AwaitingFinance --> Rejected
    AwaitingLineManager --> Withdrawn
    AwaitingBusinessUnit --> Withdrawn
    AwaitingFinance --> Withdrawn
    Returned --> Withdrawn
    AwaitingOrder --> Withdrawn
    ApprovedSelfPurchase --> Withdrawn
    Delivered --> [*]
    BoughtAndReceived --> [*]
    Rejected --> [*]
    Withdrawn --> [*]
```

| Action | Who | Function | Checks |
|---|---|---|---|
| Raise | Anyone with a line manager | `create_request` | Title, cost centre, justification, at least one valid line; files checked |
| Approve / reject / send back | The current approver only | `decide` | Not the requester; it's their step; reason needed to reject or send back |
| Resubmit | The requester | `resubmit` | Status is Returned; route worked out again |
| Withdraw | The requester | `withdraw` | Status is in `WITHDRAWABLE` (before ordering or buying) |
| Mark ordered | Procurement, not the requester | `advance` | PO number required |
| Mark received | Goods-in, not the requester | `advance` | — |
| Confirm delivered / bought | The requester | `advance` | Receipt required for a self-purchase |
| Comment | Anyone who can see the request | `add_comment` | Up to 2,000 characters; status unchanged |

Every action adds an `events` row and notifies whoever is next.

## 5. Approval routing

Worked out when a request is raised or resubmitted, from the **total
including VAT** ([ADR 0004](adr/0004-approval-rules-use-total-inc-vat.md)).

```mermaid
flowchart TB
    start["Total inc VAT"] --> lm["Step 1: requester's line manager"]
    lm --> q1{"Total within the line<br/>manager's limit?"}
    q1 -->|no| bu["Step 2: business unit approver:<br/>lowest role whose limit covers it"]
    q1 -->|yes| fin
    bu --> fin["Last step: finance partner:<br/>lowest finance role whose limit covers it"]
    fin --> pick["For each step, pick a person in that role<br/>who isn't the requester, the line manager<br/>or already on the route; if none, go up a role"]
```

- **Rules without people:** `plan_route(total_pence, line_manager_role)`,
  which is pure logic and easy to test.
- **Rules with people:** `resolve_route` and `pick_approver`. They skip the
  requester and anyone already on the route (R2: no self-approval).

**Limits** (`app/config.py`, inclusive):

| Business role | Limit | | Finance role | Limit |
|---|---|---|---|---|
| Senior Engineer | £20,000 | | Senior Finance Partner | £100,000 |
| Lead Engineer | £100,000 | | Lead Finance Partner | £500,000 |
| Principal Engineer | £250,000 | | Deputy Director (Finance) | no limit |
| Chief/Head Engineer | £500,000 | | | |
| Deputy Director | £1,000,000 | | | |
| Director | no limit | | | |

**After approval:** a total of £1,000 or more inc VAT goes to procurement;
under £1,000 is a self-purchase (`route_for`).

## 6. Routes and who can use them

Every route needs sign-in except the two marked "public". Every `POST`
needs the session's CSRF token (section 7). "Can see" means need-to-know
(section 8).

| Method and path | Purpose | Who can use it |
|---|---|---|
| `GET /login` | Sign-in page | Public |
| `POST /login` | Sign in | Public (needs the sign-in form's own token) |
| `POST /login/demo` | One-click sign-in | Public, **demo mode only** (404 otherwise) |
| `POST /logout` | Sign out | Signed in |
| `GET /` | Waiting for me, My requests, All requests or Shared with you | Signed in; lists filtered by need-to-know |
| `GET /requests/new` | New request form | Signed in |
| `POST /requests/preview` | Live approval route (htmx) | Signed in |
| `POST /requests` | Raise a request | Signed in |
| `GET /requests/{id}` | Request page | Can see it |
| `GET /requests/{id}/edit` | Edit after send-back | Can see it, and is the requester |
| `POST /requests/{id}/resubmit` | Resubmit | Can see it, and is the requester |
| `POST /requests/{id}/decide` | Approve, reject or send back | Can see it, and is the current approver |
| `POST /requests/{id}/comment` | Add a comment | Can see it |
| `POST /requests/{id}/withdraw` | Withdraw | Can see it, and is the requester |
| `POST /requests/{id}/advance` | Order, receive, confirm | Can see it, and it's their role's turn (not their own request, unless the step is the requester's) |
| `GET /attachments/{id}` | Download a file | Can see the request it belongs to |
| `GET /export.csv?scope=mine` | My requests as CSV | Signed in |
| `GET /export.csv?scope=all` | All requests as CSV | Oversight roles only |
| `GET /metrics` | Metrics page | Oversight roles only |
| `GET /flags` | Flagged requests | Deputy Directors (`FRAUD_ALERT_ROLES`); their own requests left out |
| `GET /notifications` | My notifications | Signed in (own only) |
| `GET /setup` | Users, limits, theme | Signed in |
| `POST /setup/theme`, `/setup/mode` | Look and light/dark | Signed in (saved in a cookie) |
| `POST /setup/reset`, `/setup/sample` | Wipe or load demo data | Signed in, **demo mode only** |
| `GET /health` | "Is it running?" check | Signed in |
| `GET /static/...` | Tailwind, htmx, font | Public files |

Anything you can't see returns **404 Not found**, so you can't tell it
exists. `/docs`, `/redoc` and `/openapi.json` are switched off.

## 7. Sign-in, sessions and CSRF

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser
    participant A as OneBuy
    participant D as Database
    U->>B: open /requests/5
    B->>A: GET /requests/5 (no session cookie)
    A-->>B: 303 to /login?next=/requests/5
    B->>A: GET /login
    A-->>B: sign-in page + sign-in token (cookie and hidden field)
    U->>B: email and password
    B->>A: POST /login
    A->>A: tokens match? email paused?
    A->>D: check password hash (PBKDF2)
    A->>D: new session: store SHA-256 of token, CSRF token, times
    A-->>B: 303 to /requests/5 + session cookie (HttpOnly, SameSite=Lax)
    B->>A: GET /requests/5 (cookie)
    A->>D: session valid? idle under 30 min? under 8 h?
    A->>D: update last seen
    A-->>B: page (CSRF token in each form and in htmx headers)
```

| Mechanism | How | Where |
|---|---|---|
| Password storage | PBKDF2-SHA256, 600,000 rounds, random 16-byte salt | `auth.hash_password` |
| Same answer for unknown emails | A dummy hash is checked so timing matches | `auth.authenticate` |
| Session token | `secrets.token_urlsafe(32)` in an HttpOnly cookie; only its SHA-256 is stored | `auth.start_session` |
| Session limits | 8 hours from sign-in; 30 minutes idle; ended on sign-out or password change | `auth.check_session`, `set_password` |
| CSRF | A random token per session; every `POST` must send it (form field or `X-CSRF-Token` header for htmx) | `main.guard` |
| Sign-in form | Its own double-submit token (SameSite=Strict cookie plus hidden field) | `main._check_login_csrf` |
| Lockout | 5 wrong passwords for one email in 15 minutes pauses that email | `auth.is_locked` |
| Safe return | After sign-in, only paths on this site (no `//`, no `\`) | `auth.safe_next` |
| Idle sign-out from a live update | Sends `HX-Redirect` so the whole page goes to sign-in | `main.sign_in_needed` |
| Demo mode | `ONEBUY_DEMO=1` adds one-click sign-in and the reset buttons | `config.DEMO_MODE` |

## 8. Need-to-know access

One function decides what a person can see, `workflow._visible_sql(user)`.
It's used for single requests (`can_view`), lists, search, the cost-centre
filter and CSVs, so the rules can't drift apart
([ADR 0007](adr/0007-need-to-know-access.md)).

| You can see a request if… | Rule in `_visible_sql` |
|---|---|
| You're in an oversight role (`FULL_VIEW_ROLES`) | Everything |
| You raised it | `requester_id = you` |
| You line-manage the requester (directly) | `requester.line_manager_id = you` |
| You're anywhere on its approval route | a row in `approvals` with you |
| You're in Procurement | Procurement route, and it's reached ordering (or was withdrawn after full approval) |
| You're in Goods-in | Procurement route, and it's been ordered |

**Fraud flags** follow their own rule (`fraud.can_see_flags`): everyone who
can see the request **except the requester**. Approvers outside the
oversight roles don't see the other request references in a
split-purchase warning (`fraud.without_references`).

## 9. Files

```mermaid
flowchart LR
    up["Upload<br/>(quote, receipt,<br/>delivery note)"] --> chk{"Allowed type?<br/>Content matches?<br/>Size and count OK?"}
    chk -->|no| err["Error shown,<br/>nothing saved"]
    chk -->|yes| save["Saved as uploads/&lt;random&gt;.ext<br/>+ attachments row"]
    dl["Download"] --> can{"Can see<br/>the request?"}
    can -->|no| nf["404, logged"]
    can -->|yes| send["Sent as a download<br/>with the original name,<br/>nosniff"]
```

Allowed: PDF, PNG, JPG, Word (.doc, .docx) and Excel (.xls, .xlsx), up to 10 MB each and
5 of each kind per request. The first bytes must match the type
(`attachments.ALLOWED`). Files are never shown as a web page.

## 10. Notifications, fraud checks and logs

**Notifications** (`notifier.notify`): saved for the Notifications page and
"sent" by appending to `notifications.log`. Real email only needs
`send_email` changing ([ADR 0003](adr/0003-swappable-notifier.md)).

**Fraud checks** (`fraud.check_and_record`, run when a request is raised or
resubmitted; settings in `config.py`):

| Rule | Fires when |
|---|---|
| Just under a limit | Total is within 5% below an approval limit or the £1,000 threshold |
| Split purchase | Same person, same item, within 14 days, together over a limit though each is under |
| Repeat self-purchases | 4 or more self-purchases in 30 days |
| Self-approval attempt | Someone tries to approve their own request |

Flags warn; they don't stop the request. Deputy Directors are alerted; if
the requester is a Deputy Director, the Director is alerted instead.

**Security log** (`audit.log`, file `onebuy-security.log`): one JSON line
per event. Events: `sign_in`, `sign_in_failed`, `sign_in_locked`,
`sign_in_demo`, `sign_out`, `signed_out_idle`, `csrf_failed`,
`access_denied`, `password_set`. Each records the time, user, IP address
and path. Passwords and tokens are never logged.

**Security headers** (`main.SecurityHeaders`): Content Security Policy
(only this site; no framing), `X-Frame-Options: DENY`, `nosniff`,
`Referrer-Policy: same-origin`, `Cache-Control: no-store` on pages, and
HSTS when served over HTTPS.

## 11. Settings

All in `app/config.py`:

| Setting | Value | Meaning |
|---|---|---|
| `VAT_RATE` | 20 | Percent added to prices |
| `SELF_PURCHASE_THRESHOLD` | £1,000 | Below this (inc VAT): self-purchase |
| `BUSINESS_LIMITS`, `FINANCE_LIMITS` | see section 5 | Approval limits |
| `FULL_VIEW_ROLES` | finance partners, Deputy Directors, Director | See everything |
| `FRAUD_*` | 5%, 14 days, 4 in 30 days | Fraud rule settings |
| `FRAUD_ALERT_ROLES`, `FRAUD_ESCALATION_ROLE` | Deputy Directors; Director | Who's alerted |
| `MAX_ATTACHMENT_MB`, `MAX_ATTACHMENTS` | 10, 5 | Upload limits |
| `SESSION_HOURS`, `IDLE_MINUTES` | 8, 30 | Sign-in limits |
| `PASSWORD_MIN_LENGTH` | 12 | Characters |
| `LOCKOUT_ATTEMPTS`, `LOCKOUT_MINUTES` | 5, 15 | Pausing password guessing |
| `DEMO_MODE` | from `ONEBUY_DEMO` | Demo features on or off |

## 12. Testing

148 automated tests (`.venv/bin/python -m unittest`), each on a fresh
temporary database:

| File | Covers |
|---|---|
| `tests/test_workflow.py` | Routing, approvals, resubmit, delivery, VAT, files, fraud, metrics, search, CSV, comments, withdraw |
| `tests/test_login.py` | Passwords, sessions, sign-in and out, CSRF, demo mode |
| `tests/test_access.py` | Need-to-know rules, pages and files, the second security review's fixes |
| `tests/test_ncsc.py` | NCSC quick wins: closed API pages, headers, local files, lockout, security log, separation of duties |
| `tests/test_idle.py` | Inactivity sign-out |

The web tests send real requests into the app (`tests/test_login.call`),
so they test the same path a browser uses.

## 13. Known gaps

Found while writing this document, or already listed in
[NCSC-REVIEW.md](../../NCSC-REVIEW.md):

- **The Director gets fraud alerts but can't open the Flags page.**
  `can_see_flags` only lists `FRAUD_ALERT_ROLES` (the Deputy Directors).
  The Director can still open each flagged request, as an oversight role.
  *(Found while writing this.)*
- **One person per team:** if the only person in Procurement or Goods-in
  raises a request, nobody else can order or receive it.
- **No backups, no retention period**, and `notifications.log` duplicates
  notification text.
- **Python 3.7 and old libraries**; the Tailwind Play build isn't meant for
  production.
- **Single process, single file database**: fine for a pilot, not for a
  whole organisation *(inferred)*.
