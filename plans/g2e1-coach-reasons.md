# Plan: G2e1, threat and prevention facts and certified reasons

- Status: done 2026-12-11. Prevents held at 97.1% agreement.
- Session: G2e1 (Phase G). Row G2e split: G2e1 builds the probes and the check in Python. G2e2 sends the probe positions from the browser to the API.
- Branch: `feat/coach-reasons`
- Date: 2026-12-11

## Goal
- Row G2e: but-for probes. Threat, refutation and prevention reasons. Certified reason edges only. Done means: no uncertified reason in any sentence on validation.
- Design sections 3.2 to 3.6: a "because" edge enters only if its probe passed.

## Design
- New `premove_chess/coach_why.py`. `facts()` calls it after the relation reasons.
- Threat (null-move probe after the move): the mover moves again. Its best move is a threat when it gains at least 10 points of win chance and wins material or mates. Both depths must name the same move. Fact: "After Ra5, White threatens Rxh5." Claim type `threat` (the judge already checks it). Skipped when the move gives check.
- Prevention (null-move probe before the move): the opponent's best move with a free turn is a threat by the same rule. The move stops it when that move is illegal after the move, or no longer wins material or mates. Fact: "c3 stops Black's threat Rxd4." Claim type `prevents`.
- Refutation: the line fact already names the reply. The forbid probe that certifies it needs searches without one move. It moves to G2e2 with the browser probes.
- But-for certification: a relation reason is certified when the threat move lands on a square its claim names, or the stopped threat starts or lands on one. `Fact.because` marks certified facts: threat, prevents, certified relations, mate, material and result.
- A position missing from the oracle (the API today) gives no threat or prevention fact.
- Sentence check v2: a reason word (because, so that) needs a cited fact with `because`. The plan listing marks those facts, and the plan prompt says so. Prompts v7.
- Impact: threat and prevention carry their gain. A certified relation takes the larger of its stake and the threat gain.

## Steps (tests first)
1. `tests/test_coach_why.py` with a material oracle (one-ply captures): the threat and prevention fixtures, check and missing-position skips, certification, the two-depth rule, the reason-word rule.
2. `coach_why.py`, `Fact.because`, the `plan_check` rule, the listing helper and prompt.
3. Agreement report v6 on the eval positions: threat and prevents must reach 98%, or join `HELD_KINDS`.
4. Docs, PR, merge.

## Size
- About 250 lines plus tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2e Python part. Pass. 2. Fixed decisions: engine facts, LLM phrases. Pass. 3. Dependencies: none. Pass.
4. License: pass. 5. Security: no endpoint change. Pass. 6. Tests first. Pass.
7. Done means: enforced by the check, measured on validation in the G2f run. Pass. 8. Size: under 400. Pass.
9. No speculative code: refutation deferred with a reason. Pass. 10. Plain language. Pass. 11. Docs. Pass.
