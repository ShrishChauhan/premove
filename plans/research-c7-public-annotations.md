# Research plan: labels from public annotated games (cycle 7)

- Status: approved (cycle 7, extra run on 2026-12-14). Shrish decided to use public annotations and accepts the licence risk. The decision and the residual risk are in `docs/product/architecture-stack-and-costs.md`, under the licence audit.
- Slot: after the MATE licence gate (`research-c6-external-labels.md`). It shares the tag map and the prior fit with that plan.
- Owner of code: the build loop. This file is a plan only.

## Problem
- The combiner's move model needs "main reason" labels written by people. 200 hand labels is a small set.
- Public Lichess studies hold moves with comments by coaches and strong players, such as "the knight heads for d5". Each comment ties a move to a reason a human chose.
- Reading: "annotated games" means games openly posted online, such as Lichess studies and annotated broadcasts. Paid books and commercial databases stay out.

## Field and sources
- ML, distant supervision: weak labels at scale, checked on a small clean set (Mintz et al. 2009).
- Commentary datasets: Jhamtani et al. 2018 used about 300k comments from GameKnot. Comment text is noisy, and much of it is not about the move.
- The combiner's GM rules (G1 to G12): a human comment names what they saw as the main reason. Counting which concept people name, by position type, gives the priority order from data.

## Collection (within Lichess terms and rate limits)
- Official API only:
  - `GET /api/study/by/{username}` lists a user's public studies.
  - `GET /api/study/{studyId}.pgn` exports one study with its comments.
  - Broadcast round PGNs come from the broadcast API.
- One request at a time. On a 429 answer, wait a full minute. Send a browser user agent. A CLAUDE.md lesson notes that Lichess returns 404 to curl's default one.
- Seed list: public studies by titled players and Lichess coaches. Start with 50 accounts, chosen by hand in a reviewed list in `ml/data/` (not committed).
- Never scrape HTML pages.

## Handling rules (from Shrish's decision)
- Keep only derived rows: FEN, move, our concept tag, and the study id for removal. Delete the comment text after tagging.
- Never commit study text or derived files to the public repo. `ml/data/` is ignored by git (checked 2026-12-14). Check again before the first run.
- Never show or quote the text in the product, the coach or the docs.
- If an author or Lichess objects, delete that study's rows and retrain. The study id makes this possible.

## Design
1. Fetch and parse with python-chess (already a dependency). Keep commented moves only.
2. Tag the comment with phrase rules into our tags. Examples:
   - "outpost" or "strong square" maps to outpost.
   - "open file" and "half-open" map to files.
   - "weak pawn", "isolated" and "backward" map to pawn kinds.
   - "threat" or "prevents" maps to threat stopped.
   - "attack on the king" maps to king safety.
3. Board check: keep a tag only when our detector finds that concept on the board, and the move touches it (lands on it, uses the file, or hits the pawn). A human named it and the board has it, so the label is precise.
4. Output: (position, move, human main-reason tag) rows for the combiner's move model, plus a count of which tag people name first, per phase.
5. Claude reads 100 tagged rows against their comments: is the tag the comment's main point? The text is read during the run and then deleted.

## Gate (fixed before any run)
- At least 3,000 board-checked rows from the seed list. Fewer: report it, and widen the seed list once.
- Claude's read: the tag is the comment's main point in 75 or more of 100 rows.
- Combiner gain: the move model with these rows as a prior beats the model without them by 5 points top-1, on our 200 audited moves under grouped cross-validation.
- Fail on the read: fix the phrase rules once, then stop. Fail on the gain: keep the counts as evidence for the G12 order only.

## Size
- About 300 lines: API client with backoff, parser, phrase tagger, board check, sheet and card section.
- Collection: about 50 accounts, a few hundred studies, rate-limited. Hours, so it runs as a background job with resume.

## Risks
- Licence: the text belongs to its authors. Shrish accepts this. Deletion of the text and rows per study keeps the exposure small. A model trained on it is a derived work, so retraining must stay cheap.
- Selection bias: coaches' studies favour openings and model games. Report the phase mix.
- Phrase rules miss paraphrase. The board check keeps precision high, at a cost in recall.
- Devil's advocate: comments often explain the plan, not the move. Proof: Claude's read below 75%. Then the rows support the G12 order counts only.

## Sources
- Lichess API, studies: https://lichess.org/api#tag/Studies
- Mintz et al. 2009, distant supervision: https://aclanthology.org/P09-1113/
- Jhamtani et al. 2018, chess commentary from GameKnot: https://aclanthology.org/P18-1154/
- Licence decision: `docs/product/architecture-stack-and-costs.md`
