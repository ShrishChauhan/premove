# G2a inputs from the G1b run (2026-12-09)

Source: `ml/data/coach-eval/results-v3-test-template.jsonl`, the 4 hanging claims the 1,000,000-node capture line marked incorrect.

## Finding: SEE says "hanging", the engine says "taking it is not best"
- Bxf6 (pair at move 18): SEE wins the g5 knight with hxg5. But Bf6 also hits the e7 queen, so the capture line loses material.
- Qxg4 (move 20): the c4 knight is en prise. Black must first deal with the queen trade, so the capture line nets nothing.
- Ne4 "saves" the c3 knight (move 13): a two-attacker SEE on c3 gives +1. The engine line after the capture does not.
- g5 (move 17): the d5 knight is en prise, but White has a stronger move first.

## Cause
- SEE looks at one square. The judge's capture line looks at the whole board. Both are true in their own sense, but a user reads "hanging" as "they can just take it".

## Proposed rule for G2a (to test against verifier agreement)
- After-move `hanging`: state it only when the engine reply's shared first ply captures on that square. Otherwise leave it out, or later say "is attacked" as a weaker fact.
- `saves`: needs no engine line today. Measure its agreement. If under 98%, require that the engine's best line for the opponent after a null move takes the piece, or drop `saves` from the coach.
- Report agreement per kind (hanging, saves, attacks, pin, discovered, and the G2a kinds) on the v1 and v2 eval positions. Kinds under 98% do not ship (design section 9.2).
