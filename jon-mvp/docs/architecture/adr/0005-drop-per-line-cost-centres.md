# ADR 0005: One request per cost centre (per-line cost centres dropped)

| | |
|---|---|
| **Status** | Accepted (the per-line version was built, then reverted) |
| **Date** | 2 Dec 2026 (afternoon) |
| **Deciders** | Jon |
| **Related** | R6 in [REQUIREMENTS-v2.md](../../../REQUIREMENTS-v2.md); git tag `before-r6`; commit "Add per-line cost centres (R6)" |

## Context

R6 asked for one request to be charged to several cost centres, so bulk
buys get better supplier discounts. A version with a cost centre on each
line was built and tried: the request page showed the split, VAT was
shared in proportion, and the CSV and metrics counted each share.

## Decision drivers

- Each cost centre has its own budget holder and finance approval contact.
- Keep the approval route understandable.

## Options considered

### Option 1: Keep per-line cost centres
- **Good:** one request for a bulk buy.
- **Bad:** each cost centre would need its own finance approver, so one
  request would need several parallel approval routes. Much more complex
  routing, notifications and reporting.

### Option 2: One cost centre per request; raise a request per cost centre
- **Good:** keeps one clear approval route per request; matches how
  budgets are owned.
- **Bad:** several requests for one bulk buy; procurement has to spot and
  combine them to get the discount.

## Decision

We chose **Option 2**. The R6 code was removed with `git revert`, so it
can be brought back from history if needed.

## Consequences

- **Good:** routing, approvals and metrics stay simple.
- **Bad / accepted risks:** bulk discounts depend on procurement combining
  orders. The split-purchase fraud rule only looks at the same person and
  item, so it won't flag one bulk buy split across cost centres by different
  people *(inferred)*.
- **Follow-up actions:** none planned.

## When to revisit

If procurement asks for a way to group related requests into one order.
That would be "group requests into an order", not per-line cost centres.
