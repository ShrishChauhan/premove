# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-23
- Task: D3 part 4, plan plans/d3-part-4-feat-analyze-on-open-fuzzy-parnas-of-d2e32b9f-6bb0-49b1-b583-493b612526a3.md
- Branch: feat/analyze-on-open (PR #73, CI green)
- Status: done except the step 12 live check. Waiting for Cowork diff review.

## Done
- `web/lib/engine/uci.ts`: `InfoLine.pv`. chess-core `Line.pv?`. `worker-engine.ts` fills it.
- `web/lib/engine/pool.ts`: `SHALLOW_NODES`, `MoveAnalysis.shallowLines` set when the full pass wins.
- `web/lib/analysis/upload-body.ts` (`uploadBody`, `UPLOAD_SEARCH` from `engine.json`), `api.ts` (`fetchPending`, `uploadAnalysis`), `run-pending.ts` (`runPending`, `MAX_GAMES_PER_OPEN = 20`).
- `web/app/analyze-on-open.tsx` on the signed-in home page, test id `analysis-status`.
- API: `AnalysisUpload.moves` may be empty. `upload_analysis` skips the insert for no rows. Client regenerated.
- Cowork changes 1 to 3 applied. Decisions 1 to 3 accepted as recommended.

## In progress (exact stopping point)
- Step 12 live check not run. It needs Shrish's interactive Lichess sign-in.
- To run: quit the desktop app. `docker compose up -d postgres`, start api and web natively, sign in, run one sync, open `/`.
- Expect `analysis-status` to count up to 20. Then `SELECT count(*) FROM games WHERE analyzed_at IS NULL` drops by 20. Stop containers.

## Decisions made
- Plan said split step 9 past 550 lines. Not split: step 9 is about 55 lines, tests are 478 of 877. Cowork decides.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-23 Session D3 part 4, 6 lines.

## Tests
- web vitest: 108 passed. chess-core: 186 passed. Python: 243 passed (Postgres in Docker, now stopped).
- web typecheck, lint, format:check pass. ruff, mypy clean. CI on #73: all jobs pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/analyze-on-open`. Shrish runs the live check, then merges #73 with Squash and merge.
2. D4 (feat/session-generator) per docs/product/phase-d-decisions.md. Needs the E1 puzzle table.
