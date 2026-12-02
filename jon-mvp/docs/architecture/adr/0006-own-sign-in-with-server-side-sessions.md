# ADR 0006: Built-in email and password sign-in with server-side sessions, for now

| | |
|---|---|
| **Status** | Accepted (an interim decision: company single sign-on is the target) |
| **Date** | 2 Dec 2026 (evening) |
| **Deciders** | Jon, with Claude as adviser |
| **Related** | [SECURITY.md](../../../SECURITY.md), [LLD section 7](../LLD.md#7-sign-in-sessions-and-csrf), `app/auth.py` |

## Context

The MVP let anyone choose who they were ("Acting as"). The first
`/security-review` dropped this as an intended demo design, but it had to
go before any real use. The app needs to know who you are to apply
approval rules and need-to-know access. Company single sign-on (SSO) needs
the app to be registered with IT, which wasn't possible on the course.
Playbacks still need to switch quickly between demo people.

## Decision drivers

- Know who's signed in, reliably, on the server.
- Possible to build and test in an evening, without outside services.
- Keep quick demos possible without weakening the real thing.

## Options considered

### Option 1: Company SSO (e.g. Microsoft Entra ID)
- **Good:** the right long-term answer: central accounts, multi-factor
  sign-in, leavers removed automatically, no passwords in OneBuy.
- **Bad:** needs IT to register the app; can't be done on the course.

### Option 2: Built-in email and password, sessions stored on the server
- **Good:** works offline; full control; easy to end a session (sign-out,
  password change, idle timeout).
- **Bad:** OneBuy has to store password hashes and handle lockout and resets.

### Option 3: Built-in sign-in with self-contained tokens (e.g. JWT)
- **Good:** no session table.
- **Bad:** hard to end a session early; easy to get wrong; no benefit for
  a single server-built app.

## Decision

We chose **Option 2**, plus a **demo mode switch** (`ONEBUY_DEMO=1`) that
adds one-click "sign in as" buttons and the Setup reset buttons, and is off
by default.

## Consequences

- **Good:** real identities for every action; sessions end on sign-out,
  after 30 minutes idle or 8 hours, and on a password change; CSRF
  protection tied to each session; failed and paused sign-ins logged.
- **Bad / accepted risks:** OneBuy holds password hashes; passwords are set
  by an administrator from the command line; no self-service reset; no
  multi-factor sign-in; demo mode must never be used with real data.
- **Follow-up actions:** move to company SSO before real use; until then,
  add a password reset process.

## When to revisit

As soon as the app is hosted for real users and IT can register it for SSO.
