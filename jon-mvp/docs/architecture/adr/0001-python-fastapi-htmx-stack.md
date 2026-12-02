# ADR 0001: Build with Python, FastAPI, htmx and Tailwind (no separate front-end app)

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2 Dec 2026 (morning, before building) |
| **Deciders** | Jon, with Claude as adviser; agreed with the team's "MVP first" approach |
| **Related** | [PLAN.md](../../../PLAN.md), [LLD section 1](../LLD.md#1-technology), [ADR 0008](0008-serve-third-party-files-locally.md) |

## Context

A team of infrastructure engineers (not professional developers) had about
half a day to build a working purchase request tracker on a 2-day course,
with AI help. The app needed forms, lists, approvals and some live feedback
(e.g. a running total). Python 3.7 was already on the Mac.

## Decision drivers

- Working within about 4 hours.
- Code the team can read and change, with as few languages and tools as possible.
- No build step or extra tools to install.

## Options considered

### Option 1: Python + FastAPI, pages built on the server (Jinja2), htmx for live bits, Tailwind for styling
- **Good:** one language for the logic; pages are plain HTML; htmx gives
  live updates without writing JavaScript; nothing to compile.
- **Bad:** less suited to a very interactive app; Tailwind's quick-start
  build isn't meant for production.

### Option 2: A JavaScript front end (e.g. React) talking to an API
- **Good:** very common; rich interactions.
- **Bad:** two codebases and a build toolchain; much more to learn and
  get right in half a day; more places for security mistakes.

### Option 3: Low-code tool or spreadsheet with forms
- **Good:** fastest to start.
- **Bad:** hard to enforce approval rules and limits properly; harder to
  test or review for security; less to learn from.

## Decision

We chose **Option 1** because it gets a working, testable app fastest
with the least for a non-developer team to learn, and keeps the rules in
one readable language.

## Consequences

- **Good:** a working MVP in the morning; 148 automated tests in plain
  Python; security reviews only had to read one codebase.
- **Bad / accepted risks:** pinned to old library versions because of
  Python 3.7, which is out of support; inline scripts in templates mean the
  Content Security Policy must allow `'unsafe-inline'`.
- **Follow-up actions:** move to a supported Python and update libraries;
  build Tailwind CSS properly before real use (both in
  [NCSC-REVIEW.md](../../../NCSC-REVIEW.md)).

## When to revisit

If the app needs a much richer interface (e.g. offline use or a mobile
app), or the team that maintains it uses a different standard stack.
