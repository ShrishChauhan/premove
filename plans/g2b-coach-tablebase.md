# Plan: G2b, tablebase facts and judge

- Status: done. Built and run on 2026-12-09.
- Session: G2b (Phase G). G2a (#158 to #160) is merged.
- Branch: `feat/coach-tablebase`
- Date: 2026-12-09

## Goal
- Design row G2b: exact facts for positions with 7 pieces or fewer, from the Lichess tablebase. "Drawn" wording.
- Done means: golden claims 22 and 30 settle by the tablebase.

## Findings before planning
- tablebase.lichess.ovh fails TLS on this network (a firewall re-signs it). tablebase.lichess.org works. The client uses the .org host.
- Claim 22: after Kd2, Black wins (category win, black to move). The claim "White 35%" is incorrect.
- Claim 30: after Ke3, the position is a draw. The claim "White 50%" is correct.

## Steps (tests first)
1. `premove_chess/tablebase.py` (new, no network): `Outcome` (win, draw, loss for the side to move), `Tablebase` protocol (`probe(fen)`), `DictTablebase`, `MAX_PIECES = 7`, `in_range(board)` (7 pieces or fewer, no castling rights), `outcome(category)`. Cursed wins and blessed losses count as draws (the 50-move rule decides the game). Other categories give None.
2. `coach_facts.facts(..., tablebase=None)`:
   - When the position after the move is in range and probed, the eval fact is exact: "After Kd2, Black wins with best play." or "the position is a draw with best play." It replaces the win chance. Claim: eval with state winning, losing or drawn.
   - New kind `result` when the move changes the outcome: "Kd2 turns White's draw into a loss." Claim: result with color, from and to.
3. Judge (`coach_claims.verify(..., tablebase=None)`):
   - eval in range: the tablebase decides. A win needs a stated chance of 70 or more, a loss 30 or less, a draw 35 to 65. States map to win, loss or draw. "drawn" joins the equal states.
   - New claim type `result`, checked by probing before and after the move.
4. `premove_ml/tablebase.py` (new): `LichessTablebase` with a JSON cache per FEN (`ml/data/coach-eval/cache/tablebase.json`), one request at a time, 60 s wait after a 429, browser user agent.
5. `coach_eval` and `coach_agreement` pass the tablebase to facts and the judge. JUDGE_PROMPT gains `result` and the drawn state. PROMPTS_VERSION v5.
6. Golden test: claims 22 and 30 settle with a `DictTablebase` of the recorded answers. CI needs no network.
7. Agreement run with the tablebase. Docs, handoff, PR, merge.

## Not in scope
- The API and browser do not probe the tablebase yet. G3 wires it into the chat lane.

## Files
- New: two `tablebase.py` modules and their tests, this plan.
- Change: `coach_facts.py`, `coach_claims.py`, `coach_eval.py`, `coach_agreement.py`, their tests, `test_coach_golden.py`.
- Docs: coach eval card, glossary (Tablebase outcome), design-notes, HANDOFF.md, session log.

## Size
- About 250 lines of code plus tests.

## Dependencies
- None. urllib only.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2b row only. Pass. 2. Fixed decisions: Lichess API, free and cached. Pass.
3. Dependencies: none. Pass. 4. License: API use, no lila code. Pass.
5. Security: no secrets, no endpoint. Pass. 6. Tests first, golden cases offline. Pass.
7. Done means: listed. Pass. 8. Size: under 400. Pass.
9. No speculative code: API wiring left to G3. Pass. 10. Plain language. Pass. 11. Docs listed. Pass.
