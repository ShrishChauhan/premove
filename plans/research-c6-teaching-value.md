# Research plan: teaching value test with Maia-2 (cycle 6)

- Status: approved (cycle 6, extra run on 2026-12-14). Research loop, under the 2026-12-13 autonomy grant.
- Slot: after PR 2a of `research-c5-explanation-combiner.md`, which builds the candidate reasons. Runs on Kaggle.
- Owner of code: the build loop. This file is a plan only.

## Problem
- Every gate so far asks whether a reason is true or meaningful. None asks whether hearing it helps a player find the move. That is what a coach is for.
- Hand labels judge a reason by taste. Claude labels and Claude judges, so the loop can grade its own taste.

## Field and sources
- Schut et al. (PNAS 2025): a concept is teachable when a student network that learns it plays better on prototype positions. Four world champions then solved those positions better after studying them.
- Education, the hint ladder: a good hint narrows the search without giving the answer.
- Constraint flip: Maia-2 cannot read text. So "telling it the reason" becomes a prior on the moves that carry out the reason.

## Design
1. For each of the combiner's 200 moves and each candidate reason, take the moves that carry it out. For example, land on the outpost, take the weak pawn, or stop the threat.
2. Boost Maia-2's policy on those moves by a fixed factor (2, set before the run) and renormalise. This is a "reason-conditioned Maia".
3. Teaching value of a reason: the rise in Maia-2's probability of the engine-best move, at the user's rating band (1100, 1500 and 1900).
4. A reason that points at the best move raises the probability. A true reason that points at other moves lowers it.
5. Compare with the labels: is the labelled main reason also the reason with the highest teaching value?
6. Add teaching value as a feature to the combiner's PR 2b if the gate passes.

## Gate (fixed before any run)
- The labelled main reason has the top teaching value on 50% or more of the 200 moves. The chance level is 1 over the number of candidates. Report that level too.
- The mean rise is larger at 1100 than at 1900. Weaker players should gain more from a reason.
- The feature adds 3 or more points of top-1 accuracy to the move model under grouped cross-validation.
- Fail: report it as a measure only. Do not add the feature.

## Size
- About 180 lines: prior boost, per-reason scoring, Kaggle notebook and report. It reuses the Maia-2 setup from `premove_ml.human_optimal`.
- Kaggle: 200 moves, about 4 candidates, 3 ratings, 1 policy pass each. Minutes on a GPU.

## Risks
- The prior boost is a stand-in for telling a person. It tests whether the reason picks out the move, not whether a person understands it.
- A reason that names the move itself (a tactic) wins trivially. Report tactics and positional reasons apart.
- Devil's advocate: positional reasons point at many moves, so they dilute the prior. Then teaching value favours tactics. Proof: positional reasons never beat 1 over the candidate count.

## Sources
- Schut et al. 2025, concept discovery and transfer in AlphaZero (PNAS): https://pmc.ncbi.nlm.nih.gov/articles/PMC12002201
- Maia-2 study card: `ml/model-cards/human-optimal.md`
