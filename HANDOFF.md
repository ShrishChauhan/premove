# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-13
- Task: Session E7 (coach eval), plan plans/start-session-e7-from-abundant-rivest.md
- Branches: feat/coach-eval (PR #64, code, CI green), feat/coach-eval-card (draft PR #65, base #64)
- Status: in progress. Plan step 12 at 15 of 100 test pairs.

## Done
- Part 1 (#64): `coach_facts.py`, `coach_claims.py`, `coach_llm.py`, `coach_eval.py`, `themes.puzzle_start`. Review changes 1 to 4 applied.
- Part 2 (#65): `clean_san`, two-start `_check_line`, Groq user agent, `MODEL_PARAMS`, token counts, `run --max-tokens`.
- Provider: Groq free. Writer `qwen/qwen3.8-27b` (no thinking), judge `openai/gpt-oss-120b` (low reasoning). Gemini had 20 requests per model per day.
- Prompts v1 frozen after 3 validation rounds. Template arm: 1 incorrect of 45 claims on 6 pairs.
- Pairs: `ml/data/coach-eval/pairs-v1-{validation,test}.jsonl` (10 and 100). Answers cached in `ml/data/coach-eval/cache/`.

## In progress (exact stopping point)
- Test run stopped by budget after pair 15. Manifest `ml/data/coach-eval/run-v1-test.json`: judge 57,587 tokens so far.
- Groq limit: 200,000 tokens per model per day. Judge uses about 3,800 tokens per pair.

## Decisions made
- All 4 plan decisions as recommended. Decision 2 changed by Shrish: Groq instead of Gemini.

## Open problems / failing tests
- No failing tests.
- Shallow facts engine and the 10x verifier disagree on some best moves. Card must report it.
- Groq docs may show Developer plan limits. Only RPD 1,000 and TPM 8,000 are confirmed.
- Issues this session: see docs/process/issues-log.md (2026-11-13, Session E7 lines).

## Tests
- `uv run pytest ml/tests -q`: 320 passed. ruff clean. `mypy ml/src ml/tests` and root `mypy` clean.

## Next step (first thing the next session does)
1. On `feat/coach-eval-card`, at least 24 h after Nov 13 morning: `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --min-interval 2 --max-tokens 180000`.
2. Next day, the same command. It finishes pairs to 100 (cache skips done ones).
3. `coach_eval score --split test`, then `coach_eval audit --split test`. Stop for Shrish's hand audit.
4. `coach_eval audit-score --split test`. Noise test. If too noisy, Shrish decides on the $5 run.
5. Write `ml/model-cards/coach-eval.md` (note the Gemini to Groq switch and why). E7 done line in phase-e-decisions.md, ml-plan.md section 4 data line. Mark #65 ready, run /handoff.
