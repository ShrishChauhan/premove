---
status: accepted
date: 2026-10-20
decision-makers: Shrish
---

# Deny every API route by default

## Context and problem statement

A missed auth check lets one user read another user's data. AI-written code makes this mistake easy to miss in review. Sign-in does not exist yet.

## Considered options

1. Add an auth dependency to each route by hand
2. Put every module router under one router that requires a user, and keep a short list of public routes

## Decision outcome

Chosen option: "one protected router", because a new route is safe even if its author forgets auth.

### Consequences

- Good: a route is public only if someone adds it to the public list on purpose.
- Module routers go in `MODULE_ROUTERS` in `api/src/premove/main.py`.
- `api/tests/test_auth.py` fails when a route is public by mistake.
- Until Phase D, `require_user` rejects every request.

## More information

- `ARCHITECTURE.md`, "Invariants"
