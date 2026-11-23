---
status: accepted
date: 2026-11-12
decision-makers: Shrish
---

# Run the ML models in the worker with ONNX Runtime, rules as the theme fallback

## Context and problem statement

Phase E trained three LightGBM models: themes (E2b), think time (E5) and blunder risk (E6). The product needs a place to run them and a choice of method per model. Every model reads board features from `premove_ml.features`. That code is Python with python-chess. No TypeScript copy exists. Stockfish runs only in the browser (ADR 0004). The server never runs it.

## Considered options

1. The worker, with ONNX Runtime in Python
2. The browser, with onnxruntime-web
3. The worker, with LightGBM itself

## Decision outcome

Chosen option: "the worker, with ONNX Runtime". The features already exist in Python. The browser path needs a TypeScript port of 53 features with parity tests, plus several MB of runtime WASM. ONNX files are a quarter smaller than LightGBM text. The worker image then needs onnxruntime only, not LightGBM.

What runs:

- Themes: a combination. LightGBM for backRankMate, discoveredAttack, fork, pin, skewer and trappedPiece. The rules for hangingPiece, mateIn1, mateIn2 and doubleCheck. The rules are also the fallback when a model file fails to load. `premove_ml.theme_lgbm.THEME_SOURCES` holds the map.
- Blunder risk: `lightgbm_noclock`. A replayed position has no clock.
- Think time: LightGBM. The eval-gap heuristic is the fallback.

The instant report stays model-free. It runs in the browser with chess-core tags and needs no server work per report. The models serve signed-in flows only: the session generator and the nightly scoring. Never add a server call to the report.

### Data path

1. The browser engine analyzes each new user position with the product line search (ADR 0012: 10,000 nodes, MultiPV 2).
2. The browser uploads the results with the move facts in the D3 bulk upload. The route is `POST /games/{game_id}/analysis`, one game per request. The lines always come from the 10,000-node pass, also when the full pass of ADR 0012 sets the move's evals.
3. The worker rebuilds each position from the stored game and computes the board features and the line search fields.
4. The worker runs the ONNX models and stores the scores.

The upload carries, per user position:

- Game id and ply. The worker takes the position, clocks, ratings, speed and time control from the stored game.
- The two engine lines. Each line has its eval from White's view (centipawns or mate in N) and its principal variation in UCI.
- The search settings: nodes, MultiPV and the engine file sha256. The worker rejects other settings, because the models learned from these.

The worker derives `legal_moves`, `pieces`, `phase` and `prev_capture` from the position. It derives `criticality`, `gap` and `best_win` from the two lines with `premove_chess`. The theme models read the first line, cut to 4 user moves.

### Measured cost

Laptop, 2 cores, one ONNX thread, 10,000 validation rows per model. MLflow run a4389af9feb643eab9dad709abbe09d0, manifest `ml/data/models/onnx-v1/manifest.json`.

- 8 ONNX files, 11.2 MB in all. The LightGBM text files are 15.4 MB.
- Loading all 8 takes 0.43 s and adds 60 MB of resident memory. The worker loads them once at start, so the 1 s target holds.
- Per position: blunder risk 15 µs, think time 41 µs, the 6 theme models 44 µs together.
- Python features cost about 0.7 ms per position (E2a). They dominate.
- One user per night: about 2,000 candidate positions (50 games, 40 user moves each) and about 200 mistake positions for themes. That is about 1.7 s of CPU, of which 0.12 s is ONNX.
- 1,000 users cost about 30 CPU minutes per night on one core. The Oracle VM is a different CPU, so measure again there.

### Consequences

- Good: no new browser download. The models reuse the Python features that the cards measured.
- Good: ONNX and LightGBM agree. The largest difference is 4e-7 for the binary models and 7e-6 for think time, and no theme call flips at its cut.
- Bad: model scores exist only after the browser upload and the nightly job. A guest never sees them.
- Bad: `premove_ml.features` must move into a package that the worker installs. The integration session does that.
- Neutral: the converter, onnxmltools 1.16, writes opset 15 at most.

## More information

- Model cards: `ml/model-cards/theme-classifier.md`, `think-time.md`, `blunder-risk.md`.
- Rerun: `uv run --package premove-ml python -m premove_ml.onnx_export export`.
