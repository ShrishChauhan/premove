# Plan: Session E7, coach evaluation

- Status: done (Nov 22). Noise test failed 3 of 5 rules. Shrish skipped the $5 run.
- Session: E7
- Task: Coach evaluation. Raw LLM vs the engine-grounded pipeline. Share of incorrect claims.
- Branch: `feat/coach-eval` (part 1, code), `feat/coach-eval-card` (part 2, run and card, base part 1)
- Date: 2026-11-12

## Context
- HANDOFF: E8 done. #62 and #63 are on main (d5e6d31). No failing tests. 253 ml tests pass.
- E7 is the last Phase E model row. Done means: an evaluation card with both arms and the cost spent.
- Phase E decision 3 (Nov 12): free LLM tier first, about $5 only if results are too noisy.
- Finding 1: the ACT-Eval data is not public. The paper (arXiv 2608.04240) links `github.com/hebbarashwin/act_eval`, which returns 404. No Hugging Face copy exists.
- Finding 2: the same author has a public repo `chess_annotation` with JSONL files. It has no license and no README. It may be a draft of the benchmark.
- So this plan copies the ACT-Eval method on our own CC0 positions. It cannot compare against the paper's numbers one to one (decision 1).
- Paper reference points (Table 2, no tools): GPT-5.4 22.0%, Qwen3-8B 55.5%, Qwen3-32B 44.1% incorrect sub-claims.

## Goal
- Measure the share of incorrect atomic claims for 4 arms on the same 100 test positions:
  1. Raw: a small LLM explains the move from the FEN alone.
  2. Grounded, before the claim check: the same LLM verbalizes engine facts only.
  3. Grounded, after the claim check: sentences that fail the check are dropped.
  4. Template: code writes the text from the facts, no LLM. This arm checks the judge. It must score near 0%.
- Report the free tier cost (0 dollars), call counts and the noise test from decision 3.

## How the judge works (plain language)
- ACT-Eval splits commentary into atomic claims, then verifies each claim with chess tools.
- Our judge does the same in two stages:
  1. A judge LLM rewrites each sentence as typed claims in JSON. It never decides true or false.
  2. Code checks each typed claim with python-chess and Stockfish. Result: correct, incorrect or unverifiable.
- Claim types and their check:
  - `piece_on`: a piece stands on a square. Check: the board.
  - `attacks`: a piece attacks a square, before or after the move. Check: python-chess attackers.
  - `hanging`: a piece is undefended and can be taken. Check: `premove_chess.board_tags.hanging_pieces`.
  - `check` and `capture`: the move gives check or captures. Check: python-chess.
  - `mate_in`: a side mates in N. Check: engine mate score.
  - `best_move` and `move_quality`: the move is best, good, a mistake or a blunder. Check: engine drop with `move_tags` thresholds.
  - `eval`: a side is better after the move. Check: engine win chance over 55% for that side.
  - `line`: a sequence of moves follows. Check: legal, and each reply loses under 5 win-chance points against the engine's best.
  - `material`: a side wins material in the line. Check: material count after the engine line.
  - `theme`: fork, pin, skewer and the other rule themes. Check: `premove_ml.themes.tag_line` on the engine line.
  - `other`: anything else. Counted as unverifiable.
- Metric: incorrect / (correct + incorrect). Unverifiable share reported per arm next to it.
- Interval: 95% bootstrap over positions (1,000 resamples). Claims from one position move together.
- The verifier searches 10 times deeper than the facts engine. So the judge sees more than the pipeline.
- Known bias: the claim check and the judge share code. Arm 3 is optimistic. Arm 2 shows the effect of the facts alone. The card says this.

## The grounded pipeline (what the product would run)
- Facts from code, each with an id (F1, F2, ...):
  - side to move, played move, engine best move and its first 4 plies in SAN
  - win chance before and after, drop, move tag (best, good, inaccuracy, mistake, blunder)
  - check, capture, mate scores, material change along the engine line
  - hanging pieces after the move for both sides
  - rule themes of the engine line (`themes.tag_line`)
  - "quiet position" fact when nothing above fires. The LLM then says it is not sure.
- Facts engine: the product line search settings (`think_lines.NODES`, `MULTIPV`) with the pinned Node Stockfish (`think_lines.open_engine`).
- LLM prompt: 2 to 4 sentences, use only the listed facts, end each sentence with its fact ids, like `[F2, F5]`.
- Claim check (deterministic):
  - Drop a sentence with no fact id or an unknown id.
  - Drop a sentence that names a square or a SAN move absent from its cited facts.
  - If every sentence drops, use the template text. The product does the same when the LLM is down.
- Raw prompt: FEN, played move, side. "Explain in 2 to 4 sentences why this move is good or bad." Same length limit.

## Data
- 100 test pairs, fixed by md5 hash order, written once to `ml/data/coach-eval/pairs-v1.parquet`:
  - 50 puzzle positions from the frozen puzzle test split. The move is the first solution move (a good move).
  - 50 dump positions from the E6 blunder labels, test split. Half blunders, half non-blunders. Mirrors ACT-Eval's "Critical" set.
- 10 validation pairs (same rule) for prompt work. The test pairs run once, after the prompts freeze.
- Both sources are CC0 Lichess data. No data enters git. Claude Code prints counts only.

## LLM client and cost
- One stdlib client (`urllib.request`) for the OpenAI-compatible chat endpoint. Gemini, Groq and OpenRouter all offer one. No new dependency.
- Every call is cached in `ml/data/coach-eval/cache/` by sha256 of (model, prompt, temperature). A rerun skips cached calls. A free tier daily limit then costs a pause, not a rerun.
- Temperature 0. Retries with backoff on 429 and 5xx. A `--max-calls` cap per run.
- Calls: 5 per pair (raw, grounded, and 3 judge extractions: raw, grounded, template). 100 test pairs give 500 calls. Validation adds about 50.
- The key never reaches logs, MLflow, the cache or an error message. Only the model names and call counts are logged.

## Secrets
- New variables, placeholders only in `.env.example`, in the same commit as the client:
  - `COACH_EVAL_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`
  - `COACH_EVAL_API_KEY=changeme`
  - `COACH_EVAL_GEN_MODEL=changeme` and `COACH_EVAL_JUDGE_MODEL=changeme`
- The CLI reads the process environment first, then these four names from the repo `.env`. It reads no other line.
- Shrish puts the real free key into `.env` before the build starts (decision 2). The build never asks mid-way.
- gitleaks pre-commit runs on every commit. No `--no-verify`.

## Steps (in order, with file paths)

### Part 1: code on `feat/coach-eval` (about 400 lines with tests)
1. Apply the Cowork review changes. Create `feat/coach-eval` from main.
2. Tests first: `ml/tests/test_coach_facts.py` on hand-built FENs (with both kings). Fork, hanging piece, mate in 1, quiet position. Fake engine lines, no Node.
3. `ml/src/premove_ml/coach_facts.py`: `facts(fen, move_uci, lines) -> list[Fact]`, `template_text(facts)`.
4. Tests first: `ml/tests/test_coach_claims.py`. One true and one false case per claim type. A fake engine for engine-backed types.
5. `ml/src/premove_ml/coach_claims.py`: `Claim` types, `parse_claims(json)`, `verify(claim, fen, move, engine) -> Verdict`.
6. Tests first: `ml/tests/test_coach_eval.py`. Claim check drops bad sentences. Template fallback. Cache hit skips the call. Key absent from logs and cache files. Error rate and bootstrap on fixed numbers.
7. `ml/src/premove_ml/coach_eval.py`: prompts, `LlmClient` (stdlib, cached), `claim_check`, `pairs`, `run`, `score`, CLI with `--split`, `--limit`, `--max-calls`, `--dry-run` (fake LLM, no key).
8. `.env.example`: the four placeholders. `ml/README.md`: a "Coach eval" section with the commands.
9. `uv run pytest ml/tests -q`, ruff, `mypy ml/src ml/tests`, root `mypy`. Commit, push, open PR, confirm CI is green.

### Part 2: run and card on `feat/coach-eval-card` (base part 1)
10. `--dry-run --limit 5` on validation: the full path with a fake LLM.
11. Live run on 10 validation pairs. Read only the summary counts and 5 example claim verdicts. Fix prompts once if the extractor fails JSON on over 10% of answers. Freeze prompts (`PROMPTS_VERSION = "v1"`).
12. Live run on 100 test pairs. If the daily limit stops it, rerun the same command later. The cache resumes it.
13. `uv run --package premove-ml python -m premove_ml.coach_eval score --split test`: table, intervals, call counts. Log to MLflow.
14. Hand audit: 30 random judged claims (decision 3). Agreement rate goes in the card.
15. Noise test from decision 3 (below). Record the result and the $5 call for Shrish.
16. `ml/model-cards/coach-eval.md` from `TEMPLATE.md`. `docs/product/phase-e-decisions.md`: E7 done line. `ml-plan.md`: cost line.
17. Push, open PR, confirm CI is green, run /handoff.

## Noise test for decision 3 (fixed before the run)
- Results are "too noisy" if any of these holds:
  - The 95% interval for raw minus grounded (before the check) is wider than 20 points.
  - The template arm scores over 5% incorrect (the judge itself is wrong too often).
  - The hand audit agrees with the judge on under 80% of claims.
  - The extractor returns invalid JSON on over 10% of answers.
- If none holds, the free tier result is the reported result. If one holds, Claude Code stops and Shrish decides on the $5 run.

## Files to create or change
- Create: `ml/src/premove_ml/coach_facts.py`, `coach_claims.py`, `coach_eval.py`
- Create: `ml/tests/test_coach_facts.py`, `test_coach_claims.py`, `test_coach_eval.py`
- Create (part 2): `ml/model-cards/coach-eval.md`
- Change: `.env.example`, `ml/README.md`, `docs/product/phase-e-decisions.md`, `docs/product/ml-plan.md`
- Reuse: `think_lines.open_engine`, `think_lines.engine_lines`, `premove_chess.win_chance`, `premove_chess.move_tags` thresholds, `premove_chess.board_tags.hanging_pieces`, `premove_ml.themes.tag_line`, `premove_ml.tracking.start_run`, `premove_ml.paths.DATA_DIR`.

## Tests (written first for chess logic)
- `test_coach_facts.py`: fact list on 4 hand-built positions. Quiet position gives the "not sure" fact.
- `test_coach_claims.py`: each claim type has a true and a false case. Unknown type gives unverifiable. Bad JSON gives a parse error count, not a crash.
- `test_coach_eval.py`: claim check, template fallback, cache, key redaction, metric and bootstrap, `--dry-run` end to end on 2 fixture pairs.
- CI runs only these unit tests. No network call in CI.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q`: all pass, about 253 plus the new tests.
- `uv run ruff check ml` and `uv run mypy ml/src ml/tests`: clean.
- `uv run --package premove-ml python -m premove_ml.coach_eval run --split validation --limit 5 --dry-run`: exits 0 with no key set.
- `git grep -n COACH_EVAL_API_KEY`: only `.env.example` (placeholder) and code that reads the name.
- Part 2: `... coach_eval score --split test` prints 4 arms with error rate, interval, unverifiable share and call counts.
- Card `ml/model-cards/coach-eval.md` lists both arms, the noise test result and the cost spent (0 dollars on the free tier).
- CI green on both PRs.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Module docstrings explain the judge, the claim check and the bias between them.
- `ml/README.md`: "Coach eval" section, enough for a new developer to rerun it (Phase E exit test 2).
- `ml/model-cards/coach-eval.md`: the evaluation card.
- `docs/product/phase-e-decisions.md`: E7 done line. Note that ACT-Eval data was not public on Nov 12.
- `docs/product/ml-plan.md`: section 4 data line says "ACT-Eval method on our CC0 positions".
- No ADR. The product LLM choice comes later, with the coach feature.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Data, since the ACT-Eval benchmark is not public.
   - A (recommended): copy the ACT-Eval method on 100 of our own CC0 positions. Clean license. Not comparable one to one with the paper.
   - B: download the unlicensed `chess_annotation` JSONL into `ml/data/` and use it locally. Closer to the paper. No license means no right to use it, so I advise against it.
   - C: wait for the official release. Blocks the last Phase E row.
2. Free LLM provider.
   - A (recommended): Google Gemini API free tier, through its OpenAI-compatible endpoint. One key gives a small model for the generator and a stronger one for the judge. Google may use free tier prompts. Ours hold only public chess positions.
   - B: Groq free tier (open models such as Llama or Qwen). Closer to the paper's Qwen rows. Lower daily limits on larger models.
   - Either way: create the key and add the four `COACH_EVAL_*` lines to `.env` before the build starts. Claude Code checks the current free limits at build start and picks models that fit.
3. Hand audit of 30 judged claims.
   - A (recommended): Shrish marks 30 claims right or wrong in a small CSV under `ml/data/coach-eval/`. About 20 minutes. It is the only check of the judge that does not share its code.
   - B: skip it. The card then says the judge is unaudited.
4. Generator and judge as different models.
   - A (recommended): yes. A small model writes, a stronger free model extracts claims. A model judging its own text tends to agree with itself.
   - B: one model for both. Fewer limits to track.

## Risks and things out of scope
- Free tier daily limits can stretch the run over 2 days. The cache makes a pause safe.
- Our judge differs from ACT-Eval's (typed claims plus code, not an LLM with tools). The card states it and does not claim parity with the paper's numbers.
- Theme claims use rules with F1 0.72. A true fork can be judged wrong. The card reports theme claims separately.
- `line` claims judge "reasonable" replies by a 5 point threshold. Borderline lines may flip between runs (lesson: two equal engine runs disagree on 1 label in 5).
- The verifier runs Node Stockfish on the laptop. 100 pairs at 10x nodes should take minutes. At most 2 workers.
- Out of scope: the product coach endpoint, caching in Postgres, the product LLM choice, the $5 paid run (needs the spend gate and a new decision).
- No Docker.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. The LLM client uses the Python standard library. Stockfish comes from the pinned npm package already in use.
- External service (no install): the free LLM API from decision 2. Phase E decision 3 already approved it.

## Review (Cowork, 2026-11-12)

Verdict: approved with changes. Copying the ACT-Eval method on our own CC0 positions is the right answer to the missing data, and the plan is honest that the numbers are not comparable one to one. The template arm as a judge check, the noise test fixed before the run, and the cache for free-tier limits are all good design.

### Required changes
1. Puzzle board convention. A puzzle FEN is before the opponent's last move. For the 50 puzzle pairs, the position is the board after `Moves[0]`, and the move is `Moves[1]`. Use the same helper as `themes.tag_puzzle`, and add one test that a puzzle pair's move is legal in its position.
2. Extraction completeness. The judge LLM could drop or soften a false sentence while extracting claims, which would hide errors. Extend the hand audit: for 10 answers (5 raw, 5 grounded), Shrish checks that every factual statement in the text appears as a claim. Report the missed-claim count per arm in the card, and add "more than 2 missed claims in 10 answers" to the noise test.
3. Reading `.env`. The CLI may read the four `COACH_EVAL_*` names from `.env` at run time, as the API reads its settings. Claude Code itself never opens, prints or greps `.env`. Every error message that mentions configuration names the variable, never its value. Add one test that a raised error with a fake key set contains no part of the key.
4. Report claims per answer. Next to the error rate, give the mean number of verifiable claims per answer for each arm. An arm that says less can look more correct. The reader needs both numbers.

### Decisions (all accepted as recommended)
1. A: the ACT-Eval method on our own 100 CC0 positions. Do not use the unlicensed repo.
2. A: Google Gemini free tier through the OpenAI-compatible endpoint.
3. A: a hand audit of 30 judged claims, plus the completeness check from required change 2.
4. A: different models for generator and judge.

### Notes for Shrish, before the build
- Create a free key at Google AI Studio (aistudio.google.com, "Get API key"). Add the four `COACH_EVAL_*` lines to `.env` yourself in Notepad, with the real key in `COACH_EVAL_API_KEY`. Leave the model names as `changeme` if unsure. Claude Code picks models at build start and tells you which to set.
- The prompts sent to the free tier hold only public chess positions, so Google using them is acceptable.
- No Docker.
