# Plan: Coach gateway row (E7 follow-ups, eval re-run, LLM gateway)

- Status: in progress. PR 1 done (PR #113, merged). PR 2 done (PR #114). PR 3 split into 3a (tooling and frozen prompts, PR open) and 3b (card and docs, waits for both test runs at 100). v2 test pairs at 30 of 100. PR 4 done (PR #116, step 8 finished). PR 5 done (PR #117, step 4 finished). PR 3b remains.
- Session: Coach gateway, planned Dec 1, 2026. Built over 6 sequential PRs, one session each.
- Task: the Coach gateway row of `docs/product/coach-and-scale-design.md` section 6, scoped by Shrish: E7 follow-ups 1 to 3, the coach eval re-run with the 3 % gate, and the LLM gateway in the API. Position chat is the next row.
- Branch: one per PR, each from main after the previous PR merges. Never stacked.
  1. `feat/coach-shared-facts`
  2. `feat/coach-reasoning-claims`
  3a. `feat/coach-eval-v2`
  3b. `feat/coach-eval-card` (from main, after both test runs reach 100)
  4. `feat/coach-gateway-core`
  5. `feat/coach-gateway-route`
- Date: 2026-12-01

## Context (from HANDOFF.md and the docs)
- Where we stopped: D3 follow-up done. PR #104 waits for Cowork review and merge. No failing tests.
- E7 (Nov 22): grounded pipeline 10.8 % incorrect claims, template 9.5 %. 57 of 59 template errors come from facts at 10,000 nodes against a 100,000-node verifier (issues 173, 177).
- The judge cannot express "why" claims, so false reasoning scores as correct (issue 178, card Limit 2).
- The claim check is lexical and kept all 350 grounded sentences (card Limit 4). It cannot catch a wrong number or a wrong quality word.
- `api/src/premove/coach/` is an empty package. The facts code lives in `ml/` only, and the API cannot import `premove_ml` (LightGBM, MLflow).
- The session player already searches each item at 100,000 nodes (`ITEM_LIMIT`, `web/lib/session/engine.ts:9`). So 100,000 nodes is a depth the product already runs on phones.

## Goal
- Facts at product item depth (100,000 nodes) and reasoning facts built by code, with no engine call.
- Judge claim types for reasoning, so the eval scores "why" sentences.
- A product claim check that also checks numbers and quality words against the cited facts.
- Coach eval v2 on the same 100 test pairs. Gate: `grounded_post` under 3 % incorrect claims.
- An LLM gateway in the API: facts from the browser's engine output, LLM phrasing, the claim check, template fallback, Valkey cache, per-user and global daily budgets, and one free-tier provider by config.
- The engine stays the source of truth. The LLM only phrases facts. Every failed check, budget stop or provider error returns the template text.

## Steps (in order, with file paths)

### PR 1: `feat/coach-shared-facts` (shared facts code, pure move, about 60 changed lines)
Why: the API and the eval must run the same facts, prompt and claim check. Otherwise the eval measures code the product does not run.
1. Commit 1, renames only (lesson: reviewers see 100 % renames):
   - `git mv ml/src/premove_ml/themes.py packages/chess-core-py/src/premove_chess/themes.py`
   - `git mv ml/src/premove_ml/coach_facts.py packages/chess-core-py/src/premove_chess/coach_facts.py`
   - `git mv ml/tests/test_themes.py packages/chess-core-py/tests/test_themes.py` and the same for `test_coach_facts.py`.
2. Commit 2: new `packages/chess-core-py/src/premove_chess/coach_check.py`. Move `GROUNDED_PROMPT`, `split_sentences`, `_strip`, `claim_check`, `CheckResult` and the three regexes out of `ml/src/premove_ml/coach_eval.py`. No behavior change.
3. Fix imports: `premove_ml.themes` becomes `premove_chess.themes` in `coach_claims.py`, `coach_eval.py`, `hand_check.py`, `theme_eval.py`, `theme_features.py`, `theme_lgbm.py` and their tests. Same for `coach_facts`.
4. Move the `claim_check` tests from `ml/tests/test_coach_eval.py` to new `packages/chess-core-py/tests/test_coach_check.py`.
5. Push, open PR, CI green, /handoff.

### PR 2: `feat/coach-reasoning-claims` (E7 follow-ups 1 to 3, about 350 changed lines)
Tests first for every new fact kind and claim type.
1. Depth (follow-up 1): `ml/src/premove_ml/coach_eval.py` gains `FACTS_NODES = 100_000` with a docstring naming `ITEM_LIMIT`. `VERIFY_FACTOR` stays 10, so the verifier runs 1,000,000 nodes. `_cmd_run` stops using `think_lines.NODES`. A `--facts-nodes` flag allows a small laptop check. The manifest logs both node counts, as today.
2. Reasoning facts in `premove_chess/coach_facts.py`. Code computes them from the board, with no engine call, so the API can build them too:
   - `saves`: a piece of the mover hung before the move and no longer hangs after it.
   - `attacks`: after the move, the moved piece attacks an enemy piece that hangs or is worth more.
   - `develops`: a knight or bishop leaves its first rank for the first time.
   - `castling`: castling becomes legal for the mover on the next move, and was not before. Also `connects`: the back-rank rooks see each other now and did not before.
   - Each kind gets one template sentence. The quiet fact stays last.
3. Reasoning claim types (follow-up 2) in `ml/src/premove_ml/coach_claims.py`, added to `CLAIM_TYPES`:
   - `defends`: square, target, when. Correct when the piece attacks the target square and the target holds a piece of its own color.
   - `threat`: color, move (SAN). The side, given the move by a null move, plays it and gains material in the verifier line, or mates. Unverifiable when that side is in check.
   - `prevents`: threat (SAN of the other side's move). Before the played move the threat wins material. After it, the threat is illegal or wins nothing.
   - `purpose`: move, purpose in (develops, connects_rooks, prepares_castling, controls). Checked with the same code as the reasoning facts. `controls` needs a square. Any other purpose is unverifiable.
   - Every claim gets an optional `reason: true` field when the sentence gives it as a reason ("because", "so", "to"). The score reports reasoning claims in their own column.
   - `JUDGE_PROMPT` lists the new types. `PROMPTS_VERSION` becomes `v2`, so the cache keys change and old answers stay on disk.
4. Product claim check in `premove_chess/coach_check.py`. On top of the square and move tokens, a sentence now drops when:
   - it states a number (a percent, points or pawns) that no cited fact holds, or
   - it names a quality word (best, good, inaccuracy, mistake, blunder) that its cited facts do not hold, or
   - it gives a reason word (because, so that, which) without citing a reasoning fact (`saves`, `attacks`, `develops`, `castling`, `connects`, `hanging`, `material`, `mate`, `theme`).
   This addresses card Limit 4, so `grounded_post` can now differ from `grounded_pre`.
5. Follow-up 3: `coach_eval.write_audit` groups audit rows by position, so the hand audit reads one board per group.
6. Issue 174: `coach_eval.run` merges new results into the results file and keeps rows it did not rerun. A failed rerun no longer empties the file.
7. `ml/tests/test_coach_eval.py`: `FakeLlm` answers for the new prompt version. A 2-pair end-to-end run with `DictOracle` covers the new columns.
8. Push, open PR, CI green, /handoff.

### PR 3 split (Dec 1)
The test runs take about 4 more days of token-limited chunks. PR 3 splits so the tooling merges now.
- PR 3a, `feat/coach-eval-v2`: pairs v2, the `--pairs` flag, the manifest sha256, frozen prompts v2 and the merge-pr.ps1 guard. Steps 1 and the pairs half of the Review's required change 1.
- Shrish runs the daily chunk command from the repo root, before any session. PR 4 builds in the meantime.
- PR 3b, `feat/coach-eval-card`, branches from main after both test runs reach 100. Steps 3 to 6 below: score, hand audit, card v2, docs.
- Freeze rule: no change to `premove_chess/coach_facts.py` or `premove_chess/coach_check.py`, or to `premove_ml/coach_eval.py` or `premove_ml/coach_claims.py`, until the 3b card is written. The cached runs and the card must measure the same code. PR 4 and 5 import these modules but do not edit them.

### PR 3: the re-run and the card (3a holds step 1. 3b holds steps 3 to 6)
1. Validation first: `uv run --package premove-ml python -m premove_ml.coach_eval run --split validation --min-interval 2`. Prompt fixes happen only on validation, before the test run. Freeze prompts v2 in a commit.
2. Test run in daily chunks under Groq's 200,000 tokens per model per day: `... coach_eval run --split test --min-interval 2 --max-tokens 180000`. The cache makes each pause safe. Expect 2 to 3 days of chunks. Each chunk runs about 40 minutes of engine on the laptop, inside the 2-worker rule. Docker stays off.
3. `... coach_eval score --split test`, then `audit` and `audit-score` for a new 30-claim hand audit by Shrish, at claim level.
4. Write `ml/model-cards/coach-eval.md` v2: both runs side by side, the node counts, the reasoning column, the noise test, the gate result, cost.
5. Gate: `grounded_post` incorrect share under 3 % on the test pairs. The card states pass or fail plainly. The template arm under 3 % shows the judge and the depth are sound.
6. Docs (list below). Push, open PR, CI green, /handoff.

### PR 4: `feat/coach-gateway-core` (gateway logic, no route yet, about 350 changed lines)
1. `api/src/premove/settings.py`: `coach_llm_base_url`, `coach_llm_api_key` (placeholder `changeme`), `coach_llm_model`, `coach_user_daily_answers`, `coach_daily_tokens`, `coach_daily_requests`, `coach_llm_timeout_s`. Property `coach_llm_enabled` is false while the key or model is the placeholder, like `push_enabled`.
2. `.env.example`: the same variables, placeholders only, with a comment. Local dev and CI run with the LLM off.
3. `api/src/premove/coach/schemas.py`: `EngineLine` (eval as cp or mate, pv in UCI, at most 12 plies), `ExplainRequest` (fen, move_uci, before, after), `ExplainAnswer` (sentences with fact ids, the facts, `source`: llm, cache or template, and `reason` when template: off, budget, provider, check).
4. `api/src/premove/coach/facts.py`: validates the request with python-chess (legal FEN, legal move, legal pv prefix, eval bounds). It builds a `DictOracle` from the two browser analyses and calls `premove_chess.coach_facts.facts`. The API never runs an engine. It recomputes every board fact itself and trusts the browser only for eval and pv, as the session player already does.
5. `api/src/premove/coach/provider.py`: one async OpenAI-compatible chat call with `httpx` (already a dependency). Temperature 0, a client user agent (Groq answers 403 to default agents), a timeout, no retry in the request path. It returns text and `usage.total_tokens`, and logs a warning when the rate-limit headers show under 10 % left (issue 170). The prompt holds only the FEN and the facts, never a user id or name.
6. `api/src/premove/coach/gateway.py`: `explain(request, deps) -> ExplainAnswer`. Order: facts, cache read, budget check, provider call, `claim_check`, keep the checked sentences or fall back to `template_text`, cache write, budget charge. Uses `premove_chess.coach_check.GROUNDED_PROMPT`, the same prompt the eval scored.
7. Tests with a fake transport and a fake store (step list under Tests).
8. Push, open PR, CI green, /handoff.

### PR 5: `feat/coach-gateway-route` (Valkey cache, budgets, route, about 300 changed lines plus generated client)
1. `api/src/premove/coach/store.py`, following `sessions/cache.py` (Protocol, Valkey impl, 0.5 s timeout):
   - Cache: key `coach:v1:` plus sha256 of prompt version, model, question type (`explain_move` only for now), FEN, move and the fact texts. TTL 30 days. The facts are part of the key, so a client that sends false engine output can only reach its own cache entry.
   - Per-user budget: `coach:user:{user_id}:{UTC date}`, INCR on each live call, TTL 2 days. Cache hits are free.
   - Global budget: `coach:tokens:{UTC date}` INCRBY the reported tokens, and `coach:requests:{UTC date}` INCR. A call starts only when tokens used plus a 2,000-token reserve stay under the limit.
   - A Valkey error on budget reads fails closed: template answer, no LLM call. A cache error counts as a miss.
2. `api/src/premove/coach/router.py`: `POST /coach/explain`, `CurrentUser` required. Body size check like the existing upload routes. 422 on an illegal FEN or move. Never 5xx for provider or budget trouble.
3. Register the router in `api/src/premove/main.py`. Regenerate `packages/api-client/openapi.json` and `schema.d.ts` (the route docstring feeds them).
4. `ARCHITECTURE.md` and docs. Push, open PR, CI green, /handoff.

The last steps of every PR: push `feat/<task>`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- PR 1: renames into `packages/chess-core-py/src/premove_chess/` (`themes.py`, `coach_facts.py`), new `coach_check.py`. Import edits in 6 `ml/src/premove_ml/` modules and their tests. `packages/chess-core-py/tests/test_coach_check.py`.
- PR 2: `premove_chess/coach_facts.py`, `premove_chess/coach_check.py`, `ml/src/premove_ml/coach_claims.py`, `ml/src/premove_ml/coach_eval.py`, tests in both packages.
- PR 3a: `ml/src/premove_ml/coach_eval.py`, `premove_chess/coach_check.py` (prompts v2 freeze), their tests, `tools/merge-pr.ps1`, `docs/how-to/merge-a-pr.md`.
- PR 3b: `ml/model-cards/coach-eval.md`, docs only. Data stays in gitignored `ml/data/coach-eval/`.
- PR 4: `api/src/premove/settings.py`, `.env.example`, new `api/src/premove/coach/{schemas,facts,provider,gateway}.py`, `api/src/premove/coach/__init__.py` docstring.
- PR 5: new `api/src/premove/coach/{store,router}.py`, `api/src/premove/main.py`, generated `packages/api-client/openapi.json` and `schema.d.ts`.

## Tests (written first for chess logic)
- `packages/chess-core-py/tests/test_coach_facts.py`: one synthetic FEN (with both kings) per reasoning fact kind, plus a negative case each. Example: Nf3 from the start position gives `develops`. A rook move that unblocks the back rank gives `connects`.
- `packages/chess-core-py/tests/test_coach_check.py`: a wrong win chance, a wrong cost, a wrong quality word and an uncited reason each drop the sentence. A correct cited sentence stays. All drop gives `fallback`.
- `ml/tests/test_coach_claims.py`: `defends`, `threat`, `prevents`, `purpose` with `DictOracle`, correct and incorrect each. `threat` when the side is in check gives unverifiable. The three audit examples from the card (rook "cannot be saved", "challenges the knight", "connects the rooks") each score incorrect.
- `ml/tests/test_coach_eval.py`: results merge keeps old rows (issue 174). `write_audit` groups by position. Score output has the reasoning column.
- `api/tests/test_coach_facts_input.py`: illegal FEN, illegal move, illegal pv and out-of-range eval are rejected. A valid request gives the same facts as the shared function.
- `api/tests/test_coach_gateway.py` (fake transport and store): LLM off gives template with reason `off`. A failing sentence is dropped. All fail gives template with reason `check`. Provider 429 or timeout gives template with reason `provider`. A cache hit makes no call and charges nothing. User budget spent gives template with reason `budget`. Global token limit gives `budget`. Valkey error on budget gives template, no call.
- `api/tests/test_coach_route.py` (httpx ASGITransport): 401 without a session, 422 on a bad move, 200 with template when the key is the placeholder, oversize body rejected.
- Commands: `uv run pytest -q --tb=short -p no:cacheprovider packages/chess-core-py/tests ml/tests/test_coach_*.py ml/tests/test_theme*.py`, `uv run pytest -q --tb=short api/tests/test_coach_*.py` from the repo root, `uv run mypy ml/src ml/tests api/src packages/chess-core-py/src`, `uv run ruff check . && uv run ruff format --check .`.

## Done means (each check has a command and its expected result)
- PR 1: `git diff --stat main...HEAD -M` shows the renames at 100 %. `uv run pytest -q packages/chess-core-py/tests ml/tests` passes with the same count as main. mypy and ruff clean.
- PR 2: the new tests pass. `uv run --package premove-ml python -m premove_ml.coach_eval run --split validation --limit 2 --facts-nodes 10000` finishes and the score shows the reasoning column.
- PR 3a: `uv run pytest -q packages/chess-core-py/tests ml/tests/test_coach_eval.py ml/tests/test_coach_claims.py` passes. CI green.
- PR 3b: `coach_eval score --split test --pairs v2` prints `grounded_post` under 3.0 % (gate pass), or the card records a fail. The card's Reproduce commands all run with `--help` exit 0. MLflow run id and commit recorded.
- PR 4: `uv run pytest -q api/tests/test_coach_gateway.py api/tests/test_coach_facts_input.py` passes. `grep -c changeme .env.example` grows by the new keys. No real key in the diff, gitleaks passes.
- PR 5: `api/tests/test_coach_route.py` passes. `uv run python -m premove.openapi_export packages/api-client/openapi.json`, then `npm run generate -w @premove/api-client`, then `git diff --exit-code -- packages/api-client` exits 0 after the regenerated files are committed. CI green.

## Docs (what this change updates)
- PR 1: `ARCHITECTURE.md` (themes and facts now in `premove_chess`), `packages/chess-core-py/README.md`, `ml/README.md` paths.
- PR 2: docstrings of the new fact kinds and claim types. `docs/reference/glossary.md`: reasoning fact, reasoning claim.
- PR 3b: `ml/model-cards/coach-eval.md` v2. `docs/product/phase-e-decisions.md` "Carried to later phases" (follow-ups 1 to 3 and 174 done). `docs/product/coach-and-scale-design.md` section 4 (gate result). `docs/process/issues-log.md` lines 173, 174, 177, 178.
- PR 4 and 5: `ARCHITECTURE.md` (coach gateway), glossary (coach gateway, claim check), `.env.example` comments, `coach-and-scale-design.md` section 6 row status, `docs/product/architecture-stack-and-costs.md` (LLM provider on the free tier, budgets).

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Provider on a free tier.** A: Groq free tier (recommended). E7 ran on it, the client code and limits are known (1,000 requests and 200,000 tokens per model per day, issue 170 says confirm from headers). B: another OpenAI-compatible free tier. C: Gemini free tier: no, 20 requests per model per day. The gateway speaks the OpenAI chat format, so a change later is config only. Check Groq's free-tier terms allow use in a public app before production.
2. **Gateway model.** A: the E7 writer, `qwen/qwen3.8-27b` without thinking (recommended). It is the model the 3 % gate measures. B: a larger model. It needs a new eval run.
3. **Budgets (defaults, all in `.env`).** Per user: 20 live answers a day (recommended for now). The real size waits for the monetization plan, as section 4.1 says. Global: 150,000 tokens and 900 requests a day, under Groq's limits with room for the eval.
4. **Gate measure.** A: the point estimate of `grounded_post` under 3 % (recommended). It matches the doc's wording. The 95 % interval is reported next to it. B: the interval's upper end under 3 %. Stricter, may need more pairs.
5. **Same test pairs.** A: rerun the 100 v1 test pairs (recommended). Results compare one to one with E7. Prompt changes happen only on validation. Risk: PR 2's changes come from reading E7's test errors. The card names this. B: build 100 new test pairs (pairs v2). Cleaner, loses the direct comparison.
6. **If the gate fails.** A: PR 4 and 5 still go ahead (recommended). Every failure path returns the template, and the LLM stays off in production until a later eval passes. Position chat cannot release until it passes. B: stop after PR 3 and plan more facts work first.
7. **Route in this row.** A: add `POST /coach/explain` (recommended). It makes the gateway testable end to end and gives D5's Socratic "why" and position chat one entry point. No web UI calls it yet. B: module only, the route comes with position chat.

## Risks and things out of scope
- The 100,000-node facts may still disagree with the 1,000,000-node verifier on some moves. The gate can fail on depth alone. The card then reports it, and decision 6 applies.
- The browser sends the engine output. A user can send false evals for their own answer. The cache key holds the facts, so false input never reaches another user. Board facts are recomputed on the server.
- Free-tier limits and terms can change. The budgets and the template fallback keep the app working at zero LLM spend.
- The verifier at 1,000,000 nodes is slower. The test run spreads over days anyway because of token limits.
- Out of scope: position chat, question-type mapping, the browser's deeper 1 to 2 s chat search, web UI, concept cards, a paid judge run, a second provider fallback, server-side engine.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- No new package. The gateway uses `httpx` (BSD-3-Clause) and `redis` (MIT), already API dependencies. The facts use python-chess (GPL-3.0), already a dependency of `premove-chess`, which the API already uses on the server. Nothing is distributed to browsers.
- New external service: an LLM provider API, Groq free tier by default (decision 1). Reason: the fixed decision lets an LLM phrase engine facts. Its terms, not a license, govern use. It is off until a real key goes into `.env` before production.
- No new top-level folder.

## Review (Cowork, 2026-12-01)

Verdict: approve with 2 required changes to how PR 3 measures the gate. Checklist items 1 to 11 pass. Item 8 (size) passes with five sequential PRs. No new package. The writer and judge models match `ml/model-cards/coach-eval.md`. `themes.py` and `coach_facts.py` import only python-chess and `premove_chess`, so the move in PR 1 is safe.

### Required changes

1. Gate on fresh test pairs (Decision 5 becomes B, with v1 kept for comparison). PR 2's new facts, claim types and check rules come from reading E7's errors on the v1 test pairs. A pass on those same pairs is not evidence that the gateway is accurate. It would also weaken the ML portfolio claim.
   - Build `pairs-v2-test` with the same rule and the same CC0 sources, from positions not used in v1 validation or test. Record its sha256 in the card.
   - The gate is `grounded_post` under 3 % on v2. Report v1 next to it, labelled as the pairs the changes were designed on.
   - Budget the extra judge tokens in the daily chunks. Expect one or two more days.
2. Report what the claim check removes. A check that drops most sentences passes the gate trivially, because the answer falls back to the template. Then the LLM adds nothing.
   - The card reports the share of answers that fell back to the template, and the share of sentences dropped, per arm.
   - Gate condition: `grounded_post` under 3 % and fallback in at most 30 % of answers. If fallback is higher, the card says the LLM adds too little and Decision 6 applies.
   - Keep the template arm as a sanity check. If it is not under 3 % on v2, the card says the depth or the judge, not the writer, limits the result.

### Decisions for Shrish
1. Groq free tier: agree. Before production keys, confirm Groq's terms allow use in a public app and what they say about the data sent. Only a FEN, a move and facts are sent, never user data.
2. Writer `qwen/qwen3.8-27b` without thinking: agree. It is the model the gate measures.
3. Budgets of 20 answers per user and 150,000 tokens or 900 requests a day: agree for now. At these limits, about 45 users a day can use the full 20 answers. The cache and the template fallback absorb the rest. Revisit at the soft launch.
4. Point estimate under 3 %: agree, with the conditions in required change 2. Report the 95 % interval next to it.
5. Same test pairs: replaced by required change 1.
6. If the gate fails, build PR 4 and 5 with the LLM off: agree. Position chat does not release until a later eval passes.
7. Add `POST /coach/explain` now: agree. Position chat uses it in the next row.

### Notes
- PR 3 asks Shrish for a 30-claim hand audit. Plan about an hour for it.
- PR 3 runs the engine on the laptop in daily chunks. Keep Docker and other heavy apps off during a chunk.
