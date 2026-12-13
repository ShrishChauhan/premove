# Plan: Claude labels the rounds, Shrish audits a sample

- Status: approved 2026-12-13 (research cycle 1). Build order in `research-cycle-01-index.md`.
- Suggested use: every label round from G5e on. Small tooling change in `premove_ml.audit_ui` and `sts_agreement --score-audit`.
- Field: psychometrics and annotation science. Inter-rater agreement, stratified audits, chance-corrected kappa.

## Problem
- A 200-position round takes Shrish hours. In G5d Claude rechecked all 154 findings with separate code and changed only one label.
- Claude labels are not free of risk. Claude wrote the detectors, so Claude and the detectors can share blind spots. Agreement with a human must be measured, not assumed.
- Some labels are disputed between careful raters (position 16, Caro-Slav). A written label guide sets the ceiling for any rater.

## Design
1. Label guide: `ml/labels/guide.md`. One rule per finding kind, with one example and one counter-example. Start from the G5d label rule.
2. Claude labels every finding in the round. Two passes: independent code that recomputes the rule, then a written judgement on meaning. Each label carries a confidence: sure or unsure.
3. Audit sample for Shrish: 20% of findings, at least 3 per kind, all "unsure" labels, and all labels where the two passes disagree. Order shuffled. Claude's label hidden until Shrish answers.
4. Score: Cohen's kappa per kind and overall, Claude against Shrish on the sample.

## Gate (fixed before the first round)
- Overall kappa 0.8 or more, and no kind below 0.7.
- Pass: the round's results use Claude's labels. Shrish's sample answers override on their items.
- Fail on a kind: Shrish labels that kind in full. The guide gets a new rule from the disagreements.
- Every third round, Shrish audits 40% instead of 20%, to catch drift.

## Expected saving
- A 200-finding round drops from 200 answers to about 45. Most rounds need no full relabel.

## Size
- About 150 lines: sampler, hidden-label mode in the portal, kappa scorer. Tests first for the sampler and kappa.
