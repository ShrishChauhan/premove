# Model card: coach evaluation

- Session: E7
- Date: 2026-11-22
- Status: final for E7. The noise test failed 3 of its 5 rules. Read Noise test and Limits before you quote a number.

## Task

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
