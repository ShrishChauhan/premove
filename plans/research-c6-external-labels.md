# Research plan: external reason labels from MATE (cycle 6)

- Status: approved (cycle 6, extra run on 2026-12-14). Research loop, under the 2026-12-13 autonomy grant. The licence step runs first and stops the plan if it fails.
- Slot: in parallel with PR 1 of `research-c5-explanation-combiner.md`. Feeds its PR 2b.
- Owner of code: the build loop. This file is a plan only.

## Problem
- The combiner's move model needs "main reason" labels. Hand labels cost about 90 minutes of Claude time per 200 moves, and Shrish audits 40.
- 200 labels fit a 12-feature model, but not a model per phase or per rating band.
- The coordinator's idea: mine human explanations at scale from Lichess studies and annotated PGNs.

## What the licence check found (2026-12-14)
- Lichess studies: no content licence found. The terms page does not grant reuse of study text, and a forum reply is not a licence. Rejected until Lichess states one.
- Commercial annotated PGNs (books, databases): copyrighted. Rejected.
- Lichess game dumps: CC0, but almost no comments. No reason labels.
- MATE (NAACL 2025, arXiv 2411.06655): about 1 million positions with candidate moves, tagged with strategy and tactic text.
  - The Hugging Face card carries an "mit" tag.
  - Strategy uses five groups: material, piece activity, pawn structure, space and king safety.
  - The card lists about 490k strategy items and about 200k tactic items. The tactic text comes from Stockfish lines.
  - The full licence file was not read. The project website is CC BY-SA 4.0, which covers the website only.

## Field and sources
- ML, distant supervision. Labels from an outside source with known noise train a prior, and a small clean set calibrates it (Mintz et al. 2009, Snorkel).
- Education, worked examples written by experts. MATE's strategy text is written to the same five groups that coaches use (Silman's imbalances).

## Design
1. Licence gate (no code):
   - Read the dataset's full licence file and the paper's data statement.
   - Pass only if the file states MIT or another licence allowing commercial use and derived models. Record it in `docs/product/architecture-stack-and-costs.md`, under licences.
   - Fail: stop the plan and mark the queue row "licence fail".
2. Quality sample: 100 random strategy items.
   - Claude reads each one: does the text name a reason that holds on the board?
   - Report whether the text is written per position or filled in from a rule template. A template copies a rule, so it would teach the model our own rules back.
3. Tag map: map MATE's five groups to our fact kinds.
   - Material maps to material and capture facts.
   - Activity maps to outposts, files, routes and diagonals.
   - Structure maps to pawn weakness kinds.
   - King safety maps to king facts.
   - Space has no kind yet. Log it as a gap.
4. Use: a prior only. Fit the PR 2b conditional logit on MATE-mapped labels first, then fine-tune on our 200 audited moves. Our audited labels stay the only gate data.
5. DuckDB reads the download. No raw file reads by Claude.

## Gate (fixed before any run)
- Licence gate passes (step 1).
- 70 or more of 100 sampled items name a reason that holds on the board, and the text is not one template per group.
- On the combiner's 200 audited moves, the model with the MATE prior beats the model without it by 5 points top-1, with grouped cross-validation.
- Fail on any one: drop MATE. The combiner trains on our labels only.

## Size
- About 200 lines: loader, tag map, sample sheet and prior fit. The download size is unknown. If it is over 2 GB, it goes to Kaggle, not the laptop.

## Risks
- The labels may be machine-made from rules. Step 2 catches this.
- The tag map is coarse. Five groups cannot separate a hole from an outpost. The prior then helps the group choice only, which is still useful for G12's order.
- Devil's advocate: 490k items that disagree with our label order (G1 to G6) teach the wrong order. Proof: the prior lowers top-1 on our audited moves.

## Rejected and deferred from the same ask
- Counterfactual board edits: G5g already ran this (a pawn edit) and failed, with AUC 0.441. With the board held fixed, the matched control gave 0.443. Removing a piece mostly measures material. Its useful parts are already in the combiner: contrast with the second-best move (G3) and the null-move threat (G5).
- Learning from users' later games: the biggest long-term edge, but it needs users. It goes to Phase I. Under CLAUDE.md's "no code for later needs", nothing is built now.

## Sources
- MATE paper: https://arxiv.org/abs/2411.06655
- MATE dataset card: https://huggingface.co/datasets/OutFlankShu/MATE_DATASET
- MATE project page: https://mate-chess.github.io/
- Lichess terms of service: https://lichess.org/terms-of-service
- Mintz et al. 2009, distant supervision: https://aclanthology.org/P09-1113/
