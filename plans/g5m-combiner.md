# Plan: G5m, explanation combiner PR 1 (finding model)

- Status: built 2026-12-14. Gate fail. Self-reviewed, build thread, no Cowork step.
- Source: `plans/research-c5-explanation-combiner.md`, PR 1 only. Branch `feat/explanation-combiner`.
- Question: is a concept finding meaningful on this board? Output p(meaningful) from the signals that each failed alone.

## Facts checked before the plan
- G5d (`ml/data/sts/label-audit-v1`): 60 correct findings of the four square and file kinds on 34 positions. 31 meaningful, 29 not, by Shrish's notes. 20 notes there are [Claude] notes Shrish accepted.
- The research plan counts 80 G5d claims. The other 20 are isolated and backward pawns. They have no not-meaningful label, so they only lift the AUC (G5j said so). PR 1 uses the four square and file kinds in both sources.
- Label round 2 (`ml/data/label-round-2`): 335 square and file findings on 49 positions. Claude's reading marks 164 meaningful and 171 not. Use scores sit in `labels.csv`.
- Shrish has not answered the round 2 sample. Every round 2 meaning label is Claude's.
- No labelled kind is a king route. King reach would be a constant, so it stays out.
- scikit-learn is not a dependency. numpy and lightgbm are.

## Build
1. Tests first: `ml/tests/test_finding_model.py`.
2. `ml/src/premove_ml/finding_model.py`:
   - Features per finding, 8 before the kind one-hot:
     - `use`: the G5j use score. `used`: use above 0.
     - `reach` and `safe_reach` of the side that gains, capped at 4 when no piece gets there.
     - `see_arrival`: the nearest piece by plain reach can stand on the last route square without losing material (G5i arrival test). For reach 0, its own square.
     - `pieces`: all pieces on the board. `phase`: pieces other than pawns and kings.
     - `center`: the G5j center rule.
     - Kind one-hot: outpost, open file and half-open file, hole as the base.
   - Logistic regression with L2 (lambda 1 on standardized features, intercept free), Newton steps in numpy.
   - Platt scaling inside each training fold, fit on inner grouped out-of-fold scores.
   - 5 folds grouped by position, seed 5. One position never splits across folds.
   - LightGBM challenger on the same folds: 4 leaves, 10 rows per leaf, rate 0.05, 200 rounds.
3. G5d use scores: the G5j use test on the 34 positions, depth 12, MultiPV 3, 2 engines. Lines cache in `ml/data/combiner-v1/g5d-lines.json` in the worktree. The engine is the main checkout's `node_modules` build, read only.
4. Output: `ml/data/combiner-v1/summary.json` and `rows.csv` (worktree, gitignored).

## Gate (fixed in the research plan, before any run)
- The model trains on both sources pooled. Out-of-fold p is scored on each source apart.
- Per source, all must hold:
  - Grouped AUC 0.80 or more.
  - At least 0.05 above piece count alone on the same rows.
  - Calibration slope between 0.8 and 1.2 (logistic fit of the label on logit p).
  - Brier score below the base-rate Brier. The base rate comes from the training folds.
  - At 90% recall of meaningful findings, it removes 40% or more of the not-meaningful ones.
- Verdict: pass needs every check on both sources.
- Leakage guard: Shrish's round 2 answers do not exist yet. So the audited set is G5d, labelled without engine lines. If the round 2 AUC beats the G5d AUC by 0.05 or more, the verdict reads G5d alone.
- Challenger: LightGBM replaces the logistic model only if its AUC is 0.03 higher on both sources.
- Devil's advocate (no gate): the combined AUC within 0.03 of the best single signal means the signals share a failure.
- No gate: models trained on one source only, scored on it.
- Fail: report each weight, keep concepts ungated, skip PR 2.

## Files
- `ml/src/premove_ml/finding_model.py`, `ml/tests/test_finding_model.py`.
- Docs: `ml/model-cards/concepts.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -m premove_ml.finding_model --audit <label-audit-v1> --round <label-round-2> --engine <stockfish-19-lite-single.js>`: prints the summary. About a minute.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- `uv run pytest ml/tests -q -p no:cacheprovider --basetemp <worktree tmp>`: all pass.

## Size
About 220 lines of code and 100 of tests. One PR.

## Self-review (docs/process/review-checklist.md)
1. Scope: PR 1 of the combiner plan only. No move model, no answer plan change. Pass.
2. Fixed decisions: offline Python. The engine stays the source of truth. No LLM at run time. Pass.
3. Dependencies: none. numpy and lightgbm are in `ml/pyproject.toml`. Pass.
4. License: own code. Stockfish runs as the product's separate build. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: the fit, folds, calibration slope, removal count, features and gate verdict have tests first. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: no move model hooks, no export. Pass.
10. Plain language: each feature is one sentence. The gate reads per source. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build. Training on Claude's round 2 labels teaches the model Claude's taste. The per-source report shows how far it carries to Shrish's G5d labels.

## Result (2026-12-14)
- Gate fail. Each source misses one check.
- G5d (Shrish): AUC 0.866. Piece count alone 0.818, so the margin is 0.048, under 0.05. Slope 1.188, Brier 0.204 against 0.255, 18 of 29 removed.
- Round 2 (Claude): AUC 0.831, piece count 0.655. Slope 1.311, over 1.2. Brier 0.169 against 0.252, 74 of 171 removed.
- No leak: round 2 AUC is 0.035 below G5d. LightGBM loses (0.823 and 0.871).
- Decision: concepts stay ungated. Combiner PR 2 does not start. Details: `ml/model-cards/concepts.md`, "Finding model (G5m)".

## Decisions for Shrish (after the build)
- Both misses are narrow. Option A (recommended): answer the round 2 sample first. Then rerun with his labels and a fresh gate, fixed before the run. Option B: close the combiner and state concepts as board facts only, as today.
