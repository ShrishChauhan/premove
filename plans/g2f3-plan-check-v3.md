# Plan: G2f3, plan check v3 and a rerun on fresh pairs

- Status: built, then judge v10 (below). The rerun waits for a Groq budget.
- Session: G2f3 (Phase G). Follows G2f2 (#260): the template erred on 1.7% of claims, the plan on 2.9% of them.
- Branch: `feat/plan-check-v3`
- Date: 2026-12-18

## Diagnosis (offline, no LLM calls)
- Source: the G2f2 results file `ml/data/coach-eval/results-v8-test-pairs-v3-plan.jsonl` (gitignored).
- Method: rebuild each plan prompt from the stored facts and read the writer reply from the call cache. All 200 replies were cached. Then map each wrong claim to its sentence and cited facts.
- The judge marked 27 of 928 verifiable plan claims wrong.

| Cause | Wrong claims |
|---|---|
| Idea or outcome name not in the fact | 1 |
| Outcome word added (wins, loses, mate) | 0 |
| Wrong square or piece added by the writer | 0 |
| Other: the judge invents a field the sentence does not state | 14 |
| Other: the deep engine disagrees with the fact | 12 |

- Examples:
  1. "White mates in 1 after Qg4+ because it is the move that leads to mate." The writer added a reason clause to one fact. The judge read a mate-in-1 theme.
  2. "White plays Qg4+." The judge added "queen on d2 before". The sentence names no origin square.
  3. "Black plays Qxb2#." The judge added "captures a pawn". The sentence names no captured piece.
  4. "Bxg4 is the engine's best move." The sentence copies the fact. The deep engine prefers another move.
  5. "Ka3 is a blunder that costs White 46 points of win chance." Same fact content. The deep engine grades the cost differently.
- 611 of 815 plan sentences copy a fact word for word. 9 of the 27 wrong sentences are also wrong in the template arm.
- The bare move sentence draws more judge claims in the plan arm: 12 wrong of 312 verifiable claims, against 2 of 151 in the template arm.
- The plan says fewer facts (4.64 verifiable claims per answer, against 6.83 for the template). Slot errors (best move, grade) stay, so the share of wrong claims grows.
- Read: the writer adds almost nothing wrong. A stricter sentence check can remove at most one of the 27 wrong claims. Without the 14 judge inventions the plan would score 1.4% wrong.

## Steps (tests first)
1. `plan_check` v3 in `premove_chess/coach_plan.py`. A sentence falls back to its template when:
   - it names an idea or outcome stem its cited facts do not hold. Stems come from the fact kinds and the diagnosis: fork, pin, skewer, discover, overload, defend, battery, attack, threat, hang, trap, sacrifice, deflect, mate, check, develop, castle, connect, block, promot, material, advantage, equal, draw, decisive. "check" passes on a `+` in the facts, "mate" on a `#`.
   - it names a piece its cited facts do not hold. A SAN move in the facts names its piece.
   - it uses a cause phrase (because, so that, leads to, in order to, thanks to, therefore) with fewer than two cited facts. One fact cannot be its own reason.
   - The v2 rules stay: squares, SAN moves, numbers, quality and polarity words.
2. `PLAN_PROMPT`: name no idea, outcome or piece the facts do not name. Join a reason fact to another fact. `PROMPTS_VERSION` becomes v9 for new cache keys.
3. Pairs v4 in `coach_eval`: 200 fresh test pairs. They skip every v1, v2 and v3 test position and the v1 validation positions.
4. Offline replay: apply v3 to the stored G2f2 replies. Count wrong and correct claims in dropped sentences.
5. Docs: this plan, one line each in `docs/product/design-notes.md` and `docs/process/session-log.md`.

## Offline replay (v3 on stored G2f2 replies, no new calls)
- Method: rerun the v2 check and v3 on each cached reply. v2 rebuilt every stored answer. Claims in a dropped sentence count as removed. Its template sentence borrows the template arm's verdicts for the same text.
- v3 drops 22 of 815 sentences. Every drop is the cause rule. The idea and piece rules drop none.
- Removed: 1 wrong claim, 25 correct, 2 unverifiable. The 22 template sentences add about 19 correct and 0 wrong claims.
- Estimated plan error: 2.9% (27 of 928) before, 2.8% (26 of 921) after.
- Typical drop: "Rd8# is checkmate because it is checkmate." The v8 prompt reads as an order to use "because".
- Read: v3 removes filler, not error. The rerun will likely fail the gate.
- Two levers would move the gate, outside this PR:
  1. The judge invents origin squares and captured pieces (14 of 27). A judge rule "add no square or piece the sentence does not name" applies to both arms. Without those claims the plan scores 1.4% wrong.
  2. The move fact could name its origin square, so the judge has nothing to guess.

## Gate (fixed before the rerun)
- Pairs: `pairs-v4-test`, 200 pairs G2f2 never used.
- Pass: plan claim error at or under 1.7% (the template's G2f2 error), so also under the 2% gate.
- Fail: the API coach keeps the template. The next lever is the judge or the move fact, not the check.

## Rerun
- `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v4 --arms plan --min-interval 2 --max-tokens 180000`, once a day until 200 pairs finish.
- Then `uv run --package premove-ml python -m premove_ml.coach_eval score --split test --pairs v4 --arms plan`.

## Size and dependencies
- About 250 changed lines with tests. No new dependency.

## Self-review (docs/process/review-checklist.md)
1. Scope: plan check v3 and fresh pairs only. Pass. 2. Fixed decisions: the LLM only phrases engine facts. Pass.
3. Dependencies: none. Pass. 4. License: own code. Pass. 5. Security: no endpoint change, no key used. Pass.
6. Tests: `test_coach_plan.py` v3 cases first, a v4 pairs test in `test_coach_eval.py`. Pass.
7. Done means: ruff, mypy and pytest pass, the replay is reported, the gate is fixed. Pass.
8. Size: under 400 lines. Pass. 9. No speculative code: the replay script stays out of the repo. Pass.
10. Plain language. Pass. 11. Docs: design notes and session log. Pass.

## Judge v10 (feat/judge-v10, Dec 18)
- Goal: fix the judge before the Groq rerun on pairs v4. The writer is not the main error source.
- Changes, tests first:
  1. `JUDGE_PROMPT` asks for fields the sentence states only. It adds no origin square, captured piece or other unnamed square or piece.
  2. `guard_claims` in `coach_claims.py` drops each square or piece field its sentence does not name. A SAN move names its piece and destination. A claim that loses a needed field turns unverifiable.
  3. `score` adds `engine_disagreement`: wrong engine claims from a sentence that copies a fact word for word. It also adds `writer_error_rate`, the claim error without those claims.
  4. `PROMPTS_VERSION` becomes v10, so judge calls get new cache keys.
- Skipped: the move fact does not name its origin square. The text "White plays Qg4+." is the API coach's answer and sits in golden fixtures and about 25 wording tests. The guard already removes the origin-square guess.
- Gate: unchanged. It uses the total claim error (`error_rate`), at or under 1.7%. `writer_error_rate` is reported next to it, never in its place.
- Limit: a bare square counts as a pawn move, so it names a pawn.

### Offline replay (stored G2f2 judge outputs, no new calls)
- Method: apply `guard_claims` to the stored claims of `results-v8-test-pairs-v3-plan.jsonl`. Re-verify each changed claim. No changed claim needed the engine.
- Changed claims: plan 127 (12 were wrong), template 65 (2 were wrong). 2 wrong capture claims turn correct. The rest turn unverifiable.

| Arm | Error before | Error after | Disagreements | Writer error before | Writer error after |
|---|---|---|---|---|---|
| template | 1.68% (23 of 1367) | 1.59% (21 of 1319) | 15 | 0.59% | 0.46% |
| plan | 2.91% (27 of 928) | 1.79% (15 of 840) | 10 | 1.85% | 0.60% |

- The guard clears 12 of the 27 wrong plan claims. The diagnosis counted 14 judge inventions.
- Cost: 136 correct claims become unverifiable (88 plan, 48 template). The plan keeps 4.2 verifiable claims per answer.
- Read: the plan nears the gate but still misses 1.7% on this replay. Engine disagreement is 10 of its 15 wrong claims. The next lever is the facts engine depth, not the writer.

### Rerun
- `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v4 --arms plan --min-interval 2 --max-tokens 180000`, once a day until 200 pairs finish.
- Then `uv run --package premove-ml python -m premove_ml.coach_eval score --split test --pairs v4 --arms plan`.

### Self-review (docs/process/review-checklist.md)
1. Scope: judge prompt, parser guard and two score columns. Pass. 2. Fixed decisions: the engine stays the source of truth. Pass.
3. Dependencies: none. Pass. 4. License: own code. Pass. 5. Security: no endpoint, no key. Pass.
6. Tests: guard tests in `test_coach_claims.py`, a disagreement test in `test_coach_eval.py`. Pass.
7. Done means: ruff, mypy and pytest pass, and the replay is reported. Pass.
8. Size: under 300 lines. Pass. 9. No speculative code: the replay script stays out of the repo. Pass.
10. Plain language. Pass. 11. Docs: this plan, design notes and session log. Pass.
