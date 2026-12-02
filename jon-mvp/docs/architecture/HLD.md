# OneBuy: High-Level Design (HLD)

*Version 1.0 · 2 Dec 2026 · describes commit `8f9ec86` · owner: Jon*

## 1. Purpose and scope

OneBuy lets staff **raise a purchase request**, has it **approved by the
right people for the amount**, and **tracks it** through ordering and
delivery. It replaces ad hoc emails and spreadsheets with one record per
purchase that everyone involved can follow.

**In scope:** raising multi-line requests (with VAT and quotes), approval
routing by spending limit, sending back and resubmitting, ordering and
goods-in, self-purchases under £1,000, notifications, search, CSV export,
metrics, fraud warnings, comments, and sign-in with need-to-know access.

**Out of scope for now:** real email, company single sign-on, hosting,
paying suppliers, links to a finance or ordering system, and AI auto-fill
from quotes (R11, paused: needs paid API access).

## 2. Users and roles

| Role (demo user) | What they do in OneBuy |
|---|---|
| **Requester** (anyone, e.g. Alex Engineer) | Raises, edits after a send-back, withdraws and confirms delivery of their own requests |
| **Line manager** (e.g. Sam Senior) | First approver for their direct reports' requests |
| **Business unit approvers** (Lead, Principal, Chief Engineer, Deputy Director, Director) | Approve when the amount is over the line manager's limit |
| **Finance partners** (Senior, Lead, Deputy Director (Finance)) | Final financial approval; see everything for oversight |
| **Procurement** (Priya) | Orders approved purchases of £1,000 or more, entering the PO number and supplier |
| **Goods-in** (Gus) | Marks ordered items as received at the office |
| **Deputy Directors and Director** | Receive fraud alerts; see everything and the Metrics page |
| **Administrator** (not a web role) | Sets passwords from the server's command line |

The 12 demo users and their limits are set up in `app/db.py` and
`app/config.py`.

## 3. System context

What OneBuy talks to, and who talks to it.

```mermaid
flowchart LR
    staff(["Staff<br/>(requesters, approvers,<br/>procurement, goods-in)"])
    admin(["Administrator"])
    browser["Web browser"]
    onebuy["OneBuy<br/>web application"]
    email["Email system<br/>(Target, not built:<br/>simulated in a log file)"]
    sso["Company single sign-on<br/>(Target, not built)"]
    finance["Finance / ordering system<br/>(Target, not built)"]
    staff --> browser -->|"HTTPS in target;<br/>HTTP on a laptop today"| onebuy
    admin -->|"command line<br/>(set passwords)"| onebuy
    onebuy -.->|notifications| email
    onebuy -.->|sign-in| sso
    onebuy -.->|"POs, spend"| finance
```

**Today, OneBuy has no live outside connections.** Notifications are
written to a log file, sign-in is built in, and nothing is sent to a
finance system. The page's styling, live-update script and font are served
by OneBuy itself (see [ADR 0008](adr/0008-serve-third-party-files-locally.md)).

## 4. Building blocks

OneBuy is a single web application (a "monolith") with one database and
two folders of files.

```mermaid
flowchart TB
    subgraph Browser
        pages["HTML pages<br/>(Tailwind styling,<br/>htmx live updates)"]
    end
    subgraph App["OneBuy application (Python, FastAPI)"]
        guard["Sign-in guard<br/>+ CSRF check"]
        web["Web pages and forms"]
        rules["Workflow rules<br/>(routing, approvals,<br/>delivery, access)"]
        fraud["Fraud checks"]
        notifier["Notifier"]
        audit["Security log"]
    end
    db[("SQLite database<br/>onebuy.db")]
    uploads[["Uploaded files<br/>uploads/"]]
    logs[["Log files<br/>notifications.log<br/>onebuy-security.log"]]
    pages <--> guard --> web --> rules
    rules --> fraud
    rules --> notifier
    guard --> audit
    rules --> db
    web --> uploads
    notifier --> logs
    audit --> logs
```

| Block | Job | Where |
|---|---|---|
| Web pages and forms | Show pages, accept forms, call the rules | `app/main.py`, `app/templates/` |
| Sign-in guard | Every page needs sign-in; every form needs its CSRF token | `app/main.py` (`guard`), `app/auth.py` |
| Workflow rules | Approval route, decisions, ordering and delivery, who can see what | `app/workflow.py` |
| Fraud checks | Warn about suspicious requests (R14) | `app/fraud.py` |
| Notifier | Tell people what to do next (simulated email) | `app/notifier.py` |
| Security log | Record sign-ins, failures and blocked access | `app/audit.py` |
| Files | Check and store quotes, receipts and delivery notes | `app/attachments.py` |
| Metrics | Spending figures for the oversight roles | `app/metrics.py` |

## 5. Main flow: from request to delivery

```mermaid
flowchart LR
    raise["Requester<br/>raises request"] --> lm["Line manager<br/>approves"]
    lm --> bu{"Over line<br/>manager's limit?"}
    bu -->|yes| bua["Business unit<br/>approver"] --> fin
    bu -->|no| fin["Finance partner<br/>approves"]
    fin --> route{"Total inc VAT<br/>£1,000 or more?"}
    route -->|yes| order["Procurement<br/>orders it"] --> gi["Goods-in<br/>receives it"] --> conf["Requester<br/>confirms delivery"]
    route -->|no| self["Requester buys it<br/>and uploads receipt"]
```

At any approval step the approver can **reject** (closes it) or **send it
back** for changes (the requester edits and resubmits, and approval starts
again). The requester can **withdraw** it until it's ordered or bought.
Each step notifies whoever is next. Full detail is in the
[LLD](LLD.md#4-request-lifecycle).

## 6. Data

| Data | Where it lives | Sensitivity *(inferred)* |
|---|---|---|
| Requests, items, approvals, timeline, comments, fraud flags | `onebuy.db` | Commercial: prices, suppliers, justifications |
| People: names, roles, line managers, emails, password hashes | `onebuy.db` | Personal data; password hashes are secrets |
| Sessions and failed sign-ins | `onebuy.db` | Secrets (only hashes of session tokens are stored) |
| Quotes, receipts, delivery notes | `uploads/` (random file names) | Commercial; receipts may contain personal details |
| Notification copies | `notifications.log` | Commercial |
| Security events | `onebuy-security.log` | Personal data (who, when, IP address) |
| CSV downloads | The user's own computer | Commercial; outside OneBuy's control once downloaded |

Money is stored as whole pence to avoid rounding errors. Nothing is
deleted automatically yet (no retention period).

## 7. Security in summary

The full picture is in [SECURITY.md](../../SECURITY.md) and
[NCSC-REVIEW.md](../../NCSC-REVIEW.md); the mechanics are in the
[LLD](LLD.md#7-sign-in-sessions-and-csrf).

- **Who you are:** email and password, hashed passwords, server-side
  sessions; signed out after 30 minutes idle or 8 hours
  ([ADR 0006](adr/0006-own-sign-in-with-server-side-sessions.md)).
- **What you can see:** need-to-know, decided on the server
  ([ADR 0007](adr/0007-need-to-know-access.md)).
- **What you can do:** each action checks it's your turn and your role; no
  self-approval; procurement and goods-in can't action their own requests.
- **Protection:** CSRF tokens on every form, escaped pages, checked
  uploads, security headers, sign-in paused after 5 wrong passwords.
- **Detection:** a security event log and fraud warnings.
- **Assurance so far:** two `/security-review` runs (the second found no
  high-confidence issues) and an NCSC design review (10 of 33 principles
  met, 13 partly, 5 not met, 5 depend on hosting).

## 8. Non-functional summary

| Quality | As built | Target, not built |
|---|---|---|
| **Availability** | One process on one laptop; down when the laptop is | Hosted service with monitoring and a restart policy |
| **Scale** | SQLite and one process: fine for a team pilot *(inferred)* | Server database (e.g. PostgreSQL) if usage grows |
| **Backup and recovery** | None | Daily database and file backups, a tested restore |
| **Performance** | Instant at demo scale; passwords deliberately slow to check (about 1.5 s on the demo laptop, to slow down guessing) | Load-tested before wider rollout |
| **Accessibility** | Checked against main WCAG 2.2 AA points ([ACCESSIBILITY.md](../../ACCESSIBILITY.md)) | Tested with real screen-reader users |
| **Maintainability** | 148 automated tests; settings in one file | Supported Python version; dependency checks |

## 9. As built vs target

```mermaid
flowchart LR
    subgraph Now["As built (laptop)"]
        b1["Browser"] -->|HTTP| a1["OneBuy<br/>uvicorn --reload"]
        a1 --> d1[("SQLite")]
        a1 --> f1[["Local files + logs"]]
    end
    subgraph Target["Target, not built"]
        b2["Browser"] -->|HTTPS| p2["Reverse proxy<br/>(TLS)"] --> a2["OneBuy<br/>(production server)"]
        a2 --> d2[("Managed database<br/>with backups")]
        a2 --> s2[["File store<br/>+ virus scanning"]]
        a2 --> e2["Company email"]
        a2 --> sso2["Single sign-on"]
        a2 --> l2["Central logging<br/>and monitoring"]
    end
```

The main steps from one to the other are listed under "Before any real use"
in [NCSC-REVIEW.md](../../NCSC-REVIEW.md): supported Python, backups,
single sign-on, a named service owner, retention periods, proper hosting,
and an independent penetration test.

## 10. Key decisions

See the [decision records](README.md#decisions-adrs). The ones that shape
this design most are the single-application stack
([0001](adr/0001-python-fastapi-htmx-stack.md)), SQLite
([0002](adr/0002-sqlite-for-storage.md)), the swappable notifier
([0003](adr/0003-swappable-notifier.md)) and need-to-know access
([0007](adr/0007-need-to-know-access.md)).
