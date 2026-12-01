# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Coach gateway PR 3a, eval v2 tooling. Plan: `plans/jiggly-stargazing-parnas-of-be73d6dd-daeb-446f-85e3-b332e8ea1148.md`.
- Branch: feat/coach-eval-v2. PR #115 open, CI green (8 of 8 checks).
- Status: PR 3a done, waits for Cowork review and merge. PR 3 now splits into 3a and 3b.

## Done
- PR #115: `coach_eval --pairs v1|v2`, `pairs-v2-test.jsonl` (sha256 54b99ed8...fd7ae), prompts v2 frozen, `tools/merge-pr.ps1` branch guard.
- Plan: PR 3a (tooling, this PR) and PR 3b `feat/coach-eval-card` (score, hand audit, card v2, docs).
- Freeze rule: no edits to `premove_chess/coach_facts.py`, `premove_chess/coach_check.py`, `premove_ml/coach_eval.py`, `premove_ml/coach_claims.py` until the 3b card is written.

## In progress (exact stopping point)
- `results-v2-test-pairs-v2.jsonl`: 30 of 100. No chunk ran this session.
- Shrish runs the daily chunk himself, from the repo root, before any session, Docker off:
  `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v2 --min-interval 2 --max-tokens 180000`
- After v2 reaches 100: same command with `--pairs v1`, `--max-tokens` 180000 minus `tokens_last_run` in `run-v2-test-pairs-v2.json`.

## Decisions made
- PR 3 splits so tooling merges now. PR 4 builds while the chunks run.
- PR 4 and 5 import the frozen modules but never edit them.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Coach gateway PR 3a, 1 line (freeze rule vs PR 4 bugs).

## Tests
- `pytest packages/chess-core-py/tests ml/tests/test_coach_eval.py ml/tests/test_coach_claims.py`: 331 passed. CI green on #115.

## Next step (first thing the next session does)
1. After Shrish merges #115: /pickup PR 4 `feat/coach-gateway-core` from main (plan section PR 4).
2. When both test runs reach 100: PR 3b `feat/coach-eval-card` from main. `coach_eval score --split test --pairs v2` and `--pairs v1`, `audit --pairs v2`, card v2, docs.
