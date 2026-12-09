# Plan: G1a, legal hanging, pin and discovered facts

- Status: done. Built on 2026-12-09.
- Session: G1a (Phase G). First half of G1 in `plans/coach-verified-fact-graph-design-2026-12-09.md` section 10. G1b (two depths, Lichess eval DB, template rerun) follows.
- Branch: `feat/coach-relations`
- Date: 2026-12-09

## Goal
- Fix the G0 audit bug: `hanging_pieces` counts pinned attackers and ignores the side to move. Claim 5 (`Ne2+`, "White's rook on g6 is hanging") passed both the facts and the judge.
- Give the coach exact `hanging`, `pin` and `discovered` facts from legal moves only.
- Give the judge a hanging check that shares no code with the fact (two-key rule).
- Add the mirror test harness and golden cases from the 30 audited claims.

## Steps (in order, with file paths)
1. Tests first, `packages/chess-core-py/tests/test_relations.py`, hand-built FENs with both kings:
   - SEE: a pawn takes an undefended knight wins 3. A queen takes a pawn defended by a pawn loses 8. A pinned attacker is skipped. An x-ray recapture (rook behind rook) counts. En passant and promotion captures work.
   - `hanging(board)`: lists only pieces of the side not to move with SEE above 0 for the side to move. The claim 5 FEN after `Ne2+` gives no hanging g6 rook.
   - `threatened(board, color)`: the same rule as if the other side moved next. Empty for the side to move when it is in check.
   - `pins(board)`: absolute pins (to the king) and relative pins (to a more valuable piece). A piece between two of its own pieces is not pinned. A pinned piece really loses legal moves: a property check over every fixture.
   - `discovered(board, move)`: a move that opens a line from the mover's slider to an enemy king or to a piece worth more than the slider, or a hanging piece. Discovered check is included.
   - Mirror suite: each fixture and its `board.mirror()` give mirrored relations.
2. `packages/chess-core-py/src/premove_chess/relations.py` (new): `see`, `hanging`, `threatened`, `pins`, `discovered`. Small frozen dataclasses with squares and colors, so the mirror test compares data, not text. SEE takes the least valuable legal capturer at each step, so pinned pieces drop out.
3. `coach_facts.py`:
   - `hanging` facts from `relations.hanging(after)`: only the side not to move. The text stays "After {san}, {color}'s {piece} on {sq} is hanging.", so the judge prompt needs no new wording.
   - `saved` and `new_attacks` use `threatened`, so pins and checks count.
   - New `pin` fact: "After {san}, the {piece} on {sq} pins {color}'s {piece} on {sq} to the {piece} on {sq}." Only pins that the move creates.
   - New `discovered` fact: "{san} opens the {piece} on {sq} onto {color}'s {piece} on {sq}."
   - Tests first in `tests/test_coach_facts.py`: claim 5 position gives no hanging fact, a pin and a discovered fixture each give their fact, the mirror suite over every fact fixture (swap colors and ranks in the text).
4. `board_tags.hanging_pieces` stays. Its docstring already says pins are ignored. The blunder labels and theme features rely on it, and changing it would move their frozen results.
5. Judge, `ml/src/premove_ml/coach_claims.py`:
   - Independent hanging check. The capturing side must be to move: if the owner is to move, push a null move, unless the owner is in check, then the claim is incorrect. Correct if a legal capture on the square exists and the verifier's capture line (capture plus `LINE_PLIES` engine plies) gains material for the capturer, by `material_gain`. No `relations` or `board_tags` import.
   - Claim types `pin` (pinner, pinned, behind) and `discovered` (move, slider, target). Pin check: the pinned piece has a pseudo-legal move off the line that is illegal (absolute), or that lets the pinner win the piece behind by the verifier line (relative). Discovered check: the slider attacks the target after the move and not before.
   - `JUDGE_PROMPT` lists the two new types. `PROMPTS_VERSION` becomes v3, so the cache keys change.
   - Tests first in `ml/tests/test_coach_claims.py` with `DictOracle` lines.
6. Golden cases, `ml/tests/fixtures/coach-golden-v2.json` (new, 30 rows: FEN, move, claim, hand verdict) and `ml/tests/test_coach_golden.py`:
   - Board claims (capture, check, piece_on, hanging) run in CI. Claim 5 must be incorrect and claim 19 correct.
   - The four documented sentence-versus-claim cases (11, 16, 25, 27) are listed as known and asserted at their current judge verdict.
   - Engine claims are scored in the G1b rerun, not in CI.
7. Docs, checks, handoff, diff review, PR, merge with tools/merge-pr.ps1.

## Files to create or change
- New: `relations.py`, `test_relations.py`, `coach-golden-v2.json`, `test_coach_golden.py`, this plan.
- Change: `coach_facts.py`, `test_coach_facts.py`, `coach_claims.py`, `coach_eval.py` (prompt, version), `test_coach_claims.py`.
- Docs: `ml/model-cards/coach-eval.md` (judge v3 types, under "Changes after v2"), `docs/reference/glossary.md` (SEE, relation), `docs/product/design-notes.md`, HANDOFF.md, session log.

## Tests (written first for chess logic)
- Listed in steps 1, 3, 5 and 6. API tests (`api/tests/test_coach_facts_input.py`, `test_coach_gateway.py`) must still pass: the API calls the same `facts`.

## Done means (each check has a command and its expected result)
- `uv run --package premove-chess pytest packages/chess-core-py -q -p no:cacheprovider`: all pass.
- `uv run --package premove-ml pytest ml/tests -q -p no:cacheprovider`: all pass.
- `uv run --package premove-api pytest api/tests -q -p no:cacheprovider -k coach`: all pass (no database needed for these).
- `ruff check`, `ruff format --check`, `mypy` on the three packages: clean.
- Golden test: claim 5 incorrect, claim 19 correct.

## Size
- About 380 changed lines of code, plus tests and the fixture. The TS port waits for G2a, which ports the whole relation map at once.

## Dependencies
- None. The design suggests a property-test library. Not needed here: the pin property runs over the hand fixtures and the 30 golden positions.

## Not in G1a
- Two depths, the Lichess eval DB and the template rerun (G1b). TS relations (G2a). Tablebase cases 22 and 30 (G2b). Reason extraction (G2e).

## Self-review (docs/process/review-checklist.md)
1. Scope: G1 audit inputs only. Pass.
2. Fixed decisions: the engine stays the source. The API still runs no engine. Pass.
3. Dependencies: none. Pass.
4. License: own code. No lila or chessground code. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named and first. Pass.
7. Done means: commands listed. Pass.
8. Size: near 400 with G1b split out. Pass.
9. No speculative code: only the relations the audit needs (hanging, pin, discovered). Pass.
10. Plain language: SEE is explained in the module docstring and glossary. Pass.
11. Docs: listed. Pass.
- Decision kept: `hanging_pieces` is not changed, so frozen E-phase results stay valid.
