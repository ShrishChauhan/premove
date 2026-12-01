# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Coach gateway PR 2, reasoning claims. Plan: `plans/jiggly-stargazing-parnas-of-be73d6dd-daeb-446f-85e3-b332e8ea1148.md`.
- Branch: feat/coach-reasoning-claims (PR #114, base main)
- Status: PR 2 done. CI green. PR 3 to 5 not started.

## Done
- `.github/scripts/ci-changes.sh`: `packages/chess-core-py/` runs the `ml` job. Doc: `docs/how-to/add-a-ci-path-rule.md`.
- `premove_chess/coach_facts.py`: `REASON_KINDS`, `saved`, `new_attacks`, `develops`, `castling_gained`, `connects`, `_reasons`. Facts follow the hanging facts.
- `premove_chess/coach_check.py`: `claim_check` drops unheld numbers, quality words, uncited reasons (`REASON_FACTS`).
- `premove_ml/coach_claims.py`: `defends`, `threat`, `prevents`, `purpose`, `REASON_TYPES`, `PURPOSES`, `is_reason`.
- `premove_ml/coach_eval.py`: `FACTS_NODES`, `--facts-nodes`, `PROMPTS_VERSION` v2, judge prompt, results merge, audit grouped by position.
- `score` adds `reason_error_rate`, `fallback_share`, `dropped_sentence_share` per arm (review change 2).
- Glossary: reasoning fact, reasoning claim.

## In progress (exact stopping point)
- None. PR #114 waits for Cowork review.

## Decisions made
- Reasoning claim means a `REASON_TYPES` type or `reason: true`.
- `saves` and `attacks` count as tactics. `develops`, `castling`, `connects` keep the quiet fact.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Coach gateway PR 2, 5 lines.

## Tests
- Local: `pytest packages/chess-core-py/tests ml/tests` 534 passed (main 481). mypy and ruff clean.
- Done means: `coach_eval run --split validation --limit 2 --facts-nodes 10000` 2 of 2 done. Score shows reason err, fallback, dropped (14.3 % grounded_post).
- CI on PR #114: changes, lint, secrets, chess-core-py, ml, python, web, e2e, docker pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/coach-reasoning-claims`.
2. Shrish merges with tools/merge-pr.ps1.
3. Next session: PR 3 `feat/coach-eval-v2` from main: v2 test pairs, validation run, test run, card.
