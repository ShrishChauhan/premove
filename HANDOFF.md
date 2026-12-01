# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Coach gateway PR 3, eval v2. Plan: `plans/jiggly-stargazing-parnas-of-be73d6dd-daeb-446f-85e3-b332e8ea1148.md`.
- Branch: feat/coach-eval-v2 (pushed, no PR yet: opens after test runs, hand audit and card)
- Status: in progress. Step 1 done. Step 2 started: v2 test pairs 30 of 100.

## Done
- `tools/merge-pr.ps1` refuses when the folder has a branch other than main or the merged one (ba56a6d).
- `coach_eval`: `--pairs v1|v2`, `pick_pairs`, `position_key`, `write_pairs`, `pairs_sha256`, `file_stem`. Audit files go to `ml/data/coach-eval/audit-<stem>/`.
- `pairs-v2-test.jsonl`: 50 puzzle, 25 blunder, 25 other. No v1 position. sha256 54b99ed80987833b6bd80221b61dd8fa4c28ec35b6dcd28d7db2f2561c8fd7ae. v1 rebuild matches its file.
- Validation (10 pairs): "which" dropped 6 plain relative clauses (12 correct claims). Removed from `_REASON`. No number drops: facts state whole numbers.
- Validation after fix: grounded_post 3.9 %, fallback 0 %, dropped 0 %, template 3.9 %. Errors: 1 judge, 2 depth. No prompt change.
- Prompts v2 frozen in 958d38d.

## In progress (exact stopping point)
- `results-v2-test-pairs-v2.jsonl`: 30 of 100. Stopped on the token budget. Judge used 176,081 tokens today.
- Judge cost is about 4,400 tokens per pair. v2 needs about 2 more days, v1 test about 2.5.
- Resume tomorrow (Dec 2) from the repo root, Docker off:
  `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v2 --min-interval 2 --max-tokens 180000`
- After v2 reaches 100, spend the rest of that day on v1: same command with `--pairs v1` and `--max-tokens` set to 180000 minus the day's judge tokens (`tokens_last_run` in `run-v2-test-pairs-v2.json`).

## Decisions made
- Reason words are "because" and "so that" only. "which" removed on validation evidence.
- v1 and v2 test runs run one after the other, not in parallel. Tokens, not engine time, limit them.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Coach gateway PR 3, 3 lines.

## Tests
- `pytest packages/chess-core-py/tests ml/tests/test_coach_eval.py ml/tests/test_coach_claims.py`: 331 passed. ruff and mypy clean.

## Next step (first thing the next session does)
1. Run the resume command above. Repeat daily until both test runs reach 100.
2. `coach_eval score --split test --pairs v2`, same with `--pairs v1`. Then `audit --pairs v2` for Shrish's 30-claim audit.
3. Card v2, docs, open PR, /handoff.
