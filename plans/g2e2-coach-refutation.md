# Plan: G2e2, refutation facts from forbid probes

- Status: done 2026-12-11. Refutes agrees 100% (26 of 26).
- Session: G2e2 (Phase G). G2e1 (#170) is merged. G2e3 then sends the probe positions from the browser to the API.
- Branch: `feat/coach-refutation`
- Date: 2026-12-11

## Goal
- Row G2e names three reasons: threat, refutation and prevention. G2e1 built two. This adds refutation.

## Design
- Forbid probe (design section 3.2): search a position without one move. `ForbidOracle.analyse_without(fen, uci)`. `EngineOracle` passes the other legal moves as root moves. `DictOracle` takes optional forbid rows.
- Refutation: the played move is a mistake or blunder at both depths, and every depth names the same first reply. Forbidding that reply must raise the mover's win chance by at least 10 points at every depth. Fact: "Nxa5 refutes Ra5." Claim type `refutes` (color, move). Certified, so it may back "because".
- A forced reply (one legal move) or an oracle without forbid rows gives no fact.
- Judge: new claim type `refutes`, checked at the verifier depth with its own code: the reply is legal, and forbidding it raises the mover's win chance by at least 5 points. One judge prompt line.
- Agreement report v8 on the eval positions. Under 98% joins `HELD_KINDS`.

## Steps (tests first)
1. Tests in `test_coach_why.py` (material oracle with forbid) and `ml/tests/test_coach_claims.py` (the judge check).
2. Code in `coach_facts.py`, `coach_why.py` and `premove_ml/coach_claims.py`. Judge prompt line in `coach_eval.py`.
3. Agreement v8. Docs, PR, merge.

## Size
- About 200 lines plus tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2e refutation. Pass. 2. Fixed decisions: engine facts. Pass. 3. Dependencies: none. Pass.
4. License: pass. 5. Security: no endpoint change. Pass. 6. Tests first. Pass.
7. Done means: agreement gate per kind. Pass. 8. Size: under 400. Pass.
9. No speculative code. Pass. 10. Plain language. Pass. 11. Docs. Pass.
