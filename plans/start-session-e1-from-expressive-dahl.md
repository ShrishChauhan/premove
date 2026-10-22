# Plan: Session E1, rule-based theme tagger, evaluation harness and puzzle table

- Status: done (review changes 1 to 7 applied, decisions 1 to 3 as recommended, PRs #33 and #34)
- Session: E1 (docs/product/phase-e-decisions.md, session plan table)
- Task: rule-based theme tagger with python-chess for 10 themes. Evaluation harness with per-theme precision, recall and F1 on the validation split. Puzzle table export for D4. Tests first
- Branch: `feat/theme-rules` (part 1), `feat/theme-rules-eval` stacked on it (part 2, see Decision 1)
- Date: 2026-10-22

## Context
- E0 is merged (#32, a4394ae). `ml/data/puzzles/puzzles.parquet` and `manifest.json` exist on the laptop. Split rule v1 is frozen.
- Phase E decision 2 is accepted: python-chess (GPL-3.0) in `ml/` only. Nothing in `ml/` ships to users.
- E1 gives two things. The rules are the baseline that E2 (LightGBM) must beat. The puzzle table is an input for D4.
- Lichess puzzle format: `FEN` is the position before the opponent's last move. `Moves[0]` is that move. The rest is the solution. The solver is the side to move after `Moves[0]`.
- Our rules are written from the theme descriptions on lichess.org/training/themes. We do not copy or read the lichess-puzzler tagger (`cook.py`, AGPL). CLAUDE.md forbids copying Lichess code.

## Goal
- `premove_ml.themes.tag_line(board, line)` returns the themes of a line from a position. `tag_puzzle(fen, moves)` applies `Moves[0]` first. The product later calls `tag_line` with the engine's best line.
- `uv run --package premove-ml python -m premove_ml.theme_eval` scores the rules on the validation split. It prints a per-theme table, writes a JSON report and logs one MLflow run.
- `uv run --package premove-ml python -m premove_ml.puzzle_table` writes `ml/data/puzzles/puzzle_table.parquet` (id, FEN, moves, rating, themes).
- `ml/model-cards/theme-classifier.md` (draft) holds the rules F1 table on validation.

## The 10 rules (v1, in plain language)
Names are the Lichess theme names. "Line" means the solution moves. "Solver move" means a move by the solver. Piece values follow `PIECE_VALUES` in `packages/chess-core/src/board-tags.ts`.
1. `mateIn1`: the line ends in checkmate after 1 solver move.
2. `mateIn2`: the line ends in checkmate after 2 solver moves.
3. `backRankMate`: the line ends in checkmate. The king stands on its first rank. The checker is a rook or queen on that rank. Every square in front of the king holds the king's own piece (tuned in the dev loop, was "at least one").
4. `doubleCheck`: a solver move gives check with two pieces (`len(board.checkers()) >= 2`).
5. `discoveredAttack`: a solver move uncovers a solver slider that now checks, or attacks a piece the solver later takes. The moved piece's from-square lies between the slider and the target (`chess.between`). (Tuned, was "king, queen, rook or undefended piece".)
6. `fork`: after a solver move, the moved piece attacks two or more targets. A target is the king, a piece worth more than the mover, or an undefended piece. The solver later captures one of them that is not the king (tuned, mate alone no longer counts).
7. `pin`: after a solver move, an enemy piece is pinned to its king (`board.is_pinned`). The solver later captures that piece. Pins to the queen are out of scope for v1.
8. `skewer`: a solver slider attacks the king, queen or rook. The opponent moves that piece away. The same slider then captures a cheaper piece behind it on the same line.
9. `hangingPiece`: the first solver move captures a piece that is hanging in the puzzle position. Hanging means attacked, and undefended or attacked by a cheaper piece (same rule as `hangingPieces` in `board-tags.ts`).
10. `trappedPiece`: after a solver move that gives no check, an enemy knight, bishop, rook or queen hangs that did not hang before. It is not pinned, has at least one legal move and no safe square. The solver later captures it (tuned).

`RULES_VERSION = "v1"`. Each rule is one small function. A rule change bumps the version. Tuning a rule after a full run bumps it to `v2` (review 7).

Board convention (review 1): every rule runs on the position after `Moves[0]`, with the solver to move. `hangingPiece` means hanging in that position, not in the raw `FEN`. The `themes.py` module docstring says so, and one test checks it.

## Steps (in order, with file paths)

### Part 1: `feat/theme-rules` (dependency, tagger, rule tests)
1. `git switch -c feat/theme-rules` from main.
2. `uv add --package premove-ml chess` (python-chess, PyPI name `chess`). Check `uv tree --package premove-api` and `uv tree --package premove-workers` show no `chess`. The Dockerfiles need no change.
3. Tests first: `ml/tests/test_themes.py` (see Tests). Run them and see them fail.
4. `ml/src/premove_ml/themes.py`: `Theme` (Literal of the 10 names), `THEMES`, `RULES_VERSION`, `PIECE_VALUES`, `_hanging_pieces(board, color)`, one `_is_<theme>` function per rule, `tag_line(board, line) -> frozenset[Theme]`, `tag_puzzle(fen, moves) -> frozenset[Theme]`. Illegal moves raise `ValueError` with the puzzle-free message "illegal move at ply N".
5. Run tests until green. `uv run mypy ml/src ml/tests`, `uv run ruff check .`, `uv run ruff format --check .`.
6. Docs for part 1 (see Docs). Commit, push, open PR 1, confirm CI is green.

### Part 2: `feat/theme-rules-eval` (harness, export, card)
7. `git switch -c feat/theme-rules-eval` from `feat/theme-rules`.
8. Tests first: `ml/tests/test_theme_eval.py`, `ml/tests/test_puzzle_table.py`. Run them and see them fail.
9. `ml/src/premove_ml/theme_eval.py`:
   - `Counts` dataclass (tp, fp, fn) with `precision`, `recall`, `f1` (0 when undefined).
   - `score(pairs: Iterable[tuple[set[str], frozenset[Theme]]]) -> dict[Theme, Counts]`. Truth is the Lichess `Themes` string split on spaces, kept to the 10 themes.
   - `macro_f1` and `micro_f1`.
   - `evaluate(parquet, split, limit)`: DuckDB reads `PuzzleId, FEN, Moves, Themes` for one split, in batches of 10,000 (`fetchmany`). With `--limit N` it takes the first N by `md5(PuzzleId)`, so the sample is fixed. Every puzzle in the split counts, also those with none of the 10 themes, so precision is real.
   - `main()`: args `--split` (default validation), `--limit`, `--misses N` (default 0), `--data-dir`, `--mlruns-dir`. Writes `ml/data/eval/theme-rules-<split>.json`. Logs MLflow experiment `theme-rules`: params (rules version, git commit, split rule, split, limit, data sha256 from `manifest.json`), metrics (per-theme precision, recall, F1, support, macro and micro F1, rows, seconds). Prints a Markdown table of counts only. Never prints a row.
   - Progress (review 4): one line every 50,000 puzzles with count done, elapsed seconds and estimated time left.
   - Misses (review 5): with `--misses N`, up to N PuzzleIds per theme for false positives and false negatives go to `ml/data/eval/theme-rules-misses.json`. Ids only. Claude Code never opens that file. The script prints per-theme miss counts only.
   - Overlap (review 6): the JSON report holds a predicted-vs-true theme co-occurrence count matrix.
   - The JSON report carries `RULES_VERSION` and the git commit (review 7).
10. `ml/src/premove_ml/puzzle_table.py`: `export(parquet, out)` with one DuckDB `COPY`. Columns `puzzle_id VARCHAR, fen VARCHAR, moves VARCHAR, rating INTEGER, rating_deviation INTEGER, popularity INTEGER, nb_plays INTEGER, themes VARCHAR[], opening_tags VARCHAR[]` (`string_split` on spaces, empty tags give an empty list) (review 2). All rows, all splits. Writes `<out>.part`, then renames. `main()` prints the row count and checks it equals the source count.
11. Run tests until green. mypy and ruff as in step 5.
12. Real runs on the laptop. While tuning rules, run `theme_eval --limit 20000` (review 3). Then `python -m premove_ml.puzzle_table`, then one full `python -m premove_ml.theme_eval --misses 20`. Record both run times in the PR body.
13. `ml/model-cards/theme-classifier.md` from `TEMPLATE.md`: status draft. Baseline section with the rules F1 table on validation, `RULES_VERSION`, the reproduce command, git commit and MLflow run id. Test-split rows say "E2". The test split stays unread in E1.
14. Docs for part 2. Push, open PR 2 (base `feat/theme-rules`), confirm CI is green.
15. Run /handoff on `feat/theme-rules-eval`. HANDOFF.md gives the stacked merge order from C7a: merge PR 1 with `gh pr merge <n> --squash` (no `--delete-branch`), retarget PR 2 to main, merge main into part 2, wait for green CI, merge PR 2.

## Files to create or change
- Part 1: `ml/pyproject.toml`, `uv.lock`, `ml/src/premove_ml/themes.py`, `ml/tests/test_themes.py`. Docs below.
- Part 2: `ml/src/premove_ml/theme_eval.py`, `ml/src/premove_ml/puzzle_table.py`, `ml/tests/test_theme_eval.py`, `ml/tests/test_puzzle_table.py`, `ml/model-cards/theme-classifier.md`. Docs below.
- Size estimate, hand-written, without `uv.lock`: part 1 about 390 lines (rules 210, tests 180). Part 2 about 380 lines (code 170, tests 130, card and docs 80).

## Tests (written first for chess logic)
- `test_themes.py`, all positions hand-built and synthetic. No real puzzle rows. Every FEN has both kings.
  - Per rule: at least one case that has the theme and one near miss that lacks it. Examples: knight fork of king and rook (has `fork`) and a knight attacking two defended pawns (no `fork`). Rook mate on the back rank behind pawns (has `backRankMate`, `mateIn1`) and a queen mate in the middle of the board (no `backRankMate`). Skewer of king and rook by a bishop, and the same line with the rook defended by a pawn and not taken.
  - `mateIn1` and `mateIn2` never both on one line.
  - `tag_puzzle` applies `Moves[0]` before tagging: the same line passed with and without the setup move gives the same result.
  - Board convention (review 1): a piece hanging in the raw `FEN` but defended after `Moves[0]` gives no `hangingPiece`, and the reverse case does.
  - An illegal move raises `ValueError` and the message holds no FEN.
  - A quiet line with no tactic returns an empty set.
- `test_theme_eval.py`:
  - `Counts` math: hand counts give the expected precision, recall, F1. Zero support gives 0, not a crash.
  - `score` ignores themes outside the 10 and counts puzzles with no themes as true negatives.
  - `evaluate` on a small Parquet built with the E0 `puzzle_zst` fixture and `build`: counts match by hand. `--limit` gives the same sample twice.
  - `main` on the fixture writes the JSON report (with rules version, commit and overlap counts) and one MLflow run in a temp store.
  - `--misses 2` writes at most 2 ids per theme and kind, ids only.
  - Progress lines appear at the set interval (interval passed as a parameter in the test).
- `test_puzzle_table.py`: the export has the 9 columns and types, all rows, and `themes` and `opening_tags` as lists.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q --tb=short`: all pass (17 old tests plus the new ones).
- `uv run mypy ml/src ml/tests`: no errors.
- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- `uv tree --package premove-api` and `uv tree --package premove-workers`: no `chess`.
- `pre-commit run --all-files`: all hooks pass.
- `uv run --package premove-ml python -m premove_ml.puzzle_table`: prints 6,157,341 rows.
- `uv run --package premove-ml python -m premove_ml.theme_eval`: prints a 10-row table plus macro and micro F1 on 616,750 validation puzzles. One run in MLflow experiment `theme-rules`.
- `ml/model-cards/theme-classifier.md` holds that table with its git commit and run id.
- CI green on both PRs.

## Docs (what this change updates)
- Part 1: docstrings on every public function and on each rule. `docs/product/phase-e-decisions.md`: decision 2 marked accepted (Oct 22). `docs/product/design-notes.md`: one dated line for decision 2. `docs/reference/glossary.md`: "theme tagger", "solver". `ARCHITECTURE.md`: `themes.py` in the ml map.
- Part 2: `ml/README.md`: "Score the theme rules" and "Export the puzzle table" sections, with the puzzle FEN convention. `ml/README.md` layout table gains `data/eval/`. Glossary: "puzzle table". `ARCHITECTURE.md`: the two new modules. `docs/product/phase-e-decisions.md`: E1 done line. Session log as /handoff does it.
- No ADR. ADR 0002 already names python-chess. Decision 2 only confirms it for `ml/`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Split. A: two stacked PRs (part 1 tagger, part 2 harness, export and card). B: one PR of about 770 lines. Recommend A. Each part stays under 400 lines, and the rules get a focused review.
2. Evaluation size. A: the full validation split (616,750 puzzles). Estimate 15 to 40 minutes on the 2-core laptop. B: a fixed 100,000 sample. Recommend A for the card. If a run passes 60 minutes, fall back to B and say so in the card.
3. Puzzle table form. A: all puzzles, Lichess FEN convention (before the setup move), Lichess themes. B: filter now (for example RatingDeviation under 100) and store the position after the setup move. Recommend A. D4 picks its own filters, and E1 builds nothing D4 has not asked for.

## Risks and things out of scope
- Rules will miss many cases. That is fine: they are a baseline, not a target. No F1 gate in E1.
- The `hangingPiece` helper copies the logic of `hangingPieces` in chess-core. D0 builds `premove_chess` and replaces it. A comment in `themes.py` says so.
- Lichess tags describe the whole solution, and some tags depend on the puzzle generator's view. Some false positives are label noise. The card's Limits section says so.
- Runtime: python-chess is pure Python. If the full run is too slow, Decision 2 B applies. No multiprocessing in v1.
- Out of scope: the test split (E2), LightGBM features (E2), pins to the queen, mates longer than 2, loading the puzzle table into Postgres (D4), any API or web change.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `chess` (python-chess) in `ml/pyproject.toml` only. Reason: legal moves, attacks, pins and checkmate for the rules. License GPL-3.0. It runs on the laptop, Kaggle and the server, never in the web bundle (Phase E decision 2, accepted). DuckDB and the standard library have no chess logic. chess.js is TypeScript and cannot run in `ml/`.
- No new service. No new top-level folder. `ml/data/eval/` is under the gitignored `ml/data/`.

## Review (Cowork, 2026-10-22)

Verdict: approved with changes. The rules are plain, small and testable. Writing them from the theme descriptions, without reading `cook.py`, is the right call. Every puzzle counts in the score, so the precision numbers are real. The test split stays unread.

### Required changes
1. Board convention, stated once. Each rule runs on the position after `Moves[0]`, with the solver to move. `hangingPiece` means hanging in that position, not in the raw `FEN`. Put this in the `themes.py` module docstring and in one test.
2. Puzzle table columns. Decision 3 says D4 picks its own filters, so D4 needs the columns to filter on. Add `rating_deviation INTEGER`, `popularity INTEGER` and `nb_plays INTEGER`. Keep `opening_tags VARCHAR[]` too, since D4 may match puzzles to the user's openings. Still all rows, still the Lichess FEN convention.
3. Dev loop on a sample. While building the rules, run `theme_eval --limit 20000`. Run the full validation split once, at the end, for the card. Record both times in the PR body.
4. Progress output. `theme_eval` prints one line every 50,000 puzzles: count done, elapsed seconds, estimated time left. Counts only. This tells Shrish early if Decision 2 needs fallback B.
5. Error analysis without reading rows. The project rule forbids printing puzzle rows. Add `--misses N` (default 0): write up to N PuzzleIds per theme for false positives and false negatives to `ml/data/eval/theme-rules-misses.json`. Ids only. Claude Code does not open that file. Shrish can open any id at `https://lichess.org/training/<id>` to see why a rule missed. Print only the per-theme counts.
6. Overlap counts. The JSON report also holds a co-occurrence count for predicted vs true themes (for example predicted `fork`, true `pin`). Counts only. E2 uses it to pick features.
7. Rule version in outputs. The JSON report, the MLflow params and the card all carry `RULES_VERSION` and the git commit. Tuning a rule after a full run bumps the version to `v2`.

### Decisions (all accepted as recommended)
1. Two stacked PRs. Use the stacked merge order from C7a.
2. The full validation split for the card, with the 60 minute fallback to a fixed 100,000 sample.
3. All puzzles, the Lichess FEN convention, Lichess themes, with the extra columns from required change 2.

### Notes, no action
- Some false positives will be label noise. Lichess tags describe the whole solution as its generator saw it. The card's Limits section says so, as planned.
- The rules are tuned while looking at validation scores. That is fine for a baseline, because E2 reports the final numbers on the frozen test split.
