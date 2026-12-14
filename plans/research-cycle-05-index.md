# Research cycle 5: ranked index (2026-12-14, extra run)

- Status: approved by the research loop (cycle 5), under the 2026-12-13 autonomy grant. Source: Shrish's idea to combine today's signals into a distribution over explanations.
- One plan: `plans/research-c5-explanation-combiner.md`. Its ranked options table is the scoring for this cycle.
- Build order: after `g5l-label-round-2.md` lands. PR 1 (finding model), then PR 2 (move model) and PR 3 (answer plan) only if PR 1 passes.
- Fields: medicine (clinical prediction models, differential diagnosis), economics (discrete choice), ML (weak supervision, calibration, conformal sets).
- Settled choice kept: no LLM at run time. Code picks the reasons, the LLM phrases them.

## Failures harvested
- G5i safe reach: engine agreement 80.5%, 4 meaningful label drops.
- G5h round 3: 11 of 30 clear. 13 of 19 unclear pairs reach by a losing trade on board A.
- G5j concept use: AUC 0.725 under piece count 0.770. No line uses a not-meaningful finding.
- G5k king routes: STS11 best 15.7%, lift 20.6.
