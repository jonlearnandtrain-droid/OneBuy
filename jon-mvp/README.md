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

Run the tests:

```bash
cd ~/OneBuy/jon-mvp
.venv/bin/python -m unittest -v
```

## How to use it

- **Acting as** (purple bar at the top): switch between demo users. There's no
  real login yet.
- **Home:** Waiting for me, My requests and All requests, with CSV downloads.
- **New request:** add one or more item lines; the total and route are worked out for you.
- **Request page:** the approval route, the timeline, and an action box when
  it's your turn.
- **Notifications:** simulated emails (also written to `notifications.log`).
- **Setup:** demo users, approval limits and a **Reset demo data** button.

## The workflow

Raise request → line manager → extra business unit approver (only if over the
line manager's limit) → finance partner → then either:

- **£1,000 and above:** procurement orders → goods-in receives → requester confirms delivery
- **Under £1,000:** requester buys it themselves and marks it as bought

All limits are in [`app/config.py`](app/config.py).

## Where things are

| File | What it does |
|---|---|
| `app/main.py` | Web pages and buttons |
| `app/workflow.py` | The rules: approval route, approve/reject, ordering, CSV |
| `app/config.py` | Approval limits and the £1,000 threshold |
| `app/attachments.py` | Attached files (quotes, receipts, delivery notes): file checks and storage (files go in `uploads/`) |
| `app/fraud.py` | Fraud checks and flags (R14) |
| `app/metrics.py` | The numbers on the Metrics page |
| `app/notifier.py` | Notifications (swap `send_email()` for real email later) |
| `app/db.py` | Database tables and demo users |
| `app/templates/` | The HTML pages |
| `tests/test_workflow.py` | 107 tests for the rules |
| `ACCESSIBILITY.md` | What was checked for accessibility, what was fixed and what's left |
| `SECURITY.md` | Security review results, the fix, and what must happen before real use |

## Known limits (MVP)

- No real login: anyone can act as anyone.
- One demo user per role. Nobody can approve their own request (R2).
- Python 3.7 on this Mac, so packages are pinned to older versions.
