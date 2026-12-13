# Research cycle 1: ranked index (2026-12-13)

- Status: approved 2026-12-13. Shrish approved all five and left the order to Claude.
- Build order: (1) label rounds, folded into G5e. (2) Reach test as G5f. (3) Relevance probe. (4) Feed-forward, at the next coach eval gate. (5) Contrasting pairs.
- Loop: research and plan. The build loop owns code, branches and merges.
- Inputs: G5d card (`ml/model-cards/concepts.md`), H5 card (`ml/model-cards/eval-traces.md`), G5e plan, coach design v3.
- Deduped against: knowledge/claude/research-01 to 08, `plans/claim-judge-research-2026-12-09.md`, `plans/coach-inference-cross-field-2026-12-09.md`.

## Problem this cycle targets
- G5d: board rules hold, but 30 of 154 findings are true and mean nothing. Holes 8 of 15, outposts 9 of 15, files 12 of 30.
- Structures: 4 of 10 correct. STS2 and STS3 fail the 40% gate. STS1 undermining shows no lift (1.1).
- Coach answers state facts. Nothing yet checks that the coach gives the player something to do next time.
- Hand label rounds take Shrish hours per round.

## Scoring
- Relevance, impact and fit: 1 to 5, higher is better. Effort: 1 to 5, higher is more work.
- Score = relevance + impact + fit - effort.
- Fit covers browser engines, near-zero hosting, the LLM only phrasing engine facts, Kaggle for long jobs and licences.

## Ranked shortlist

| # | Plan | Field | Rel | Imp | Fit | Eff | Score | After |
|---|---|---|---|---|---|---|---|---|
| 1 | `research-c1-concept-reach.md` Reach test for holes, outposts and files, plus knight routes | Game AI (Botvinnik trajectories) | 5 | 5 | 5 | 2 | 13 | G5e |
| 2 | `research-c1-label-rounds.md` Claude labels every round, Shrish audits a stratified sample | Psychometrics (rater agreement) | 5 | 4 | 5 | 2 | 12 | Now, any label round |
| 3 | `research-c1-concept-relevance.md` Remove-the-concept probe: does the eval care? | Explainable ML (SARFA), causal but-for | 5 | 5 | 4 | 3 | 11 | Plan 1 |
| 4 | `research-c1-feed-forward.md` Every mistake answer ends with one checkable rule | Education (formative feedback) | 4 | 4 | 5 | 2 | 11 | G2f gate |
| 5 | `research-c1-contrasting-cases.md` Concept lessons as pairs: matters here, not there | Education (contrasting cases) | 4 | 4 | 4 | 3 | 9 | Plan 3 |

## Considered and set aside
- Pawn lever detector for STS1 (Kmoch). Chess theory, not a new field. Small. Folded into plan 1 as an optional step.
- Salience model trained on chess commentary (Jhamtani et al., ACL 2018). The corpus is scraped forum text with no clear licence. Method only: our own labels give the salience signal (plans 2 and 3).
- Cognitive diagnosis models (DINA, Q-matrix checks). Needs learner attempts. Revisit after soft launch with real users.
- Already covered elsewhere, not repeated: metamorphic tests, conformal thresholds, Maia surprise ranking, but-for test for reasons, concept probes and SAEs.

## Suggested order
1. Plan 2 first. It changes how every later check is labelled, including G5e.
2. Plan 1 as G5f, right after G5e. Plan 3 then measures against the same labels.
3. Plan 4 slots into the next coach eval gate. Plan 5 waits for plan 3.

## Sources
- Botvinnik's Pioneer and Stilman's trajectories: https://www.chessprogramming.org/Trajectory
- SARFA, Puri et al., ICLR 2020: https://arxiv.org/abs/1912.12191
- Contrasting cases: Schwartz and Bransford 1998, Alfieri, Nokes-Malach and Schunn 2013 meta-analysis: https://www.lrdc.pitt.edu/Schunn/papers/ContrastingCasesMeta-AlfieriEtAl2013.pdf
- Shute 2008, Focus on Formative Feedback: https://myweb.fsu.edu/vshute/pdf/shute%202008_b.pdf
- Kluger and DeNisi 1996, feedback intervention meta-analysis (over a third of interventions lowered performance).
- LLM label agreement against human audits, stratified samples and kappa: https://arxiv.org/html/2412.14461v3
- Chess commentary corpus and content selection: https://aclanthology.org/P18-1154/
