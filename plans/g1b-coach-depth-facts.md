# Plan: G1b, two-depth coach facts and the Lichess eval DB

- Status: done. Built and run on 2026-12-09. Gate passes at 2.6%.
- Session: G1b (Phase G). Second half of G1 in `plans/coach-verified-fact-graph-design-2026-12-09.md` section 10. G1a (#156) is merged.
- Branch: `feat/coach-depth-facts`
- Date: 2026-12-09

## Goal
- G0: 25 of 29 template errors were engine-depth types (best_move, move_quality, eval, line). Facts at 100,000 nodes disagreed with the 1,000,000-node verifier.
- Fix: state an engine fact only when two depths agree, else leave it out. The deep answer comes from the Lichess eval DB when it knows the position, else a 300,000-node search.
- Gate (fixed now): template arm on the frozen E7 test pairs (pairs v1) under 9.5% incorrect claims. Also report the eval DB hit rate by ply.

## Steps (in order, with file paths)
1. Tests first, `packages/chess-core-py/tests/test_coach_facts.py`, with two `DictOracle`s:
   - No `deep` oracle: the facts are unchanged (the API path).
   - Same answers at both depths: same facts as one depth.
   - Best moves differ: no `best` fact. Grades differ: no `quality` fact. Win chances 6 points apart: no `eval` fact. 4 points apart: the `eval` fact uses the deep value.
   - Replies share 2 plies: the `line` fact shows those 2. No shared first ply: no `line`, `material` or `theme` from the line.
   - Material gain differs between the lines: no `material` fact. Themes: only those on both lines.
   - Mate after the move at one depth only: no `mate` fact.
2. `packages/chess-core-py/src/premove_chess/coach_facts.py`: `facts(fen, move, oracle, deep=None)`. Engine facts come from a small `_view` per oracle (best eval, best line, after eval, reply). With `deep`, each engine fact needs agreement under `EVAL_AGREE = 5` win-chance points. Board facts (check, capture, hanging, pin, reasons) never need it.
3. Tests first, `ml/tests/test_cloud_eval.py`, with a fake fetch:
   - A 200 answer at depth 20 or more is used. Lower depth or a 404 falls back to the engine. A 429 waits and retries once.
   - Cache by EPD (FEN without move counters). A second ask makes no fetch.
   - Mate and cp answers are both read from White's view. The PV comes back as UCI moves.
   - Hit counts by ply bucket (0 to 19, 20 to 39, 40 to 59, 60 and up).
4. `ml/src/premove_ml/cloud_eval.py` (new): `CloudEvalOracle(fallback, cache_path, fetch)`. GET `https://lichess.org/api/cloud-eval?fen=...&multiPv=1`, one request at a time, 1 second apart, browser user agent (CLAUDE.md lesson). Cache in `ml/data/coach-eval/cache/cloud-eval.json`. Eval run only: the API still runs no engine and calls no Lichess.
5. `ml/src/premove_ml/coach_eval.py`:
   - `--deep-nodes` (default 300,000) and `--no-cloud`. Facts use the facts engine plus the deep oracle.
   - `--arms template` runs only the template arm, so no generation calls. `score` scores the arms present.
   - Manifest adds `deep_nodes`, `cloud` and the hit rate by ply bucket.
   - Tests first in `ml/tests/test_coach_eval.py`: template-only run and score, manifest fields.
6. Run: `coach_eval run --split test --pairs v1 --arms template` at 100,000 facts nodes, 300,000 deep and 1,000,000 verify. Judge calls only, about 130,000 tokens of the 200,000 daily cap. Then `coach_eval score`.
7. Docs, checks, handoff, diff review, PR, merge with tools/merge-pr.ps1.

## Files to create or change
- New: `cloud_eval.py`, `test_cloud_eval.py`, this plan.
- Change: `coach_facts.py`, `test_coach_facts.py`, `coach_eval.py`, `test_coach_eval.py`.
- Docs: `ml/model-cards/coach-eval.md` (G1b result, gate, hit rate), `docs/product/design-notes.md`, `docs/process/issues-log.md` if the run shows a problem, HANDOFF.md, session log.

## Done means (each check has a command and its expected result)
- `uv run --package premove-chess pytest packages/chess-core-py -q -p no:cacheprovider`: all pass.
- `uv run --package premove-ml pytest ml/tests -q -p no:cacheprovider`: all pass.
- API coach tests pass unchanged (`api/tests/test_coach_facts_input.py`, `test_coach_gateway.py`).
- ruff and mypy clean.
- The run's score shows the template arm under 9.5% on pairs v1, or the card records the fail.

## Size
- About 300 changed lines of code plus tests.

## Dependencies
- None. Lichess cloud eval is a public API on the stdlib `urllib`. Its data is CC0.

## Not in G1b
- A second browser search for the product facts. The browser engine pool gains it in G2c, with the probes. Until then the API uses one depth, as today.
- Tablebase (G2b). Relations in TS (G2a).

## Self-review (docs/process/review-checklist.md)
1. Scope: the G1 row minus the G1a part. Pass.
2. Fixed decisions: the engine is the source. The API runs no engine. Pass.
3. Dependencies: none. Pass.
4. License: Lichess eval data is CC0. No lila code. Pass.
5. Security: no secret, no endpoint. The cloud eval request holds only a FEN. Pass.
6. Tests: named and first. Pass.
7. Done means: commands listed. Pass.
8. Size: about 300 lines. Pass.
9. No speculative code: `deep` is optional only because the API has no second depth yet. Pass.
10. Plain language: agreement rules are one line each. Pass.
11. Docs: listed. Pass.
