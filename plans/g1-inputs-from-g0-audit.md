# G1 inputs from the G0 hand audit (2026-12-08)

Findings from Shrish's v2 audit (`ml/data/coach-eval/audit-v2-test-pairs-v2`), checked against the facts and judge verdicts in `results-v2-test-pairs-v2.jsonl`. G1's plan must address each one.

## 1. The hanging fact ignores pins and the side to move (confirmed bug)
- Pair `7k/p1q2r1p/1p4R1/4p1Q1/1P1nP3/7R/P5PP/6K1 b`, move Ne2+. Fact: "After Ne2+, White's rook on g6 is hanging."
- The only attacker is the h7 pawn, pinned to the king by the rook on h3. Black has no legal capture on g6. White is also in check, so White moves next, not Black.
- Cause: `premove_chess.board_tags.hanging_pieces` counts pseudo-legal attackers. Its docstring says pins are ignored on purpose.
- Measurement risk: the judge verifies with the same function, so it marked the template and grounded claims correct. Error rates for `hanging` claims are understated until the verifier is independent.
- G1 fix: a coach-side hanging fact from legal captures that win material for the side to move, and a verifier that does not share code with the fact (for example a short engine check of the capture).

## 2. Raw LLM invents attacks through pieces and calls a mate a blunder (checker works)
- Answers 1 and 2 are the raw arm, which gets no facts. Claims like "the rook on a1 pins the queen on h1" (two pieces in between) and "Qf3+ is a blunder" (it mates) were all marked incorrect by the checker.
- So the claim check catches these. No change needed. It shows why the coach must stay grounded.

## 3. True claim, false reasoning (known gap, E7 limit 2)
- Claims 25 (Bd1) and 27 (dxc4). The sentence gives a false reason. The extractor keeps a true side fact, so the judge scores it correct.
- Per the audit rule, the hand audit scores the claim, not the sentence. Both stay "correct" for agreement, but the gap is real.
- G1 or G3: extract the reason as its own claim, or drop sentences whose reason is not a fact kind (`REASON_KINDS`).

## 4. Product notes, not G1
- Claim 30: a 50% win chance in a drawn ending reads as a coin flip. Consider saying "about level" or showing draw chance apart from win chance.
- Claim 4: the "best move" fact gives no reason. The coach could name the line's theme or the material won.

## Open audit items
- Claim 16 (Bxh3) is marked incorrect, but the note says it is the engine's best move. Shrish to confirm.
- Claims 11, 26 and 28 are now marked. The 10 completeness answers stay skipped.
- Note check (2026-12-09): notes on claims 11, 16, 25 and 27 argue against their verdicts. See `plans/claim-judge-research-2026-12-09.md` section 6.

## Added by the accepted design (2026-12-09)
- G1 also adds the mirror test harness and the golden cases from the 30 audited claims. See `plans/coach-verified-fact-graph-design-2026-12-09.md` sections 9 and 10.
