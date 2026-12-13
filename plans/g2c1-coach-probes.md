# Plan: G2c1, key-piece, pair and null-move probes in the browser

- Status: done. Built on 2026-12-09. Mid-phone timing done 2026-12-13 (below). Budget-phone timing waits for F12 phones. G2c2 adds the request field.
- Session: G2c1 (Phase G). First part of G2c. G2b (#161) and H2 (#162) are merged.
- Branch: `feat/coach-probes`
- Date: 2026-12-09

## Goal
- Design section 3 step 2: probes show which pieces matter. A key-piece probe removes one piece and searches again. A pair probe removes two of the five most important pieces. The null-move probe passes the move.
- Row G2c, done means: unit tests on probe selection, probe time measured on a real phone.
- Split: G2c1 builds selection, the runner and a lab page to time it. G2c2 adds the `probes` field to the coach request and the API client.

## Steps (tests first)
1. `packages/chess-core/src/probes.ts` (new), with `probes.test.ts`:
   - `keyProbes(fen)`: one probe per knight, bishop, rook and queen of both sides. The probe FEN drops the piece and any castling right of a removed rook. A probe is skipped when the side not to move would be in check, since that position is illegal.
   - `pairProbes(fen, effects)`: pairs of the 5 pieces with the largest effect, at most 10, with the same rules.
   - `effect(base, probe, owner)`: the owner's loss in win chance (0 to 100 points) when the piece is gone. Mates are bounded by the win chance curve.
2. `web/lib/coach/probes.ts` (new), with tests on a fake engine: `runProbes(engine, fen)` searches the base, every key probe, the top-5 pairs and the null move at `PROBE_LIMIT` (20,000 nodes), one at a time. Returns each probe's squares, eval, effect and ms.
3. `web/app/lab/probes/` (new, dev only like `/lab/session`): runs the probes on three fixture positions and shows probe count, total and slowest ms. Shrish opens it on his phone over Wi-Fi.
4. Checks: chess-core and web unit tests, typecheck, lint, format. Docs, PR, merge.

## Probe count
- A middlegame with 6 pieces a side gives 12 key probes, 10 pairs and 1 null move: 23 searches. The design budget is about 36 probes over two depths.

## Not in scope
- The coach request field, API and facts that use probe results (G2c2, G2d).

## Size
- About 300 lines plus tests.

## Dependencies
- None.

## Self-review (docs/process/review-checklist.md)
1. Scope: first half of G2c. Pass. 2. Fixed decisions: engine in the browser. Pass.
3. Dependencies: none. Pass. 4. License: own code. Pass. 5. Security: dev-only page, 404 in production. Pass.
6. Tests first. Pass. 7. Done means: phone timing needs Shrish's phone, asked after merge. Pass.
8. Size: under 400. Pass. 9. No speculative code: G2c2 consumes it next. Pass. 10. Plain language. Pass. 11. Docs. Pass.

## Phone timing (2026-12-13)
- Device: Shrish's mid-range Android phone (8 cores, Chrome 158), dev server over the phone hotspot. Three runs.
- Engine load: 1,164 ms cold, then 334 and 398 ms.

| Position | Probes | Total ms (3 runs) | Slowest probe ms |
|---|---|---|---|
| 1 | 25 | 2,499 / 2,668 / 2,643 | 169 / 165 / 144 |
| 2 | 26 | 2,573 / 2,832 / 2,854 | 130 / 126 / 128 |
| 3 | 24 | 2,421 / 2,442 / 2,495 | 108 / 116 / 132 |

- About 105 ms per 20,000-node probe on one worker, about 190,000 nodes per second.
- The design's 36-probe, two-depth explanation would take about 4 s on one worker. It runs before the session (prewarm), so the user does not wait. Probes in parallel workers would cut it.
- Budget phones are still unmeasured. They wait for the F12 phones.
