# OneBuy architecture documents

This folder describes how OneBuy is designed, at three levels of detail.
OneBuy is a fictional purchase request tracker built on a 2-day course, but
it's documented the way a real system would be.

## The three kinds of document

| Document | Question it answers | Level of detail | Who reads it |
|---|---|---|---|
| **HLD** (High-Level Design) | *What is the system, who uses it, what does it connect to, and how does it hang together?* | Boxes and arrows. No code. | Managers, architects, security, operations, anyone new |
| **LLD** (Low-Level Design) | *How exactly does each part work?* | Modules, database tables, every web address, rules, sequences. | Developers, testers, security reviewers, whoever supports it |
| **ADR** (Architecture Decision Record) | *Why did we choose this, and what did we give up?* | One decision per record, with the options considered. | Anyone who later asks "why is it like this?" before changing it |

A simple way to remember it: the **HLD** is the map of the town, the **LLD**
is the plan of each building, and the **ADRs** are the planning decisions
that explain why the roads go where they do.

**Why ADRs matter:** designs change, and people move on. Without a record,
the reasons behind a decision are lost, and someone later either repeats an
old debate or undoes a choice without knowing what it protected. An ADR is
short, written when the decision is made, and never rewritten: if the
decision changes, a new ADR *supersedes* the old one.

## What's here

| File | What it covers |
|---|---|
| [HLD.md](HLD.md) | Purpose, users, context, building blocks, main flows, data, security in summary, as built vs target |
| [LLD.md](LLD.md) | Modules, database, every route and who can use it, the request lifecycle, approval routing, sign-in, access rules, files, logging, settings |
| [adr/0000-template.md](adr/0000-template.md) | The ADR template, with a note on each section |
| [adr/](adr/) | Decisions 0001 to 0008, listed below |

## Decisions (ADRs)

| # | Decision | Status |
|---|---|---|
| [0001](adr/0001-python-fastapi-htmx-stack.md) | Build with Python, FastAPI, htmx and Tailwind (no separate front-end app) | Accepted |
| [0002](adr/0002-sqlite-for-storage.md) | Store data in SQLite for the MVP | Accepted |
| [0003](adr/0003-swappable-notifier.md) | Simulate notifications behind one swappable module | Accepted |
| [0004](adr/0004-approval-rules-use-total-inc-vat.md) | Approval limits and the £1,000 threshold use the total including VAT | Accepted |
| [0005](adr/0005-drop-per-line-cost-centres.md) | One request per cost centre (per-line cost centres dropped) | Accepted |
| [0006](adr/0006-own-sign-in-with-server-side-sessions.md) | Built-in email and password sign-in with server-side sessions, for now | Accepted |
| [0007](adr/0007-need-to-know-access.md) | Need-to-know access to requests, decided on the server | Accepted |
| [0008](adr/0008-serve-third-party-files-locally.md) | Serve Tailwind, htmx and the font from the app, not public CDNs | Accepted |

## How to read the diagrams

Diagrams are written in **Mermaid**, a text format that GitHub draws as a
picture. On GitHub you see the diagram; in a text editor you see the text
that describes it.

## Honesty rules used in these documents

- They describe what the code **actually does**, with file paths so each
  point can be checked.
- Anything not built is marked **Target, not built**.
- Anything worked out rather than read directly from the code is marked
  **(inferred)**.
- Written 2 Dec 2026, from commit `8f9ec86`. If the code changes, these
  documents need updating too.

## Related documents

[README](../../README.md) (how to run it) ·
[PLAN](../../PLAN.md) (the original MVP plan) ·
[REQUIREMENTS-v2](../../REQUIREMENTS-v2.md) (requirements and decisions log) ·
[SECURITY](../../SECURITY.md) · [NCSC-REVIEW](../../NCSC-REVIEW.md) ·
[ACCESSIBILITY](../../ACCESSIBILITY.md)
