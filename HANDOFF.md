# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-23
- Task: D3 part 3b, plan plans/d3-part-3b-feat-move-facts-upl-happy-anchor-of-4b46e9a8-d360-4925-901c-f2c3cadcacd8.md
- Branch: feat/move-facts-upload-post (PR #72, CI green including docker)
- Status: done. Waiting for Cowork diff review.

## Done
- `games/router.py`: `list_pending` skips a game with no export and logs our game id (own commit).
- `web/lib/engine/engine.json`: `.js` and `.wasm` sha256. `web/scripts/copy-engine.mjs` exits 1 on a mismatch.
- `api/pyproject.toml` adds `premove-chess`. Both Dockerfiles copy `packages/chess-core-py/src`. `ci-changes.sh` runs python on chess-core-py.
- `profile/router.py`: `LimitedBodyRoute.max_body_bytes`. `GamesRoute` allows 512 KB. Guest upload keeps 256 KB.
- `POST /games/{game_id}/analysis` (`upload_analysis`, `_replay`, `_check_moves`, `_rows`, `_tags`). Row lock, 201/200/404/409/422.
- New `games/schemas.py`: body models and `ENGINE_SHA256`. The router would pass 250 lines, as the plan allowed.
- Cowork changes: line first-move legality check (422), wasm hash in engine.json.
- API client regenerated. Docs: design-notes, schema-v1, ADR 0014, engine README, phase-d, ARCHITECTURE.

## In progress (exact stopping point)
- None. All 8 plan steps done.

## Decisions made
- Cowork decisions 1 to 3 accepted as A. One `type: ignore[valid-type]` on `Literal[ENGINE_SHA256]`.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-23 Session D3 part 3b, 4 lines.
- Size: 655 changed lines without the generated client, over the 400 guide. Flagged in the PR.

## Tests
- `uv run pytest -q`: 241 passed (19 new). Postgres in Docker, now stopped.
- mypy, ruff check, ruff format: clean. pre-commit --all-files: exit 0.
- web typecheck and format:check pass. Client regeneration leaves no diff. CI on #72: all 10 jobs pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/move-facts-upload-post`. Shrish merges #72 with Squash and merge.
2. D3 part 4: browser analysis and upload. Import `web/lib/engine/engine.json` for `engine_sha256`. The TypeScript `Line` gains a PV.
