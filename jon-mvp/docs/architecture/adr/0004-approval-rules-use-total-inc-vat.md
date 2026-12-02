# ADR 0004: Approval limits and the £1,000 threshold use the total including VAT

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2 Dec 2026 (afternoon) |
| **Deciders** | Jon |
| **Related** | R10 in [REQUIREMENTS-v2.md](../../../REQUIREMENTS-v2.md) (decisions log), [LLD section 5](../LLD.md#5-approval-routing) |

## Context

Adding VAT (R10) meant every request has two totals: before VAT and after.
Approval limits (e.g. a Senior Engineer up to £20,000) and the £1,000
self-purchase threshold had to compare against one of them. A £900 item is
£1,080 with VAT, so the choice changes who approves it and whether
procurement buys it.

## Decision drivers

- Approvers should approve what the organisation actually pays.
- One clear rule that's easy to explain.

## Options considered

### Option 1: Use the total including VAT
- **Good:** matches the money that leaves the organisation; simple to explain.
- **Bad:** organisations that reclaim VAT may think in ex-VAT figures.

### Option 2: Use the total excluding VAT
- **Good:** common where VAT is reclaimed; matches supplier price lists.
- **Bad:** approvers sign off less than is actually paid.

## Decision

We chose **the total including VAT** for both the approval limits and the
self-purchase threshold (two separate decisions by Jon, recorded in the
decisions log).

## Consequences

- **Good:** consistent rules; the route preview, approvals and fraud
  checks all use the same figure (`total_pence`).
- **Bad / accepted risks:** if finance works in ex-VAT figures, the limits
  in `config.py` need adjusting.
- **Follow-up actions:** confirm with finance at the playback.

## When to revisit

If finance confirms the organisation's limits are set ex VAT.
