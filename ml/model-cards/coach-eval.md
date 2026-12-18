# Model card: coach evaluation

- Session: E7 (v1), G0 (v2, coach gateway PR 3b)
- Date: 2026-11-22, v2 on 2026-12-09
- Status: final for v2. The 3% gate fails. Read the v2 section first. The E7 sections below it are v1.

## Version v2 (G0)

### What changed from v1
- Facts at 100,000 nodes, the product's item depth (`ITEM_LIMIT`). The verifier runs 1,000,000 nodes.
- Reasoning facts built by code, new claim types and check rules, prompts v2 frozen on validation before the test run.
- Fresh test pairs: `pairs-v2-test`, 100 pairs by the v1 rule from positions not used in v1, sha256 `54b99ed80987833b6bd80221b61dd8fa4c28ec35b6dcd28d7db2f2561c8fd7ae`. The v1 changes were designed on the v1 test pairs, so a pass there would prove little.
- Same writer and judge models as v1, Groq free tier.

### Gate
- Rule fixed in the plan: `grounded_post` under 3% incorrect claims, with fallback to the template in at most 30% of answers.
- Result: **fail**. `grounded_post` is at 5.4% (3.1% to 8.1%). Fallback is 0%, so the LLM still does the work. Even the template arm misses 3%, so the gap is in the facts, not the writer.

### Results on pairs-v2-test

100 pairs. No judge reply failed to parse.

| Arm | Incorrect | 95% interval | Checked claims per answer | Unverifiable | Theme incorrect | Fallback | Sentences dropped |
|---|---|---|---|---|---|---|---|
| raw | 63.3% | 58.3% to 68.7% | 3.76 | 36.9% | 100% (4 of 4) | 0% | |
| grounded_pre | 5.3% | 3.1% to 8.1% | 5.26 | 9.6% | 14.3% | 0% | |
| grounded_post | 5.4% | 3.1% to 8.1% | 5.22 | 7.9% | 14.3% | 0% | 4.0% |
| template | 4.1% | 2.4% to 6.4% | 7.00 | 17.9% | 7.5% | 0% | |

- Raw minus grounded_pre: 52.7 to 63.6 points, 95% interval.
- Against v1 on its own pairs: grounded_post 10.8% to 5.4%, template 9.5% to 4.1%. The pairs differ, so read this as direction, not size.
- The v2 pipeline did not run on the v1 pairs. The v1 rows below come from the E7 code.

### Incorrect claims by type (v2)

| Type | raw | grounded_post | template |
|---|---|---|---|
| best_move | 2 / 2 | 5 / 87 | 6 / 100 |
| move_quality | 46 / 53 | 7 / 87 | 7 / 100 |
| eval | | 4 / 63 | 5 / 100 |
| line | | 4 / 24 | 7 / 97 |
| piece_on | 7 / 65 | 3 / 89 | 0 / 59 |
| capture | 30 / 53 | 2 / 41 | 0 / 41 |
| hanging | 33 / 37 | 1 / 45 | 0 / 81 |
| attacks | 38 / 54 | 0 / 21 | 0 / 31 |
| threat | 40 / 44 | | |
| purpose | 18 / 23 | 0 / 6 | 0 / 6 |
| theme | 4 / 4 | 2 / 14 | 3 / 40 |
| check | 2 / 20 | 0 / 33 | 0 / 33 |

25 of the 29 template errors and 20 of the 28 grounded_post errors are engine-depth types: best_move, move_quality, eval and line. Facts at 100,000 nodes still disagree with the verifier at 1,000,000 nodes. G1 states a fact only when two depths agree.

### Hand audit (v2)
- Shrish checked 30 random judged claims on a one-item-at-a-time page (`premove_ml.audit_ui`).
- Agreement as scored: 25 of 30, 83%. The noise test passes.
- The 5 disagreements:
  - Claim 5: the judge is wrong. The fact says White's rook on g6 hangs after Ne2+. The only attacker, the h7 pawn, is pinned to its king, and White is in check. `hanging_pieces` ignores pins, and the judge checks with the same function. So `hanging` error rates in all arms are too low.
  - Claims 11, 25 and 27: the sentence gives a false reason, and the extracted claim is a true side fact. The audit rule scores claims, so these count as disagreements here and as true claims for the judge (v1 Limits, item 2).
  - Claim 16: "Bxh3 is a good move. It costs 1 point." Shrish marked it incorrect and noted it is the engine's best move. A best move can cost 1 point when the Lichess eval and the engine disagree by depth.
- Completeness (10 answers) was skipped. It measures claims the judge failed to extract, not the gate. Shrish found most raw answers wrong for reasons the claim types cannot express, such as attacks through blocking pieces. The v1 audit already showed raw answers lose claims (12 in 5 answers).

### Cost
- 0 dollars. 500 live calls. Tokens: writer 51,358, judge 430,801, over several daily chunks under Groq's 200,000 tokens per model per day.

### Reproduce (v2)

```
uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v2 --min-interval 2 --max-tokens 180000
uv run --package premove-ml python -m premove_ml.coach_eval score --split test --pairs v2
uv run --package premove-ml python -m premove_ml.coach_eval audit --split test --pairs v2
uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/coach-eval/audit-v2-test-pairs-v2
uv run --package premove-ml python -m premove_ml.coach_eval audit-score --split test --pairs v2
```

- Git commit of the last run: `a06c672`
- MLflow run id: `f4ecc2e309f648c3a30e2c16cd87b467`

### Limits (v2)
1. `hanging` facts ignore pins and the side to move, and the judge shares the code. Errors of this kind are not counted.
2. Engine depth still drives most errors in the grounded and template arms.
3. False reasons pass when the claim types cannot express them.
4. 100 pairs from one CC0 source, as in v1.

## Changes after v2 (G1a, prompts v3)
- Facts: `hanging` now lists only pieces of the side not to move that the side to move wins by legal captures (SEE). Pinned attackers drop out. New `pin` and `discovered` facts. `saves` and `attacks` use the same legal rule.
- Judge: claim types `pin` and `discovered`. The `hanging` check plays each legal capture plus the verifier's reply line and counts material. It shares no code with the facts.
- Golden cases: `ml/tests/fixtures/coach-golden-v2.json` holds the 30 audited claims. CI checks the 12 board claims. Claim 5 now scores incorrect, as the audit said.

## G1b result: two-depth facts (prompts v3, gate passes)
- Change: an engine fact is stated only when the facts engine (100,000 nodes) and a deep answer agree. The deep answer is the Lichess cloud eval at depth 20 or more, else a 300,000-node search. Rules: same best-move verdict, same grade, win chances within 5 points, same mate, only the shared plies of the line, the same material, themes on both lines.
- Gate, fixed in `plans/g1b-coach-depth-facts.md`: template arm on the frozen E7 test pairs (pairs v1) under 9.5% incorrect claims.
- Result: **pass**. Template arm 2.6% (1.5% to 4.0%), 6.46 verifiable claims per answer, 16.0% unverifiable. E7 on the same pairs: 9.5%. MLflow run 875932c3fce44867b31c2b3f51e07c64. Verifier 1,000,000 nodes.
- Errors (17 of 646): best_move 4, move_quality 4, hanging 4, piece_on 2, eval 1, line 1, defends 1. Depth types fell from 57 of 59 errors in E7 to 10 of 17.
- Abstentions: best move left out in 11 of 100 answers, grade in 4, eval in 4, line in 18.
- Lichess eval DB hits by ply: 0 to 19, 12 of 15 positions. 20 to 39, 1 of 69. 40 and up, 0 of 105. The DB helps only in openings, so the 300,000-node search does most of the work.
- Cost: 151,219 judge tokens, 98 live calls, 22 minutes. The run used the G1b branch code on top of commit f9614f4, which the manifest records.
- Limit: facts nodes also rose from E7's 10,000 to 100,000, so the 9.5% to 2.6% drop mixes both changes. G2f runs the one-depth ablation on fresh pairs.
- Limit: 4 hanging claims fail the 1,000,000-node capture line. The SEE fact and the engine line disagree on those. G2a reports agreement per kind and holds any kind under 98%.
- Reproduce: `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v1 --arms template`, then `score` with the same flags.

## Changes after G1b (G2a1, prompts v4)
- Facts and judge claim types for fork, skewer, battery, sole defender, overloaded piece and block. The judge checks each with python-chess attacks only, not the relation code.
- No new numbers. G2a2 measures the agreement of each fact kind with its check.

## G2a2: agreement per fact kind (design section 9.2)
- Each relation and reason fact carries the typed claim the judge would extract. `coach_agreement` verifies it with no LLM: 210 eval positions (pairs v1 validation and test, pairs v2 test), facts at 100,000 nodes with the deep oracle, verifier at 1,000,000 nodes. 11 minutes. Report: `ml/data/coach-eval/agreement-v4.json`.
- Rule: a kind under 98% is held (`HELD_KINDS`) and never stated.

| Kind | Facts | Agreement | Ships |
|---|---|---|---|
| attacks | 51 | 100% | yes |
| battery | 42 | 100% | yes |
| sole_defender | 32 | 100% | yes |
| pin | 22 | 100% | yes |
| fork | 13 | 100% | yes |
| skewer | 13 | 100% | yes |
| develops | 12 | 100% | yes |
| discovered | 5 | 100% | yes |
| blocks | 5 | 100% | yes |
| connects | 5 | 100% | yes |
| overloaded | 1 | 100% | yes |
| castling | 1 | 100% | yes |
| saves | 49 | 98.0% (48 of 49) | no, held |
| hanging | 30 | 80.0% (24 of 30) | no, held |

- Hanging stays under the gate even with the reply rule (the engine's reply must take the piece). SEE wins the piece on its square, but the deep capture line often nets no material. G2e's threat and refutation reasons are the next try.
- Small samples: overloaded and castling have 1 fact each. G2f measures again on 200 fresh pairs.

## G2b: tablebase facts (design section 10)
- Positions with 7 pieces or fewer use the Lichess tablebase (`tablebase.lichess.org`, cached in `ml/data/coach-eval/cache/tablebase.json`). The eval fact states the exact result ("Black wins with best play", "a draw with best play"). A new `result` fact says when the move changes it ("Kd2 turns White's win into a loss").
- The judge lets the tablebase decide eval claims in range: a stated chance of 70 or more for a win, 30 or less for a loss, within 15 of 50 for a draw. Result claims need the tablebase.
- Golden claims 22 and 30 now settle by the tablebase, offline, with recorded answers.
- 8 of the 210 eval positions are in range. Before G2b, 1 of their 7 win-chance facts contradicted the tablebase (claim 22: "35%" in a lost position). Agreement report `agreement-v5.json`: every stated kind at 100%. Tablebase facts pass by construction, since the tablebase is also their check.
- Prompts v5: the judge prompt adds `result` and the drawn state.

## G2f1: fact calibration and layer ablations (design section 9.3, no LLM)

- Pairs v3: `pairs-v3-calibration` (600 pairs, validation sources, sha256 `aca8f990896560dec3bd9a71b25ce56566d257f8166ab7e5a0e51b6c1c583d1b`) and `pairs-v3-test` (200 fresh pairs, test sources, sha256 `ff308423ba31f64d69212a6c6abe40a0b17521fdaa3fb8a66263722f69cfabf1`). Neither holds a v1 or v2 position.
- Labels: the 1,000,000-node verifier and the tablebase check every claim-carrying fact, with no kind held. Code: `premove_ml.coach_calibration`.
- Keep rule: the kept facts as a pool must have a one-sided 95% Clopper-Pearson bound of 2% or less. A kind over 2% observed is held. The per-kind rule in the plan was dropped after the run: it needs 149 error-free facts per kind, and 600 pairs gave none.

Calibration (600 pairs), claim-carrying facts by kind:

| Kind | Facts | Errors | Decision |
|---|---|---|---|
| hanging | 89 | 16 | held (18%) |
| saves | 130 | 13 | held (10%) |
| prevents | 171 | 2 | kept by this rule, held by the judge agreement gate (97.1%) |
| threat | 122 | 2 | kept |
| refutes | 68 | 0 | kept |
| 14 relation and engine kinds | 561 | 0 | kept |

- Held kinds match `HELD_KINDS` (hanging, saves, prevents). No code change to the filter.

Test check and ablations (200 fresh pairs):

| Arm | Facts per pair | Checked facts | Errors | 95% bound | Unclear plans |
|---|---|---|---|---|---|
| All layers | 7.47 | 273 | 0 | 1.1% | 15% |
| No filter | 8.07 | 393 | 7 | 3.3% | 14% |
| No probes | 7.13 | 205 | 0 | 1.5% | 17% |
| No relations | 6.50 | 79 | 0 | 3.7% | 22% |

- Test check: pass. Kept facts show no error in 273, bound 1.1%, under the 2% target.
- The filter removes all 7 errors (hanging 4 of 20, saves 3 of 44). Probes add 0.3 facts per pair and cut unclear plans from 17% to 15%. Relations cut them from 22% to 15%.
- Not yet measured: the LLM's faithfulness on these pairs (G2f2) and the hand audit.

## G2f2: LLM faithfulness on fresh pairs (prompts v8, 2026-12-18)
- Run: `coach_eval run --split test --pairs v3 --arms plan`, five daily Groq budgets, then `score`. MLflow run 5a90a8cc.
- Models: qwen3.8-27b writes, gpt-oss-120b judges. Invalid judge JSON 0.0%.

| Arm | Claim error | 95% interval | Verifiable claims per answer | Unverifiable | Reason error |
|---|---|---|---|---|---|
| Template | 1.7% | 1.0% to 2.4% | 6.83 | 15.2% | 2.9% |
| Plan | 2.9% | 1.9% to 4.1% | 4.64 | 10.6% | 1.8% |

- G2f gate (2% or under): template passes, plan fails.
- G2d3: the intervals overlap and the plan gives fewer unverifiable claims, so the rule allows a switch. The API coach keeps the template, because the plan misses the 2% gate.
- Plan theme error is 50% on few theme claims. The plan fallback rate is 0.5%.
- Still open: the hand audit of 50 answers.

## Puzzle themes (G6b)
- Question: can Lichess puzzle themes (CC0) be the second key for our relation facts? Plan: `plans/g6b-puzzle-themes.md`.
- Sample: 2,000 train-split puzzles. Six theme kinds times four rating bands, 75 each, plus 200 with no rule. Seed 7. 722 have 1,000 plays or more.
- Facts: the fact graph's own reasons (`coach_facts._reasons`) on each solver move, with no engine. Hanging means the move takes a piece in `relations.hanging`. Code: `premove_ml.puzzle_theme_check`.
- Output (gitignored): `ml/data/puzzle-themes-v1/` holds `labels.jsonl`, `agreement.json`, `readsheet.md` and `verdicts.csv`. The run takes about 75 seconds.

Agreement, all 2,000 puzzles. Tagged: share of puzzles with the theme where the fact fires. Untagged: share without it where the fact fires.

| Fact | Themes | Tagged, any move | Tagged, first move | Untagged, any move | Untagged, first move |
|---|---|---|---|---|---|
| fork | fork | 57.5% (208 of 362) | 32.3% | 6.6% | 4.5% |
| pin | pin | 64.6% (221 of 342) | 38.9% | 24.9% | 13.4% |
| skewer | skewer | 97.7% (298 of 305) | 55.7% | 15.1% | 8.0% |
| discovered | discoveredAttack | 48.7% (173 of 355) | 31.0% | 2.1% | 1.1% |
| overloaded | deflection, capturingDefender | 1.3% (5 of 374) | 0.8% | 0.8% | 0.5% |
| hanging | hangingPiece | 100% (312 of 312) | 100% | 78.4% | 5.2% |

- Puzzles with 1,000 plays or more give close rates: fork 54.8% and 7.8%, pin 65.9% and 26.8%, skewer 97.1% and 14.5%.
- Hanging on any move means little. Later captures in a won line take loose pieces. Its first-move rate is the fair one.
- Gate: fail. Fork (57.5%) and pin (64.6%) miss 80% tagged. Pin (24.9%) and skewer (15.1%) miss 10% untagged. Every kind passes the read rule: 45 to 50 of 50 have a clear verdict.

Read verdicts, 50 disagreements per kind. Fact: our fact is wrong or names a relation with no force. Theme: the theme misses a real motif. Scope: both are true and name different things.

| Fact | Fact wrong | Theme wrong | Scope | Unclear |
|---|---|---|---|---|
| fork | 29 | 6 | 14 | 1 |
| pin | 21 | 2 | 25 | 2 |
| skewer | 29 | 9 | 7 | 5 |
| discovered | 30 | 4 | 16 | 0 |
| overloaded | 4 | 3 | 43 | 0 |
| hanging | 13 | 10 | 27 | 0 |

- Fork misses: 24 of 25 are checking forks. `threatened` returns nothing when the side is in check. So a fork with check counts only a target worth more than the forker.
- Discovered misses: 18 of 25 have the same check cause. 6 more open a line onto a pawn, and pawn targets are excluded.
- Pin: our fact reports pins the move creates. The theme marks pins the line uses, often ones that exist before the move or that the defender's block makes. 21 of 25 extras pin a pawn to a piece and win nothing.
- Skewer: only 7 misses exist, so the sheet holds 43 extras. 27 of them have a pawn or a defended piece behind, a slider taken at once, or a mating move. 2 misses have an equal-value front piece, which our rule excludes.
- Overloaded: deflection and capturing the defender mostly remove a defender with one duty. Our fact needs two attacked pieces. The map from those themes to overloaded is wrong.
- Hanging: 13 of 50 extras are recaptures after a trade. The theme rightly skips them.
- The themes also miss real motifs: 9 skewers, 6 forks and 10 hanging pieces.

Decision: the themes do not become the second key, and the mapped labels do not join the combiner's training data. The fix list per fact is in `plans/g6b-puzzle-themes.md`. A rerun after the fixes can test the gate again.

### Rerun after the G6c fixes (2026-12-14)
- Plan: `plans/g6c-relation-fixes.md`. Same 2,000 puzzles, seed 7, same gate.
- Fact fixes, both ports: `threatened` answers in check, forks and skewers that win nothing drop, a pawn counts as pinned only to its king.
- Map fixes, checker only: overloaded leaves the table, discovered adds discoveredCheck, pin also fires when the move uses a pin that exists before it.

| Fact | Tagged, any move | Tagged, first move | Untagged, any move | Untagged, first move |
|---|---|---|---|---|
| fork | 82.6% (299 of 362), was 57.5% | 44.5% | 5.1%, was 6.6% | 2.6% |
| pin | 94.2% (322 of 342), was 64.6% | 67.5% | 27.0%, was 24.9% | 14.4% |
| skewer | 91.5% (279 of 305), was 97.7% | 47.5% | 2.7%, was 15.1% | 1.1% |
| discovered | 79.0% (286 of 362), was 48.7% | 55.8% | 2.1%, was 2.1% | 1.2% |

- Gate: fail on pin untagged only. Fork and skewer pass both rates.
- Pin split: the created-pin fact alone fires on 56.7% tagged (194) and 11.8% untagged (195). The used-pin rule lifts both. The rule was fixed before the rerun and is not tuned after it.
- Puzzles with 1,000 plays or more agree: fork 80.7% and 5.6%, pin 93.8% and 28.8%, skewer 91.3% and 3.4%.
- The G6b verdict file went with its worktree. This rerun reports rates only. No new read.

### Rerun after the G6d pin scope (2026-12-15)
- Plan: `plans/g6d-pin-scope.md`. Same 2,000 puzzles, seed 7, same strata, same gate.
- Checker: pin fires on created pins only, as the coach states them. The used-pin rule is gone.
- Fact, both ports: a pin counts only when it holds something. The piece behind is the king, or the escape loses material after SEE, or the pinned piece is attacked more times than defended.
- Before is a fresh run of the G6c code. It matches the G6c table.

| Fact | Tagged, any move | Tagged, first move | Untagged, any move | Untagged, first move |
|---|---|---|---|---|
| fork | 82.6% (299 of 362), was 82.6% | 44.5%, was 44.5% | 5.1%, was 5.1% | 2.6%, was 2.6% |
| pin | 56.4% (193 of 342), was 94.2% | 34.2%, was 67.5% | 11.8%, was 27.0% | 6.5%, was 14.4% |
| skewer | 91.5% (279 of 305), was 91.5% | 47.5%, was 47.5% | 2.7%, was 2.7% | 1.1%, was 1.1% |
| discovered | 79.0% (286 of 362), was 79.0% | 55.8%, was 55.8% | 2.1%, was 2.1% | 1.2%, was 1.2% |
| hanging | 100% (312 of 312), was 100% | 100%, was 100% | 78.4%, was 78.4% | 5.2%, was 5.2% |

- Gate: fail on pin, both rates. Fork and skewer pass.
- The new rule barely moves created pins: 56.7% to 56.4% tagged, 11.8% to 11.8% untagged. It dropped 21 pin texts and added 23 old pins that start to hold after the move.
- Untagged pin hits: 102 pin to the king, 69 to a rook, 30 to a queen. A puzzle can count twice. Pins to the king always count.
- Puzzles with 1,000 plays or more: pin 61.2% and 12.0%.
- No tuning after the rerun.

Pin read (option 2, rule fixed before reading). 50 of 102 untagged puzzles with a created pin to the king, seed 7.
- Real pin: the pinned piece cannot leave the line without exposing its king, and cannot take the pinner and come out even or ahead.
- Real pins: 39 of 50. The pass mark is 40. Read: fail.
- All 11 false pins: the pinned piece takes the pinner along the line, for a gain or an even trade.
- The solution uses 6 of the 39 real pins. The other 33 are true pins the solution ignores. That is why the theme skips them.
- Pin is not yet recorded as limited in scope. The next step is a rule that drops pins the pinned piece can break by taking the pinner. Details: `plans/g6d-pin-scope.md`.
- The theme gate stays for fork and skewer. Both pass it.

### Pin capture rule and a fresh read (G6e, 2026-12-15)
- Plan: `plans/g6e-pin-capture.md`. Same 2,000 puzzles, seed 7, same strata, same gate.
- Fact, both ports: a pin drops when the pinned side is to move and the pinned piece takes the pinner for free or for an even trade.
- Before is the G6d result. Fork, skewer, discovered and hanging do not move.

| Fact | Tagged, any move | Tagged, first move | Untagged, any move | Untagged, first move |
|---|---|---|---|---|
| pin | 51.2% (175 of 342), was 56.4% | 29.8%, was 34.2% | 10.4%, was 11.8% | 5.8%, was 6.5% |

- Gate: fail on pin, both rates. Fork and skewer pass.
- Puzzles with 1,000 plays or more: pin 54.3% and 10.5%.

Pin read (rule fixed before reading, same rule as G6d). 50 new untagged puzzles with a created pin to the king, seed 8, G6d read puzzles skipped.
- Real pins: 50 of 50. The pass mark is 40. Read: pass.
- The solution uses 7 of the 50. The other 43 are true pins the solution ignores.
- Pin is recorded as limited in scope. The fact states pins a move creates, not pins the line uses. So pin leaves the theme gate. The pin reads are its check.
- The theme gate stays for fork and skewer. Both pass it.

## Task (v1, E7)

Measure how often the coach states false chess facts. Compare a raw LLM with the engine-grounded pipeline the product would run. The method copies ACT-Eval (arXiv 2608.04240) on our own positions. The ACT-Eval data is not public.

## Data

- Source and license: Lichess open database, CC0. 50 puzzle positions from the frozen puzzle test split, with the first solution move. 50 dump positions from the E6 blunder labels, test split: 25 blunders and 25 other moves.
- Pairs: `ml/data/coach-eval/pairs-v1-test.jsonl`, 100 pairs, fixed by md5 order. sha256 `1128bb810043f1dab8907c19f9b203a5feb53c4f93b54600c986d050b9943ab3`.
- Validation: 10 pairs by the same rule, used only for prompt work. Prompts v1 froze before the test run.

## Arms

1. `raw`: the writer LLM explains the move from the FEN alone.
2. `grounded_pre`: the writer LLM verbalizes engine facts only and cites a fact id per sentence.
3. `grounded_post`: `grounded_pre` after the claim check drops unsupported sentences.
4. `template`: code writes the facts as text, no LLM. This arm checks the judge. It should score near 0%.

Facts engine: the product line search, 10,000 nodes. Verifier: the same engine at 100,000 nodes.

## Judge

A judge LLM rewrites each sentence as typed claims in JSON. Code then checks each claim with python-chess and Stockfish. A claim is correct, incorrect or unverifiable. Our judge differs from ACT-Eval's LLM with tools. Do not compare our numbers with the paper's one to one.

## Models and cost

- Provider: Groq free tier. Writer `qwen/qwen3.8-27b` without thinking. Judge `openai/gpt-oss-120b` with low reasoning.
- The plan named Gemini. Its free tier allows 20 requests per model per day. The run needs about 500 calls, so E7 switched to Groq.
- Cost: 0 dollars. The run manifest logs 260 live calls. Tokens logged: writer 25,230, judge 191,954. Groq caps each model at 200,000 tokens per day, so the run spread over several days. The cache made each pause safe.
- The $5 paid judge run did not happen. See Noise test.

## Metric

Share of incorrect claims: incorrect / (correct + incorrect). Unverifiable claims stay out of the rate and are reported next to it. The 95% interval is a bootstrap over pairs, 1,000 resamples, seed 0.

## Results on the test split

100 pairs. No judge reply failed to parse.

| Arm | Incorrect | 95% interval | Checked claims per answer | Unverifiable | Theme incorrect |
|---|---|---|---|---|---|
| raw | 57.2% | 51.7% to 63.2% | 3.76 | 34.7% | 100% (6 of 6) |
| grounded_pre | 10.8% | 7.6% to 14.6% | 4.55 | 11.7% | 5.0% |
| grounded_post | 10.8% | 7.6% to 14.6% | 4.55 | 11.7% | 5.0% |
| template | 9.5% | 7.1% to 12.5% | 6.22 | 19.0% | 2.1% |

Raw minus grounded_pre: 39.6 to 53.3 points, 95% interval. Read it as a lower bound (Limits, item 3).

Paper reference points without tools, on different data and a different judge: GPT-5.4 22.0%, Qwen3-32B 44.1%, Qwen3-8B 55.5%.

### Incorrect claims by type

Incorrect over checked claims.

| Type | raw | grounded_pre | template |
|---|---|---|---|
| best_move | | 12 / 93 | 13 / 100 |
| move_quality | 47 / 56 | 20 / 86 | 19 / 101 |
| eval | | 11 / 62 | 19 / 100 |
| line | | 2 / 32 | 6 / 89 |
| piece_on | 16 / 106 | 1 / 47 | 1 / 44 |
| attacks | 48 / 72 | | |
| hanging | 48 / 56 | 0 / 27 | 0 / 60 |
| capture | 41 / 58 | 2 / 37 | 0 / 31 |
| check | 4 / 16 | 0 / 36 | 0 / 34 |
| material | 5 / 6 | | 0 / 3 |
| mate_in | | 0 / 15 | 0 / 12 |
| theme | 6 / 6 | 1 / 20 | 1 / 48 |

57 of the 59 template errors are engine-depth types: best_move, move_quality, eval and line. The template text restates the facts word for word. So these errors come from the facts engine at 10,000 nodes disagreeing with the verifier at 100,000 nodes. They do not come from the judge LLM. The same 4 types hold 45 of the 49 grounded_pre errors.

## Hand audit

Shrish checked 30 random judged claims and 10 answers for completeness (5 raw, 5 grounded).

- Agreement as scored: 21 of 29 marked claims, 72%. One claim stayed unmarked: Shrish could not map an engine score of -6.3 to a win chance.
- Agreement at claim level: 27 of 29, 93%. This counts 6 raw claims as agreements. In each, the extracted claim is a true side fact, and the sentence around it gives false reasoning (Limits, item 2).
- The other 2 disagreements are template claims. One says a queen hangs after Qxg4, which is true, but the sentence misses the real reason. The other says Qg4 costs 22 points of win chance. Shrish marked it correct. The verifier marked it incorrect. White was already losing before Qg4, so the measured drop is about 14 points, outside the 5-point slack.
- Missed claims: 12 in the 5 raw answers, 1 in the 5 grounded answers. The judge did not extract these statements, so nobody checked them.

## Noise test

The rules were fixed before the run (plan decision 3). The result is too noisy when any rule holds.

| Rule | Limit | Result | Holds |
|---|---|---|---|
| Width of the raw minus grounded interval | over 20 points | 13.7 points | no |
| Template arm incorrect | over 5% | 9.5% | yes |
| Hand audit agreement | under 80% | 72% as scored | yes |
| Missed claims in 10 answers | over 2 | 13 | yes |
| Invalid judge JSON | over 10% | 0% | no |

3 of the 5 rules hold. The interval and JSON rules pass. The plan leaves the next step to Shrish. He decided against the $5 paid judge run, for these reasons:

- The template rule fails on engine depth, not on the judge. A paid judge would not change it.
- The audit rule fails mostly because the audit scored sentences and the judge scores claims. At claim level the audit agrees on 93%.
- Missed claims could fall with a stronger judge. They shrink the gap, so the reported gap stays a lower bound.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.coach_eval run --split test --min-interval 2 --max-tokens 180000
uv run --package premove-ml python -m premove_ml.coach_eval score --split test
uv run --package premove-ml python -m premove_ml.coach_eval audit --split test
uv run --package premove-ml python -m premove_ml.coach_eval audit-score --split test
```

- The run command reads the four `COACH_EVAL_*` variables from `.env`. Cached answers make a rerun free.
- Git commit of the last run: `651c786`
- MLflow run id: `e2aac0ca8a774ae6bc728097d7535520`

## Limits

1. Missed claims. The judge missed 12 claims in 5 raw answers and 1 in 5 grounded answers. Unchecked statements in raw text hide raw errors. The raw rate is too low, so the gap is a lower bound.
2. False reasoning with true claims. Several raw sentences reason falsely while their extracted claim is a true side fact. The judge then scores the claim correct. Examples from the audit:
   - "White cannot save the rook, as the king on g5 is too far away to intervene." The claim checked is only that the white king stands on g5. The rook is not under threat at all.
   - "h4 is a strong pawn break that challenges the knight on g3." The claim checked is only that a pawn stands on h4. The engine rates h4 an inferior move.
   - "Be2 is a solid developing move that connects the rooks and prepares to castle." The claim checked is only that the bishop stands on e2. The rooks were connected and the king had castled already.
   The claim types cannot express "why" a move is good. So the raw rate misses false reasoning, and the gap is again a lower bound.
3. Engine depth. The facts engine (10,000 nodes) and the verifier (100,000 nodes) disagree on some best moves, evals and move tags. The grounded and template arms carry these errors. The product engine would show the user the same facts. The errors make grounded_pre look worse against the deeper verifier, which also shrinks the gap.
4. grounded_pre and grounded_post are identical. The claim check kept all 350 grounded sentences, with no fallback. Every sentence cited known fact ids and named only squares and moves from its cited facts. The check is lexical. It catches invented squares and moves, and the writer invented none. It cannot catch a wrong eval or best move inside a cited fact, and those are the grounded errors. The check and the judge also share code, so a sentence that passes the check tends to pass the judge.
5. Theme claims use rules with F1 0.72. A true fork can be judged wrong. Theme rates are reported apart for this reason.
6. `line` claims accept replies within 5 win-chance points of the engine's best. Borderline lines can flip between engine runs.
7. 100 pairs from one CC0 source. The positions mirror ACT-Eval's mix but not its data.

## Outside recall check (ACT-Eval, 2026-12-18)
- Data: gold atoms of Textbook 75 and Candidates 50 from ACT-Eval (Hebbar, Sheng, Oh and Viswanath, arXiv 2608.04240), commit `4ffa8b3`, annotations CC BY 4.0.
- Question: how many expert reasons does a certified fact cover? Claude marked all 252 atoms. Shrish's 20-mark check is pending.
- Result: **fail**. Textbook 75 reaches 19.5% and Candidates 50 reaches 18.1%. The bar is 40% over both sets, and they reach 19.0%.
- Four atoms contradict the `quiet` fact. An engine probe confirms two of those threats, with a third just under the threat bar.
- The largest missing class is threat or defence, 49 atoms. It becomes the next detector target.
- Details: `plans/c9h-act-eval-recall.md`.
