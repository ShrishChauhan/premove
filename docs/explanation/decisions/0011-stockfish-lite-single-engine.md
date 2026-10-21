---
status: accepted
date: 2026-10-21
decision-makers: Shrish
---

# Use the Stockfish lite single-threaded build with a 50,000 node limit

## Context and problem statement

The instant report analyzes a visitor's last 50 games in the browser (ADR 0004). Session C2 had to answer three questions with measurements. Can the browser call the Lichess games export directly? Which engine package and build? Which search limit fits the time budget of about 60 seconds?

## Considered options

Engine builds:

1. `stockfish` 19.0.1, lite single-threaded build (`stockfish-19-lite-single`, 1.9 MB)
2. `stockfish` 19.0.1, full single-threaded build (`stockfish-19-single`, 99 MB)
3. `@lichess-org/stockfish-web` 0.5.0

Search limits, each with MultiPV 2: 50,000, 100,000 and 200,000 nodes, depth 10 and depth 12.

## Decision outcome

Chosen option: the `stockfish` lite single-threaded build, with a limit of 50,000 nodes per position and 4 engine workers. The reasons:

- It is 1.9 MB, loads in about 1 second or less and needs no cross-origin isolation headers.
- 50,000 nodes gives the same eval quality as 100,000 nodes at half the time. Depth 10 is fast but its evals are often wrong.
- A node limit takes a steady time per position. A depth limit varies a lot (see the p95 column).

No search limit gives good evals for a full 50-game report inside 60 seconds on a phone. The report must show partial results after the first 20 games, not use a weaker limit.

### Import: CORS confirmed

- Headless Chromium on `http://127.0.0.1:3000` fetched 50 games for two users. Both requests returned 200. Lichess sends `access-control-allow-origin: *`.
- The Samsung phone fetched 50 games in 3.0 s.
- Import time depends on the user: 2.8 s for `thibault`, 10.1 s for `DrNykterstein`. Games with Lichess evals make the export larger. The plan assumed 2 s.
- Lichess returns 404 to the default curl user agent. Browsers are not affected. Scripts that call the export must send a user agent.

### Real position count

The report analyzes the user's moves from the middlegame ply (Lichess `division`). It skips moves that have a Lichess eval.

| User | Games | User moves | From the middlegame | Without a Lichess eval |
|---|---|---|---|---|
| `thibault` | 50 | 1,915 | 1,432 | 207 |
| `DrNykterstein` | 50 | 2,004 | 1,451 | 10 |

Both test users analyze most of their games on Lichess. A visitor with no analyzed games needs about 1,450 positions. The budget below uses 1,300 to 2,000 positions.

### Speed

Each run analyzed the same 120 positions, with MultiPV 2 and 16 MB hash per worker. Positions per second (pos/s) is the wall-clock rate of the whole pool.

Laptop: Windows 11, 4 cores, 8 GB, Chrome 156 headless. Phone: Samsung Galaxy F55 5G (SM-E556B/DS), Android, 8 cores, Chrome 155.

| Limit | Workers | Laptop pos/s | Laptop median / p95 ms | Phone pos/s | Phone median / p95 ms |
|---|---|---|---|---|---|
| 50,000 nodes | 1 | 7.3 | 140 / 197 | 4.6 | 228 / 300 |
| 50,000 nodes | 2 | 10.6 | 187 / 314 | 7.4 | 285 / 369 |
| 50,000 nodes | 4 | 15.0 | 256 / 441 | 13.2 | 305 / 382 |
| 100,000 nodes | 4 | 6.8 | 579 / 863 | 6.7 | 641 / 789 |
| 200,000 nodes | 4 | 3.4 | 1,205 / 1,780 | 3.3 | 1,306 / 1,584 |
| depth 10 | 4 | 49.0 | 47 / 249 | 38.8 | 67 / 273 |
| depth 12 | 4 | 14.1 | 183 / 766 | 16.2 | 146 / 812 |

- Engine load time: 0.3 to 1.0 s on the laptop, 0.45 to 0.8 s on the phone.
- 4 workers on the 4-core laptop are only 2 times as fast as 1 worker.
- The 4x CPU throttle in Chrome DevTools slowed the workers by only 12 to 31 %. It does not model a slow phone. The phone numbers replace it.

### Memory

The bench measured the working set of the headless browser processes, minus a 240 MB baseline before any engine started.

| Workers | Peak engine memory |
|---|---|
| 1 | 39 to 51 MB |
| 2 | 103 to 107 MB |
| 4 | 216 to 228 MB |

Each lite worker uses about 50 to 55 MB.

### Quality

50 positions were analyzed at depth 18 with the lite build as the reference. Each limit was compared with it on the same positions, at 1, 2 and 4 workers.

| Limit | Same best move | Top eval more than 50 cp from depth 18 |
|---|---|---|
| 50,000 nodes | 54 to 62 % | 28 to 30 % |
| 100,000 nodes | 56 to 64 % | 28 to 30 % |
| 200,000 nodes | 60 to 70 % | 18 to 26 % |
| depth 10 | 50 to 54 % | 54 to 62 % |
| depth 12 | 50 to 56 % | 32 to 42 % |

The best-move match is low for every limit. Many positions have two or more moves of almost equal value, so the best move changes with depth. The eval gap matters more, because error size comes from the eval.

### Time budget

Phone, 4 workers, all positions of 50 games:

| Limit | 1,300 positions | 2,000 positions |
|---|---|---|
| 50,000 nodes | 98 s | 151 s |
| depth 12 | 80 s | 123 s |
| depth 10 | 33 s | 51 s |

Only depth 10 fits 60 seconds, and its evals are often wrong. With 50,000 nodes, the first 20 games (about 520 to 800 positions) take 40 to 60 s on the phone.

### Rejected options

- Full single-threaded build: each visitor must download 99 MB. That alone rejects it. Also, on the 8 GB laptop, 1 worker ran, but 2 workers stalled for more than 50 minutes. During a second run with the full build, the laptop ran low on memory and the run stopped.
- `@lichess-org/stockfish-web`: not measured (Decision 2 in the plan). It is AGPL-3.0-or-later. Its threaded builds need COOP and COEP headers, which break third-party embeds. It stays the fallback if the lite build fails later.

### Consequences

- Good: a 1.9 MB engine, no special headers, and about 50 MB per worker.
- Good: CORS works, so the import runs in the browser with each visitor's own rate limit.
- Bad: a full report takes about 100 to 150 s on a mid-range phone. C4 and C7 must show partial results after 20 games and keep the analysis going.
- Bad: the engine runs at 4 workers. A phone with fewer cores gets less speed. C4 sets the pool size from `navigator.hardwareConcurrency`, with 4 as the maximum.
- Lichess evals have no second-best move, so the critical vs obvious tag (MultiPV 2) cannot use them. C5 decides whether to re-analyze those positions.
- `/lab` is a spike tool. A production build returns 404 for it. C4 deletes or replaces it.
- `web/public/engine/` is filled from the pinned npm package by `web/scripts/copy-engine.mjs`. The engine files are not in git.

## Follow-up (C4)

- The pool needs the eval after each user move too. When the played move is not one of the 2 lines, a second search with MultiPV 1 runs on the position after the move.
- C4 laptop run, `german11`, 50 games: 801 user moves from the middlegame, 71 with Lichess evals, 730 for the engine. 51 % of engine moves needed the second search. So 50 games need about 1,100 searches, not 730.
- Phone run, Samsung Galaxy F55, Chrome 155, 8 cores, 4 workers, `german11`: 44 games parsed (6 skipped). 790 user moves, 91 with Lichess evals, 699 for the engine. 52 % needed the second search. No failed moves.

| Phone result | Value |
|---|---|
| Engine load | 0.5 s |
| First 20 games done (partial report) | 43 s |
| All games done | 88 s |
| Rate | about 8 user moves per second |

- `german11`'s games are short: 699 engine moves, against the 1,450 that C2 counted for a user with no Lichess analysis. The phone run passes the budget only for short games.
- Extrapolation for about 1,450 engine moves at the measured rate (both times scaled by 1,450 / 699): about 90 s to the partial report and about 180 s for all games. That misses the 60 s target for the partial report and the 150 s budget for the full report.
- Conclusion: C4b measures the two-pass idea (a shallow pass on every move, then 50,000 nodes only where the eval drops sharply) before C5 starts. C5 tags depend on which evals the pool produces.
- The laptop run took 325 s, with 206 s to the first 20 games. Another process kept about 2 of the 4 cores busy, so this number is not a speed result.
- `/lab` now runs the C4 pool. The bench moved to `web/e2e/lab-run.spec.ts`. The C2 speed grid is in commit eb4c434.

## Follow-up (C4b)

C4b measured two-pass analysis. A shallow pass runs on every engine move. A move is flagged when its shallow win-chance drop reaches a threshold. Only flagged moves would get the 50,000 node searches. The experiment changes nothing in the pool.

- Method: `/lab` runs the 50,000 node pass (the reference pass), then shallow passes at 5,000 and 10,000 nodes on the same moves. `web/app/lab/two-pass.ts` pairs the runs per move.
- Error levels are drops in the mover's win chance, 0 to 100: inaccuracy 5, mistake 10, blunder 15 points. These are the Lichess levels. Each level counts worse errors too.
- Recall is the share of reference errors that the shallow pass flags. It measures agreement with the 50,000 node pass, not with a deeper truth.
- Time is a projection, not an end-to-end run: shallow time plus the reference time of flagged moves. Workers do not split flagged moves perfectly, so the projection is slightly optimistic.
- A level with fewer than 20 reference errors is marked low confidence.
- Pass order: the reference first, then 5,000, then 10,000 nodes. Heat makes later passes on a phone look slower.
- Test user: `thibault` with Lichess evals ignored (Decision 1 C). 50 games, 1,402 engine moves, close to the 1,450 worst case.

### Laptop

4 cores, Chrome headless through Playwright. Another process kept about 1 of 4 cores busy, so the times are slower than a quiet laptop. The phone decides.

| Pass | Order | Partial | Total | Second search |
|---|---|---|---|---|
| 50,000 nodes (reference) | 1 | 117.6 s | 253.4 s | 41 % |
| 5,000 nodes | 2 | 16.9 s | 31.5 s | 40 % |
| 10,000 nodes | 3 | 14.5 s | 33.7 s | 40 % |

Reference errors: 256 inaccuracies or worse, 148 mistakes or worse, 99 blunders. No level is low confidence.

| Shallow | Threshold | Flagged | Recall inaccuracy (256) | Recall mistake (148) | Recall blunder (99) | Projected partial | Projected total |
|---|---|---|---|---|---|---|---|
| 5,000 | 1 | 39.4 % | 92.6 % | 95.3 % | 94.9 % | 78.9 s | 156.4 s |
| 5,000 | 2 | 31.2 % | 89.1 % | 95.3 % | 94.9 % | 67.9 s | 133.0 s |
| 5,000 | 3 | 25.2 % | 85.2 % | 94.6 % | 94.9 % | 57.8 s | 115.2 s |
| 5,000 | 5 | 17.4 % | 75.8 % | 89.2 % | 92.9 % | 46.3 s | 91.9 s |
| 10,000 | 1 | 38.6 % | 94.1 % | 97.3 % | 98.0 % | 76.7 s | 157.3 s |
| 10,000 | 2 | 30.9 % | 92.2 % | 96.6 % | 98.0 % | 68.0 s | 137.6 s |
| 10,000 | 3 | 25.5 % | 88.7 % | 95.3 % | 98.0 % | 59.1 s | 119.5 s |
| 10,000 | 5 | 18.0 % | 79.3 % | 92.6 % | 96.0 % | 47.5 s | 95.5 s |

- 10,000 nodes costs almost the same time as 5,000 and catches more blunders. Fixed cost per search dominates at these limits.
- Only 10,000 nodes at threshold 1 or 2 meets the recall bar (blunder 98 %, mistake 95 %, inaccuracy 90 %).
- Two-pass cuts the laptop total from 253 s to about 138 s at 10,000 nodes and threshold 2. The partial report drops from 118 s to about 68 s. The laptop misses the 60 s partial target, but it was busy.

### Phone

Samsung Galaxy F55 5G, Android, 8 cores, Chrome 155, 4 workers. `thibault`, Lichess evals ignored, 1,402 engine moves, 0 failed. The passes started at 0 s, 160 s and 179 s.

| Pass | Order | Partial | Total | Second search |
|---|---|---|---|---|
| 50,000 nodes (reference) | 1 | 61.6 s | 148.2 s | 40 % |
| 5,000 nodes | 2 | 8.5 s | 19.4 s | 41 % |
| 10,000 nodes | 3 | 14.6 s | 34.7 s | 40 % |

Reference errors: 257 inaccuracies or worse, 154 mistakes or worse, 102 blunders. No level is low confidence.

| Shallow | Threshold | Flagged | Recall inaccuracy (257) | Recall mistake (154) | Recall blunder (102) | Projected partial | Projected total |
|---|---|---|---|---|---|---|---|
| 5,000 | 1 | 39.7 % | 91.8 % | 94.8 % | 97.1 % | 42.2 s | 93.4 s |
| 5,000 | 2 | 32.1 % | 89.9 % | 94.8 % | 97.1 % | 37.6 s | 81.3 s |
| 5,000 | 3 | 26.7 % | 85.2 % | 92.9 % | 95.1 % | 33.3 s | 71.9 s |
| 5,000 | 5 | 17.8 % | 77.0 % | 88.3 % | 93.1 % | 23.7 s | 55.2 s |
| 10,000 | 1 | 38.4 % | 93.8 % | 96.8 % | 99.0 % | 46.5 s | 107.4 s |
| 10,000 | 2 | 30.8 % | 91.4 % | 95.5 % | 98.0 % | 40.1 s | 94.5 s |
| 10,000 | 3 | 25.5 % | 89.1 % | 95.5 % | 98.0 % | 36.3 s | 85.8 s |
| 10,000 | 5 | 18.0 % | 78.6 % | 92.2 % | 97.1 % | 30.6 s | 71.2 s |

- The reference pass alone took 62 s to the partial report and 148 s in total for 1,402 moves. It just misses the 60 s partial target.
- Two-pass at 10,000 nodes meets Decision 2 A at thresholds 1 and 2. No 5,000 node row meets it.
- Cowork recommends 10,000 nodes, threshold 1, for its margin. Recall: blunder 99.0 %, mistake 96.8 %, inaccuracy 93.8 %. Projected 47 s partial and 107 s total.
- On the phone, 10,000 nodes took about twice as long as 5,000 nodes. On the busy laptop the two took about the same time.
- The reference ran first, on a cool phone. The shallow passes ran after it and may be slightly slow from heat.
- Adoption, with an end-to-end run of the real pool, is a later session with its own ADR.
- C4c adopted 10,000 nodes at threshold 1. See [ADR 0012](0012-two-pass-engine-analysis.md). The 50,000 node limit stays the full search.

### Unflagged moves

Unflagged moves keep shallow evals and shallow lines. C5's critical vs obvious tag needs MultiPV 2 lines on every move. C5 must check whether shallow lines are good enough for it.

### If the phone misses the bar

If no threshold meets the bar on the phone, the adoption session chooses one of:

- a lower node limit for the reference search,
- fewer games in the partial report,
- MultiPV 1 on the search before the move.

## More information

- Plan: `plans/start-phase-c-session-lazy-locket.md`
- Bench: `web/e2e/lab-bench.spec.ts`. Run it with `LAB_BENCH=1 npx playwright test lab-bench` in `web/`.
- [ADR 0004](0004-engines-run-in-the-browser.md): engines run in the browser.
- `docs/product/phase-c-decisions.md`, "Import" and "Engine"
