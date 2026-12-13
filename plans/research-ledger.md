# Research ledger

One row per idea that reached scoring. Fate: rejected, proposed, approved, merged, gate passed, gate failed.

| Cycle | Idea | Field | Channel | Fate | Plan |
|---|---|---|---|---|---|
| 1 | Reach test for squares and files | Game AI (Botvinnik, Stilman) | Failure mining | approved | research-c1-concept-reach.md |
| 1 | Claude labels, Shrish audits a sample | Psychometrics | Failure mining | approved, taken as G5e PR 3, gate pending | research-c1-label-rounds.md |
| 1 | Remove-the-concept relevance probe | Explainable ML (SARFA), causal inference | Failure mining | approved | research-c1-concept-relevance.md |
| 1 | Next-time check per mistake answer | Education (formative feedback) | Adjacent field | approved | research-c1-feed-forward.md |
| 1 | Contrasting pairs | Education (contrasting cases) | Adjacent field | approved | research-c1-contrasting-cases.md |
| 1 | Pawn lever detector | Chess theory (Kmoch) | Failure mining | folded into reach test | research-c1-concept-reach.md |
| 1 | Salience model from commentary corpus | NLG content selection | Adjacent field | rejected: no clear licence | none |
| 1 | Cognitive diagnosis Q-matrix check | Psychometrics | Adjacent field | deferred: needs users | none |

## Cycle notes

### Cycle 2 (2026-12-13): no new plans
- The queue held 4 unbuilt plans: reach test, relevance probe, feed-forward, contrasting pairs. Step 3 skips idea generation.
- No distant fields drawn. Cycle 3 may draw any 3 fields, since cycle 1 used none from the list.
- Gate results: no cycle 1 plan has run its gate yet.
- Failures harvested from G5e PR 1 (`ml/model-cards/concepts.md`), for the next idea round:
  - Outposts: 4 of 9 meaningless findings survive. 2 rim squares now flagged, 2 bishop-colour squares (b4, b5) remain. The reach test targets these.
  - Holes: the tighter rule drops 3 of 8 correct holes. One is an endgame king entry square, a concept no detector covers.
  - Structures: 8 of 9 labels agree. Position 34 IQP stays wrong, because the few-pieces rule misses queenless middlegames.
