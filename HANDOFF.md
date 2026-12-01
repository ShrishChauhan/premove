# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Coach gateway PR 4, gateway core. Plan: `plans/jiggly-stargazing-parnas-of-be73d6dd-daeb-446f-85e3-b332e8ea1148.md`.
- Branch: feat/coach-gateway-core. PR #116 open, CI green.
- Status: PR 4 done, waits for Cowork review and merge.

## Done
- `api/src/premove/settings.py`: `coach_llm_*` settings, 3 daily budgets, `coach_llm_enabled`. `.env.example`: placeholders.
- `api/src/premove/coach/schemas.py`: `EngineLine`, `ExplainRequest`, `ExplainAnswer` (source, reason).
- `coach/facts.py`: `build_facts`, `InvalidRequest`. `coach/provider.py`: `chat`, `ProviderError`, `USER_AGENT`.
- `coach/gateway.py`: `explain`, `cache_key`, `CoachStore` Protocol, `StoreError`, `Usage`, `TOKEN_RESERVE`.
- Docs: `ARCHITECTURE.md` coach row, glossary (claim check, coach gateway).
- Frozen modules untouched. No bug found in them.

## In progress (exact stopping point)
- PR 4 complete. PR 5 not started.
- v2 test run: 30 of 100. Shrish runs the daily chunk from the repo root, Docker off:
  `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v2 --min-interval 2 --max-tokens 180000`

## Decisions made
- The gateway sends `max_tokens: 400`, which the eval did not send. Caps cost.
- `MODEL_PARAMS` copied from `premove_ml.coach_llm`. The API cannot import `premove_ml`.
- Check fallbacks are cached too. Provider failures charge one request, 0 tokens.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Coach gateway PR 4, 3 lines.

## Tests
- `pytest api/tests/test_coach_gateway.py api/tests/test_coach_facts_input.py`: 45 passed. mypy, ruff clean. CI green on #116.

## Next step (first thing the next session does)
1. After Shrish merges #116: /pickup PR 5 `feat/coach-gateway-route` from main. Valkey `CoachStore` in `coach/store.py`, `POST /coach/explain`, regenerate the API client.
2. When both test runs reach 100: PR 3b `feat/coach-eval-card` from main.
