# Plan: G2f1, fresh pairs, fact calibration and layer ablations

- Status: done 2026-12-12.
- Session: G2f1 (Phase G). G2e (#170, #173, #174, #175) is merged. G2f2 runs the LLM eval on the fresh pairs.
- Branch: `feat/coach-eval-v3`
- Date: 2026-12-11

## Goal
- Design section 9.3: fresh 200 pairs, frozen and hashed. A per-kind filter calibrated offline so kept facts have at most 2% error with 95% confidence. The test split must show error at or under alpha. Ablations show what each layer buys.
- This session does every part that needs no LLM. The LLM run waits for token budget (G2f2).

## Design
- Pairs v3: `calibration` (300 puzzle and 300 dump pairs from the validation sources) and `test` (100 and 100 from the test sources). Both skip every v1 and v2 position. Built once, then read. The card records each sha256.
- New `premove_ml/coach_calibration.py`:
  - Facts with no kind held. The 1,000,000-node verifier and the tablebase label each claim-carrying fact, as in the agreement check.
  - Clopper-Pearson upper bound per kind at 95%.
  - Keep a kind when its own bound is at most 2%. A kind with too few facts for that keeps only when it has no error and its family bound is at most 2%. Families: board relations, engine outcomes, probes.
  - Changed after the calibration run (2026-12-12): the per-kind rule needs 149 error-free facts per kind. 600 pairs gave none, and the family fallback held clean kinds (eval 0 of 28, refutes 0 of 68). The rule now bounds the kept facts as a pool, the design's own wording. A kind over 2% observed is held. If the pool bound is over 2%, the highest-rate kind is held until it is not. The fresh test split carries the unbiased check.
  - The kept set replaces the hand list in `HELD_KINDS` (written to the card and the constant).
  - Test check: the kept facts' error on test pairs, with its bound, must be at most 2%.
  - Ablations, no LLM, on the test pairs: all layers, no filter, no probes, no relations. For each: facts per pair, fact error with bound, share of unclear plans.
- Reports: `calibration-v1.json` and `ablation-v1.json`. Card: a new section in `ml/model-cards/coach-eval.md`.

## Steps (tests first)
1. `ml/tests/test_coach_calibration.py`: the bound against known values, the keep rule (own bound, family fallback, any error), ablation configs on a dict oracle, pairs v3 rules.
2. Code. Run on the laptop in the background (about 800 pairs, 3 engines).
3. Update `HELD_KINDS` from the result. Docs, PR, merge.

## Size
- About 260 lines plus tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2f, no-LLM part. Pass. 2. Fixed decisions: engine facts, LLM phrases. Pass. 3. Dependencies: none (scipy is not needed: the bound uses a beta quantile by bisection). Pass.
4. License: CC0 data. Pass. 5. Security: no endpoint. Pass. 6. Tests first. Pass.
7. Done means: the calibration and test check on the card. Pass. 8. Size: under 400. Pass.
9. No speculative code. Pass. 10. Plain language. Pass. 11. Docs. Pass.
