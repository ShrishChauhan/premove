# Fixtures

Test inputs for `packages/chess-core`. The games are public Lichess data, fetched on 2026-10-21. Do not edit the real fixtures by hand.

| File | What it is |
|---|---|
| `lichess-50.ndjson` | The last 50 finished games of the Lichess user `thibault`, from the games export |
| `lichess-50.summary.json` | Per game: id, ply count, moves with a clock, moves with an eval, division. The Phase D Python port must produce the same summary |
| `pgn/*.pgn` | 5 games from `lichess-50.ndjson` as PGN. The tests compare their `[%clk]` and `[%eval]` comments with the parsed clocks and evals |
| `edge-cases.ndjson` | Short games written by hand: missing fields, variants, mate evals, castling, promotion, en passant |
| `move-tags.json` | Tag cases with hand-checked expected values (C5). Each `note` shows the arithmetic. The Phase D Python port must pass the same cases |
| `report-facts.json` | `moveFacts` cases (C6): missed mate, motifs only on errors, Lichess-eval moves without criticality, clocks. Each `note` gives the hand check. The Phase D Python port must pass the same cases |
| `board-tags.json` | Board tag cases (C5b): center, hanging pieces, missed capture, obvious moves. Each `note` gives the hand check. The Phase D Python port must pass the same cases |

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
