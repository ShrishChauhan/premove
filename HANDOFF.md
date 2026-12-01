# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Coach gateway PR 1, shared facts. Plan: `plans/jiggly-stargazing-parnas-of-be73d6dd-daeb-446f-85e3-b332e8ea1148.md`.
- Branch: feat/coach-shared-facts (PR #113, base main)
- Status: PR 1 done. CI green. PR 2 to 5 not started.

## Done
- Commit 1 (renames only, 100 %): `themes.py`, `coach_facts.py`, `test_themes.py`, `test_coach_facts.py` moved from `ml/` to `packages/chess-core-py/`.
- Commit 2: new `premove_chess/coach_check.py` with `GROUNDED_PROMPT`, `split_sentences`, `_strip`, `claim_check`, `CheckResult`, `_CITE`, `_SQUARE`, `_SAN`. Cut unchanged from `ml/src/premove_ml/coach_eval.py`.
- Imports now `premove_chess.themes` and `premove_chess.coach_facts` in 6 `premove_ml` modules and 7 ml tests.
- Claim check tests moved to `packages/chess-core-py/tests/test_coach_check.py`.
- Docs: ARCHITECTURE.md, `packages/chess-core-py/README.md`, `ml/README.md`.

## In progress (exact stopping point)
- None. PR #113 waits for Cowork review.

## Decisions made
- Commit 1 skipped only the ruff-check hook. Ruff's import sort broke the 100 % renames. gitleaks ran.
- Theme classifier model card keeps `premove_ml.themes`, the code as it ran.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Coach gateway PR 1, 3 lines.
- CI `ml` filter misses `packages/chess-core-py/`. Cowork decides whether PR 2 adds it.

## Tests
- Local: `pytest packages/chess-core-py/tests ml/tests` 481 passed, main also 481. mypy and ruff clean.
- CI on PR #113: lint, secrets, chess-core-py, ml, python, web, e2e, docker pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/coach-shared-facts`.
2. Shrish merges with tools/merge-pr.ps1.
3. Next session: PR 2 `feat/coach-reasoning-claims` from main, plan steps for PR 2.
