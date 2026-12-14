# Research ledger

One row per idea that reached scoring. Fate: rejected, proposed, approved, merged, gate passed, gate failed.

| Cycle | Idea | Field | Channel | Fate | Plan |
|---|---|---|---|---|---|
| 1 | Reach test for squares and files | Game AI (Botvinnik, Stilman) | Failure mining | merged (G5f). Label check gate failed. STS3 routes gate passed (50.0%, lift 27.4) | research-c1-concept-reach.md |
| 1 | Claude labels, Shrish audits a sample | Psychometrics | Failure mining | merged (G5e PR 3). Gate passed, weak: kappa 1.0 with no disagreements | research-c1-label-rounds.md |
| 1 | Remove-the-concept relevance probe | Explainable ML (SARFA), causal inference | Failure mining | merged (G5g). Gate failed: AUC 0.441 | research-c1-concept-relevance.md |
| 1 | Next-time check per mistake answer | Education (formative feedback) | Adjacent field | approved, queued for the coach eval gate | research-c1-feed-forward.md |
| 1 | Contrasting pairs | Education (contrasting cases) | Adjacent field | merged (G5h, two rounds). Gate failed: 80% twice, Shrish audit pending | research-c1-contrasting-cases.md |
| 1 | Pawn lever detector | Chess theory (Kmoch) | Failure mining | folded into reach test | research-c1-concept-reach.md |
| 1 | Salience model from commentary corpus | NLG content selection | Adjacent field | rejected: no clear licence | none |
| 1 | Cognitive diagnosis Q-matrix check | Psychometrics | Adjacent field | deferred: needs users | none |
| 3 | Engine-line use test for concepts and levers | Search-tree explanation, epidemiology | Failure mining, inversion | approved | research-c3-concept-use.md |
| 3 | One-story check and reach fixes for pairs | Medicine (differential diagnosis) | Failure mining, distant field | approved | research-c3-pair-differential.md |
| 3 | Implementation intention at onboarding | Economics (nudges) | Distant field | sent to design loop | research-for-design.md |
| 3 | Emergency reserve rest days in the streak | Economics (goal design) | Distant field | sent to design loop | research-for-design.md |
| 3 | King entry routes, STS11 gate | Robotics (reachability) | Failure mining | approved | research-c3-king-activity.md |
| 3 | Matched control rank for relevance | Epidemiology (case-control) | Failure mining | folded into concept use | research-c3-concept-use.md |
| 3 | Fresh-start prompts for lapsed users | Economics (temporal landmarks) | Distant field | sent to design loop | research-for-design.md |
| 3 | Streak copy that forgives one missed day | Health psychology (habits) | Practitioner | sent to design loop | research-for-design.md |
| 3 | Diagnostic timeout in the board reading rubric | Medicine (premature closure) | Distant field | folded into pair differential | research-c3-pair-differential.md |
| 3 | Lever salience | Chess theory | Inversion | folded into concept use | research-c3-concept-use.md |
| 3 | Worst-placed piece finding | Chess coaching (Aagaard) | Practitioner | deferred: after concept use | none |
| 3 | Usefulness test with a solver | NLG evaluation | Practitioner | deferred: Groq quota busy | none |
| 3 | Etude week | Music pedagogy | Distant field | rejected: curriculum covers it | none |
| 3 | Recital proof game | Music pedagogy | Distant field | rejected: duplicate of product thesis | none |
| 3 | Template-only coach baseline | Constraint flip | Constraint flip | deferred: after G2f2 | none |
| 3 | Bishop-only outposts need knight reach | Chess theory | Failure mining | rejected: guide covers it | none |
| 3 | Mistake triage | Medicine (triage) | Distant field | rejected: duplicate of teachability filter | none |

## Cycle notes

### Cycle 7 (2026-12-14): extra run, free and public labels
- Approved: puzzle themes as second key and tactic labels (practitioner data, CC0), public study annotations as distant labels (Shrish's licence call).
- Finding: puzzle themes hold no positional concept labels. They cannot train the finding model.
- Rejected: commercial annotated collections (copyright).

### Cycle 6 (2026-12-14): extra run, coordinator's 4 ideas
- Approved: external labels (MATE, distant supervision, practitioner channel), teaching value with Maia-2 (concept transfer, constraint flip).
- Rejected: counterfactual board edits (G5g failed, AUC 0.441), Lichess study text (no licence), commercial annotated PGNs (copyright).
- Deferred: learning from users' later games, to Phase I.
- Method: frontier step added as cycle step 7.

### Cycle 5 (2026-12-14): extra run, Shrish's combiner idea
- One plan: explanation combiner. Ideas and scores in `plans/research-c5-explanation-combiner.md`.
- Approved: logistic stacking (medicine, prediction models), conditional logit (economics, discrete choice), probability-mass plan rule (inversion of the impact rule). GBM kept as a challenger.
- Deferred: conformal reason sets. Rejected: Snorkel label model, LLM orchestrator at run time (settled choice), engine Shapley values (G5g failed).
- Gate results since cycle 4: G5i safe reach fail (engine agreement 80.5%). G5h round 3 fail (11 of 30). G5j concept use fail (AUC 0.725). G5k king routes fail (STS11 15.7%).
- Practitioner channel (Shrish's ask): 12 GM rules from Aagaard, Dvoretsky, Silman, de Groot, Caruana and Kim et al. 2025 folded into the combiner as features, label order and a rule baseline. No fixed priority order exists in the sources.
- Channel note: failure mining keeps giving plans, but 4 of 4 single-signal plans failed today. A combined test is the next step before more single detectors.

### Cycle 4 (2026-12-14): extra run, ML only
- One plan: safe reach. Ideas and scores in `plans/research-c4-safe-reach.md`.
- Approved: SEE on arrival (failure mining), SEE-safe stops (ecology, distant field), engine route check (adjacent), inversion unit cases (inversion).
- Deferred: tempo race (robotics), Maia-2 route likelihood. Rejected: risk-weighted cost (ecology), square control count. Folded: hold test (military).
- Gate results since cycle 3: G5h round 1 failed Shrish's human check, 10 of 18 (56%).
- Channel count so far: failure mining 7 approved, distant field 2, adjacent field 3, inversion 2.
- From this cycle the loop runs ML and detector research only. Engagement ideas go to the design loop.

### Cycle 3 (2026-12-14)
- Queue held 1 unbuilt plan (feed-forward), so the loop wrote 3 new plans.
- Fields drawn: medicine, music pedagogy, economics. Medicine gave a plan. Economics gave 2 design-loop findings. Music pedagogy gave nothing new.
- Channel count so far: failure mining 6 approved, adjacent field 2, distant field 1 (folded), inversion 1 (folded).
- Gate results: label rounds passed (weak). Reach passed for STS3 routes, failed the label check. Relevance failed. Contrasting pairs failed twice.
- The knowledge/claude library is not in this checkout. Dedupe ran against plans/ only.

### Cycle 2 (2026-12-13): no new plans
- The queue held 4 unbuilt plans: reach test, relevance probe, feed-forward, contrasting pairs. Step 3 skips idea generation.
- No distant fields drawn. Cycle 3 may draw any 3 fields, since cycle 1 used none from the list.
- Gate results: no cycle 1 plan has run its gate yet.
- Failures harvested from G5e PR 1 (`ml/model-cards/concepts.md`), for the next idea round:
  - Outposts: 4 of 9 meaningless findings survive. 2 rim squares now flagged, 2 bishop-colour squares (b4, b5) remain. The reach test targets these.
  - Holes: the tighter rule drops 3 of 8 correct holes. One is an endgame king entry square, a concept no detector covers.
  - Structures: 8 of 9 labels agree. Position 34 IQP stays wrong, because the few-pieces rule misses queenless middlegames.
