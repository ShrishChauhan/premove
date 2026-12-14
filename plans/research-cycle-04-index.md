# Research cycle 4: ranked index (2026-12-14, extra run)

- Status: approved by the research loop (cycle 4), under the 2026-12-13 autonomy grant. Extra run on Shrish's request, to use expiring usage limits.
- Scope: ML and detector research only. From this cycle, product, UI and engagement research belongs to the design loop.
- The queue held 4 unbuilt plans, so the usual rule writes no new plans. Shrish asked for safe reach at the top, so the loop wrote that one plan only.
- Build order: (1) safe reach, (2) pair differential, (3) concept use, (4) king activity. Feed-forward still waits for the coach eval gate after G2f2.
- Fields drawn: ecology (landscape of fear), compilers (may versus must), military (key terrain). Robotics (pursuit and evasion) as an extra.

## Failures harvested
- Shrish's round 1 pair sample: 10 of 18 match (56%). He marked 11 unclear, Claude 6. Claude's reading is too lenient.
- Reach counts a piece lost on arrival (pair 27: queen takes a2, rook takes back). `_piece_reach` never checks the last square.
- Pair 2: Shrish sees a knight route to e5 that the outpost rule did not list. Logged for a later outpost review.

## Ranked ideas
- Scored table: `plans/research-c4-safe-reach.md`, "Ideas scored". Top: SEE on arrival (13), SEE-safe stops (12), inversion unit cases (11), engine route check (8, calibration only).

## Changes to queued plans
- Pair differential: builds after safe reach. Gate adds a Shrish sample at 90% match, since his audit shows Claude reads pairs too leniently.
- King activity: the king's target capture uses the new `see` function.
