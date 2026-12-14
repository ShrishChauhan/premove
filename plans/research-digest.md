# Research digest

## Cycle 7 (2026-12-14, extra run)
- Puzzle themes checked: 6.16M puzzles, 73 themes, mostly tactics and mates. No theme covers holes, outposts, files or pawn weaknesses.
- Plan `research-c7-puzzle-themes.md`: themes become the second key for fork, pin and skewer facts, plus labels for tactics, king safety and threat stopped.
- Plan `research-c7-public-annotations.md`: human main-reason labels from public Lichess studies, official API only. Text is deleted after tagging and never shown. Rows are kept only when our detector confirms the concept.
- Licence: Shrish accepts the risk for public annotation text. Recorded in the licence audit. Paid collections stay out.
- Needs Shrish: nothing.

## Cycle 6 (2026-12-14, extra run)
- Ranked the 4 coordinator ideas for engine-to-human explanations:
  1. External labels: the MATE dataset, with about 490k strategy-tagged positions and an MIT tag.
  2. Teaching value with Maia-2.
  3. User outcomes: Phase I.
  4. Counterfactual board edits: already failed as G5g.
- Approved 2 plans: `research-c6-external-labels.md` and `research-c6-teaching-value.md`. Both feed the combiner.
- Lichess studies rejected: no content licence found. Commercial annotated PGNs rejected: copyrighted.
- Method change: every cycle now has a frontier step. It writes 3 to 5 leap ideas, each with a payoff estimate, a cheap test and a kill rule.
- Human judges: Shrish (2026-12-14) defers outside testers until the ideas are built and tested. Gates keep Claude labels plus Shrish's sampled audits. Needs Shrish: nothing.

## Cycle 5 (2026-12-14, extra run)
- Approved 1 plan from Shrish's idea: the explanation combiner (`plans/research-c5-explanation-combiner.md`).
- Step 1: a small calibrated logistic model scores each concept finding from today's near-miss signals. Step 2: a choice model gives a distribution over a move's certified reasons.
- No LLM at run time. Code still picks what to say. Claude labels offline and Shrish audits.
- Labels: about 200 not-meaningful findings after label round 2 is enough for step 1. Step 2 needs 200 labelled moves and a 40-move check by Shrish.
- Gate for step 1: grouped AUC 0.80 or more, 0.05 above piece count, and calibrated.
- Today's gates: safe reach, pair differential, concept use and king activity all failed. Their signals feed the combiner.
- GM reasoning added: 12 practitioner rules become features, a fixed label order and a rule baseline. Key ones: explain what the move changes, contrast with the second-best move, stopping the opponent's threat, dynamic before static.
- New gate: the model must beat a fixed GM rule order by 5 points, or the rule order ships instead.
- Needs Shrish: nothing now. The 40-move check comes with step 2.

## Cycle 4 (2026-12-14, extra run)
- ML only. Product, UI and engagement research now runs in the design loop.
- Approved 1 plan: safe reach (`plans/research-c4-safe-reach.md`), top of the queue. A piece counts as reaching a square only if it does not lose material there (SEE) or on the way.
- Engine route check calibrates SEE offline. Gate: SEE agrees with the engine on 85% of 200 findings, and fixes pair 27.
- Pair differential now builds after safe reach and adds a Shrish sample to its gate. Your audit showed Claude reads pairs too leniently (you 11 unclear, Claude 6).
- No new plans beyond this: the queue holds 5 unbuilt plans. The build loop is the bottleneck.
- Needs Shrish: nothing.

## Cycle 3 (2026-12-14)
- Approved 3 plans (`plans/research-cycle-03-index.md`). Order: pair differential, concept use, king activity.
- Pair differential: rules out a bigger story on board A, fixes castling and blocker reach. Targets both G5h 80% fails.
- Concept use: does the engine's line use the finding? Replaces the failed G5g pawn edit. Must beat a piece-count baseline.
- King activity: king entry routes with an STS11 gate. Closes the endgame gap from G5e.
- Gates: label rounds pass (weak, no disagreements). Reach: STS3 pass, label check fail. Relevance fail (AUC 0.441). Pairs fail twice (80%).
- Design loop: 4 habit findings (implementation intentions, rest-day reserve, forgiving streaks, fresh starts).
- Needs Shrish: no new escalations. His 18-pair G5h audit still decides whether Claude's board reading is too strict.

## Cycle 2 (2026-12-13)
- No new plans. The queue holds 4 unbuilt cycle 1 plans, so the loop wrote ledger and digest updates only.
- Gate results: none yet. Label rounds is taken as G5e PR 3. Reach test, relevance probe, feed-forward and contrasting pairs wait.
- G5e PR 1 evidence: structures now 8 of 9 correct. Holes drop all 7 meaningless findings, but also 3 of 8 correct ones.
- Outposts still keep 4 of 9 meaningless findings. This supports building the reach test (G5f) next.
- New gap for cycle 3: endgame king entry squares. No detector covers them.
- Needs Shrish: nothing new.

## Cycle 1 (2026-12-13)
- Five plans approved by Shrish: label rounds, reach test, relevance probe, feed-forward, contrasting pairs. See `plans/research-cycle-01-index.md`.
