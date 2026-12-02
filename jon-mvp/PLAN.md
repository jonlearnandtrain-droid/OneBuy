# OneBuy – Jon's MVP build plan

Stack: Python, FastAPI, htmx, Tailwind CSS (CDN), SQLite, CSV export.
Built solo in about 2 hours, to compare with the team's other MVPs after lunch.

> Note: this Mac has Python 3.7, so package versions are pinned to ones that
> still support it (see `requirements.txt`). Upgrading Python is a good MVP 2 task.

## 1. Scope

**In:** single-item requests (all 7 fields, total calculated); automatic approval
route from the limits tables; approve/reject with comment; two routes
(procurement for £1,000 and above, self-purchase under £1,000); ordered →
received at office → delivered; "who am I" dropdown with seeded demo users;
simulated notifications (in-app and log file); timeline on each request (audit
trail); CSV export.

**Out (deferred):** real login/permissions, real email, multi-item requests,
editing or resubmitting, cover for absent approvers, attachments and quotes,
budget tracking against cost centres, AI price search, hosting, security hardening.

## 2. Request lifecycle

| Status | Who acts | Next status |
|---|---|---|
| Awaiting line manager | Line manager | Awaiting business unit approval (if needed), otherwise Awaiting finance, or Rejected |
| Awaiting business unit approval | Approver whose limit covers the amount | Awaiting finance, or Rejected |
| Awaiting finance | Finance partner | Awaiting order (≥ £1,000), Approved to self-purchase (< £1,000), or Rejected |
| Awaiting order | Procurement | Ordered (with supplier reference) |
| Ordered | Goods-in | Received at office |
| Received at office | Requester | Delivered (closed) |
| Approved to self-purchase | Requester | Bought and received (closed) |
| Rejected | – | Closed; requester notified with the reason |

- Rejection is final in MVP 1 (simplest; "send back for changes" in MVP 2).
- The requester confirms delivery, which is proof the right person got the goods.
- A purchase of exactly £1,000 goes to procurement (assumption: "under" means strictly below).

## 3. Choosing approvers

When a request is submitted, the whole route is worked out and saved:

1. **Line manager:** always the requester's line manager.
2. **Additional approver:** only if the total is above the line manager's limit; the
   lowest role whose limit covers the total.
3. **Finance partner:** the lowest finance role whose limit covers the total.

| Request | Line manager (Senior Engineer, £20k) | Additional approver | Finance partner | Then |
|---|---|---|---|---|
| £750 | Approves | Not needed | Senior Finance Partner | Self-purchase |
| £75,000 | Approves | Lead Engineer (£100k) | Senior Finance Partner (£100k) | Procurement |
| £300,000 | Approves | Chief/Head Engineer (£500k) | Lead Finance Partner (£500k) | Procurement |

Assumptions: limits include the amount itself; one demo user per role; amounts
stored in pence as whole numbers to avoid rounding errors.

### Limits (kept in `app/config.py`)

Business: Senior Engineer £20k · Lead Engineer £100k · Principal Engineer £250k ·
Chief/Head Engineer £500k · Deputy Director £1m · Director above £1m.

Finance partners: Senior Finance Partner £100k · Lead Finance Partner £500k ·
Deputy Director (Finance) above £500k.

## 4. Data model (SQLite)

- **users:** id, name, role_title, line_manager_id
- **requests:** id, reference, requester_id, item_name, sku, description,
  unit_price_pence, quantity, total_pence, cost_centre, justification, route,
  status, supplier_ref, created_at
- **approvals:** id, request_id, step_order, step_type, approver_id,
  approver_role, approver_limit, decision, comment, decided_at
- **events:** id, request_id, user_id, action, from_status, to_status, note, at
- **notifications:** id, request_id, to_user_id, message, created_at, read

## 5. Pages

- **Top bar:** "Acting as" dropdown.
- **Home:** Waiting for me / My requests / All requests (status filter).
- **New request:** form with live total and predicted approval route.
- **Request detail:** fields, approval route with ticks, timeline, action buttons.
- **Notifications:** the current user's simulated emails.
- **Export:** CSV download.

## 6. Folder structure

```
jon-mvp/
  app/
    main.py        # web routes
    config.py      # limits tables, £1,000 threshold
    db.py          # tables and seed users
    workflow.py    # approval route and status changes
    notifier.py    # single swappable notification module
    templates/
  tests/test_workflow.py
  requirements.txt
  README.md
```

## 7. Build steps (about 2 hours)

1. Setup: virtual environment, packages, "Hello OneBuy" page (10 min)
2. Database, config and seed users (15 min)
3. Request form, list and detail (25 min) – first demo point
4. `workflow.py` and tests for £750 / £75k / £300k (25 min)
5. "Who am I", "Waiting for me" and action buttons (20 min)
6. Fulfilment: ordered, received, delivered, self-purchase (15 min)
7. Notifier, notifications page and log (10 min)
8. CSV export (5 min)
9. Tidy up and rehearse the demo (15 min)

If short of time, cut in this order: live route preview, notifications page
(keep the log), styling.

## 8. Run it

```bash
cd ~/OneBuy/jon-mvp
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000

## 9. Three-minute demo script

1. (15 s) Show `config.py`: all limits in one place.
2. (60 s) £750 drill: raise as Requester → Line Manager approves → Senior Finance
   Partner approves → Requester marks "Bought and received".
3. (90 s) £300,000 storage array: route shows Line Manager → Chief/Head Engineer →
   Lead Finance Partner; approve each → Procurement marks ordered → Goods-in
   marks received → Requester confirms delivery; show timeline and log.
4. (15 s) Download the CSV.

## 10. Risks and open questions

- No login: anyone can act as anyone (first thing for the secure-by-design pass).
- Separation of duties: nothing stops self-approval yet.
- Which person in a role approves (by business unit or cost centre)?
- Old Python on this Mac.
- Do limits include VAT?
- Price changes after approval; part deliveries.
- After rejection: resubmit or send back?
- Cover for absent approvers.
- Agree comparison criteria for the MVPs before lunch.
