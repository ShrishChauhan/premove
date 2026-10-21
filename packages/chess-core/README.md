# Chess core

## What it is

Chess logic as pure TypeScript functions, with no React and no browser APIs. Phase C runs it in the browser. Phase D ports it to Python, and the port must pass the same fixtures.

Session C3 adds the parser. Session C4 adds the list of moves to analyze. Session C5 adds the engine and clock tags. Session C5b adds the board tags. Report math (C6) comes later.

## Entry points

- `src/index.ts`: the public API.
- `parseGames(ndjson)`: parses a Lichess games export into `Game` objects. Lines it cannot use go into `skipped` with a reason.
- `parseGame(raw)`: parses one export line that is already JSON.
- `userColor(game, username)`: the side a user played.
- `analysisJobs(game, color)`: one `AnalysisJob` per user move from the middlegame (ply 20 when Lichess sends no division). Each job has the positions before and after the move. `lichess` holds the Lichess evals when both exist, and then the move needs no engine search.
- `errorClass(fenBefore, evalBefore, evalAfter)`: good, inaccuracy, mistake or blunder, from the drop in win chance.
- `phase(game, ply)`: opening, middlegame or endgame, from the Lichess division.
- `timeSpentCs`, `timeLeftCs`, `clockBucket`, `moveBudgetCs` in `src/clock.ts`: clock facts for one move. Undefined for games without clocks.
- `criticality(fenBefore, lines)`: critical, normal, flexible or forced, from the gap between the two best engine lines.
- `timeUse(game, ply, criticality)`: `rushed-critical`, `slow-flexible` or undefined.
- `center(fen)`: open, closed or mixed, from the pawns on the d and e files.
- `hangingPieces(fen, color)`, `hangsPiece(fenAfter)`, `missedCapture(fenBefore, playedUci, bestUci)`: the v1 motifs.
- `splitObvious(criticality, fenBefore, bestUci, previous)`: turns a critical position into `obvious` when the best move is easy to see.
- `moveFacts(game, job, analysis)`: every tag of one `AnalyzedMove` as `MoveFacts`. A missed mate grades at least mistake. Motifs count only on inaccuracies or worse. Lichess-eval moves have no criticality.
- `rate(count, total)` and `MIN_SAMPLE` in `src/report-rates.ts`: a share only when the sample has 20 positions or more. `criticalityRates(facts)`: the critical share, rushed critical and slow flexible rates.
- Each tag threshold is a named constant in `src/move-tags.ts`, `src/board-tags.ts` or `src/clock.ts`. `docs/how-to/add-a-tag.md` shows how to add a tag. `docs/reference/glossary.md` defines each tag value.
- `src/types.ts`: `Game`, `Move`, `Eval`, `Line`, `Player`, `SkipReason`.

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
