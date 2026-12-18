# Research plan: sibling fallback for puzzles without a detector theme (cycle 9)

- Status: approved (cycle 9, 2026-12-17). Research loop, under the 2026-12-13 autonomy grant.
- Slot: any free slot after G9 part 2. Offline check first. No product change in this plan.
- Owner of code: the build loop. This file is a plan only.

## Problem
- H6: the G7 keys find siblings only for seeds with a detector theme. 4,598 of 13,264 motif-tagged puzzles have none.
- For those seeds every method is weak. ChessLM motif P@10 0.185, Maia-2 0.211, random about 0.11.
- G9 re-tests draw one sibling per due card. A seed with no sibling cannot be re-tested on a new board.

## Field and sources
- H6 model card `ml/model-cards/sibling-embeddings.md`.
- Lichess puzzle themes are CC0 and already in the catalog (cycle 7).
- Information retrieval: a backoff key when the main key is empty, as in language-model backoff.

## Design
1. Fallback key for seeds with no detector theme: share a Lichess motif theme, same phase, then the G7 order (material, structure, rating distance).
2. Tie-break by Maia-2 cosine, the best tie-break in H6 (keys+maia read P@10 0.465).
3. Reuse the H6 Kaggle job and its 20,000-puzzle sample. Only the 4,598 fallback seeds are queries.

## Gate (fixed before any run)
- The motif label is circular for this key, so it does not count.
- Outside-label P@10 0.20 or more (the keys reach 0.222 on their own seeds).
- Board read: Claude reads 20 fallback seeds and their top 10, method hidden, against Maia-2 cosine alone. Read P@10 0.35 or more, and above Maia-2 alone.
- Fail: seeds with no detector theme keep no sibling. G9 skips them, as today.

## Size
- About 80 lines: the fallback rule in `premove_ml.sibling_embeddings`, tests, report. Product wiring waits for a later plan.

## Risks
- Lichess motif themes come from the puzzle tagger. Some are coarse (for example "advantage"). Use only `sibling_embeddings.MOTIFS`.
- Devil's advocate: seeds with no detector theme may be ones our detectors cannot see because the motif is rare. Then siblings stay rare too. Proof: fewer than 10 candidates in the 200-point window for most fallback seeds. Report the pool size.

## Sources
- `ml/model-cards/sibling-embeddings.md` (H6)
- `plans/research-c7-puzzle-themes.md`
