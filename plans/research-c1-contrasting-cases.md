# Plan: concept lessons as contrasting pairs

- Status: approved 2026-12-13 (research cycle 1). Build order in `research-cycle-01-index.md`.
- Field: education science. Contrasting cases (Schwartz and Bransford 1998): learners who compare two cases notice what matters, and then learn more from a short explanation. Case comparison meta-analysis (Alfieri, Nokes-Malach and Schunn 2013): moderate gains, about half a standard deviation. Evidence is strongest for near transfer.

## Problem
- G5d found many concepts that are present but do not matter. A beginner sees the same: a hole on e5 in one game matters, in another it does not.
- Rules alone teach "what a hole is". They do not teach "when a hole matters".

## Design
- New session item `contrast`. Two positions from the user's own games, or from the dump when the user has too few.
  - Position A: the concept passes the relevance threshold.
  - Position B: the same concept is present but fails it.
- Prompt: "In which position does the outpost matter?" The user picks. Then one engine-grounded line explains each.
- Pairs are picked offline. Same concept kind, similar material, both from the same rating band.
- The item feeds the learner model as one attempt on the concept, like other items.

## Check
- Offline first: 30 pairs labelled with the label-round method (`research-c1-label-rounds.md`). Gate: 85% of pairs judged clear.
- After soft launch: compare concept-item success one week later, contrast items against single-position items. The D7 transfer check stays the final measure.

## Size
- About 300 lines across pair picking, item type and UI. Split into picker and UI sessions.

## Risks
- Two boards on a phone screen. Use the same stacked layout as existing two-step items. Check on the mid phone.
