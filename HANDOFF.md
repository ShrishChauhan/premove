# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-21
- Task: Session C3 (chess-core), plan plans/start-phase-c-session-jolly-leaf.md
- Branch: feat/chess-core
- Status: done. PR #20 open (https://github.com/ShrishChauhan/premove/pull/20), CI run 39626637570 green, awaiting Cowork merge review.

## Done
- `packages/chess-core/src/`: `parse.ts` (`parseGames`, `parseGame`), `players.ts` (`userColor`), `types.ts` (`Game`, `Move`, `Eval`, `Player`, `SkipReason`, `ParseResult`), `index.ts`.
- Skip reasons: `not-json`, `missing-fields`, `variant`, `from-position`, `illegal-move`, `no-moves`.
- Fixtures: `lichess-50.ndjson` (thibault, 120 KB), `lichess-50.summary.json`, `pgn/*.pgn` (5 games), `edge-cases.ndjson`. Script: `scripts/fetch-fixture.mjs`.
- `packages/eslint.config.mjs` lints chess-core and api-client. Pre-commit hook `eslint-packages`. CI web job runs package lint, format, types, tests.
- `web/Dockerfile` copies `packages/chess-core/package.json`. `.gitignore` allows `packages/chess-core/fixtures/pgn/*.pgn`.
- Review changes 1 to 5 applied. Decisions 1A, 2A, 3A, 4A accepted.

## In progress (exact stopping point)
- None. Waiting on Cowork review of `git diff main...feat/chess-core`.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- `clocks[i]` = clock after ply i. Non-mate games have one extra trailing entry, ignored. Proven by the PGN test.
- No `analysis` entry after a mating move. `evalAfter` stays undefined. mate = 0 applies in Phase D.
- `packages/README.md` not created (did not exist). Each package has its own README.

## Files changed
- Created: `packages/chess-core/*` (src, fixtures, scripts, configs, READMEs), `packages/eslint.config.mjs`
- Changed: `package.json`, `package-lock.json`, `packages/api-client/{package.json,README.md}`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `.gitignore`, `web/Dockerfile`, `ARCHITECTURE.md`, `CONTRIBUTING.md`, `docs/reference/{glossary,versions}.md`, `docs/process/{issues-log,session-log}.md`, CLAUDE.md

## Open problems / failing tests
- No failing tests. chess-core Vitest: 28 passed. Web Vitest: 22 passed. Lint, typecheck, Prettier, pre-commit clean. CI all jobs green.
- Issues logged: single-game PGN export redirects to signup, diff size about 590 code lines.

## Next step (first thing the next session does)
1. Cowork reviews PR #20. Shrish merges with Squash and merge.
2. Start C4 (feat/engine-pool) with /pickup in plan mode.
