# Plan: G2f2, the LLM gate on fresh pairs (template and plan arms)

- Status: done 2026-12-18. Template 1.7% (1.0% to 2.4%), plan 2.9% (1.9% to 4.1%). G2d3: keep the template. Results are on the coach-eval card.
- Session: G2f2 (Phase G). Replaces the rest of the G2d2 run. G2f1 (#178) is merged.
- Branch: none for the run. Results go on the card in a later PR, with G2d3.

## Why the G2d2 run stops
- G2d2 ran prompts v6 on pairs v2. A resume on 2026-12-12 missed the call cache: the cloud-eval cache had grown, so the deep facts and prompts changed. The run redid the first 53 pairs and hit the token budget again.
- Interim result on 53 pairs (v6): template 1.8% error, plan 1.8% (0.4% to 3.3%). Plan is not worse so far.
- Prompts are now v8, with threat and refutation facts. The decision should rest on the shipped prompts and fresh pairs.

## Run
- `coach_eval run --split test --pairs v3 --arms plan --min-interval 2 --max-tokens 180000`, once a day until all 200 pairs finish. Then `score` with the same flags.
- The cloud-eval cache already holds these positions from G2f1, so reruns hit the call cache.
- About 100 pairs a day, so 2 to 3 days.

## Gates
- G2f: plan or template arm claim error at or under 2% on pairs-v3-test (design section 9.3).
- G2d3: switch the API coach to the plan when its error is not higher than the template's (overlapping 95% intervals) and it gives fewer unverifiable claims.
- The hand audit of 50 answers waits for Shrish.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2f gate. Pass. 2. Fixed decisions. Pass. 3. Dependencies: none. Pass. 4. License. Pass.
5. Security: the key stays in .env. Pass. 6. Tests: no new code. Pass. 7. Done means: card results. Pass.
8. Size: docs only. Pass. 9. No speculative code. Pass. 10. Plain language. Pass. 11. Docs. Pass.
