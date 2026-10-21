# Chess core

## What it is

Chess logic as pure TypeScript functions, with no React and no browser APIs. Phase C runs it in the browser. Phase D ports it to Python, and the port must pass the same fixtures.

Session C3 adds the parser. Session C4 adds the list of moves to analyze. Tags (C5) and report math (C6) come later.

## Entry points

- `src/index.ts`: the public API.
- `parseGames(ndjson)`: parses a Lichess games export into `Game` objects. Lines it cannot use go into `skipped` with a reason.
- `parseGame(raw)`: parses one export line that is already JSON.
- `userColor(game, username)`: the side a user played.
- `analysisJobs(game, color)`: one `AnalysisJob` per user move from the middlegame (ply 20 when Lichess sends no division). Each job has the positions before and after the move. `lichess` holds the Lichess evals when both exist, and then the move needs no engine search.
- `src/types.ts`: `Game`, `Move`, `Eval`, `Player`, `SkipReason`.

## Rules the parser follows

- Only standard chess from the start position parses. Chess960 and From Position games are skipped.
- An illegal move skips the whole game. A game with no moves is skipped.
- `clocks[i]` in the export is the mover's clock after ply `i`, in centiseconds. A game that ends without mate has one more entry. The parser ignores it.
- `analysis[i]` is the eval after ply `i`. Lichess sends no eval after a mating move, so `evalAfter` stays undefined there. The schema rule "a mating move stores mate = 0" applies in Phase D, when results go into `move_analysis`.
- `division` passes through as Lichess sends it. A missing value stays undefined.

## How to test it

From the repo root:

```
npm test -w @premove/chess-core
npm run typecheck -w @premove/chess-core
npm run lint -w @premove/chess-core
npm run format:check -w @premove/chess-core
```

Lint rules for all packages are in `packages/eslint.config.mjs`.

## Where to read more

- `fixtures/README.md`: where the test data comes from and how to refresh it.
- `docs/product/phase-c-decisions.md`, "Where the chess logic lives".
