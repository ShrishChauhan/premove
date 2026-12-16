# Phase G and H rows

Copied on 2026-12-16 from the Claude Doc "Research-driven build plan: Phases F to I" (Dec 7). G2 was later replaced by G2a to G2f and G3 by G3a to G3d (`plans/coach-verified-fact-graph-design-2026-12-09.md`). The build loop marks a row's state here when it starts and ends.

Order (Dec 9): G4, G5, G7, G6, G8, G9, G10, G3a to G3c, G11, G12, G13, G3d, with one H after every two G. Since Dec 16 design rows are on hold and the core product comes first. Phase F is on hold for phones, so user-facing rows ship behind flags or randomized arms.

| Row | Branch | Scope | Done means | Deps | State |
|---|---|---|---|---|---|
| G4 | feat/why-check | A Why check lesson type. Before the answer, the user picks the reason from engine-built options. On or off is randomized per item and logged | Attempts store the arm. Playwright plays both arms | none | queued |
| G5 | feat/concept-detectors | Concept detectors | Done (G5a to G5m) | none | done |
| G6 | feat/concept-relevance | Compare detector output after the best move and the played move, with the eval loss. Concept facts in the coach, positional concepts in the weakness profile and concept cards | An audit of 30 outpost mistakes is recorded. Strategy cards unlock only for detected concepts | G5 | partly researched (G5g to G5m) |
| G7 | feat/similarity-keys | Keys in Postgres (theme, structure class, material signature, phase, rating window). Sibling retrieval from the puzzle table, recurrence counts over the user's games, one coach memory line from stored facts | 30 sibling queries audited. The memory line has tests. No new dependency | G5 | taken (Dec 16) |
| G8 | feat/item-elo | Per-card Elo for items, priors from puzzle ratings (Maia-2 priors after H3). Success target as a config value with arms 70, 80 and 90. The planner picks items by predicted success | Offline AUC and calibration in the worker match H1. Golden session updated | H1 | queued |
| G9 | feat/fsrs-retests | Missed patterns return as sibling re-tests on an FSRS schedule, graded by correctness plus think time against the E5 model. Licence check for py-fsrs (MIT) | Planner tests cover due re-tests. A re-test always uses a sibling, never the same board | G7, G8 | queued |
| G10 | feat/transfer-proof | Reworks the old D7 proof. Per-family miss rate in real games, with the H2 noise floor and minimum games, no verdict before week 3. Randomized order between leaks with close scores. Monday recap | A golden recap for a fixture user. The noise, sample and lag rules have tests | H2 | queued |
| G11 | feat/engine-cache | IndexedDB cache of engine results keyed by FEN and limits, so repeat positions skip the search | A returning guest's report reuses cached lines, with unit tests | none | queued |
| G12 | feat/human-advice | Human-optimal hint. Maia-2 at the user's rating proposes, Stockfish confirms within 50 cp. Hint type randomized per item. Only on devices that pass the H3 gates | The fallback works with Maia-2 off. The kill switch flag is tested | H3, H4 | queued |
| G13 | feat/loss-review | After an imported loss, offer a 2-minute review of the critical moment first, behind a flag with a control arm | The flag and arm are logged. Playwright covers both | none | queued |
| H1 | feat/learner-models | Rating-only logistic, single and multi-concept Elo, FSRS replay, forgetting curves on H0 data | AUC 0.72 or more and calibration error under 5 points, or a recorded miss | H0 | done (H1a, H1b: gate missed, recorded) |
| H3 | feat/maia-browser | Maia-2 rapid to ONNX. fp16 and int8 against fp32 on 10k positions: size, load time, p95 latency, memory on the test phone and budget phones. WASM against WebGPU. Licence check for onnxruntime-web (MIT) | Top-1 parity 99% or more, p95 within budget, memory under the ceiling, a fallback with Maia-2 off, a kill switch | none | queued (phone part waits for phones) |
| H4 | feat/human-optimal-offline | Human-optimal move rate on 2,000 mistakes at 1200 and 1600. Maia-2 difficulty prior on 20k puzzles | Card with both rates, go or no-go for G12 | none | done (G12 go) |
| H5 | feat/concept-labels | Stockfish 11 to 15 eval term traces on 10k mistakes. GPL binary only on Kaggle | Weak-label card | none | done |
| H6 | feat/sibling-embeddings (optional) | G7 keys against ChessLM (Apache-2.0) and the Maia-2 penultimate layer on 20k puzzles, precision at 10 | The card says the keys win, or names the embedding and the pgvector test | G7 | queued |
