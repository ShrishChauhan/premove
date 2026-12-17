# Model card: sibling keys against position embeddings (H6)

- Session: H6
- Date: 2026-12-17
- Status: final. Verdict: the keys win.

## Task
G7 finds sibling puzzles with four keys: detector themes, structures, material and phase. H6 asks whether a learned position embedding finds better siblings. Two embeddings were tried: ChessLM and the Maia-2 penultimate layer. A winner would need pgvector, which the stack does not have today.

## Licences (checked 2026-12-17)
- ChessLM: `odestorm1/chesslm` on Hugging Face (`config.json`, `model.safetensors`) and github.com/bluehood/Encoder-ChessLM. Apache-2.0 on both. Our loader rebuilds the layer layout and loads the weights. No ChessLM code is copied.
- Maia-2 rapid: code and weights MIT (CSSLab, maia2 0.11.0).
- Kaggle-only packages: `huggingface_hub` and `safetensors`, both Apache-2.0. Nothing new in `pyproject.toml`.

## Data
- 20,000 puzzles from the filtered catalog (deviation 80 or less, popularity 90 or more, 500 plays or more), in md5 order of the id. Kaggle dataset `premove-sibling-embeddings-v1`.
- Every method keys or embeds the position after `Moves[0]`, with the solver to move. All 20,000 lines were legal.
- 13,264 puzzles carry a Lichess motif theme. 8,666 of those also carry a detector theme. The keys return 10 siblings for 8,611. Those are the queries.

## Methods
The pool for a seed is every other sample puzzle within 200 rating points. That is the G7 window, a filter in every method.
- `keys`: the G7 rule. Shared detector theme and the same phase, ranked by exact theme set, material, structure, then rating distance.
- `chesslm`: cosine of the mean-pooled ChessLM vectors (256).
- `maia`: cosine of the Maia-2 vector after `last_ln` (1,024), both ratings at 1500.
- `keys+chesslm` and `keys+maia`: the keys filter and score, with cosine in place of rating distance as the tie-break.
- `random`: a seeded shuffle of the pool.

## Labels and metric
- Motif label: seed and sibling share a Lichess motif theme. Length, result, phase, endgame type and source tags do not count. The list is `sibling_embeddings.MOTIFS`.
- Outside label: the same, with only motifs the detectors never tag. It removes the keys' edge from sharing names with Lichess. 4,761 queries have one.
- Board read: 20 seeds by SHA-256 of `h6/<id>`. Claude read each seed and the pooled top 10 of four methods, method hidden. A sibling counts when it trains the same pattern, as in the G7 audit.
- P@10: relevant siblings in the top 10, over 10. The difference to the keys has a paired bootstrap 95% interval (2,000 resamples of seeds).

## Decision rule (set before the run)
A challenger beats the keys when its motif P@10 is 5 points or more higher with the interval above 0, or its outside P@10 is, with motif P@10 at most 2 points lower. Its outside P@10 must not be lower than the keys', and its board-read P@10 must not be lower either.

## Results
Kaggle kernel `premove-sibling-embeddings` version 2, code commit 24677e0, 506 s. ChessLM took 180 s and Maia-2 200 s for 20,000 positions on CPU.

| Method | Motif P@10 | Diff to keys (95%) | Outside P@10 | Diff to keys (95%) | Board read P@10 |
|---|---|---|---|---|---|
| keys | 0.547 | | 0.222 | | 0.395 |
| chesslm | 0.164 | -0.383 (-0.390 to -0.376) | 0.139 | -0.083 (-0.089 to -0.076) | 0.120 |
| maia | 0.202 | -0.346 (-0.353 to -0.338) | 0.170 | -0.052 (-0.059 to -0.045) | 0.175 |
| keys+chesslm | 0.556 | +0.009 (0.006 to 0.012) | 0.236 | +0.014 (0.011 to 0.017) | 0.265 or more |
| keys+maia | 0.561 | +0.014 (0.011 to 0.016) | 0.244 | +0.022 (0.019 to 0.026) | 0.465 |
| random | 0.110 | -0.437 | 0.078 | -0.144 | not read |

- Verdict: the keys win. No challenger clears the 5-point bar on either label.
- Seeds the keys cannot answer (4,598 with a motif and no detector theme): ChessLM motif P@10 0.185, Maia-2 0.211. Random sits near 0.11. Neither embedding serves those seeds well.

### Board read (20 seeds, same-idea siblings in each top 10)

| Seed | Idea | keys | chesslm | maia | keys+maia |
|---|---|---|---|---|---|
| dEOcC | Discovered attack with check | 8 | 0 | 1 | 9 |
| Njyjv | Back-rank or promotion mate | 7 | 2 | 6 | 7 |
| KEojV | Queen mate in one | 8 | 0 | 1 | 9 |
| 0NyDh | Capture, desperado, recapture | 4 | 0 | 0 | 4 |
| 3iiz6 | Discovered attack with check | 8 | 2 | 2 | 8 |
| WFb0n | Rook skewer in an endgame | 5 | 1 | 2 | 6 |
| 9VRLU | Check that wins a loose piece | 3 | 2 | 2 | 2 |
| h3BNm | Sacrifice with check, then mate | 5 | 2 | 1 | 6 |
| LVqn9 | Sacrifice on the king's pawn cover | 0 | 2 | 3 | 2 |
| pkpG5 | Queen check forks a loose piece | 2 | 5 | 3 | 4 |
| VqYMG | Sacrifice with check, then mate | 2 | 0 | 1 | 2 |
| hDz41 | Check that wins a loose piece | 7 | 0 | 1 | 9 |
| BuuCn | Knight fork | 4 | 2 | 3 | 7 |
| ZOzjd | Pile up on a pinned piece | 0 | 0 | 0 | 0 |
| NwbZt | Queen check forks a rook | 6 | 2 | 7 | 8 |
| 8aET2 | Rook pins the queen to the king | 2 | 1 | 0 | 2 |
| fvM9g | Bishop attacks or traps the queen | 8 | 0 | 2 | 7 |
| MQBk7 | Discovered check wins the queen | 0 | 0 | 0 | 0 |
| ERRWE | Trap the knight after a fork | 0 | 0 | 0 | 0 |
| HBTyQ | Deflect a blocker to open a file | 0 | 3 | 0 | 1 |

`keys+maia` was the better hybrid on labels, so it was the hybrid read. `report.json` shows 0.265 for `keys+chesslm`. That is a floor: it counts only its siblings that also sat in the four lists read. The judgments are in `ml/data/siblings/board-read-v1.json` on the laptop.

## What this means
- ChessLM and Maia-2 alone find positions that look alike, not puzzles with the same idea. Their top 10 often shares pieces and pawn shape, rarely the tactic.
- The keys' top 10 is weaker than their top 1 (G7 audit: 26 of 30). Many top-10 slots go to puzzles that only share a broad theme such as mate in 2.
- `keys+maia` is the best arm on every measure. The gain is small on labels (1.4 and 2.2 points) and larger on the board read (0.465 against 0.395, better on 10 seeds, worse on 2). It stays under the fixed bar, so the keys stay. A rerun with more board-read seeds could change that.
- No pgvector test follows from this run.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.sibling_embeddings --build --table <puzzle_table.parquet>
uv run --package premove-ml python -m premove_ml.kaggle_run data --job siblings --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run push --job siblings --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job siblings --user <name>
uv run --package premove-ml python -m premove_ml.sibling_embeddings --score ml/data/siblings/sibling-embeddings-v1 --reads <board read JSON>
```

- Git commit: 24677e0 (the Kaggle run).
- MLflow: experiment `sibling-embeddings`, one run from `fetch`.

## Limits
- One reader, 20 seeds. The board read is a sanity check, not a gate on its own.
- The motif label shares names with five detector themes. The outside label and the board read cover that bias.
- The sample has 20,000 puzzles. The catalog has 1.68M, so the product pool per window is about 80 times larger. All methods face the same pool here.
- Maia-2 used one rating pair (1500). Other ratings were not tried.
- ChessLM mean-pools square vectors, as its example does. Other pooling was not tried.
