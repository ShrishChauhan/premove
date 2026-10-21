# Plan: Session C3, chess-core package

- Status: done
- Session: C3
- Task: `packages/chess-core`. Parse the Lichess games-export ndjson into typed games with chess.js. Add ESLint for `packages/` (issues-log row from C1).
- Branch: feat/chess-core
- Date: 2026-10-21

## Context
- C2 is merged (eb4c434). ADR 0011 is accepted. The lab page has a throwaway parser in `web/app/lab/positions.ts`.
- `docs/product/phase-c-decisions.md` puts all chess logic in a pure TypeScript package with JSON fixtures. A Python port in Phase D must pass the same fixtures.
- C4 (engine pool), C5 (tags) and C6 (report) build on the types this session defines.
- C1 left `packages/api-client` without lint. Cowork assigned that fix to C3.

## Goal
- `@premove/chess-core` turns one ndjson export into `Game` objects: moves (SAN, UCI, FEN before), clocks, Lichess evals, division, players, opening.
- Games the package cannot handle are skipped with a reason, never thrown.
- A real fixture of 50 games parses with clocks and division. Vitest passes.
- ESLint with the TSDoc rules checks `packages/chess-core` and `packages/api-client` in pre-commit and CI.

## Public API (all in `src/`, re-exported from `src/index.ts`)
- `parseGames(ndjson: string): ParseResult`. Returns `{ games: Game[]; skipped: SkippedGame[] }`. Blank lines are ignored.
- `parseGame(raw: unknown): Game | SkippedGame`. One export line, already JSON-parsed.
- `userColor(game: Game, username: string): Color | undefined`. Case-insensitive match on `players.<color>.user.id`.
- Types:
  - `Game`: `id`, `rated`, `speed`, `perf`, `createdAt`, `status`, `winner?`, `players: { white: Player; black: Player }`, `opening?: { eco; name; ply }`, `division: { middle?; end? }`, `clock?: { initialCs; incrementCs }`, `moves: Move[]`.
  - `Player`: `userId?`, `name?`, `rating?`, `aiLevel?`. Anonymous and AI players have no `userId`.
  - `Move`: `ply` (0-based), `color`, `san`, `uci`, `fenBefore`, `clockAfterCs?`, `evalAfter?`.
  - `Eval`: `{ kind: "cp"; cp: number } | { kind: "mate"; mate: number }`, White's view, as Lichess sends it.
  - `SkippedGame`: `{ id?: string; reason: SkipReason }`. `SkipReason` = `"not-json" | "missing-fields" | "variant" | "from-position" | "illegal-move" | "no-moves"`.
- Rules, each with a reason comment in code:
  - Only `variant: "standard"` games without `initialFen` parse. Chess960 and "From Position" games need a start FEN and are rare. They are skipped.
  - `clocks[i]` is the clock after ply `i` in centiseconds. The fixture test checks this against `clock.initial` on plies 0 and 1.
  - `analysis[i]` is the eval after ply `i`. Missing entries stay `undefined`.
  - `division` keeps Lichess values as they are. A missing value stays `undefined`. Defaults are a C5 decision.
  - An illegal SAN skips the whole game. A half-parsed game would give wrong tags.
  - A game with no moves (aborted, instant resign) is skipped with reason `no-moves`. No later step can use it.
- Out of this API: time per move, phases, tags, positions to analyze. C4 and C5 own them.

## Steps (in order, with file paths)
1. Create branch `feat/chess-core` from main.
2. Add the workspace. Root `package.json`: add `packages/chess-core` to `workspaces`.
3. Create `packages/chess-core/package.json`: name `@premove/chess-core`, `type: module`, `exports: "./src/index.ts"` (same as api-client). Scripts: `test` (`vitest run`), `typecheck` (`tsc --noEmit`), `lint` (`eslint .`), `format:check` (`prettier --check .`). Dependency `chess.js` 1.4.0 exact. Dev dependencies listed below.
4. Create `packages/chess-core/tsconfig.json` (copy of api-client, plus `"types": ["node"]` and `include: ["src"]`), `vitest.config.ts` (environment `node`), `.prettierrc.json` (`printWidth: 100`, same as web).
5. Create `packages/chess-core/scripts/fetch-fixture.mjs`. It downloads 50 games for one username with the C2 query parameters and a browser user agent. It drops `analysis[].best`, `analysis[].variation` and `analysis[].judgment`, which the package never reads, to stay under the 500 KB hook limit. Node `fetch` only, no dependency.
6. Run it once: `node packages/chess-core/scripts/fetch-fixture.mjs thibault > packages/chess-core/fixtures/lichess-50.ndjson`. Check the size with `wc -c`. Do not open the file. Print a small summary with a one-off `node -e` (games, variants, games with clocks, division, analysis).
7. Write `packages/chess-core/fixtures/edge-cases.ndjson` by hand: 8 short lines (see Tests). Each line is a trimmed real-shaped game.
8. Write the tests first (see Tests). Run `npm test -w @premove/chess-core`. Expect failures.
9. Write `src/types.ts`, `src/parse.ts` (`parseGames`, `parseGame`), `src/players.ts` (`userColor`), `src/index.ts`. Each export gets TSDoc.
10. Write `packages/chess-core/fixtures/lichess-50.summary.json` from the parse output with a one-off `node` command. The summary is language-neutral, so the Phase D Python port can assert the same file.
10a. (Review 1) For 5 fixture games, fetch `GET https://lichess.org/game/export/{id}?clocks=true&evals=true` (PGN, browser user agent) into `fixtures/pgn/{id}.pgn`. Test: "clocks and evals match the PGN export for 5 games" compares `[%clk]` and `[%eval]` on the first 3 and last 3 plies with `clockAfterCs` and `evalAfter`.
11. Run tests until green.
12. ESLint for packages. Create `packages/eslint.config.mjs`: `typescript-eslint` recommended, the same `jsdoc` rules as `web/eslint.config.mjs`, `eslint-config-prettier` last, ignore `**/schema.d.ts` (generated). ESLint 9 finds this file from each package folder, so both packages share one config.
13. `packages/api-client/package.json`: add a `lint` script and the ESLint dev dependencies. Fix any finding in `src/index.ts`.
14. `.pre-commit-config.yaml`: add hook `eslint-packages` (`files: ^packages/.*\.(ts|mjs)$`, entry `npm run lint -w @premove/chess-core -w @premove/api-client --silent`). `.github/workflows/ci.yml`: add `eslint-packages` to `SKIP` in the lint job. In the web job add steps "Lint packages", "Format check packages", "Type check packages" and "Test packages". `ci-changes.sh` already maps `packages/` to the web job, so no path rule changes.
15. `web/Dockerfile`: copy `packages/chess-core/package.json` beside the api-client line, so `npm ci` sees every workspace in the lockfile. Web does not import chess-core yet, so no `transpilePackages` change.
16. `npm install` from the repo root. Check `git diff package.json web/package.json` for surprises.
17. Docs (see Docs). Run `uvx pre-commit run --all-files`.
18. Commit, push `feat/chess-core`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `packages/chess-core/{package.json,tsconfig.json,vitest.config.ts,.prettierrc.json,README.md}`
- Create: `packages/chess-core/src/{index,types,parse,players}.ts`, `src/parse.test.ts`, `src/players.test.ts`
- Create: `packages/chess-core/scripts/fetch-fixture.mjs`
- Create: `packages/chess-core/fixtures/{lichess-50.ndjson,lichess-50.summary.json,edge-cases.ndjson,README.md}`, `fixtures/pgn/*.pgn` (5 files)
- Create: `packages/eslint.config.mjs`
- Change: `package.json`, `package-lock.json`, `packages/api-client/package.json`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `web/Dockerfile`
- Change (docs): `ARCHITECTURE.md`, `packages/README.md`, `docs/reference/versions.md`, `docs/reference/glossary.md`, `docs/process/issues-log.md`, `docs/process/session-log.md`, `CONTRIBUTING.md`
- Not changed: `web/app/lab/*`. C4 deletes or replaces the lab.
- Estimate: about 300 hand-written code lines (150 source, 150 tests) plus about 60 config lines. Fixtures are data, not counted.

## Tests (written first for chess logic)
`src/parse.test.ts`, real fixture (`lichess-50.ndjson`):
- "parses all 50 games of the fixture" (skipped list empty, or each skip has a reason and the summary lists it).
- "every parsed game has one move per SAN token".
- "clocks map to plies and start at the initial time" (ply 0 and ply 1 clock within one increment of `clock.initial`).
- "division values pass through unchanged".
- "the parse matches lichess-50.summary.json" (per game: id, ply count, moves with clocks, moves with evals, division).
- "fenBefore of ply 0 is the start position, and each fenBefore plus its SAN gives the next fenBefore".

`src/parse.test.ts`, edge cases (`edge-cases.ndjson`), one test each:
- No `division` field: parses, `division` is `{}`.
- No `clocks` (correspondence): parses, no `clockAfterCs`.
- Mate eval in `analysis`: `{ kind: "mate", mate: -3 }`.
- Shorter `analysis` than moves: trailing `evalAfter` is `undefined`.
- Chess960 game: skipped, reason `variant`.
- From Position game: skipped, reason `from-position`.
- Illegal SAN: skipped, reason `illegal-move`, with the id.
- A line that is not JSON: skipped, reason `not-json`. Blank lines produce nothing.
- (Review 3) A game with no moves: skipped, reason `no-moves`.
- (Review 2) UCI: castling gives `e1g1`, `e1c1`, `e8g8`, `e8c8`. A promotion gives `e7e8q`. En passant gives the pawn's from and to squares.

`src/parse.test.ts`, PGN cross-check (Review 1):
- "clocks and evals match the PGN export for 5 games".

`src/players.test.ts`:
- "finds the user's color in any letter case".
- "returns undefined for a user who did not play".
- "handles an anonymous or AI opponent" (no `user` field).

Commands: `npm test -w @premove/chess-core`.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/chess-core`: all tests pass, including the 50-game fixture with clocks and division.
- `npm run typecheck -w @premove/chess-core`: no errors.
- `npm run lint -w @premove/chess-core -w @premove/api-client`: no errors. (Review 5) Also `npx eslint .` inside `packages/chess-core/`: no errors. Removing a TSDoc comment from an export makes it fail (checked once by hand, then reverted).
- `npm run format:check -w @premove/chess-core`: clean.
- `npm run lint -w @premove/web` and `npm test -w @premove/web`: still pass.
- `uvx pre-commit run --all-files`: passes. The new `eslint-packages` hook runs.
- `wc -c packages/chess-core/fixtures/lichess-50.ndjson`: under 500,000 bytes.
- CI on the PR: all jobs green, including the docker job.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every export in `packages/chess-core/src`.
- `packages/chess-core/README.md`: purpose, entry points, how to test, how to refresh the fixture.
- `packages/chess-core/fixtures/README.md` (Review 4): public Lichess data, fetch date, query parameters, fields dropped, the PGN files. No names beyond Lichess usernames in the data. The Python port asserts the same summary.
- Package README notes that a missing eval after a mating move stays undefined. The "mate = 0" rule applies in Phase D.
- `packages/README.md`: list chess-core.
- `ARCHITECTURE.md`: add a `packages/chess-core/` row to the code map.
- `docs/reference/versions.md`: `chess.js` row now names `packages/chess-core/package.json`. Web keeps its copy until C4 removes the lab.
- `docs/reference/glossary.md`: add "ply" and "fixture" if missing.
- `CONTRIBUTING.md`: add the package test and lint commands to the command table.
- `docs/process/issues-log.md`: close the C1 row "`packages/api-client` has TSDoc, but no ESLint checks it".
- No ADR. The package location is already decided in phase-c-decisions.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Fixture user.
   - A: `thibault` (Lichess founder, public games, used in C2). B: your own Lichess account. C: both.
   - Recommendation: A. C2 already measured it, and it mixes analyzed and unanalyzed games. Your account can be a second fixture later.
2. Unsupported games (Chess960, From Position).
   - A: skip them with a reason. B: support a custom start FEN now.
   - Recommendation: A. The report trains standard chess. Skipping is visible in `skipped`, and C7 can say "3 games skipped".
3. Fixture size.
   - A: drop `best`, `variation` and `judgment` from `analysis` in the fetch script. B: keep the raw export and raise the hook limit.
   - Recommendation: A. The package computes its own judgments in C5. The 500 KB hook limit stays.
4. ESLint config for packages.
   - A: one shared `packages/eslint.config.mjs`. B: one config per package.
   - Recommendation: A. One set of rules, and each new package gets lint with no config file.

## Risks and things out of scope
- Risk: the 50-game fixture is over 500 KB even after step 5. Fallback: fetch 40 games and record it in the issues log. Done means still asks for 50, so I would stop and ask first.
- Risk: the fixture holds a real user's public games. They are public on Lichess. The fixture README names the source.
- Risk: the TSDoc rules now live in two configs (web and packages). C9 can merge them if they drift.
- Risk: `typescript-eslint` was a transitive dependency of `eslint-config-next`. It becomes a direct one, at the same 8.x version.
- Out of scope: time per move, phase tags, position selection, engine code, the lab page, the web app import of chess-core, the Python port.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `chess.js` 1.4.0 in `packages/chess-core` (BSD-2-Clause). Already in web. The package needs its own declaration.
- Dev dependencies in `packages/chess-core`: `vitest` ^5.0.5, `typescript` ^5, `@types/node` ^24, `prettier` ^3.9.10. All already in the repo through web.
- Dev dependencies in both packages: `eslint` ^9, `eslint-plugin-jsdoc` ^65.4.0, `eslint-config-prettier` ^10.1.8. Already in web.
- New direct dev dependency: `typescript-eslint` ^8.72.0 (MIT). It is already installed through `eslint-config-next`. The web config gets its TypeScript parser from Next. Packages have no Next config, so they need the parser directly.
- New service: none. New top-level folder: none (`packages/` exists).

## Review (Cowork, 2026-10-21)
Verdict: approve with changes.

Checked: the API is small and typed, and it stops at parsing (no tags, no position choice), so C4 and C5 own their parts. Skip-with-reason instead of throw is right for a report. The language-neutral `lichess-50.summary.json` is a good contract for the Phase D Python port. Copying the new package.json into `web/Dockerfile` avoids a broken `npm ci` in the image. The shared `packages/eslint.config.mjs` closes the C1 lint gap.

Required changes:
1. Step 10: "check against lichess.org by hand" is not something this session can do. Check index alignment against an independent source instead: for 5 fixture games, fetch `GET https://lichess.org/game/export/{id}?clocks=true&evals=true` (PGN, browser user agent). Compare the `[%clk]` and `[%eval]` comments on the first 3 and last 3 plies with `clockAfterCs` and `evalAfter`. Commit the 5 PGNs as small fixtures and turn the check into a test: "clocks and evals match the PGN export for 5 games". This proves the `clocks[i]` and `analysis[i]` mapping, which every later tag depends on.
2. Add edge-case tests for UCI conversion: castling both sides gives `e1g1`, `e1c1`, `e8g8`, `e8c8` (not the king-takes-rook form). A promotion gives `e7e8q`. An en passant capture gives the right squares.
3. Add one edge case for a game with no moves (aborted or instant resign). Decide and test it: either a parsed game with `moves: []`, or a skip with reason `no-moves`. Recommend the skip, since no later step can use it. Add the reason to `SkipReason`.
4. `fixtures/README.md`: state that the games are public Lichess data, the fetch date, the query parameters, and the fields dropped. Name no person beyond the Lichess usernames already in the data.
5. Done means: run `npm run lint -w @premove/chess-core` once from the repo root and once from `packages/chess-core/`, so the shared config and plugin resolution are both proven.

Decisions: accept all 4 as recommended (1 A, 2 A, 3 A, 4 A).

Notes:
- Lichess `analysis` has no entry for the mating move in some games. Keep `evalAfter` undefined there. The schema rule "a mating move stores mate = 0" is applied later, when results go into `move_analysis` (Phase D), not in this parser. Add one line to the package README so the Python port knows.
- Shrish's own account as a second fixture can come with C5, when a user with no Lichess analysis is useful for the time budget.
