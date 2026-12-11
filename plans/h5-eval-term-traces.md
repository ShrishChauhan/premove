# Plan: H5, Stockfish eval term traces as weak concept labels

- Status: done 2026-12-12. Kaggle run finished. Gate passed, recorded in the card.
- Session: H5 (Phase H), stream B worktree.
- Branch: `feat/eval-term-traces`
- Date: 2026-12-11

## Goal
- Stockfish 11 to 15 keep a hand-written classical eval. Its `eval` command prints one row per term: pawns, mobility, king safety, threats, passed pawns, space and more.
- H5 checks which terms move when a player makes a positional mistake, per rating band. Terms that move often can serve as weak concept labels.
- Done means: a weak-label card with term rates per band, a gate outcome and a decision. G5d later checks agreement against it.

## Definitions (fixed before the run)
- Mistake: the mover's move lost 10 or more win-chance points by the Lichess evals (`MISTAKE_DROP`, the E4 and E6 rule).
- Control: a move that lost under 2 points, from other games of the same sample.
- Short line: 6 plies of the engine's principal variation, extended while the next move is a capture.
- Positional mistake: neither the best line (best move, then its PV) nor the played line (played move, then the reply PV) changes the material balance. Material counts P 1, N 3, B 3, R 5, Q 9.
- Term value: the trace's Total column (White minus Black), MG and EG, in centipawns. It is blended with our own phase: non-pawn material over 62, capped at 1. The phase comes from the position before the move, so a delta reflects the term only.
- Delta: the blended term after the move minus before, from the mover's view. A term "moves against the mover" when its delta is -25 cp or lower.
- Gap: the term after the played move minus after the engine best, from the mover's view. Both positions have the opponent to move.
- Change after the sample run (n = 5 per band, before any full result): the delta mixes in the side-to-move flip. Threats and king safety rose by 30 cp on average across positional mistakes, since any move creates threats. The gap compares two positions with the same side to move. So the gap is the main measure and the gate reads it. The delta stays in the report, as the brief asked.

## Data
- Dump positions v2, 2026-11, rapid (CC0). v1 holds only players rated 1600 or more. v2 has an 800 floor, so it covers the 1200 band.
- Bands by mover rating: 1200 to 1299, 1600 to 1699, 2000 to 2099. 3,400 mistakes per band (10,200), 1,000 controls per band.
- Ply 10 or later. Lichess eval before within 300 cp and no mate, so the classical eval does not take its lazy exit. Neither position is in check, since the trace prints no table in check. One row per game per kind, md5 order, from a fixed 1 in 50 game sample.
- The laptop writes one small file, `h5-positions.parquet`, with DuckDB. `kaggle_run data --job traces` uploads it as the private dataset `premove-eval-traces-v1`.

## Versions: 11 and 15, not all five
- Both share the same term rows. 12 renamed Initiative to Winnable. 12 to 14 are retunes between the two ends.
- 11 is the last purely classical release. 15 is the last with a classical eval.
- If 11 and 15 agree on which terms move, the middle versions add nothing. If they disagree, a later run can add 13.

## Engines (GPL kept on Kaggle)
- The kernel clones `official-stockfish/Stockfish` at tags `sf_11` and `sf_15` into `/tmp` and builds with `make build ARCH=x86-64-modern`. Nothing lands in `/kaggle/working`, so `fetch` never downloads a binary.
- Each binary runs as a separate process. The module sends `position fen` and `eval` and parses the text. No Stockfish code is copied. Trace formats come from each tag's `evaluate.cpp`.
- 15 gets `setoption name Use NNUE value false`. Its classical table prints either way. The option makes its final line classical too.
- Short lines use the Kaggle image's Debian Stockfish (`apt`), 1 thread, 100,000 nodes. The sample searched at about 1.3 s per 200,000 nodes, so the full run halves them.

## Method (`ml/src/premove_ml/eval_traces.py`, new)
1. `parse_trace`: text to `{term: (white, black, total)}`, each a (MG, EG) pair in cp. Handles both table layouts, `----` cells and the in-check line.
2. `short_line_end`, `material`, `is_positional`: the material rule above.
3. `deltas`: blended mover-view deltas per term.
4. Per version, kind (mistake or control), band and term: n, the against rate, the moved rate (either sign), the mean delta and the mean gap. Lift: the against rate on positional mistakes over the rate on quiet controls.
5. Detector check (G5a, cheap): a rise in the mover's isolated, doubled and backward pawns, against the pawns term. A fall in the mover's passed pawn edge, against the passed term.
6. A trace with all mobility cells at zero counts as a lazy exit and drops the row for that version. The report counts drops.
7. Output: `eval-traces-v1/report.json`, `rows.parquet` (no names, no player ids), `manifest.json`. `fetch` logs one MLflow run in `eval-traces`.

## Gate (set before the run)
- Weak labels usable: for both versions, at least 3 terms other than Material and Imbalance have a gap of -25 cp or lower in 10% or more of positional mistakes, in every band.
- The card also reports lift. Lift is the gap rate on positional mistakes over the gap rate on quiet controls. A term with lift under 1.5 moves on good moves too, so the card marks it a weak label at best.

## Kaggle job
- New job `traces` in `kaggle_run`: kernel `premove-eval-traces`, 4 workers, `apt` stockfish, args `--engine /usr/games/stockfish --build-dir /tmp/sf`.
- `data --job traces` stages the one input file.
- Sample run with `--limit 20`, then the full run. Expected time: about 13,000 rows times 2 searches at 100,000 nodes, near 75 minutes on 4 cores.

## Steps (tests first)
1. `ml/tests/test_eval_traces.py`, with hand-written trace fixtures in both formats:
   - `parse_trace` reads an 11 table and a 15 table, `----` cells, negative numbers, and returns None in check.
   - `blend` and `phase` on start and bare-king positions.
   - `deltas` flips sign for Black.
   - `short_line_end` extends through captures. `is_positional` is False when a line wins a piece, True on a quiet line and on an even trade.
   - `term_rates` and `gate` on synthetic rows.
   - `TraceEngine` against a fake engine script that prints a fixture.
   - `run` end to end with a fake trace engine and a fake search engine.
2. The module and CLI: `--build` on the laptop, the run with `--out-dir`, `--workers`, `--limit`, `--commit`, `--no-mlflow`, `--engine`, `--build-dir`, `--sf`.
3. `kaggle_run`: the `traces` job and `data --job traces`. Tests in `test_kaggle_run.py`.
4. Build inputs, upload, Kaggle sample run, full run, fetch.
5. Card `ml/model-cards/eval-traces.md`.

## Size
- About 380 lines of module, 220 of tests, 40 in `kaggle_run` and its tests. Card and docs extra. Close to the limit, one PR.

## Dependencies
- None. Stockfish 11 and 15 are built inside the Kaggle kernel only and never shipped or committed. No new Python package.

## Docs
- New card `ml/model-cards/eval-traces.md`. One line in `docs/product/design-notes.md` and `docs/process/session-log.md`. `ml/README.md` gains the traces job in its job list if it has one.

## Not in scope
- STS: it stays an internal test set for G5d. No STS positions here.
- Product use of the labels. Versions 12 to 14.

## Self-review (docs/process/review-checklist.md)
1. Scope: H5 only. G5d is not built. Pass.
2. Fixed decisions: the engine stays the source of truth. No product change. Pass.
3. Dependencies: none new. Pass.
4. License: the GPL binary runs on Kaggle as a separate process. No code copied. Nothing shipped. Pass.
5. Security: no secrets, no endpoints. The Kaggle token stays with the CLI. Pass.
6. Tests: named above, chess logic first. Pass.
7. Done means: ruff, mypy and pytest commands with zero errors. Kaggle run complete and logged. Pass.
8. Size: near 400 lines of code. Pass, watch it.
9. No speculative code: two versions only. No option for other versions beyond `--sf`. Pass.
10. Plain language: definitions above. Pass.
11. Docs: named above. Pass.

## Cowork Review
- Build thread workflow: self-reviewed above, no Cowork step.
