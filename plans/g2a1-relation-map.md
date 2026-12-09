# Plan: G2a1, the rest of the relation map in Python

- Status: done. Built on 2026-12-09.
- Session: G2a, split in three: G2a1 (this, Python relations, facts, judge types), G2a2 (verifier agreement per kind, hanging rule from `plans/g2a-inputs-from-g1b.md`), G2a3 (TS port with shared fixtures).
- Branch: `feat/coach-relation-map`
- Date: 2026-12-09

## Goal
- Add the relations the design names (section 3.2): `fork`, `skewer` (the x-ray kind), `battery`, `sole_defender`, `overloaded`, `blocks`. Legal moves only, as in G1a.
- Each becomes a coach reason fact when the move creates it, and a judge claim type with its own check.

## Definitions (one line each, from the module docstring)
- `fork`: one piece attacks two or more enemy pieces that are each the king, worth more than it, or loose (`threatened`).
- `skewer`: a slider's line passes through one enemy piece to another enemy piece worth less or equal. The front piece is worth more than the slider or is the king. A pin is the opposite order.
- `battery`: two sliders of one side on one line with nothing between, both able to move along it (queen with bishop on a diagonal, queen or rook with rook on a rank or file).
- `sole_defender`: an attacked piece with exactly one defender that may legally recapture.
- `overloaded`: a piece that is the sole defender of two or more attacked pieces.
- `blocks`: the moved piece now stands on a line where an enemy slider attacked one of the mover's pieces before the move.

## Steps (in order, with file paths)
1. Tests first, `packages/chess-core-py/tests/test_relations.py`: one true and one false fixture per kind, plus the mirror suite over all of them.
2. `packages/chess-core-py/src/premove_chess/relations.py`: the six functions, frozen dataclasses as in G1a.
3. Tests first, then `coach_facts.py`: reason facts for relations the move creates (`fork`, `skewer`, `battery` by the mover, `overloaded` enemy pieces, `blocks`). `sole_defender` is a fact only when the move attacks the defended piece. Mirror suite extends.
4. Tests first, then `ml/src/premove_ml/coach_claims.py`: claim types with checks that use only python-chess attacks: fork (square, targets), skewer (slider, front, behind), battery (front, back), sole_defender (defender, target), overloaded (square, targets), blocks (square, slider, target). `JUDGE_PROMPT` lists them. `PROMPTS_VERSION` v4.
5. Docs, checks, handoff, diff review, PR, merge.

## Files
- Change: `relations.py`, `test_relations.py`, `coach_facts.py`, `test_coach_facts.py`, `coach_claims.py`, `test_coach_claims.py`, `coach_eval.py` (prompt and version).
- Docs: `docs/reference/glossary.md` (six kinds), `ml/model-cards/coach-eval.md` (claim types v4), `docs/product/design-notes.md`, HANDOFF.md, session log.

## Done means
- chess-core, ml and API coach tests pass. ruff and mypy clean on whole packages (CLAUDE.md lesson).
- Every new claim type has a true and a false case (existing test).

## Size
- About 380 lines of code. Tests on top.

## Dependencies
- None.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2a row, Python part only. Agreement and TS are G2a2 and G2a3. Pass.
2. Fixed decisions: engine and code make facts. Pass.
3. Dependencies: none. Pass.
4. License: own code. Pass.
5. Security: no endpoint. Pass.
6. Tests: first, named. Pass.
7. Done means: commands as in G1a. Pass.
8. Size: split to fit. Pass.
9. No speculative code: only the six named kinds. Pass.
10. Plain language: one-line definitions above. Pass.
11. Docs: listed. Pass.
