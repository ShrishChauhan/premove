# Review Checklist

The reviewing account uses this list for every plan review and every pre-merge diff review. Each item is pass or fail. A fail needs a required change.

## Plan review
1. Scope: the plan covers only this session's row in the session plan. Nothing from later sessions.
2. Fixed decisions: the plan matches "Fixed decisions" in CLAUDE.md and docs/product/phase-b-decisions.md.
3. Dependencies: every new library, service, framework or top-level folder has a reason, a license and a "why not existing tools". Otherwise "None".
4. License: no GPL or AGPL code copied. Stockfish WASM stays a separate worker file.
5. Security: secrets only in `.env`. No client-side database access. Every endpoint checks auth.
6. Tests: tests are named. Chess logic tests come first.
7. Done means: each check has a command and an expected result.
8. Size: the planned change fits in about 400 lines. Otherwise split it.
9. No speculative code: no abstractions, options or files for future needs.
10. Plain language: Shrish can explain every step. "Decisions for Shrish" has options and a recommendation.
11. Docs: the plan has a Docs step that names each doc it updates, or says none.

## Diff review (before merge to main)
1. Files changed match the plan's file list. Explain any extra file.
2. Dependency files (`pyproject.toml`, `package.json`, `uv.lock`, `package-lock.json`, `compose.yaml`) change only as the plan says.
3. No secrets, `.env` files or large data files are committed.
4. No Co-Authored-By or "Generated with" lines in any commit message or the PR body (`git log --format=%B main..feat/<task>`).
5. Tests and CI pass. No skipped or deleted tests.
6. Changed lines stay near the plan's estimate. Flag anything over about 400 lines.
7. HANDOFF.md, docs/process/session-log.md and the plan Status are updated.
8. A Dependabot PR keeps the pinned versions: TypeScript 5.x, Node 24, Python 3.13, ESLint 9.
9. Docs: the diff updates each doc the Docs step names.
