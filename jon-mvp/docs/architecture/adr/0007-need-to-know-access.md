# ADR 0007: Need-to-know access to requests, decided on the server

| | |
|---|---|
| **Status** | Accepted (two details still to confirm with the business) |
| **Date** | 2 Dec 2026 (evening) |
| **Deciders** | Jon |
| **Related** | [SECURITY.md](../../../SECURITY.md) "Need to know", [LLD section 8](../LLD.md#8-need-to-know-access), `workflow._visible_sql` |

## Context

Once sign-in was built, every signed-in person could still see every
request, its files and comments, the "All requests" CSV and the Metrics
page, just by changing the number in the address. Requests can contain
supplier prices, justifications and receipts with personal details. This
is "broken access control", the most common web weakness.

## Decision drivers

- People see only what their job needs.
- Approvers and delivery teams must still see what they act on.
- Some roles need oversight of everything (finance, fraud).
- The rules must be enforced on the server, the same way everywhere.

## Options considered

### Option 1: Everyone sees everything (as before)
- **Good:** simple; transparent.
- **Bad:** leaks commercial and personal data; fails need-to-know.

### Option 2: Only your own requests, plus requests you act on
- **Good:** very tight.
- **Bad:** line managers can't see their team's spending; finance and
  fraud oversight impossible.

### Option 3: Need-to-know by role (chosen)
Your own; your direct reports'; any you're on the approval route for;
procurement and goods-in once a request reaches their stage; everything for
finance partners, Deputy Directors and the Director.
- **Good:** matches the jobs; oversight still possible.
- **Bad:** more rules to get right and test.

## Decision

We chose **Option 3**, with every rule in one function
(`workflow._visible_sql`) used for pages, files, comments, buttons, lists,
search and CSVs. Anything you can't see returns **"Not found"**, so you
can't tell it exists.

## Consequences

- **Good:** changing the number in the address no longer works; one set of
  rules can't drift apart; 11 tests in `tests/test_access.py`; the second
  `/security-review` found no gaps.
- **Bad / accepted risks:** line managers see direct reports only (not
  their whole reporting line); finance partners see every cost centre.
- **Follow-up actions:** confirm both points with the business; with SSO,
  take roles and line managers from the company directory.

## When to revisit

If the organisation's structure changes, or the business answers the two
open points differently.
