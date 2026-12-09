# Plan: G2a2, agreement per fact kind and the hanging rule

- Status: done. Built and run on 2026-12-09. Hanging and saves held.
- Session: G2a2 (Phase G), second part of G2a. G2a1 (#158) is merged.
- Branch: `feat/coach-agreement`
- Date: 2026-12-09

## Goal
- Design section 9.2: measure how often each relation fact agrees with its independent judge check. A kind under 98% does not ship to the coach.
- Apply the hanging rule from `plans/g2a-inputs-from-g1b.md`: state "is hanging" after the move only when the engine's reply takes that piece.

## Steps (in order, with file paths)
1. Tests first, `packages/chess-core-py/tests/test_coach_facts.py`:
   - Each relation fact carries `claim`, the typed claim the judge would extract (type and fields). Board-only kinds (move, check, capture, engine kinds) carry none.
   - Hanging rule: the HANG fixture with reply `h6g5` keeps the fact. The same position with reply `e8e7` drops it.
   - `HELD_KINDS` facts are never emitted.
2. `coach_facts.py`: `Fact.claim: Mapping[str, Any] | None = None` (last field, so the API is unchanged). The hanging rule uses the shared first reply ply. `HELD_KINDS = ()` until the measurement says otherwise.
3. Tests first, `ml/tests/test_coach_agreement.py`: with a `DictOracle`, every MAP fixture fact's claim verifies correct. The report counts per kind and flags kinds under 98%.
4. `ml/src/premove_ml/coach_agreement.py` (new): over all eval positions (pairs v1 validation and test, pairs v2 test), build facts at 100,000 nodes with the deep oracle, verify each fact's claim with the 1,000,000-node verifier, and write `ml/data/coach-eval/agreement-v4.json`. CLI: `--limit`, `--facts-nodes`. No LLM, so no Groq tokens.
5. Run it. Put every kind under 98% in `HELD_KINDS`, with the rate in a comment.
6. Docs, checks, handoff, diff review, PR, merge.

## Files
- New: `coach_agreement.py`, `test_coach_agreement.py`, this plan.
- Change: `coach_facts.py`, `test_coach_facts.py`.
- Docs: `ml/model-cards/coach-eval.md` (agreement table), `docs/product/design-notes.md`, `docs/process/issues-log.md` (close the hanging line), HANDOFF.md, session log.

## Done means
- chess-core, ml and API coach tests pass. ruff and `mypy ml/src ml/tests packages/chess-core-py` clean.
- `agreement-v4.json` lists every relation kind with n and rate. Kinds under 98% are held.

## Size
- About 250 lines of code plus tests.

## Dependencies
- None.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2a done-means (agreement per kind) only. Pass.
2. Fixed decisions: no change. Pass.
3. Dependencies: none. Pass.
4. License: pass. 5. Security: no endpoint, no secret. Pass.
6. Tests: first, named. Pass.
7. Done means: listed. Pass.
8. Size: about 250. Pass.
9. No speculative code: `claim` exists for this measurement and for G2d's sentence check. Pass.
10. Plain language: one rate per kind. Pass.
11. Docs: listed. Pass.
