# Security review (2 Dec 2026)

Part of the secure-by-design thread. OneBuy was reviewed with Claude Code's
built-in **`/security-review`**, which reads all the code on the `Jon`
branch that isn't on `main` (the whole app, 33 files) and looks for
weaknesses an attacker could use.

**What this gives:** an independent, structured check of the code against
common weaknesses (injection, broken access control, unsafe file handling,
cross-site scripting, data leaks), with each finding double-checked to weed
out false alarms.

**What it doesn't give:** it's an AI code review, not a penetration test
(nobody attacked the running app). It doesn't check third-party libraries
for known vulnerabilities, or hosting, network or data protection. It can
miss things.

## How it worked

1. One reviewer read the code and listed possible vulnerabilities.
2. Each one was checked separately to filter out false alarms.
3. Only findings with confidence 8/10 or higher were kept.

## Finding fixed

| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | **Fraud alerts reached the suspect.** R14 says the requester never sees a flag on their own request, but this was only enforced on the request page. A Deputy Director (who receives fraud alerts) could raise a request themselves and then get the alert about it, see it on the Flags page and in the menu badge, and learn exactly which rule fired. | Medium | ✅ Fixed |

**Fix:** the person who raised a request is never sent its fraud alert,
and their own requests are left out of the Flags page and badge. If a
Deputy Director's own request is flagged, the **Director** is told
instead, so it still reaches someone above them (`FRAUD_ESCALATION_ROLE`
in `config.py`). Three tests cover it.

## Checked and dropped (false alarms)

| Candidate | Why it was dropped |
|---|---|
| Setup's "Reset demo data" and "Load sample data" need no login | Deliberately demo-only and labelled so. With no login there's no boundary to bypass, and the impact is losing demo data. |
| Anyone can choose who they are ("Acting as") | The app's intended, documented demo design. **Must be replaced before any real use** (see below). |

## Checked and found safe

- **SQL injection:** every query uses bound parameters, including search.
- **Cross-site scripting:** templates escape everything automatically; nothing is marked "safe".
- **File uploads:** random stored names, allowed types only, contents checked, always downloaded (never opened as a web page).
- **Redirects:** only back to pages on this app.
- **Workflow rules:** who can approve, withdraw, resubmit and update is checked on the server, not just hidden in the page.
- **CSV export:** cells that could run as spreadsheet formulas are escaped.
- No `eval`, shell commands, unsafe file formats or hard-coded secrets.

## Real sign-in (added after the review)

"Acting as" has been replaced with a real sign-in:

- **Email and password.** Passwords are hashed (PBKDF2-SHA256, 600,000 rounds,
  a random salt each), never stored as text. At least 12 characters. A wrong
  email and a wrong password get the same message and take the same time, so
  nobody can find out which emails exist.
- **Sessions on the server.** A random token in a cookie that scripts can't
  read (HttpOnly, SameSite). Only a fingerprint (hash) of the token is stored.
  Sessions end after 30 minutes without activity, after 8 hours whatever
  happens, on Sign out, or when the password changes. Inactivity sign-outs
  are recorded in the security log.
- **Every page** needs a signed-in user; you're sent back to the page you
  wanted after signing in (only pages on this app).
- **CSRF protection:** every form, and every htmx request, must carry a secret
  token tied to the session, so another website can't submit forms as you.
  The sign-in form has its own token.
- **Demo features are off by default.** One-click "sign in as" and the Setup
  reset and sample buttons only exist when the app is started with
  `ONEBUY_DEMO=1`.

14 tests cover this (`tests/test_login.py`).

## Need to know (added after the review)

Before this, every signed-in person could see every request, its files and
comments, the "All requests" CSV and the Metrics page, just by changing the
number in the address. This is "broken access control", the most common web
weakness (OWASP Top 10, number 1). Now:

| Who | Can see |
|---|---|
| Everyone | Their own requests |
| Line managers and approvers | Requests from people they manage, and any request they're on the approval route for (even before their turn) |
| Procurement | Procurement requests that have reached ordering (including any withdrawn after full approval, as they were told) |
| Goods-in | Requests that have been ordered |
| Finance partners, Deputy Directors, Director | Everything, plus the Metrics page and "All requests" CSV |

- The check runs **on the server** for the request page, its files, comments
  and every button, not just by hiding links. One set of rules
  (`workflow.can_view`) is used for single requests, lists, search and CSVs.
- A request you can't see shows **"Not found"**, so you can't tell it exists.
- Fraud checks still compare every request behind the scenes.

8 tests cover this (`tests/test_access.py`).

**Still open:** line managers see only their direct reports (not their whole
reporting line), and finance partners see every cost centre. Both are
decisions to confirm with the business.

A design review against the NCSC Secure design principles, with a
prioritised fix list, is in [NCSC-REVIEW.md](NCSC-REVIEW.md). Its six quick
wins are built: API pages closed, a security event log, sign-in paused after
repeated wrong passwords, separation of duties for procurement and goods-in,
security headers, and no public CDNs.

## Second /security-review (2 Dec 2026, evening)

Run again after real sign-in, need-to-know access, the NCSC quick wins and
the inactivity sign-out, the same way as the first (one reviewer, then each
finding checked separately, only 8/10 confidence or above kept).

**Result: no high-confidence vulnerabilities.** It confirmed that every page,
file, CSV, comment, button and live update checks need-to-know access on the
server; fraud flags still never reach the requester; and SQL, file handling,
page escaping, sign-in, sessions and CSRF protection hold up.

Three low-impact points came up below the reporting bar. All three are fixed
anyway (3 tests in `tests/test_access.py`):

| # | Point | Fix |
|---|---|---|
| 1 | Someone who commented on a request kept getting new comments by notification after a resubmit took them off the approval route, so they could no longer open it. | Comment notifications only go to people who can still see the request. |
| 2 | The split-purchase warning listed the requester's other request references to approvers who can't open those requests. | Approvers see the count and combined total but not the references; the oversight roles still see them. |
| 3 | The CSV guard against spreadsheet formulas missed cells starting with a tab or carriage return. | Those are escaped too. |

## Before any real use (deployment blockers)

1. ~~Real login~~ ✅ and ~~CSRF protection~~ ✅ (above). Better still: the
   company's **single sign-on** (e.g. Microsoft Entra), so passwords and
   multi-factor sign-in are handled centrally.
2. ~~Lock out or slow down repeated wrong passwords~~ ✅ (NCSC quick wins).
   Still needed: a way for people to reset their own password.
3. ~~Restrict the Setup demo buttons~~ ✅ (demo mode only). Never run demo mode with real data.
4. **Run over HTTPS** (the session cookie is marked Secure automatically on HTTPS).
5. **Check third-party libraries** for known vulnerabilities (e.g. `pip-audit`),
   and move to a supported Python version (this Mac has 3.7).
6. **Virus scanning** of uploaded files.
7. ~~Run `/security-review` again~~ ✅ (above). Run it again after the remaining items, and a proper test by the
   security team before going live.
