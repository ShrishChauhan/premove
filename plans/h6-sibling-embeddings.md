# Plan: H6, sibling keys against embeddings

- Status: done 2026-12-17. The keys win. Results in `ml/model-cards/sibling-embeddings.md`.
- Session: H6 (Phase H), own worktree.
- Branch: `feat/sibling-embeddings`
- Date: 2026-12-17

## Goal
- G7 finds sibling puzzles with four keys: detector themes, structures, material and phase. Its audit of 30 top siblings found 26 with the same idea and 4 with the same theme only.
- H6 asks whether a learned position embedding finds better siblings. Two candidates: ChessLM and the Maia-2 penultimate layer.
- Done means: the card says the keys win, or it names the embedding and the pgvector test to run next.

## Candidates (checked 2026-12-17)
- ChessLM: `odestorm1/chesslm` on Hugging Face, code at github.com/bluehood/Encoder-ChessLM. Apache-2.0 on both. A 6-layer Transformer encoder, about 4.5M parameters, `config.json` and `model.safetensors`. Input: 64 squares with signed piece codes (P 1 to K 6, black negative) and a turn embedding. Output: 64 square vectors of 256. The repo's example mean-pools them into one 256 vector. Trained on masked pieces and the ply gap between two positions. Its card says it is not very sensitive to tactical detail.
- Maia-2 rapid (MIT, maia2 0.11.0): the 1,024-wide vector after `last_ln`, the input of the move head. Maia-2 needs a rating. Both sides use 1500 here, the middle bin.
- pgvector: not in the stack today (`docs/product/architecture-stack-and-costs.md` names no vector store). A winning embedding would need it.

## Data (one new small upload)
- 20,000 puzzles from the filtered catalog: rating deviation 80 or less, popularity 90 or more, 500 plays or more (`puzzle_catalog` rule). Ordered by md5 of the puzzle id. Columns: id, FEN, moves, rating, Lichess themes.
- The laptop builds `h6-puzzles.parquet` with DuckDB, about 3 MB. `kaggle_run data --job siblings` uploads it as `premove-sibling-embeddings-v1`.
- Every method embeds or keys the position after `Moves[0]`, the solver to move.

## Methods (all use the product filter)
The candidate pool for a seed is every other sample puzzle within 200 rating points of the seed. That is the G7 rating window, a filter in every method.
1. `keys`: the G7 rule. Shared detector theme and the same phase. Rank by exact theme set 2, same material 1, shared structure 1, then rating distance, then id.
2. `chesslm`: cosine of the mean-pooled ChessLM vectors.
3. `maia`: cosine of the Maia-2 penultimate vectors.
4. `keys+chesslm` and `keys+maia`: the keys filter and score, with cosine in place of rating distance as the tie-break. This tests an embedding as a reranker inside pgvector-free SQL.
5. `random`: a seeded shuffle of the pool. A floor, not a contender.

## Relevance labels (fixed before the run)
The keys must not define relevance. Two labels come from Lichess themes, one from a board read.
- Motif label: the seed and the candidate share a Lichess motif theme. Motifs are the allowlist in `sibling_embeddings.MOTIFS`: tactics (fork, pin, skewer, deflection, and so on), mate patterns, and attack and pawn themes. Left out: length (`oneMove`, `short`, `long`, `veryLong`), result (`mate`, `mateIn1` to `mateIn5`, `advantage`, `crushing`, `equality`), phase and endgame type, and source tags (`master`, `superGM` and similar).
- Outside label: the same, with only motifs the detectors never tag. The 10 detector themes share names with Lichess themes, so the motif label favours the keys. The outside label removes that edge. It is scored on seeds with one or more outside motifs.
- Board read: 20 seeds, picked by SHA-256 of `h6/<id>`. Claude reads each seed and each top-10 sibling of `keys`, `chesslm`, `maia` and the better hybrid, pooled and with the method hidden. Each pair is "same idea" (the sibling trains the same pattern, as in the G7 audit) or not.

## Queries
- A seed qualifies when it has a detector theme, one or more Lichess motifs, and the keys return 10 siblings. All methods answer the same seeds.
- The card also reports keys coverage: the share of motif seeds the keys can answer, and the embeddings' motif P@10 on seeds the keys cannot answer.

## Metric
- Precision at 10 (P@10): relevant siblings in the top 10, divided by 10. Mean over seeds.
- Paired bootstrap of the difference to `keys`: 2,000 resamples of seeds, seed 0, 95% interval.

## Decision rule (fixed before the run)
A challenger is `chesslm`, `maia`, `keys+chesslm` or `keys+maia`. It beats the keys when all of these hold:
1. Labels: motif P@10 is 5 points or more above the keys with the interval above 0. Or outside P@10 is 5 points or more above with the interval above 0, and motif P@10 is no more than 2 points below.
2. Outside label: P@10 is not below the keys (point estimate), unless rule 1 used it.
3. Board read: its P@10 is not below the keys'.
- No challenger beats the keys: the card says the keys win.
- One or more beat the keys: the best board-read P@10 wins, ties by motif P@10. The card names it and the pgvector test.

## Kaggle job
- New job `siblings` in `kaggle_run`: kernel `premove-sibling-embeddings`, dataset `premove-sibling-embeddings-v1`. maia2 with `--no-deps` as in H3. Also `huggingface_hub` and `safetensors` for ChessLM. Torch comes with the Kaggle image.
- ChessLM: our own module with the repo's layer names loads `model.safetensors` from the Hub. No ChessLM code is copied beyond the layer layout.
- Output folder `sibling-embeddings-v1`: `report.json`, `manifest.json` and `lists.json` (the 20 board-read seeds with each method's top 10 ids). No vectors leave Kaggle.
- Laptop: unit tests only. The job needs torch.
- H3 lesson: confirm the code dataset version is ready before the kernel push. `_upload` waits for "ready".

## Steps (tests first)
1. `ml/tests/test_sibling_embeddings.py`:
   - `motif_set` keeps allowlisted motifs and drops generic ones. `outside_set` drops detector themes.
   - `chesslm_planes` gives signed piece codes by square and the turn.
   - `rank_keys` filters by theme and phase, orders by score, rating distance, then id, and swaps in cosine for the hybrid.
   - `rank_cosine` keeps the rating window and drops the seed.
   - `precision_at_k` on known lists. `paired_bootstrap` gives 0 on equal arms and a positive interval on a clear gain.
   - `verdict` returns keys on a tie, names a challenger that passes all rules, and refuses one that fails the board read.
   - `build_inputs` on a tiny Parquet catalog applies the filter and the md5 order.
2. `ml/src/premove_ml/sibling_embeddings.py`: the pure parts, `--build`, the Kaggle run and `log_manifest`.
3. `kaggle_run`: the `siblings` job and its `data` case. Tests in `test_kaggle_run.py`.
4. Kaggle with `--limit 500`, then the full 20k. `fetch` to `ml/data/siblings/`.
5. Board read of `lists.json` with a scratch script that prints the SAN lines. Score the verdict with `--board-read`.
6. Card `ml/model-cards/sibling-embeddings.md`.

## Not in scope
- pgvector, a migration or any product change. A winning embedding gets a named test, not a build.
- A mating-piece key for the keys (seen in G7). The card may suggest it.

## Size
- About 330 lines of code plus tests.

## Dependencies
- None in `pyproject.toml` or `package.json`.
- Kaggle only: maia2 0.11.0 (MIT) with its imports as in H3, `huggingface_hub` (Apache-2.0) and `safetensors` (Apache-2.0) to fetch ChessLM. ChessLM weights: Apache-2.0.

## Docs
- `ml/model-cards/sibling-embeddings.md` (new), `ml/README.md` (the siblings job), `plans/phase-g-h-rows.md` (H6 row only), `docs/product/design-notes.md` (one line), `docs/process/session-log.md` (one line). HANDOFF.md stays untouched.

## Self-review (docs/process/review-checklist.md)
1. Scope: H6 only. No product change, no pgvector. Pass.
2. Fixed decisions: Postgres stays. Maia-2 stays an offline tool here. Pass.
3. Dependencies: Kaggle-only packages, each with a reason and licence. Pass.
4. Licence: ChessLM Apache-2.0, Maia-2 MIT. No GPL code. No Lichess lila code. Pass.
5. Security: no secrets, no endpoint. The kaggle CLI reads its own token. Pass.
6. Tests: named above, written first. Pass.
7. Done means: the card with P@10 per method and the verdict by the fixed rule. Pass.
8. Size: about 330 lines. Pass.
9. No speculative code: the hybrid arms test the cheapest way to use an embedding. Pass.
10. Plain language. The labels and the rule are fixed above. Pass.
11. Docs: listed. Pass.
