# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session D0 (Python port of chess-core), plan plans/start-session-d0-from-resilient-taco.md
- Branch: feat/py-chess-core (PR #35), feat/py-chess-core-tags on it (PR #36), feat/py-chess-core-facts on that (PR #37)
- Status: done. CI green on all 9 jobs of all three PRs.

## Done
- #35: `packages/chess-core-py` workspace member (`premove_chess`), `types.py`, `parse.py`, `players.py`. CI job `chess-core-py`, path group `chess_py`. Dockerfiles copy its pyproject.
- #36: `win_chance.py`, `clock.py`, `analysis_jobs.py`, `move_tags.py`. `fixture_game` in `tests/fixture_data.py`.
- #37: `board_tags.py`, `report_facts.py` (`move_facts`), `tests/test_fixture_coverage.py`, package README with port rules, docs. `ml/.../themes.py` comment only.

## In progress (exact stopping point)
- None. Waiting for Cowork review of #35, then #36, then #37.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- Review changes 1 to 5 applied. Decisions 1 to 3 as recommended. No plan change.

## Files changed
- New: `packages/chess-core-py/` (10 modules, 10 test files, README, pyproject).
- Changed: root `pyproject.toml`, `uv.lock`, `api/Dockerfile`, `workers/Dockerfile`, `.github/scripts/ci-changes.sh`, `.github/workflows/ci.yml`, `ml/src/premove_ml/themes.py` (comment).
- Docs: ARCHITECTURE, README CI, glossary, add-a-tag, add-a-ci-path-rule, both chess-core READMEs, phase-d decisions.

## Open problems / failing tests
- No failing tests. chess-core-py 156 passed, mypy clean. chess-core npm 186 passed, 1 skipped (GOLDEN_ANALYZE).
- Issues logged: PR sizes 810, 722, 575 lines. Coverage set keys on name only.

## Next step (first thing the next session does)
1. Cowork reviews #35, #36, #37 in order. Merge #35: `gh pr merge 35 --squash` (no `--delete-branch`).
2. `gh pr edit 36 --base main`. On feat/py-chess-core-tags: `git merge origin/main`, push, wait for green CI. `gh pr merge 36 --squash` (no `--delete-branch`).
3. `gh pr edit 37 --base main`. On feat/py-chess-core-facts: `git merge origin/main`, push, green CI. `gh pr merge 37 --squash --delete-branch`.
4. `git push origin --delete feat/py-chess-core feat/py-chess-core-tags`.
5. Then plan D1 (feat/lichess-oauth). Still open: the C7a phone run for ADR 0012.
