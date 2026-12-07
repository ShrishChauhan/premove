# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-07
- Task: H0a, H0b1 and H0b2 (plans `plans/h0-implicit-attempts.md`, `plans/h0b-implicit-attempts.md`).
- Branches: PR #146, #147 (dump v2), #148 (attempt rules) merged. `feat/implicit-attempts-run` (runner) in its PR.
- Status: code done. Waits for the Kaggle dump, then the full run and the data card.
- Phase F is on hold (no budget phones). G and H go ahead.

## Done
- `dump_extract.py` v2: 800 rating floor, `mover_id`, `opp_id`, `played_at` (UTC start).
- `implicit_attempts.py`: rules (`is_opportunity`, `attempts`, `search_pv`), `sample_players`, `opportunities`, sharded resumable `run`, manifest, MLflow, CLI.
- Laptop slice (10,000 raw games, `--per-band 200 --min-games 2 --limit 3000`): 19 players, 131 opportunities, 24 attempts, 25.8 ms per search.

## In progress (exact stopping point)
- Kaggle kernel `premove-dump-extract` version 5 runs dump v2 for 2026-10. Launched 2026-12-07 about 17:05 UTC, about 7.5 h.
- Version 4 (pushed before #147) may still run. Ignore its output.

## Decisions made
- One run for all players rated 800 or more. 2,500 players per band, 10 or more analysed games. Month 2026-10.
- Data card, glossary and ml-plan row move to a last H0 docs PR after the full run.

## Open problems / failing tests
- No failing tests. Issues: none.
- `feat/implicit-attempts-run` is about 530 changed lines, over the 400 guide. Runner and its tests belong together.

## Tests
- `pytest ml/tests`: 329 passed. ruff and mypy clean.

## Next step (first thing the next session does)
1. `kaggle_run status --job dump`. When done: `kaggle_run fetch --job dump --user shrishchauhan`.
2. `python -m premove_ml.implicit_attempts --month 2026-10 --workers 2` (about 1 h).
3. Write `ml/model-cards/implicit-attempts.md`, glossary entry, ml-plan H0 row. PR, merge.
4. Then G0 and G1.
