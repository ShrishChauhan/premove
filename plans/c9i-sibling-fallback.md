# Plan: the sibling fallback key (research cycle 9)

- Status: code built 2026-12-18, the Kaggle run follows. Self-reviewed, build loop on account B.
- Source: `plans/research-c9-sibling-fallback.md` (approved 2026-12-17).
- Branch: `feat/sibling-fallback`. One PR. Offline only, no product change.

## Task
- 4,598 sample puzzles carry a Lichess motif and no detector theme. The G7 keys give them no sibling.
- Test a backoff key: share a Lichess motif and the phase, then the G7 order, with Maia-2 cosine as the tie-break.

## Change to the gate (fixed before the run)
- The research plan asks for outside-label P@10 of 0.20 or more. That label is a subset of the motifs the key reads, so it is circular too.
- Replacement: hide one motif. For seeds with two or more motifs, the key loses one, picked by SHA-256 of `c9/<id>`. A sibling counts when it carries the hidden motif. The bar stays at 0.20.
- The hidden-motif score must also beat Maia-2 cosine alone, with the 95% interval above 0.
- The board read stays as planned: 20 seeds, top 10 of both methods, method hidden. Read P@10 of 0.35 or more, and above Maia-2 alone.
- All rules must pass. Fail: those seeds keep no sibling, as today.

## Build
- `sibling_embeddings.rank_fallback`, `held_out_bit` and `fallback_stats`. `run` adds a `fallback` block to the report and writes `fallback-lists.json` for the board read.
- `VERSION` v2. The H6 arms run again unchanged, so their numbers check the rerun.
- The Kaggle `siblings` job and its private input dataset are reused.

## Checks
- `uv run pytest ml/tests/test_sibling_embeddings.py -q -p no:cacheprovider`: pass.
- `uv run ruff check` and `uv run mypy` on both files: clean.
- The rerun gives the H6 motif P@10: keys 0.547, Maia-2 0.202.

## Product note
- A re-test card belongs to a detector theme (`sessions/retests.seed_keys`). A seed with no theme makes no card today.
- So a pass needs a second step before any user sees it: a card keyed by a Lichess motif.

## New dependencies, services or top-level folders
- None
