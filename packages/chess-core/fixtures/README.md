# Fixtures

Test inputs for `packages/chess-core`. The games are public Lichess data, fetched on 2026-10-21. Do not edit the real fixtures by hand.

| File | What it is |
|---|---|
| `lichess-50.ndjson` | The last 50 finished games of the Lichess user `thibault`, from the games export |
| `lichess-50.summary.json` | Per game: id, ply count, moves with a clock, moves with an eval, division. `packages/chess-core-py` reads this file too |
| `pgn/*.pgn` | 5 games from `lichess-50.ndjson` as PGN. The tests compare their `[%clk]` and `[%eval]` comments with the parsed clocks and evals |
| `edge-cases.ndjson` | Short games written by hand: missing fields, variants, mate evals, castling, promotion, en passant |
| `move-tags.json` | Tag cases with hand-checked expected values (C5). Each `note` shows the arithmetic. `packages/chess-core-py` reads this file too |
| `report-facts.json` | `moveFacts` cases (C6): missed mate, motifs only on errors, Lichess-eval moves without criticality, a Lichess-eval move with lines (C7a), clocks. Each `note` gives the hand check. `packages/chess-core-py` reads this file too |
| `golden-analyses.json` | Analyses of every `thibault` move in `lichess-50.ndjson` for the golden report (C6a). Lichess evals where the export has them, engine lines for the rest |
| `golden-report.json` | The expected `buildReport` output for `thibault` with a fixed self-rating. Checked by hand (see below) |
| `board-tags.json` | Board tag cases (C5b): center, hanging pieces, missed capture, obvious moves. Each `note` gives the hand check. `packages/chess-core-py` reads this file too |
| `concepts.json` | Concept detector cases (G5a): hand-built FENs, each with a `note` and the detectors it checks. `reach` holds square and file reach cases (G5f). `packages/chess-core-py` reads this file too |
| `structures.json` | Pawn structure cases (G5c): hand-built FENs with near misses, each with a `note` and the expected classes. `packages/chess-core-py` reads this file too |
| `slides.json` | Slow slide cases (c8): own-move win chances and drops with the expected slides. Each `note` gives the hand check. `packages/chess-core-py` reads this file too |
| `chesscom/games.json` | 12 synthetic games in the shape of a Chess.com monthly archive (CC2). See below |
| `chesscom/expected.json` | Per game: the parsed fields, SAN, UCI and clocks in cs, or the skip reason. `packages/chess-core-py` reads this file too |

## How `lichess-50.ndjson` was made
The query matches the report import: `max=50`, `clocks`, `evals`, `opening`, `division`, `accuracy` and `finished`, all `true`.

The script drops `best`, `variation` and `judgment` from each `analysis` entry. The package does not read them, and the file stays under the 500 KB commit limit.

To refresh it, run from `packages/chess-core/`:

```
node scripts/fetch-fixture.mjs thibault > fixtures/lichess-50.ndjson
```

Then refresh the PGN files and `lichess-50.summary.json`. The summary test prints the expected shape when it fails. Check the new summary by hand before you commit it.

## How the PGN files were made
Lichess redirects single-game PGN exports to its signup page after one anonymous request. Export several games at once:

```
curl -A "Mozilla/5.0" -H "Accept: application/x-chess-pgn" -X POST --data "id1,id2" "https://lichess.org/api/games/export/_ids?clocks=true&evals=true&literate=false"
```

Save each game as `pgn/<id>.pgn`. `.gitignore` ignores `*.pgn` except in this folder.

## How the `move-tags.json` lines were made
The real-position criticality cases use engine lines from the npm `stockfish` 19.0.1 package, file `stockfish-19-lite-single.js`, run in Node. Each search sends `ucinewgame`, `setoption name MultiPV value 2` and `go nodes 50000`, the full search of ADR 0011. Each case note gives the depth. Two runs gave the same lines.

The real-game clock cases read `lichess-50.ndjson`. Their notes compare the values with the `[%clk]` comments in `pgn/`.

## How the Chess.com fixtures were made
The games are synthetic, with made-up usernames. Real games name opponents, and fixtures stay in the repo.

The shape follows a real archive game, checked in the browser on 2026-12-05 (`docs/product/chesscom-design.md` section 2). A script wrote both files and checked every SAN with python-chess.

The cases cover tenths in `%clk`, increment, daily, promotion, a threefold repetition, a timeout, a draw by agreement, and the skips. In the repetition game the start position comes back twice, with a different clock each time. A parser that keys comments by position fails it.

## How the golden report was made
`src/golden-analyses.test.ts` writes `golden-analyses.json`. It follows `analyzeMove` in `web/lib/engine/pool.ts` at one pass of 50,000 nodes, with `stockfish` 19.0.1 lite single in Node. It sends `ucinewgame` before each search, so two runs give the same file. Run from `packages/chess-core/`:

```
GOLDEN_ANALYZE=1 npx vitest run golden-analyses
```

The golden tests the report math, not engine noise. Its lines come from a fresh hash per search. The pool's lines come from a warm hash (ADR 0012), so a browser run can differ by a few moves.

To rewrite `golden-report.json`, run `GOLDEN_WRITE=1 npx vitest run report-golden`. Check the new file by hand before you commit it.

Hand checks on the C6a file (1,402 positions in 46 games, 180 engine and 1,222 Lichess-eval moves):
- The 4 games with no positions end before ply 20.
- Center totals 990 + 231 + 181 and phase totals 696 + 706 both give 1,402. Errors by center (279) equal errors by phase (168 + 111).
- Clock totals 139 + 1,263 give 1,402. Errors under 30 s (20) equal the time-trouble leak moves.
- Play frequency: 15 play days over 22.9 days give 4.59 days per week, so "most days".
- The missed-mate leak has 3 moves with drops under 10, so its cost is 3 times 10.
- Only engine moves have a criticality, so the sharp area (10 positions) and rushed critical say "not enough data".
