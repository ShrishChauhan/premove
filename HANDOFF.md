# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Coach gateway PR 5, store and route. Plan: `plans/jiggly-stargazing-parnas-of-be73d6dd-daeb-446f-85e3-b332e8ea1148.md`.
- Branch: feat/coach-gateway-route. PR #117 open, CI green.
- Status: PR 5 done, waits for Cowork review and merge.

## Done
- `api/src/premove/coach/store.py`: `ValkeyCoachStore`, `connect`, `get_coach_store`. Cache TTL 30 days. Counters by UTC date, TTL 2 days. Valkey errors raise `StoreError`.
- `coach/router.py`: `POST /coach/explain`, `CurrentUser`, `CoachBodyRoute` (4 KB), 422 on `InvalidRequest`, `get_coach_client`.
- `main.py`: `coach_router` registered. Lifespan builds `app.state.coach_store` and `coach_client`.
- `coach/gateway.py`: provider failure calls `charge(None, 0)` (day only). `CHECK_VERSION = 1` in `cache_key`.
- `coach/schemas.py`: `EngineLine` renamed `CoachEngineLine` (OpenAPI name clash with games).
- Regenerated `packages/api-client/openapi.json`, `src/schema.d.ts`. Docs: ARCHITECTURE coach row, costs doc.
- Frozen modules untouched.

## In progress (exact stopping point)
- PR 5 complete. Gateway row waits only for PR 3b.
- v2 test run: Shrish runs the daily chunk from the repo root, Docker off:
  `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v2 --min-interval 2 --max-tokens 180000`

## Decisions made
- `CoachStore.charge(user_id: UUID | None, tokens)`. None counts only the day's tokens and requests.
- The route uses one shared `httpx.AsyncClient`. The provider call sets its own timeout.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Coach gateway PR 5, 3 lines.

## Tests
- `pytest api/tests`: 625 passed (Postgres in Docker, 3 GB). ruff, mypy clean. Client drift check exits 0. CI green on #117.

## Next step (first thing the next session does)
1. After Shrish merges #117: when both test runs reach 100, /pickup PR 3b `feat/coach-eval-card` from main.
