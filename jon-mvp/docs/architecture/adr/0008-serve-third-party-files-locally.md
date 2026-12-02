# ADR 0008: Serve Tailwind, htmx and the font from the app, not public CDNs

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2 Dec 2026 (evening) |
| **Deciders** | Jon, from the NCSC design review |
| **Related** | [NCSC-REVIEW.md](../../../NCSC-REVIEW.md) principles 1.3 and 3.4, `app/static/VENDORED.md`, [ADR 0001](0001-python-fastapi-htmx-stack.md) |

## Context

Tailwind loaded from cdn.tailwindcss.com, htmx from unpkg.com and the Inter
font from Google Fonts. The NCSC review found this made OneBuy depend on
three outside services: if any was down, blocked by a company proxy or
tampered with, the app would look broken, stop updating live, or run
someone else's code. Each page visit also told those services who was
using OneBuy.

## Decision drivers

- The app should work with no outside connections.
- Know exactly which third-party code runs, and spot any change.
- Allow a strict Content Security Policy (only this site).

## Options considered

### Option 1: Keep the CDNs
- **Good:** nothing to manage; always the pinned version.
- **Bad:** three outside dependencies; no integrity check on the scripts.

### Option 2: Keep the CDNs but add integrity hashes (SRI)
- **Good:** the browser refuses a changed file.
- **Bad:** still breaks if a CDN is down or blocked; Tailwind's build
  can't easily be pinned this way.

### Option 3: Download pinned versions and serve them from the app
- **Good:** no outside dependency at runtime; changes show up in git;
  Content Security Policy can be "this site only".
- **Bad:** someone has to update them deliberately.

## Decision

We chose **Option 3**. The files are in `app/static/`, with their source,
version and SHA-256 in `VENDORED.md`. The htmx file was checked against
the integrity hash htmx publishes.

## Consequences

- **Good:** works offline; a "this site only" Content Security Policy; no
  third parties learn who uses the app.
- **Bad / accepted risks:** updates are manual; the Tailwind Play build
  still turns class names into styles in the browser and isn't meant for
  production.
- **Follow-up actions:** build a proper Tailwind CSS file before real use;
  check `VENDORED.md` hashes when updating.

## When to revisit

When the front end moves to a build step, or a security fix is released
for htmx.
