# ADR 0003: Simulate notifications behind one swappable module

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2 Dec 2026 (morning) |
| **Deciders** | Jon, with Claude as adviser |
| **Related** | `app/notifier.py`, [LLD section 10](../LLD.md#10-notifications-fraud-checks-and-logs) |

## Context

At every step the next person must be told (approver, procurement,
goods-in, requester). Sending real email needs a mail server, credentials
and IT approval, none of which were available on the course.

## Decision drivers

- Show the notification flow working in a demo.
- No credentials or outside services.
- Real email later without rewriting the app.

## Options considered

### Option 1: Simulate it, behind one module
Save each notification for the in-app Notifications page and write an
"email" to a log file, all in `notifier.py`.
- **Good:** works offline; visible in the demo; one place to change later.
- **Bad:** nobody is actually told unless they open the app.

### Option 2: Send real email now
- **Good:** realistic.
- **Bad:** needs a mail server and secrets; risk of emailing real people
  from a demo.

### Option 3: No notifications in the MVP
- **Good:** least work.
- **Bad:** the brief needs it; the workflow stalls without it.

## Decision

We chose **Option 1**. All notifications go through `notifier.notify()`,
and only `send_email()` needs changing for real email.

## Consequences

- **Good:** every workflow step notifies correctly and is tested; the
  in-app list and unread badge are useful anyway.
- **Bad / accepted risks:** `notifications.log` keeps a second copy of
  notification text (noted in the NCSC review, principle 5.8).
- **Follow-up actions:** connect company email or Teams when approved,
  with credentials kept outside the code.

## When to revisit

When the app is hosted and IT approves an email or Teams connection.
