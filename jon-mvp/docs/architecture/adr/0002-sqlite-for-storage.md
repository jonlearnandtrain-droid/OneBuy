# ADR 0002: Store data in SQLite for the MVP

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2 Dec 2026 (morning) |
| **Deciders** | Jon, with Claude as adviser |
| **Related** | [ADR 0001](0001-python-fastapi-htmx-stack.md), [LLD section 3](../LLD.md#3-database), [HLD section 8](../HLD.md#8-non-functional-summary) |

## Context

The app needs to keep requests, items, approvals, a timeline and users,
with relationships between them, and survive restarts. It runs on one
laptop for a demo. The brief also asked for requests to be saved to a CSV
file.

## Decision drivers

- Nothing extra to install or run.
- Proper relationships and queries (e.g. "requests waiting for me").
- Easy to reset for demos and to use in tests.

## Options considered

### Option 1: SQLite (a database in a single file)
- **Good:** built into Python; one file; real SQL; each test can use a
  fresh temporary database.
- **Bad:** one writer at a time; no network access; backups and
  high availability are up to you.

### Option 2: A server database (PostgreSQL or SQL Server)
- **Good:** handles many users; standard for production; backup tooling.
- **Bad:** a server to install, secure and run; slower to get started.

### Option 3: CSV files as the store
- **Good:** matches the brief's wording; opens in Excel.
- **Bad:** no relationships, no safe concurrent updates, easy to corrupt;
  hard to enforce rules.

## Decision

We chose **SQLite** for storage, with **CSV as an export** rather than the
store, because it gives a real database with nothing to run.

## Consequences

- **Good:** zero set-up; fast tests; simple resets; data model can move
  to a server database later because the app uses plain SQL.
- **Bad / accepted risks:** no backups; one process; the file holds
  personal data and password hashes, so the laptop's own security matters.
- **Follow-up actions:** backups and a recovery plan before real use
  ([NCSC-REVIEW.md](../../../NCSC-REVIEW.md) fix 8).

## When to revisit

When the app is hosted for real users, needs more than one server, or
needs managed backups.
