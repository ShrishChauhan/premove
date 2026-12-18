# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-18, account B (build and research lanes, see `docs/process/cowork.md`).
- Task: c9 ACT-Eval recall check (plan `plans/c9h-act-eval-recall.md`).
- Branch: feat/act-eval-recall, in its PR.

## Done
- `premove_ml/act_eval_recall.py`: facts next to 252 expert reasons, and the scorer.
- Gate fail: certified recall 19.0% (bar 40%). Four contradictions with the `quiet` fact, three confirmed by the engine.
- Earlier on Dec 18, merged: c11a PR 1 (#263), slide items (#264), slide mix (#265), play-it-out (#266 to #270).

## In progress (exact stopping point)
- c11a PR 2 is not started. The Kaggle `concept` job is complete. Next: `kaggle_run fetch --job concept`, then the PR 2 outline in `plans/c11a-concept-ebm.md`.
- Account A holds an unnamed claim in `plans/claims.md` until 2026-12-19 12:00. Check it before c11a PR 2.

## Decisions made
- Next detector target: threat or defence, the largest missing class (49 of 252 atoms).

## Open problems / failing tests
- No failing tests.
- The `quiet` fact ignores the threat probe, so it denies real quiet threats.
- Research notes and plans from cycles 9 to 13 sit uncommitted in the laptop checkout. So do `cowork.md` and `loops.md`.

## Waits for Shrish
- Check 20 ACT-Eval marks. The bar is 17 of 20. Earlier samples from G5h, G5l and G2f2 are also open.

## Next step (first thing the next session does)
1. Plan the `quiet` fix: state it only when a free move gains under `THREAT_MIN` at both depths.
2. c11a PR 2 once account A's claim ends or names another task.
3. Plan the threat or defence detector in the next research cycle.
