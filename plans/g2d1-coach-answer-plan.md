# Plan: G2d1, answer plan and sentence check v2

- Status: done. Built on 2026-12-09.
- Session: G2d1 (Phase G), first part of G2d. G2c (#163, #164) is merged.
- Branch: `feat/coach-answer-plan`
- Date: 2026-12-09

## Goal
- Design sections 3.3 to 3.6: code picks what to say, the LLM only phrases it.
- G2d1 builds the plan, the plan prompt and sentence check v2 in `premove_chess`, with tests. G2d2 adds the plan arm to the coach eval, runs it on Groq and switches the API.

## Steps (tests first)
1. `premove_chess/coach_plan.py` (new):
   - `impact(fact, after, probes)`: win-chance points at stake. Quality facts: the move's cost. Mate 100. Result 50 or 100. Eval: distance from 50. Material and capture: the pawns as win chance. Relation facts: the most valuable piece their claim names, as win chance, or its probe effect when larger. Purpose facts: 2.
   - `answer_plan(found, after, probes=None)`: the move fact and the quality fact first (the slot), then facts by impact until they hold 80% of the largest stake, at most 4 in all besides the move fact. "Unclear" when nothing beyond the slot passes: eval and line only.
   - The light calibration is `HELD_KINDS` (G2a2): held kinds never reach the plan. Full conformal calibration is G2f.
2. `PLAN_PROMPT`: the plan facts only. JSON out: one sentence per plan item, with fact ids.
3. `plan_check(reply, plan)`: per sentence, the v1 entity rules (squares, SAN, numbers, quality words, reason words) plus polarity (wins, loses, can, cannot, before, after must appear in the cited facts). A failed sentence becomes its cited facts' template sentences. A plan fact no sentence cites gets its template sentence. Plan recall is 100% by construction. Returns the sentences and the template share.
4. Docs, PR, merge.

## Size
- About 250 lines plus tests.

## Dependencies
- None.

## Self-review (docs/process/review-checklist.md)
1. Scope: first half of G2d. Pass. 2. Fixed decisions: LLM only phrases. Pass. 3. Dependencies: none. Pass.
4. License: own code. Pass. 5. Security: no endpoint change. Pass. 6. Tests first. Pass.
7. Done means: plan recall 100% tested here, fallback rate and rerun in G2d2. Pass.
8. Size: under 400. Pass. 9. No speculative code: G2d2 wires it. Pass. 10. Plain language. Pass. 11. Docs. Pass.
