# D17 Your rule in your words

Design queue row D17 (`plans/design-queue.md`, evidence section #rule in the "Premove design loop" artifact). Branch `feat/rule-words`.

## Goal

After a correct answer on an item whose card is practised, one optional prompt: "In one line, what is the rule?". The user can skip it. The text is saved per card with its date and shown on the card in Collection. When the idea comes up again, the session quotes it back: "Your rule, Dec 2: ...". Never graded, no model call. The prompt is randomized per card per user. Both arms are logged.

Done means: the prompt shows only on practised cards, is skippable, the text is stored per card and shown on the card. The growth doc holds the re-test accuracy query (3+ days later, with and without a rule) and the session time query (rise under 45 s).

## What exists

- Practised (D9, `concepts.ladder`): 3 solves on 2 or more local days of items that show the card. `concepts.store.solve_days` reads them.
- `TodayItem.concepts` holds the item's card keys from `concepts_for`, in library order. `save_attempt` computes the same keys.
- `user_concepts` has one row per user and met card. Export and deletion cover it through `privacy.tables`.
- `SessionRun` shows the "concept met" card between items, after `onDone`. The item player ends before that. So the prompt fits between items with no item-player change. The parallel D20 build changes the move button inside the item player, so the two stay apart.
- No card sheet exists apart from the card's article on the Collection page. "The sheet" means that article.
- The coach text in a session comes from stored engine facts and templates. The user's rule is not a fact. It shows as a quote, labelled as the user's own words and date. The coach never rewrites it.

## Rules (pure, `api/src/premove/concepts/rules.py`)

- Arm: `prompt` or `none`, from the first byte of SHA-256 of `d17/<user id>/<card key>`. Even means prompt. Salted apart from D3 and D11.
- Practised for this rule means practised from solves before this session. So the server reads the same state when the session loads and when the attempt saves.
- The item's rule card: the first key of the item's cards that is met and practised.
- Offer: a new correct attempt whose rule card was never offered. The server sets `rule_offered_at` and logs `rule_prompt` with the arm. Both arms log at that moment. So each card is offered once per user, in either arm.
- Ask: the same rule, read at load. `TodayItem.rule_ask` holds the card key in the prompt arm only. The web asks only after a correct answer, and once per card in a run.
- Quote: the first key of the item's cards with a saved rule. `TodayItem.rule_quote` holds the key, text and date. The web shows it after a played item. A skipped or dropped item shows nothing.
- Re-test log: a new attempt on an item whose cards include an offered card writes `rule_retest` with the card, arm, correct and skipped. The offering attempt itself logs no re-test.
- Text: whitespace runs become one space, control and format characters go, ends trimmed. 1 to 140 characters after that. Plain text, never parsed. React escapes it on render. No `dangerouslySetInnerHTML`.

## Storage (migration)

`user_concepts` gains three nullable columns:

- `rule_text text`: check `rule_text IS NULL OR char_length(rule_text) BETWEEN 1 AND 140`.
- `rule_saved_at timestamptz`: check `(rule_text IS NULL) = (rule_saved_at IS NULL)`.
- `rule_offered_at timestamptz`: when the card was first offered, in either arm.

Why columns, not a table: one rule per user and card, and the card must be met first. Export and deletion already cover the row. The downgrade drops the columns.

## API

- `PUT /concepts/{key}/rule`, body `{text}`. `CurrentUser`. The concepts router gets `LimitedBodyRoute`. Returns `CardRule` (`text`, `saved_at`). 404 when the user has not met the card. 409 in the none arm. 422 for empty or long text. A second save replaces the text and date.
- `GET /concepts`: `ConceptCard.rule: CardRule | None`.
- `GET /sessions/today` and `POST /sessions/card`: `rule_ask` and `rule_quote` filled on the way out, like the D3 arm, so cached entries get fresh values. The user_concepts read is one query. The solves read runs only when an item's card is met, not offered and in the prompt arm.
- `save_attempt`: the offer and the re-test log, after the unlock. The solves read runs only for a correct attempt with a met card not yet offered.
- `concepts.store`: `solve_days` gains `before_session`, `rule_rows` reads the three columns, `practised_keys` wraps the ladder rule.
- Regenerate `packages/api-client`.

## Web

- `web/lib/concepts/rule.ts`, pure: `RULE_MAX`, `ruleLabel(savedAt, now, timeZone?)` gives "Your rule, Dec 2" (another year adds it), `ruleStep(item, correct, asked)` gives ask, quote or nothing.
- `web/lib/concepts/api.ts`: `saveRule(key, text)`, never throws.
- `web/app/session/rule-card.tsx`: `RulePrompt` (card title, "In one line, what is the rule?", one text input with `maxLength` 140, Save and Skip, a plain error line) and `RuleQuote` ("Your rule, Dec 2:", the text in a `blockquote`, Continue).
- `web/app/session/session-run.tsx`: after `onDone`, the rule step shows first, then the concept-met card, then the next item. A `Set` keeps keys asked in this run.
- `web/app/collection/collection-client.tsx`: a met card with a rule shows "Your rule, Dec 2:" and the text.
- Motion: none. Nothing animates, so reduced motion needs nothing.

## Tests first

- `api/tests/test_concepts_rules.py` (pure): the arm is stable, near half over 200 cards, salt apart from D11, fixed across processes. Rule card: first met and practised key, none when no key is practised. Ask: prompt arm only, never once offered, never for an unpractised card. Quote: first key with text. Clean text: spaces, newlines, control characters, 140 cap, empty refused. Props.
- `api/tests/test_card_rules.py` (DB, CI): an unpractised card gives no offer. A correct attempt on a practised card sets `rule_offered_at` and logs `rule_prompt` with the arm. A wrong one logs nothing. A second correct attempt on the same card logs no second offer. A later attempt logs `rule_retest`. Today sends `rule_ask` in the prompt arm only. PUT saves text and date, 404 for an unmet card, 409 in the none arm, 422 for long text, and the quote and the Collection card show it. Another user's rule stays hidden. Export holds the text.
- `api/tests/test_authz.py` and `api/tests/test_no_lichess.py`: the new route.
- `web/lib/concepts/rule.test.ts`: label same year and other year. `ruleStep`: ask only when correct, once per card, quote after a played item.
- `web/app/session/rule-card.test.tsx`: Save sends the trimmed text, Skip sends nothing, an error keeps the prompt, the quote renders markup as text.
- `web/app/collection/collection-client.test.tsx`: the rule line on a card with a rule.

## Metric queries (growth doc)

- Re-test accuracy: per offered card, `rule_retest` attempts 3 or more days after its `rule_prompt`. First re-test per card. Compare arms (the randomized read) and, in the prompt arm, saved against skipped. Beta target: 5+ points higher in the prompt arm.
- Session time: wall time from the first attempt's start to `completed_at`, for daily sessions with exactly one `rule_prompt`, by arm. Pass when the prompt arm's median rises under 45 s.

## Security

`PUT /concepts/{key}/rule` and the touched routes keep `CurrentUser`. Every query filters by the caller's `user_id`. The arm check stops a none-arm save. The text is length-capped by a check and the body model, and the body is capped by `LimitedBodyRoute`. Export and deletion cover `user_concepts`. Event props hold no text.

## Dependencies

None.

## Size

Planned: about 200 API code lines (migration 40) and 170 web lines. Tests and generated files extra. One PR.

Built: about 365 API lines (migration 51, `rules.py` 123) and 225 web lines, docstrings and comments included. Near 440 without them. Over 400. Kept as one PR, as D10 and D18 did: the route alone has no screen, and the screens alone have nothing to save or quote. A split would ship PR 1 (API, migration, client) and PR 2 (web) after PR 1 merges.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_concepts_rules.py`. DB tests and the migration round trip run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the two queries.
- `docs/reference/schema-v1.md`: the three columns and two checks.
- `docs/reference/glossary.md`: a "Card rule" row.
- `ARCHITECTURE.md`: the concepts row names the rule.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D17 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D17. No grading, no model call, no edit screen for rules.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. No LLM. The quote is the user's text, labelled as theirs. Reduced motion needs nothing.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. One new route with `CurrentUser`, owner-filtered queries, capped plain text rendered escaped, covered by export and deletion.
6. Tests: pass. Named above. Pure rule tests come first.
7. Done means: pass. DB tests check practised-only, the offer once per card, storage and the quote. The growth doc holds both queries.
8. Size: pass with a note. Planned near 370 code lines. Built near 590 with docstrings, see Size.
9. No speculative code: pass. Three columns, one route, one arm.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Where does the quote show? (a) After a played item of that card, on its own screen with Continue, recommended: it never acts as a hint before the answer, so the re-test stays a test. (b) Before the answer, as a coach line. It would help the re-test it is meant to measure. Built: (a).
2. When does the 3-week trial end? (a) No end date in code, recommended. After 3 weeks, read the queries and set every card to prompt or remove the prompt in one change. (b) A coded end date. Built: (a).
3. Can a user edit a rule? (a) Not yet, recommended: the prompt shows once per card. The route replaces text, so an edit control is a small later change. (b) An edit control on the card now. Built: (a).

## Status

Built 2026-12-16 on `feat/rule-words`. Local checks pass: ruff format and check, mypy, the 27 pure rule tests, web typecheck, lint, format and vitest on `lib/concepts`, `app/session` and `app/collection`. DB tests (`test_card_rules`, authz, privacy) and the migration round trip run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.

Changes from the plan: the PUT route checks the met card before the arm, so an unmet card answers 404 in both arms. The growth doc's D10 guard query lacked its closing fence. This PR adds it, so the D11 and D17 sections render.
