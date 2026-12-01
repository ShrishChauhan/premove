# Chess core for Python

## What it is

A Python port of `packages/chess-core`, import name `premove_chess`. The server uses it for the Phase D planner, the transfer check and the recap. The browser keeps the TypeScript package.

Both ports read the same fixtures in `packages/chess-core/fixtures/`. A tag change edits both ports in the same PR.

The port uses python-chess (GPL-3.0). It runs on the server only and never ships to the browser.

## Entry points

- `src/premove_chess/__init__.py`: the public API.
- Each module mirrors one TypeScript file. Compare a rule side by side.

| Python module | TypeScript file | Functions |
|---|---|---|
| `types.py` | `types.ts` | `Game`, `Move`, `Cp`, `Mate`, `Line`, `Player`, `SkippedGame` |
| `parse.py` | `parse.ts` | `parse_games`, `parse_game` |
| `players.py` | `players.ts` | `user_color` |
| `win_chance.py` | `win-chance.ts` | `win_chance`, `mover_drop`, `side_to_move` |
| `clock.py` | `clock.ts` | `time_left_cs`, `time_spent_cs`, `clock_bucket`, `move_budget_cs` |
| `analysis_jobs.py` | `analysis-jobs.ts` | `analysis_jobs` |
| `move_tags.py` | `move-tags.ts` | `error_class`, `phase`, `criticality`, `time_use` |
| `board_tags.py` | `board-tags.ts` | `center`, `hanging_pieces`, `hangs_piece`, `missed_capture`, `split_obvious` |
| `report_facts.py` | `report-facts.ts` | `move_facts` |

Three modules have no TypeScript twin. They live here so `ml/` and the API can share them. The eval then measures the code the product runs.

| Python module | Functions |
|---|---|
| `themes.py` | `tag_line`, `tag_puzzle`, `puzzle_start` |
| `coach_facts.py` | `facts`, `template_text`, `EngineOracle`, `DictOracle` |
| `coach_check.py` | `GROUNDED_PROMPT`, `split_sentences`, `claim_check` |

The report cards stay in TypeScript. Port `rate` and `MIN_SAMPLE` when a server job needs them.

## Port rules

- Names go to snake case: `fenBefore` becomes `fen_before`. Constants keep their names in upper snake case.
- Tag values keep the same strings, for example `rushed-critical` and `30-120s`. The database stores them, so both ports must write the same text.
- Types are frozen dataclasses. TypeScript `undefined` becomes `None`.
- `Eval` is `Cp | Mate`, the same as `{ kind: "cp", cp }` and `{ kind: "mate", mate }`.
- Index trap: TypeScript `moves[-1]` is undefined, but Python `moves[-1]` is the last move. Check `ply >= 1` before every `moves[ply - 1]` read. Check the length before every `moves[ply + 1]` read.
- Rounding trap: JavaScript `Math.round` rounds halves up. Python `round` rounds halves to even. Port it with a helper and a test, like `js_round` in `tests/fixture_data.py`.
- Modulo trap: JavaScript `%` keeps the sign of the dividend. Python `%` and `//` follow the divisor. Port them on negatives with a helper and a test.
- `AnalyzedMove` has no `pass` field. `pass` is a Python keyword. Name it `pass_` when a caller needs it.

## How to test it

From the repo root:

```
uv run pytest packages/chess-core-py/tests -q
uv run mypy packages/chess-core-py/src packages/chess-core-py/tests
```

The CI job `chess-core-py` runs both. It runs when the package, the fixtures or the Python lock files change.

`tests/test_fixture_coverage.py` fails when a fixture case has no Python test. Add the case to the matching Python test before you merge.

## Where to read more

- `packages/chess-core/README.md`: the rules each function follows.
- `packages/chess-core/fixtures/README.md`: where the test data comes from.
- `docs/product/phase-d-decisions.md`, "Python tags".
