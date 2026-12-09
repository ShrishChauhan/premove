# Plan: G2d2, plan arm in the coach eval

- Status: code done 2026-12-09. The Groq run waits for the next daily budget.
- Session: G2d2 (Phase G). G2d1 (#165) is merged.
- Branch: `feat/coach-plan-arm`
- Date: 2026-12-09

## Goal
- Row G2d done means: plan recall 100%, fallback rate reported, template-arm rerun not worse.
- G2d2 adds the plan arm to `coach_eval`. The Groq run follows when the daily token budget allows. G2d3 switches the API to the plan if the run passes.

## Steps (tests first)
1. `ml/tests/test_coach_eval.py`: a plan run judges the template and plan arms. The plan row holds the plan ids, items and templated count. A broken reply templates every item. The score reports `template_item_share`. File stem `-plan`.
2. `coach_eval`: `RUN_ARMS` (all, template, plan) replaces `template_only`. `_plan_arm` builds the plan, asks `PLAN_PROMPT`, runs `plan_check` and judges the sentences. The full run gains the plan arm. `FakeLlm` answers the plan prompt with JSON. PROMPTS_VERSION v6.
3. Run (next day, fresh budget): `coach_eval run --split test --arms plan`, then `score`. About 360,000 tokens over two days with `--max-tokens`, resumable.
4. Docs, PR, merge.

## Size
- About 120 lines plus tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2d eval part. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass. 4. License: pass.
5. Security: no endpoint. Pass. 6. Tests first. Pass. 7. Done means: reported after the run. Pass.
8. Size: small. Pass. 9. No speculative code. Pass. 10. Plain language. Pass. 11. Docs. Pass.
