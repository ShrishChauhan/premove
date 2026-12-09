# ML Plan

Machine learning components that we build and evaluate ourselves (as opposed to models we only integrate, such as Stockfish's NNUE network or pre-trained Maia-2).

## Guiding rules

1. **Heuristic first, model second.** Ship a simple rule, then replace it with a model only when the model beats it on a held-out metric. The comparison is the resume line.
2. **Public data first.** The highest-value models train on free Lichess data, so the ML work is worth doing even if the product never gets users.
3. **Zero cost.** Train on the laptop or free cloud notebooks; serve in the browser (ONNX Runtime Web) or on the free VM CPU.
4. **Every model gets a one-page model card:** data, baseline, metric, result, limitations.

## Components buildable now (no users needed)

### 1. Mistake theme classifier (start here)
- **Purpose:** label a user's mistake as fork, pin, back-rank weakness, hanging piece, etc. Feeds the weakness profile and puzzle selection.
- **Data:** Lichess puzzle database, 6.1M positions with theme tags, CC0. Fields: PuzzleId, FEN, Moves, Rating, RatingDeviation, Popularity, NbPlays, Themes, GameUrl, OpeningTags.
- **Baseline:** rule-based tagger using python-chess (detect forks, pins, hanging pieces from the position before and after the move).
- **Model v1:** LightGBM on hand-built features (material, attacked/defended pieces, king safety, checks, piece mobility, move type). Laptop.
- **Model v2:** small CNN on board planes. Kaggle GPU.
- **Metric:** per-theme F1 vs the rule-based baseline; multi-label setup.
- **Product use:** applied to the position before each user mistake.

### 2. Expected think-time model
- **Purpose:** predict how long a strong player would spend on a position. Makes the "slow on obvious moves, rushed on critical ones" score data-driven instead of hand-tuned. Original: existing chess apps do not do this.
- **Data:** Lichess monthly game dumps (clock comments on each move), filtered to rapid/classical, higher-rated players.
- **Baseline:** eval-gap heuristic (obvious = big gap between best and second-best move; critical = several close candidates or a single only-move).
- **Model:** LightGBM on features: eval gap, number of legal moves, number of reasonable moves, material, phase, checks/captures available, clock remaining, increment, rating.
- **Metric:** error in predicted time (e.g. MAE on log seconds) vs the heuristic; calibration by phase.
- **Product use:** per-move time score = actual time vs expected time, given clock remaining.

### 3. Blunder-risk model
- **Purpose:** probability that a player at rating R blunders in a position, given their clock. Used to pick training positions where the user is likely to go wrong.
- **Data:** the same filtered dumps, using games that already contain Lichess %eval annotations (no Stockfish runs needed).
- **Baseline:** rating-only (and rating + clock) logistic model.
- **Model:** LightGBM on position + clock + rating features; optionally add Maia-2 features on Kaggle if they beat the simpler model. Personalize later with user history.
- **Metric:** AUC and log loss vs the baselines.

### 4. Grounded coach evaluation
- **Purpose:** prove the coach does not invent tactics.
- **Data:** ACT-Eval benchmark (325 position-move pairs, 125 with expert-verified gold claims). Its data is not public. E7 used 100 own CC0 pairs instead (`ml/model-cards/coach-eval.md`).
- **Comparison:** raw LLM vs engine-grounded pipeline (engine facts -> small LLM -> claim check).
- **Metric:** share of incorrect atomic claims. Reference point: GPT-5.4 without tools made incorrect sub-claims 22% of the time; smaller models over 40%.
- **Cost:** a few dollars of API usage planned. E7 spent 0 dollars on the Groq free tier.

### 5. Implicit attempts (H0)
- **Purpose:** learner data from real games before any user exists. Feeds the learner models (H1) and the transfer noise study (H2).
- **Data:** dump positions v2, 2026-10, 5,000 players rated 800 and up (`ml/model-cards/implicit-attempts.md`).
- **Method:** after an opponent's mistake, a critical position whose best line is a fork, pin or hanging piece is one attempt. Found when the played move loses under 5 points.
- **Result:** 60,245 attempts. Found rates from 55.8% (low band, pin) to 85.0% (high band, hanging piece).

### 6. Transfer noise (H2)
- **Purpose:** the minimum evidence for a transfer claim, measured on non-users.
- **Result:** one player's 4-week change has a 95th percentile of 26 to 96 points by activity. 80% power needs 250 attempts per window for a 10-point drop. Cohorts of 500 per arm detect 5 points with 94% power. CUPED does not help (`ml/model-cards/transfer-noise.md`).

## Components that need real users

| Component | Purpose | Approach | Metric |
|---|---|---|---|
| Player model (knowledge tracing) | Predict whether the user solves an item; drives the ~85% success target | Elo/IRT-style first (like Duolingo Birdbrain), deep knowledge tracing later | AUC on held-out attempts |
| Style matching for openings | "Players like you score well in these structures" | Collaborative filtering / player embeddings over structure-level results | Predicting future results by opening |
| Notification timing | Best time to remind each user | Multi-armed bandit | Session start rate |
| Churn prediction | Spot users about to leave | Classifier on engagement features | AUC; uplift of interventions |

## Compute plan

**Laptop:** Dell Inspiron 15 3511, Intel Core i3-1115G4 (2 cores / 4 threads, 3.0 GHz), integrated Intel graphics (no CUDA GPU), Windows 11. RAM not confirmed (model usually ships with 8 GB).

| Task | Laptop | Where instead |
|---|---|---|
| Data exploration on samples (DuckDB/Polars) | Yes | |
| LightGBM on up to a few million rows | Yes | |
| Theme classifier v1, think-time, blunder-risk | Yes | |
| ACT-Eval coach evaluation (API calls) | Yes | |
| ONNX export | Yes | |
| Player model (later) | Yes | |
| Full Lichess monthly dumps (tens of GB compressed) | No | Stream-filter on Kaggle or the Oracle free VM |
| CNN training on millions of positions | No | Kaggle (T4/P100, 12 h sessions, weekly GPU quota in account, commonly ~30 h) or Colab free |
| Stockfish / Maia-2 over millions of positions | No | Avoid: use %eval games + Lichess eval DB (416M positions, CC0); Maia-2 features on Kaggle only if needed |

- Paid fallback if free GPU runs out: rented GPUs around $0.30/hour.
- Stream-decompress dumps and keep only filtered rows as Parquet; never store full dumps.
- Experiment tracking: MLflow locally.

## Sequence (about 7 to 8 weeks part-time)

1. Puzzle DB to Parquet + rule-based theme tagger baseline (laptop, ~1 week)
2. Theme classifier v1 LightGBM (laptop), v2 CNN (Kaggle); per-theme F1 (~2 weeks)
3. Streaming extraction of games with clocks and evals (Kaggle or Oracle VM, ~1 week)
4. Expected think-time model (laptop, ~1 week)
5. Blunder-risk model; Maia-2 features only if they help (laptop + Kaggle, ~1 week)
6. Grounded coach evaluation on ACT-Eval (laptop, a few days)
7. ONNX export, integration, model cards

Status (Phase E closed on Nov 22, 2026, see `phase-e-decisions.md`, Exit check):

1. Done Oct 22 (E0, E1).
2. LightGBM done Nov 12 (E2a, E2b). CNN skipped by Phase E decision 4: LightGBM reached F1 0.80 on 6 of 7 pattern themes.
3. Done Nov 11 (E4).
4. Done Nov 12 (E5).
5. Done Nov 12 (E6). No Maia-2 features.
6. Done Nov 22 (E7), on our own CC0 positions.
7. Done Nov 12 (E8): ONNX export and ADR 0014. Integration in the worker comes with Phase D. All cards done Nov 22.

## Serving

- Small models exported to ONNX and run in the browser (ONNX Runtime Web) or in FastAPI on the free VM.
- Rules stay as fallbacks if a model fails to load.

## Sources
- Lichess open database (puzzles, evaluations, game dumps): https://database.lichess.org/
- ACT-Eval: https://www.alphaxiv.org/abs/2608.04240
- Duolingo Birdbrain: https://blog.duolingo.com/learning-how-to-help-you-learn-introducing-birdbrain
- Maia-2: https://github.com/CSSLab/maia2
- Free cloud GPU options 2026: https://gpuperhour.com/blog/free-cloud-gpus-and-credits
