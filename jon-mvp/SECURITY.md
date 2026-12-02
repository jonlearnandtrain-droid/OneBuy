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

## Before any real use (deployment blockers)

1. **Real login** (ideally the company's single sign-on) with server-side
   sessions, replacing "Acting as".
2. **CSRF protection** on every form (a hidden token), once there is a login
   to protect.
3. **Restrict or remove** the Setup demo buttons.
4. **Check third-party libraries** for known vulnerabilities (e.g. `pip-audit`),
   and move to a supported Python version (this Mac has 3.7).
5. **Virus scanning** of uploaded files.
6. Run `/security-review` again after these, and a proper test by the
   security team before going live.
