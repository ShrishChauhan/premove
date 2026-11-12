# Plan: Session E8, ML serving

- Status: in progress
- Session: E8 (docs/product/phase-e-decisions.md, row E8)
- Task: decide what to serve for themes, blunder risk and think time. Export the served LightGBM models to ONNX. Measure size, load time, speed and parity. Record the choice in an ADR.
- Branch: feat/ml-serving
- Date: 2026-11-12

## Context (handoff summary)
- E6 finished. PRs #60 and #61 are merged (main is at 8df0f06). No failing tests. 240 ml tests pass.
- E7 (coach eval) has not run. Shrish starts E8 first. Decision 3 (free LLM tier first) gets recorded now so E7 can start later.
- Three LightGBM models exist in `ml/data/models/`: theme-lgbm-v1 (7 boosters, 7.7 MB text), blunder-lgbm-v1 (2.3 MB, two boosters), think-lgbm-v1 (6.5 MB).
- Open problem: on 100 user positions, rules and LightGBM tie for themes. LightGBM raises fewer false alarms (7 vs 12 per 100 quiet rows) but misses 2 of 4 hanging pieces.
- Key fact for "where it runs": every model needs the 33 or 53 board features from `premove_ml.features`. That code is Python (python-chess) only. No TypeScript twin exists.

## Goal
- Pick the served method for each of the three models, with reasons from the cards.
- Export the served LightGBM boosters to ONNX. Prove ONNX output matches LightGBM on validation rows.
- Measure file size, load time and inference time on the laptop with onnxruntime (Python).
- ADR 0014 records where the models run: on the server (worker), rules as the theme fallback.
- Product integration (worker code, API, feature port) is out of scope. A later session does it.

## What to serve (proposed, see Decisions)
- Themes: a combination. LightGBM for 6 pattern themes. Rules for hangingPiece and the 3 definitional themes (mateIn1, mateIn2, doubleCheck). Why: LightGBM cuts false alarms on quiet user positions. The rules find all 4 user hanging pieces, LightGBM only 2. The combination needs no new test split read. Per-theme F1 is independent, so the test macro F1 comes from the logged per-theme test counts (about 0.83 on the 7 pattern themes, vs 0.872 LightGBM and 0.719 rules).
- Blunder risk: `lightgbm_noclock` (card, "Which variant the session generator uses"). The clock model is not exported.
- Think time: LightGBM (test MAE 0.616 vs heuristic 0.786). The heuristic stays as the fallback, because it is a few lines of code.
- Where: the server worker. Why: the features exist only in Python. Running in the browser needs a TypeScript port of 53 features with parity tests, plus onnxruntime-web (several MB of WASM). The session generator and the report facts already run in the worker. The E8 "done" row allows "or runs on the server".

## Steps (in order, with file paths)
1. Check out `feat/ml-serving` from main.
2. Commit 1: in `docs/product/phase-e-decisions.md`, decision 3, add "Accepted on Nov 12: free tier first, about $5 only if results are too noisy." Message: "Record Phase E decision 3 as accepted".
3. Add dependencies to `ml/pyproject.toml` with `uv add --package premove-ml onnx onnxmltools onnxruntime`. Check the lockfile diff and that 3.13 Windows wheels install. Run the existing tests.
4. Tests first: `ml/tests/test_onnx_export.py` (see Tests). Run them and see them fail.
5. Write `ml/src/premove_ml/onnx_export.py`:
   - `export_booster(booster, n_features, path) -> Path`: onnxmltools `convert_lightgbm`, float input named `x`, no ZipMap, opset pinned in a constant.
   - `onnx_predict(path, x) -> ndarray`: onnxruntime session, returns the positive-class probability for binary models and the value for regression.
   - `parity(booster, path, x) -> dict`: max abs difference, and for binary models the count of rows whose 0/1 call flips at a given cut.
   - `measure(path, x) -> dict`: file size in bytes, cold load (first session in the process), warm load (median of 5), latency for 1 row (median of 100), time for a batch of 10,000 rows.
   - CLI `export`: reads the three model folders, writes `ml/data/models/onnx-v1/` with one `.onnx` per booster plus `manifest.json` (source model version, sha256 of each file, opset, library versions, served method per theme, cuts). Scores parity and timing on 10,000 validation rows per model, read with the existing `theme_lgbm.load_split(..., limit=)`, `think_time.load_split` and `blunder_risk.load_split`. Never the test split. Logs to MLflow, experiment `ml-serving`.
6. Extend `ml/src/premove_ml/hand_check.py` `score_rows` with a third method, `served` (the combination above). Add a test in `ml/tests/test_hand_check.py`. Run `hand_check score` to get its row in the hand-check table.
7. Run `uv run --package premove-ml python -m premove_ml.onnx_export export`. Record numbers.
8. If any converted booster with a categorical split (`move_piece`, phase, speed) fails parity, stop and report. Fallback: none in this session. Do not retrain.
9. Docs (see Docs). ADR 0014.
10. Checks: `uv run pytest ml/tests -q --tb=short`, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy ml/src ml/tests`.
11. Push `feat/ml-serving`, open the PR, confirm CI is green, run /handoff.

If the diff passes about 400 lines, split: PR 1 is steps 2 to 7 (code, tests), PR 2 is the docs and ADR.

## Files to create or change
- Change: `docs/product/phase-e-decisions.md` (decision 3, E8 done line)
- Change: `docs/product/phase-d-decisions.md` (D3 row pointer to ADR 0014)
- Change: `ml/pyproject.toml`, `uv.lock`
- Create: `ml/src/premove_ml/onnx_export.py`
- Create: `ml/tests/test_onnx_export.py`
- Change: `ml/src/premove_ml/hand_check.py`, `ml/tests/test_hand_check.py`
- Create: `docs/explanation/decisions/0014-ml-models-run-on-the-server.md`
- Change: `docs/explanation/decisions/README.md` (index)
- Change: `ml/model-cards/theme-classifier.md`, `blunder-risk.md`, `think-time.md` (Serving section each)
- Change: `ml/README.md` (export command), `docs/reference/versions.md` (onnx, onnxmltools, onnxruntime), `docs/reference/glossary.md` (ONNX)

## Tests (written first)
`ml/tests/test_onnx_export.py`, on tiny synthetic boosters trained in the test (a few hundred rows, 20 rounds, under 2 s):
- A binary booster with one categorical column exports, and ONNX probabilities match `booster.predict` within 1e-5.
- An L1 regression booster exports and matches within 1e-4 (float32 sums).
- The exported model has one input named `x` with the booster's feature count.
- Parity reports 0 flips at cut 0.5 on the training rows.
- `measure` returns positive size and times and the keys the manifest needs.
- The manifest writer records the sha256 of each file and the served method per theme.
`ml/tests/test_hand_check.py`: the `served` method takes hangingPiece from the rules and the other pattern themes from LightGBM, on a stub predictor.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q --tb=short`: all pass (240 plus the new ones).
- `uv run mypy ml/src ml/tests`: no errors. `uv run ruff check` and `ruff format --check`: clean.
- `python -m premove_ml.onnx_export export`: 9 ONNX files (7 theme, 1 blunder no-clock, 1 think time) and a manifest. Max abs difference under 1e-5 for binary, under 1e-4 for regression. 0 threshold flips on the 10,000 theme rows.
- Each model card has a Serving section with size, cold and warm load time, latency and parity.
- ADR 0014 is in the index. CI green on the PR.

## Docs
- ADR 0014: models run in the worker with onnxruntime. Themes use the combination, rules are the fallback. Browser serving rejected for now, with the reasons. The load target (under 1 s) applies to worker start.
- Model cards: Serving section, plus the served combination row in the theme test and hand-check tables.
- `ml/README.md`: how to rerun the export. Glossary: ONNX. versions.md: three new libraries.
- phase-e-decisions.md: decision 3 accepted, E8 done line.
- ADR 0014 also states (review changes 1, 2, 4): the data path (browser engine lines, uploaded with the D3 move facts, worker adds board features and runs ONNX), the exact upload fields, that the instant report stays model-free and uses chess-core tags, and the worker cost per user per night plus memory, from laptop timings.
- `docs/product/phase-d-decisions.md`: one line on the D3 row pointing to ADR 0014 (review change 1).
- Theme card: the served row in the hand-check table says it is optimistic, since the 100 rows chose it. A larger check (about 300 rows, some labeled without drafts) confirms it (review change 3).
- Not claimed: "all model cards complete". E7's card does not exist yet. The E8 line says so.

## Decisions for Shrish
1. Themes to serve. A: the combination, LightGBM for 6 themes and rules for hangingPiece (recommended). Fewer false alarms on quiet positions, and the rules keep hanging pieces. B: LightGBM for all 7. Best puzzle numbers, but misses hanging pieces on user games. C: rules only. Simplest, no ONNX for themes, but 12 false alarms per 100 quiet positions. The user sample is 14 positives, so any pick is rough.
2. Where models run. A: the server worker (recommended). The features exist only in Python. B: the browser. Needs a TypeScript port of the features and onnxruntime-web. Free compute, but a large extra task.
3. Browser check. A: skip the onnxruntime-web phone check, since 2A needs none (recommended). B: also run a Node load check with onnxruntime-web. Adds an npm dev dependency for one number.
4. Converter. A: onnxmltools (recommended). The standard LightGBM converter. B: write our own converter from the LightGBM model dump. No new library, but about 200 lines of risky code.

## Risks and things out of scope
- onnxmltools may mishandle categorical splits. The parity check catches it, and step 8 stops the session.
- ONNX TreeEnsemble uses float32. Probabilities shift slightly. The flip count shows whether any theme call changes.
- Timings come from the 2-core laptop, not the Oracle VM. The ADR says so.
- Out of scope: worker integration, moving `features.py` into `premove-chess`, a TypeScript feature port, the E7 coach eval, retraining, any test split read.
- The API and worker images do not get onnxruntime in this session.

## New dependencies, services or top-level folders
- `onnx` (Apache-2.0): the model file format and checker. Named in the E0 plan for `ml/`.
- `onnxmltools` (Apache-2.0): converts LightGBM boosters to ONNX. LightGBM cannot write ONNX itself.
- `onnxruntime` (MIT): loads and runs the ONNX files for parity and timing. The same runtime the worker would use later.
- All three go only into the `ml` workspace member. No new service or top-level folder.

## Review (Cowork, 2026-11-12)

Verdict: approved with changes. The choice of what to serve follows the evidence in the three cards. Serving in the worker is the honest call while the features exist only in Python. Exporting without retraining and without a test read is right.

### Required changes
1. The data path in ADR 0014. A settled choice says the server never runs Stockfish. Think time and blunder risk need line-search inputs (best-line win chance, gap, criticality, legal moves). So the ADR must state the full path: the browser engine computes the lines, the browser uploads them with the move facts (D3), the worker adds the board features and runs ONNX. List the exact fields the upload must carry, and add one line to the D3 row in `docs/product/phase-d-decisions.md` that points to the ADR.
2. The instant report stays model-free. The report runs in the browser with no server work per report. The ADR says the report keeps using chess-core tags, and the models serve signed-in flows only (session generator, nightly scoring). One sentence, so nobody later wires a server call into the report.
3. Optimism in the combination's hand-check row. The combination was chosen by looking at the same 100 hand-labeled rows. Its hand-check score is therefore optimistic. Say so next to the row in the theme card, and say the bigger hand check (about 300 rows, some labeled without drafts) is what confirms it.
4. Server cost line. The ADR gives the worker cost in plain numbers from the laptop timings: CPU milliseconds per user per night for a 10-minute session's candidate positions, and memory for the loaded sessions. This feeds the capacity governor later.

### Decisions (all accepted as recommended)
1. A: the combination, LightGBM for 6 pattern themes and rules for hangingPiece and the 3 definitional themes.
2. A: the server worker.
3. A: no onnxruntime-web check now.
4. A: onnxmltools.

### Notes, no action
- No Docker this session.
- If a categorical split fails parity, stop as planned. The likely fix is retraining with integer-coded columns, which is a separate session.
