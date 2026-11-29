# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-29
- Task: D6 part 2a of 2. Plan plans/d6-part-2-feat-web-push-cues-stateless-eclipse-of-52a0f306-7292-4cec-9a21-da4af4d81f65.md, sections A to C
- Branch: feat/web-push-sender (PR #97, base main)
- Status: part 2a done (steps 1 to 8) with review change 3. CI green. Waits on Cowork review.

## Done
- R8: `enablePush` in `web/lib/push/push.ts` asks `Notification.requestPermission()` before any fetch.
- R9: `sameKey` (exported) and `subscribeAndSave` replace a stored subscription made with another key. A null key keeps it.
- `api/src/premove/push/sender.py`: `Subscription`, `Pusher`, `WebPusher.send` -> `sent`/`gone`/`failed`. `max_redirects = 0`, host recheck, push-off refusal, id-only logs.
- `api/src/premove/push/keys.py`: `new_key_lines()`, run as `uv run python -m premove.push.keys`.
- pywebpush in `api/pyproject.toml`. `uv.lock` adds pywebpush, py-vapid, http-ece only. mypy override in `pyproject.toml`.
- Docs: versions.md, ARCHITECTURE push row, environment.md, phase-d "Part 2a" block, issues-log spring-forward line.

## In progress (exact stopping point)
- None. Part 2b (sections D to F, `feat/web-push-cues`) starts from main after #97 merges.

## Decisions made
- `WebPusher` forces `max_redirects = 0` on a passed session too.
- A new `vapid_claims` dict per send. pywebpush writes `aud` into it.
- Requests errors log the class name only. Their message can hold the URL.

## Open problems / failing tests
- No failing tests.
- Full API pytest not run locally against Postgres. Desktop app open, 1.4 GB free. CI ran it green.
- Optional desktop push check after Shrish makes real keys (review change 2).
- Issues: docs/process/issues-log.md, 2026-11-29 D6 part 2a, 3 lines.

## Tests
- `pytest api/tests/test_push_sender.py`: 12 passed. Without DB: 149 passed, 342 DB-fixture errors.
- `pytest workers/tests`: 3 passed. ruff, mypy clean. API client drift clean.
- `npx vitest run lib/push app/session`: 82 passed. typecheck, lint, format:check clean.
- CI on #97: all jobs pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/web-push-sender`. Shrish merges #97.
2. /pickup D6 part 2b from the same plan file. Apply review change 1: reminder window `(tick - 30, tick]`.
