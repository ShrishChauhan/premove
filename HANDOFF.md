# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-30
- Task: D6 part 2b of 2. Plan plans/d6-part-2-feat-web-push-cues-stateless-eclipse-of-52a0f306-7292-4cec-9a21-da4af4d81f65.md, sections D to F
- Branch: feat/web-push-cues (PR #98, base main)
- Status: code, tests and docs done. 25 DB cue tests still not run. CI blocked by GitHub billing.

## Done
- `api/src/premove/push/cues.py`: `tick_of`, `due_reminders` `(tick - 30, tick]`, `due_prewarms` `[tick + 30, tick + 45)`, `unreadable_zones`, `claim`, `send_reminder`, `prewarm`. Review change 1 applied.
- Cue instant is local date plus `cue_time` in Postgres, with a MATERIALIZED CTE that drops unreadable zones.
- `workers/src/premove_workers/tasks.py`: `cue_tick` (cron `*/15 * * * *`), `prewarm_session`, `send_reminder`, `WorkerResources`, shutdown handler.
- `jobs/names.py`: `CUE_TICK`, `PREWARM_SESSION`, `SEND_REMINDER`.
- R10: `WebPusher.send` catch-all returns `failed`, logs the class name only. Test uses an off-curve `p256dh`.
- Docs: phase-d "Part 2b", glossary (cue tick, prewarm, active user), ARCHITECTURE push and worker rows, issues log.

## In progress (exact stopping point)
- Test session stopped before Docker: desktop app open, about 930 MB RAM free.
- PR #98 open. Every CI job failed before start: "recent account payments have failed or your spending limit needs to be increased". Main run 46374324802 failed the same way.

## Decisions made
- Cue instant from local date plus `cue_time`, not minute modulo math. Spring-forward gap cue now sends once.
- Tick kicks jobs by name with string args, typed `AsyncKicker[[str, str], None]`.

## Open problems / failing tests
- Unverified: 25 DB tests in `api/tests/test_push_cues.py`, and full API pytest. Not run anywhere.
- Spring gap: Postgres docs (B.1) map 02:30 Berlin to 01:30 UTC. Test expects that.
- Issues: docs/process/issues-log.md, 2026-11-30 D6 part 2b, 2 lines.

## Tests
- `pytest api/tests/test_push_sender.py`: 13 passed. `pytest workers/tests`: 5 passed.
- `test_push_cues.py`: 26 collected, 1 non-DB passed. ruff, format, mypy clean.
- `npx vitest run lib/push app/session`: 82 passed. Keys script prints both lines. API client clean.

## Next step (first thing the next session does)
1. Shrish fixes GitHub billing, then re-runs CI on #98: `gh run rerun 46375816870`.
2. Or quit the desktop app first, then start Docker, run `uv run pytest api/tests -q -p no:cacheprovider`.
3. Fix any cue test failures on feat/web-push-cues. Then Cowork reviews `git diff main...feat/web-push-cues`.
