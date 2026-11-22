# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-23
- Task: D2 part 1, plan plans/next-phase-d-task-curried-zephyr-of-70e9e4a4-4514-4ee9-a071-54faaed4a97b.md
- Branch: feat/setup-flow (PR #67, CI green)
- Status: done. Waiting for Cowork diff review.

## Done
- `compose.yaml`: `mem_limit` on every service (postgres 512m, valkey 128m, api 512m, worker 512m, web 1g).
- `design-notes.md` lines 175 to 178 use "(Mon DD)". A new "(Nov 23)" line records decision 1.
- Table `training_settings` (migration `c95321dec506`), model `TrainingSettings` in `api/src/premove/db/models.py`.
- `api/src/premove/profile/training_settings.py`: `GET` (404 "Setup not done") and `PUT /training-settings`.
- `known_timezones()` reads the `tzdata` zone list, minus "Factory". `tzdata` added to `api/pyproject.toml`.
- `LimitedBodyRoute` in `profile/router.py` now lets GET and HEAD through.
- Client regenerated. Docs: schema-v1, ARCHITECTURE, glossary, phase-d-decisions D2 row.
- Local database rebuilt from migrations on the new volume. `premove_test` created with `createdb`.

## In progress (exact stopping point)
- None.

## Decisions made
- Cowork accepted all 3: `training_settings` table, a time-only cue, D2 in two parts.
- Cue time is "HH:MM" only. A value with seconds gets a 422, not rounding.

## Open problems / failing tests
- No failing tests.
- Issues this session: docs/process/issues-log.md, 2026-11-23 Session D2 part 1, 2 lines.

## Tests
- `uv run pytest api/tests -q -p no:cacheprovider --basetemp=<job tmp>`: 156 passed (128 before).
- ruff, ruff format, `mypy api/src api/tests`: clean. `alembic downgrade -1` and `upgrade head`: pass.
- `npm run typecheck -w @premove/web`: clean. CI on PR #67: all jobs green.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/setup-flow`. Shrish merges #67 with Squash and merge.
2. D2 part 2 on `feat/setup-flow-web`: `/setup` page, timezone from the browser, home link, Vitest, Playwright reload test.
