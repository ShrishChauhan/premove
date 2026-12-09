# Coach inference and advice: methods from other fields (2026-12-09)

Status: proposal. No decision changed. Companion to `claim-judge-research-2026-12-09.md`, which covers chess-specific work and the audit check.

## 1. Question

How do teams outside chess ground model explanations in a verified source? Which methods from physics, mathematics and ML could improve the coach's facts and advice? All ideas keep the settled rules: engines in the browser, near-zero hosting, the LLM only verbalizes engine facts.

## 2. What other fields do

| Field | Practice | Lesson for the coach |
|---|---|---|
| Medicine | Clinical QA cites a verbatim quote per claim. A judge then checks the quote supports the claim. One frontier model quoted 98% of claims, but only 37% were fully supported (arXiv 2609.15964) | A citation is not support. Our runtime claim check trusts citations plus simple word rules. Support needs its own check |
| Medicine | Claim-level verification in medical RAG (MedRAGChecker, arXiv 2601.06519) | Same unit as our judge: atomic claims. Confirms the design |
| ML reliability | Conformal factuality (arXiv 2402.10978): score each sub-claim, calibrate a threshold on a small labeled set, drop low-score claims. Gives a guaranteed error bound (80 to 90% correct) and keeps most claims | Our gate is an error rate. Conformal calibration turns it into a guarantee with a stated alpha |
| ML reliability | Semantic entropy (Nature 2024): sample several answers, flag claims that vary in meaning | Useful for a free-text LLM. Our facts come from code, so the gain is small. Low priority |
| Software testing | Metamorphic tests: a known input change must give a known output change. Applied to Leela and Stockfish (arXiv 2306.09983): mirror, rotate, forced move, best move. Leela failed 20% of transforms by more than 0.05 | Mirror each eval pair. Facts and verdicts must mirror too. Finds bugs like the claim 5 pin bug without a human audit |
| Mathematics | Proof assistants (Lean) check every step. The LLM proposes, the checker accepts or rejects | Chess rules are already a formal system. python-chess and the tablebase are our checker. Use exact answers where they exist |
| Sports analytics | VAEP and expected threat (KU Leuven): value each action by the change in scoring and conceding probability. Split into attack and defence parts | Split each move's win-chance change into "threat made" and "threat allowed" with a null-move eval |
| Go AI | Interaction effects on KataGo's value net (arXiv 2310.09838): mask stone subsets, find groups whose joint effect differs from the sum | The direct tool for "pieces that matter only together" |
| Chess AI teaching | AlphaZero concept transfer (Schut et al., PNAS 2025): keep a concept only if it is teachable, then test grandmasters learn it | Keep advice only if it shows transfer. Premove's D7 transfer check already measures this in real games |
| Causal inference | Actual causation, the but-for test: X caused Y if Y fails when X is removed | Check "because" reasons by intervention, not by word rules |
| Information theory | Surprise: log-probability of an event under a model | Rank facts by how unlikely this player was to see them, using Maia-2 at their rating |

## 3. Ranked recommendations

Impact: effect on false claims, missing facts or advice value. Cost: build effort plus browser compute. Ordered by impact per cost.

| # | Method | Impact | Cost | Fits |
|---|---|---|---|---|
| 1 | Pairwise interaction of key pieces | High | Low | G, after the key-piece probe |
| 2 | Metamorphic tests for facts and judge | High | Low | G1 tests |
| 3 | Tablebase as exact truth for 7 pieces or fewer | Medium | Low | G1 or G2 |
| 4 | Conformal threshold on fact stability | High | Medium | G, next gate run |
| 5 | But-for test for reason claims | High | Medium | G3 (reasons) |
| 6 | Minimal explaining set (stop rule for completeness) | Medium | Low | With recall at k |
| 7 | Threat made versus threat allowed (null move) | Medium | Low | G, fact kinds |
| 8 | Surprise ranking with Maia-2 | Medium | Low | G, advice ranking |
| 9 | Contrastive answer against the user's or Maia's move | Medium | Low | Prompt and facts |
| 10 | Teachability filter through the transfer check | High | High | Phase I, needs users |
| 11 | Semantic entropy on the writer | Low | Medium | Skip for now |
| 12 | Lc0 concept probes, full SHAP, Lean-style formal proofs | Low here | High | Reject for runtime |

### 3.1 Pairwise interaction (Go AI, Harsanyi interactions, second-order sensitivity)

This answers "unrelated pieces that change the dynamics" most directly.

- Let v(S) be the mover's win chance with piece set S. For key pieces i and j: I(i, j) = v(all) - v(without i) - v(without j) + v(without i and j).
- I near 0: the pieces act alone. I large: each matters because of the other. That is a defensive dependency, an overload or a pin, found without a rule for each.
- The relation layer then names it when it can: `sole_defender`, `pin`, `blocks`. When it cannot, the fact says "the rook on e1 and the knight on f3 work together here" and the coach does not invent a reason.
- Cost: single removals already run in the key-piece probe. Pairs need one more eval each. Limit to the top 5 key pieces: 10 evals.
- Physics name: the mixed partial derivative of the eval. Sobol second-order indices measure the same thing in sensitivity analysis.

### 3.2 Metamorphic tests (software testing)

- Mirror each eval pair (swap colors, flip ranks). Every fact must mirror. Every judge verdict must stay the same.
- A forced move must not change the eval. Playing the best move must keep the eval within a margin.
- A fact that fails its mirror is unstable. Drop it, as with two-depth disagreement.
- Cost: one extra fact build per pair, offline in tests and the eval. No human labels.

### 3.3 Tablebase truth (mathematics: exact answers where they exist)

- With 7 pieces or fewer, use the Lichess tablebase API for win, draw or loss and the best move. No depth error is possible.
- Claims 22 and 30 in the G0 audit were endgame eval disputes. A tablebase answers them exactly.
- It also fixes the product note on claim 30: say "drawn" instead of "50% win chance".
- The product already plans the tablebase for endgame drills. Reuse it.

### 3.4 Conformal threshold (statistics)

- Give each fact a stability score: agreement across depths, agreement under mirror, margin to the next best move.
- The 1,000,000-node verifier labels facts on validation pairs at no cost. No human labels needed.
- Pick the score threshold with split conformal calibration so the error rate of kept facts is at most alpha, for example 3%.
- Result: the gate becomes a guarantee on facts, not a hope on one test run. Report how many facts the threshold drops.
- Limit: the guarantee holds for positions like the calibration set. Recalibrate when the item mix changes.

### 3.5 But-for test for reasons (causal inference)

- A reason claim says "move M is good because of X". Intervene on X and re-evaluate.
  - "because it pins the knight": move the pinning piece off the line, or remove the pinned piece's target.
  - "because it defends h7": remove the defence. Check that M's advantage drops.
- If the advantage stays, X is not the cause. The sentence drops.
- This is the missing check behind the G0 audit's claims 11, 25 and 27.
- Cost: one or two evals per reason claim.

### 3.6 Minimal explaining set (information theory, minimum description length)

- Greedily pick facts by counterfactual impact until they explain a set share of the eval change, for example 80%.
- This gives completeness a stop rule. The coach says enough to explain the move and no more.
- Recall at k (first doc) then uses this set as the reference, not a fixed k.

### 3.7 Threat made versus threat allowed (sports analytics)

- Null-move eval: let the opponent move twice. The eval change shows the threat the position holds.
- Before and after the user's move: threat made by the move, threat the move allowed, threat the move ignored.
- This maps to advice: "your move ignored the threat Nxf7".
- Limit: null-move evals fail in zugzwang. Skip them in endgames, where the tablebase or normal search applies.

### 3.8 Surprise ranking (information theory)

- Maia-2 at the user's rating gives the chance they would find each move.
- Rank facts higher when they concern a move the user was unlikely to see. That is the teaching value.
- This fits "built from your own games" and ties advice to the player model.

### 3.9 Contrastive answer

- People ask "why this and not that" (Miller, 2019, explanation in social science).
- State the gap between the best move and the user's move or Maia's likely move. The search-tree paper in the first doc found this raised contrastiveness.

### 3.10 Teachability filter

- Keep an advice type only when users who see it improve on it in real games. D7 transfer data measures this.
- This is the AlphaZero transfer study's filter, applied to a product. It needs users, so it is a Phase I experiment.

## 4. Suggested order

1. G1 as planned, plus metamorphic tests (3.2) and the tablebase source (3.3).
2. Relation layer and key-piece probe (first doc), then pairwise interaction (3.1) in the same session or the next one.
3. But-for test for reasons (3.5), as part of reason claims.
4. Conformal threshold (3.4) at the next gate run. It replaces "pass or fail" with a calibrated filter.
5. Advice ranking: minimal explaining set, surprise, threat split, contrastive (3.6 to 3.9).
6. Phase I: teachability filter (3.10).

Portfolio note: 3.1, 3.4 and 3.5 are each a clear ML story for interviews. They are measurable on the existing eval pairs, cost nothing to run, and come from named methods (Harsanyi interactions, conformal prediction, actual causation).

## Sources

- Verbatim quotes in clinical QA: https://arxiv.org/pdf/2609.15964
- MedRAGChecker: https://arxiv.org/html/2601.06519v1
- Conformal factuality: https://arxiv.org/html/2402.10978v1
- Coherent factuality (ICLR 2025): https://iclr.cc/virtual/2025/poster/30640
- Semantic entropy (Nature 2024): https://pmc.ncbi.nlm.nih.gov/articles/PMC11186750
- Consistency checks on superhuman models: https://arxiv.org/pdf/2306.09983
- Go interaction explanations: https://arxiv.org/pdf/2310.09838
- AlphaZero concept transfer (PNAS 2025): https://pmc.ncbi.nlm.nih.gov/articles/PMC12002201
- VAEP: https://arxiv.org/pdf/1802.07127
- xT and VAEP comparison: https://dtai.cs.kuleuven.be/sports/blog/valuing-on-the-ball-actions-in-soccer-a-critical-comparison-of-xt-and-vaep
- Autoformalization with tool feedback: https://arxiv.org/html/2510.06857v1
- Lichess 7-piece tablebase: https://lichess.org/blog/W3WeMyQAACQAdfAL/7-piece-syzygy-tablebases-are-complete
