---
status: accepted
date: 2026-10-21
decision-makers: Shrish
---

# Generate the TypeScript API client and commit it

## Context and problem statement

The web app (TypeScript) calls the API (Python). Hand-written types drift from the real API, and the error shows only at run time.

## Considered options

1. Hand-written fetch calls and types
2. openapi-typescript types plus openapi-fetch, generated in the build only
3. The same tools, with the generated files committed and checked in CI

## Decision outcome

Chosen option: "generated files committed and checked in CI". A reviewer sees each API change in the diff. CI fails when the files differ from the API.

### Consequences

- Good: a type error shows at build time, not in production.
- Good: openapi-fetch adds about 6 KB to the bundle.
- Bad: after an API change, the developer must regenerate two files. `CONTRIBUTING.md` gives the commands.

## More information

- `packages/api-client/`
