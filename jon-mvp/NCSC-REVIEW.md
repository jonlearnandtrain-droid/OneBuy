# OneBuy against the NCSC Secure design principles (2 Dec 2026)

Part of the secure-by-design thread. This reviews OneBuy against the NCSC's
[Secure design principles](https://www.ncsc.gov.uk/collection/cyber-security-design-principles)
(version 1.0, May 2019): 33 principles in 5 categories, one for each stage
at which an attack can be stopped.

**How it was done:** each principle was read on the NCSC site and checked
against the code and the running app (commit `2dd31ab`), with evidence for
each rating. It builds on the `/security-review` in [SECURITY.md](SECURITY.md),
which looked for bugs; this looks at the **design**.

**Limits:** an AI-assisted design review of an MVP on one laptop. It is not a
penetration test or a formal assurance. Many principles (networks, hosting,
monitoring) only really apply once the app is hosted; these are marked
"Not yet applicable" rather than failed.

**Ratings:** ✅ Met · 🟡 Partly met · ❌ Not met · ➖ Not yet applicable (depends on hosting)

## Summary

The six quick wins below have been built (see "What to fix"). Ratings in
the tables are **after** the quick wins; the first review's ratings are
kept in brackets where they changed.

| Category | ✅ | 🟡 | ❌ | ➖ |
|---|---|---|---|---|
| 1. Establish the context | 0 | 4 | 2 | 0 |
| 2. Make compromise difficult | 5 | 2 | 1 | 1 |
| 3. Make disruption difficult | 1 | 1 | 2 | 0 |
| 4. Make compromise detection easier | 1 | 2 | 0 | 3 |
| 5. Reduce the impact of compromise | 3 | 4 | 0 | 1 |
| **Total (33), after quick wins** | **10** | **13** | **5** | **5** |
| *First review* | *7* | *14* | *7* | *5* |

**In one line:** strong at keeping the wrong people out and stopping fraud
(sign-in, need-to-know, approval limits, no self-approval, fraud flags);
weak at noticing an attack, staying up, and recovering. That's normal for an
MVP, but those gaps must close before real use.

---

## 1. Establish the context before designing a system

| # | Principle | Rating | Evidence |
|---|---|---|---|
| 1.1 | Understand what the system is for and which risks are acceptable | 🟡 | Purpose, users, rules and data are clear in `PLAN.md` and `REQUIREMENTS-v2.md`. Accepted risks weren't written down until `SECURITY.md` and this review. |
| 1.2 | Understand the threat model | 🟡 | Fraud was designed for (R2, R14), but there was no written threat model. A first one is below. |
| 1.3 | Understand the role of suppliers | 🟡 | Suppliers are known (Tailwind and htmx from public CDNs, Google Fonts, GitHub, Python libraries) but there's no record of what each is trusted with. |
| 1.4 | Understand the system end to end | 🟡 | Data lives in more places than the database: `uploads/`, `notifications.log` (simulated emails), CSV downloads on people's laptops, and the browser. Listed below. |
| 1.5 | Be clear about how you govern security risks | ❌ | Decisions are logged in `REQUIREMENTS-v2.md`, but no one owns security risk for the service. |
| 1.6 | No ambiguity about responsibilities | ❌ | Nobody is named to run the app, reset passwords, apply updates or respond to an incident. |

### A first threat model

| Who | Wants to | What stops them today |
|---|---|---|
| A staff member | Buy things for themselves or approve their own spending | No self-approval (R2), approval limits, fraud flags to Deputy Directors (R14) |
| A staff member | Read other people's requests, quotes or receipts | Need-to-know access, "Not found" for everything else |
| Someone outside | Sign in as a member of staff | Hashed passwords, generic error message. **Gap: no lockout, so passwords can be guessed.** |
| Another website | Submit forms while you're signed in | CSRF tokens on every form |
| Someone outside | Knock the app over | **Gap: no rate limits, single server.** |

### Where the data is

`onebuy.db` (requests, users, password hashes, sessions) · `uploads/` (quotes,
receipts, delivery notes) · `notifications.log` (copies of notification
emails) · CSV downloads (on the user's own computer) · the browser (pages and cookies).

## 2. Make compromise difficult

| # | Principle | Rating | Evidence |
|---|---|---|---|
| 2.1 | External input can't be trusted: transform, validate or render safely | ✅ | Every form is validated on the server; SQL uses bound parameters; pages escape everything; uploads are checked by content, renamed and always downloaded; CSV cells that could be formulas are escaped. |
| 2.2 | Reduce attack surface | ✅ (was 🟡) | Demo features are off by default. **Fixed:** FastAPI's built-in API pages (`/docs`, `/redoc`, `/openapi.json`), which listed every route to anyone, are switched off. Security headers added: the app can't be shown inside another site, scripts, styles and fonts only load from the app, and pages aren't cached. |
| 2.3 | Gain confidence in crucial security controls | 🟡 | 129 automated tests, including 22 for sign-in and access, plus `/security-review`. No independent penetration test yet. |
| 2.4 | Protect management environments | ➖ | No admin web pages; passwords are set from the server's command line. Depends on how the server is run. |
| 2.5 | Prefer tried and tested approaches | ✅ | FastAPI, Jinja2, standard PBKDF2 hashing and `secrets` for tokens. The session and CSRF code is our own but short, standard and tested. A company would use its single sign-on instead. |
| 2.6 | Every operation individually authorised and accounted for | ✅ | Everyone has their own account; every action is checked on the server and recorded in the request's timeline with who did it. |
| 2.7 | Design for easy maintenance | ❌ | **Python 3.7 is out of support (since June 2023) and the libraries are pinned to old versions** (e.g. Starlette 0.27, python-multipart 0.0.8), which have published security fixes in later versions. Tests and git tags make updating and rolling back easier. |
| 2.8 | Make it easy for administrators to manage access | 🟡 | Roles are clear and need-to-know is driven by role. But no joiners/leavers process, no admin screen, no single sign-on. |
| 2.9 | Make it easy for users to do the right thing | ✅ | The route preview shows who'll approve before you submit; friendly messages; comments instead of rejecting to ask a question; one request per cost centre. |

## 3. Make disruption difficult

| # | Principle | Rating | Evidence |
|---|---|---|---|
| 3.1 | Resilient to attack and failure | ❌ | One process, one SQLite file, **no backups**. |
| 3.2 | Design for scalability | ❌ | SQLite and a single server suit a pilot, not a whole organisation. |
| 3.3 | Test for high load and denial of service | 🟡 | Upload size and count are limited. **Added:** sign-in for an email is paused for 15 minutes after 5 wrong passwords. Still no general rate limits (uploads, search) and no load testing. |
| 3.4 | Plan for third-party failure | ✅ (was ❌) | **Fixed:** Tailwind, htmx and the Inter font are now served by the app itself, so nothing loads from public CDNs. Versions, sources and checksums are in `app/static/VENDORED.md` (htmx checked against its published hash). |

## 4. Make compromise detection easier

| # | Principle | Rating | Evidence |
|---|---|---|---|
| 4.1 | Collect all relevant security events | 🟡 (was ❌) | **Added:** `onebuy-security.log` records sign-ins, failed and paused sign-ins, demo sign-ins, sign-outs, form-token failures, blocked views of requests, files, CSV and Metrics, and password changes: who, when, from which address. One JSON line each, so log lines can't be forged; no passwords or tokens. Still to do: send it somewhere an attacker can't edit it (4.4). |
| 4.2 | Simple communication flows | ✅ | One app talking to one database; the only outside calls are the browser fetching the CDN files above. |
| 4.3 | Detect malware command and control | ➖ | A hosting and network control. |
| 4.4 | Monitoring independent of the system | ➖ | A hosting control: logs should go to a separate service. |
| 4.5 | Hard for attackers to learn the security rules | 🟡 | Sign-in gives one message for any wrong email or password, and hidden requests just say "Not found". But the fraud rules are explained in full to approvers (helpful to them; a dishonest approver learns how to stay just below them). |
| 4.6 | Understand normal and detect the abnormal | ➖ | Partly covered for purchasing by the Metrics page and fraud flags (R13, R14); technical monitoring depends on hosting. |

## 5. Reduce the impact of compromise

| # | Principle | Rating | Evidence |
|---|---|---|---|
| 5.1 | Zoned or segmented network | ➖ | A hosting control. |
| 5.2 | Remove unnecessary functionality | 🟡 | Demo mode and the Setup reset are off by default, and the API pages are now off (2.2). The auto-reloading development server should not be used in production. |
| 5.3 | Beware a management bypass | ✅ | There is no admin back door: passwords can only be set by someone on the server. |
| 5.4 | Easy to recover after a compromise | 🟡 | Changing a password signs that person out everywhere; the timeline keeps evidence. No backups or recovery plan. |
| 5.5 | Separation of duties | ✅ (was 🟡) | Strong for approvals: no self-approval, approvers chosen by limit, the line manager can't be picked again later. **Fixed:** Procurement can't order, and Goods-in can't receive, a request they raised themselves; someone else in their team must. |
| 5.6 | Anonymise data exported to reporting | 🟡 | Metrics show totals only. The full CSV includes names but only oversight roles can download it. |
| 5.7 | Don't allow arbitrary queries | ✅ | Search covers fixed fields with bound parameters; there's no free-form query feature. |
| 5.8 | Avoid unnecessary caches of data | 🟡 | Expired sessions and old failed sign-ins are tidied up, and pages now tell the browser not to keep copies. But `notifications.log` keeps a second copy of every notification, and nothing is ever deleted (no retention period). |

---

## What to fix, in order

**Quick wins: all six built (2 Dec 2026, 9 tests in `tests/test_ncsc.py`):**

1. ✅ **Closed the API pages** (`/docs`, `/redoc`, `/openapi.json`). *2.2, 5.2*
2. ✅ **Security event log** (`onebuy-security.log`). *4.1*
3. ✅ **Paused sign-in after 5 wrong passwords** for 15 minutes, for any email (so it doesn't reveal who has an account). *Threat model, 3.3*
4. ✅ **Separation of duties for delivery.** *5.5*
5. ✅ **Security headers** (Content Security Policy, no framing, no-sniff, referrer policy, no caching of pages). The policy still allows inline scripts and styles, which the templates and Tailwind need; moving those into files would tighten it. *2.2*
6. ✅ **Tailwind, htmx and the font served by the app.** *3.4, 1.3*

**Before any real use:**

7. Move to a supported Python and update the libraries; check them with `pip-audit`. *2.7*
8. Backups and a written recovery plan. *3.1, 5.4*
9. Company single sign-on, with joiners and leavers handled centrally. *2.8*
10. Name an owner for the service and its security risks. *1.5, 1.6*
11. A retention period for requests, files and logs. *5.8*
12. Hosting with HTTPS, separate logging and monitoring, and network controls. *4.3, 4.4, 5.1*
13. An independent penetration test. *2.3*

## Related

- [SECURITY.md](SECURITY.md): the `/security-review` results, sign-in and need-to-know.
- NCSC also publishes the **Software Security Code of Practice** (DSIT and NCSC,
  May 2025, updated January 2026), aimed at software suppliers. Fixes 7 and 13
  above also cover its principles on third-party components and testing.
