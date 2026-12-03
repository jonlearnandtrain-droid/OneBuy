# OneBuy – Jon's MVP

A purchase request tracker: raise a request, get it approved by the right people
for the amount, then track it through ordering and delivery.

Built with Python, FastAPI, htmx, Tailwind CSS and SQLite. The full plan,
approval rules and demo script are in [PLAN.md](PLAN.md).

## Run it (macOS)

First time only:

```bash
cd ~/OneBuy/jon-mvp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Start the app:

```bash
cd ~/OneBuy/jon-mvp
.venv/bin/uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000. The database (`onebuy.db`) and 12 demo users
are created automatically the first time.

### Signing in

Every page needs you to sign in with an email and password. Demo users'
emails are `first.last@onebuy.test` (for example `sam.senior@onebuy.test`).
Nobody has a password until you set one:

```bash
cd ~/OneBuy/jon-mvp
.venv/bin/python -m app.set_password sam.senior@onebuy.test
```

It asks for the password twice (at least 12 characters). Passwords are stored
hashed, never as plain text. Changing a password signs that person out everywhere.
You're signed out after 30 minutes without activity (`IDLE_MINUTES` in
`app/config.py`), and always after 8 hours.

### Demo mode (for playbacks)

Start the app with `ONEBUY_DEMO=1` to get one-click "sign in as" buttons on the
sign-in page, a "Switch user" link at the top, and the Setup buttons that load
sample data or reset the demo:

```bash
cd ~/OneBuy/jon-mvp
ONEBUY_DEMO=1 .venv/bin/uvicorn app.main:app --reload
```

Demo mode is off unless you turn it on. Never use it for real data.

Run the tests:

```bash
cd ~/OneBuy/jon-mvp
.venv/bin/python -m unittest -v
```

## How to use it

- **Top bar:** who you're signed in as and a Sign out button (plus "Switch user"
  in demo mode).
- **Home:** Waiting for me, My requests, and either **All requests** (finance
  partners, Deputy Directors and the Director) or **Shared with you** (everyone
  else: requests from people you manage, ones you're approving, and for
  procurement and goods-in, ones at their stage). CSV downloads follow the same rules.
- **Who sees what (need to know):** you only see requests you're involved in.
  Anything else shows "Not found", even if you type its number into the address.
  The Metrics page is for the oversight roles only. The roles are in `FULL_VIEW_ROLES`
  in `app/config.py`.
- **New request:** add one or more item lines; the total and route are worked out for you.
- **Request page:** the approval route, the timeline, and an action box when
  it's your turn.
- **Notifications:** simulated emails (also written to `notifications.log`).
- **Setup:** demo users, approval limits and theme (plus **Load sample data** and
  **Reset demo data** in demo mode).

## The workflow

Raise request → line manager → extra business unit approver (only if over the
line manager's limit) → finance partner → then either:

- **£1,000 and above:** procurement orders → goods-in receives → requester confirms delivery
- **Under £1,000:** requester buys it themselves and marks it as bought

All limits are in [`app/config.py`](app/config.py).

## Where things are

| File | What it does |
|---|---|
| `app/main.py` | Web pages and buttons, and the sign-in guard on every page |
| `app/audit.py` | Security event log (`onebuy-security.log`): sign-ins, failures, blocked views |
| `app/static/` | Tailwind, htmx and the Inter font, served by the app (see `VENDORED.md`) |
| `app/auth.py` | Passwords (hashed), sign-in sessions and form (CSRF) protection |
| `app/set_password.py` | Command to set someone's password |
| `app/workflow.py` | The rules: approval route, approve/reject, ordering, CSV |
| `app/config.py` | Approval limits and the £1,000 threshold |
| `app/attachments.py` | Attached files (quotes, receipts, delivery notes): file checks and storage (files go in `uploads/`) |
| `app/fraud.py` | Fraud checks and flags (R14) |
| `app/metrics.py` | The numbers on the Metrics page |
| `app/notifier.py` | Notifications (swap `send_email()` for real email later) |
| `app/db.py` | Database tables and demo users |
| `app/templates/` | The HTML pages |
| `tests/test_workflow.py` | 107 tests for the rules |
| `tests/test_login.py` | 14 tests for signing in, sessions and form protection |
| `tests/test_access.py` | 11 tests for who can see which requests (and the second security review's fixes) |
| `tests/test_ncsc.py` | 9 tests for the NCSC review quick wins |
| `tests/test_idle.py` | 7 tests for signing out after 30 minutes without activity |
| `ACCESSIBILITY.md` | What was checked for accessibility, what was fixed and what's left |
| `PRESENTATION.md` | Presenter notes for the 5-minute playback: script, demo path and backup plan |
| `docs/architecture/` | Architecture: [HLD](docs/architecture/HLD.md) (the big picture), [LLD](docs/architecture/LLD.md) (how each part works) and [ADRs](docs/architecture/README.md#decisions-adrs) (why key decisions were made) |
| `NCSC-REVIEW.md` | The app checked against the NCSC Secure design principles, with a prioritised fix list |
| `SECURITY.md` | Security review results, the fix, and what must happen before real use |

## Known limits (MVP)

- Sign-in is email and password, set by an administrator from the command line.
  A real company would use its own single sign-on (e.g. Microsoft) instead.
- Sign-in for an email is paused for 15 minutes after 5 wrong passwords.
- Security events are written to `onebuy-security.log` (next to the database).
- One demo user per role. Nobody can approve their own request (R2).
- Python 3.7 on this Mac, so packages are pinned to older versions.
