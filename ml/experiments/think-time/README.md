# Experiment: expected think time (E5)

Plan: `plans/start-session-e5-from-witty-quokka.md`. Results: `ml/model-cards/think-time.md`.

## Line search sample

The dump positions (E4) carry the Lichess eval of the played move only. Criticality needs the two best lines. So `think_lines` runs the product line search on a fixed sample of positions: 10,000 nodes, MultiPV 2, the lite WASM engine in Node. This sample is the line search sample. Only this experiment uses it.

- Rows per split: the first N by md5(game_id:ply), from ply 3. A smaller N gives a prefix of a larger one.
- Plies 1 and 2 are left out. They are each side's first move, with no increment.
- The sample keeps the clock, ratings, phase and the previous move. It leaves out the played move, its outcome and the Lichess evals.

## Steps

Run every command from the repo root, in this order. Run `npm ci` at the root first, so `node_modules/stockfish` exists.

1. Sample run, about 6 minutes:

   ```
   uv run --package premove-ml python -m premove_ml.think_lines --month 2026-10 --limit 1000
   ```

2. Full run, about 1 h 45 min on 2 laptop workers. Run it in your own terminal, with the laptop plugged in and sleep off. A rerun resumes from the finished shards:

   ```
   uv run --package premove-ml python -m premove_ml.think_lines --month 2026-10 --workers 2
   ```

   `ml/data/think/lines-v1/2026-10/progress.json` shows rows done and time left.

3. Fit the heuristic and the model, and score validation, in under a minute:

   ```
   uv run --package premove-ml python -m premove_ml.think_time train
   ```

4. Score test, once, for the model card:

   ```
   uv run --package premove-ml python -m premove_ml.think_time score --split test --final
   ```
