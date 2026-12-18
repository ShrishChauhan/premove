# Research plan: lesson structures for positional and tactical ideas (cycle 9)

- Status: approved (research loop, 2026-12-17). Shrish's ask (2026-12-17): improve how positional ideas are taught next to tactics, and the curriculum as a whole.
- Slot: PR A and PR B can start at once. PR C and PR D wait for `research-c8-slow-slides.md` to pass its gates.
- Owner of code: the build loop. This file is a plan only.

## Problem
- Today one lesson shape serves both kinds of idea: a position, one right move, a binary grade, an 85% success target, a hint ladder that starts with "What is your opponent threatening?"
- That shape fits tactics. A tactic has one move, an immediate payoff and a pattern to recall fast.
- A positional idea has several good moves, a slow payoff and a position type to recognise. A binary grade marks good moves wrong. An immediate reveal shows no visible change.
- c8 measured the stakes: moves under the mistake line cause 28% of lost win chance at 1200, 35% at 1600 and 42% at 2000.

## What the sources say

| # | Source | Finding | Becomes |
|---|---|---|---|
| S1 | Kornell and Bjork 2008, and many replications | Interleaved examples teach categories far better than blocked ones (59% against 36%). Learners wrongly prefer blocking | Positional items interleave 2 or 3 position types from the first session. Tactics keep "block, then mix" |
| S2 | Gobet and Simon, template theory | Masters store position types as templates with plan slots. Recognition gives the plan | A positional lesson teaches "this type, this plan", shown across varied boards |
| S3 | Aagaard, Grandmaster Preparation: Positional Play | Three questions in quiet positions: where are the weaknesses, which piece is worst, what does the opponent want | The hint ladder for positional items |
| S4 | Dvoretsky and Yusupov, Positional Play | Positional sense grows from studying games of strong positional players, not from long lines | The story beat: guess the master's next moves in the same structure |
| S5 | Guess-the-move practice (Chess.com article) | Guessing a master's move with graded credit trains the candidate filter | Graded credit: full for any move near best, partial for close moves |
| S6 | Regan and Haworth | Skill has two parts: sensitivity to small gaps and consistency against big ones | Two progress measures: slides per game and mistakes per game |
| S7 | Steinitz, Aimchess advantage capitalization | Small edges add up, then get converted | Transfer proof for positional ideas: slide rate and conversion rate over weeks |
| S8 | Expertise reversal (already in principles) | Worked examples help novices, then get in the way | Unchanged. Applies to both kinds |

Sources: [Kornell and Bjork](https://bjorklab.psych.ucla.edu/wp-content/uploads/sites/13/2016/07/Kornell_Bjork_2008_PsychScience.pdf), [Gobet and Simon 1996](https://www.Gwern.net/doc/psychology/chess/1996-gobet.pdf), [Aagaard's three questions](https://www.chess.com/blog/snits/jacob-aagaards-3-questions), [Dvoretsky interview](https://www.chess.com/news/view/the-big-dvoretsky-interview-part-2), [Find the Grandmaster Move](https://www.chess.com/article/view/the-chess-guessing-game), [Regan and Haworth](https://cse.buffalo.edu/faculty/regan/papers/pdf/ReHa11c.pdf), [Aimchess](https://aimchess.com).

## How coaches teach positional ideas (added 2026-12-17, Shrish's ask)
Practitioner methods, not measured laws. Each maps to an item or a rule.

| # | Coach method | Who | Becomes |
|---|---|---|---|
| T1 | Guess the move (Solitaire Chess) through a master game. Most coaches recommend it | Kaidanov, Dvoretsky | Story beat as the main positional item: guess 3 to 5 moves in the user's structure, graded credit |
| T2 | Study model games grouped by pawn structure, tied to the openings you play | Soltis, Pawn Structure Chess | Positional cards keyed by structure family (G5c detectors), ordered by the structures in the user's games |
| T3 | Socratic questions, the student answers before the coach does | Heisman | Three-question ladder (S3). The user answers each rung before the fact shows |
| T4 | Play out a quiet position against a stronger partner | Dvoretsky's training sessions | PR E: play the slide's start 8 moves against Maia-2 at the user's rating plus 200. Score the net win-chance change at the end |
| T5 | Explain the plan in words, then play | Model-game voice-overs, D21 name the idea | Before the move, pick the plan from 3 statements, each backed by a fact |
| T6 | Lesson, then a test, mixed with tactics in every unit | Yusupov, Build Up Your Chess | Every session holds both kinds. No positional-only sessions |
| T7 | Understanding is not applying. Check it in your own games | Coach blogs, our first principle | Transfer proof by slides per game (S6, S7) |

Coach sources: [Find the Grandmaster Move](https://www.chess.com/article/view/the-chess-guessing-game), [Heisman's coach page](https://lichess.org/coach/danheisman), [Pawn Structure Chess](https://www.readthistwice.com/book/pawn-structure-chess), [Yusupov series review](https://www.chess.com/blog/beccrajoy/book-review-yusupovs-build-up-your-chess-the-fundamentals), [Dvoretsky and Yusupov, Positional Play](https://es.scribd.com/document/399257183/Dvoretsky-M-Yusupov-A-04-Positional-Play-Batsford-1996-pdf).

## Two lesson shapes

| Part | Tactical idea | Positional idea |
|---|---|---|
| Trigger | A single mistake with a tactic tag | A slow slide that recurs, 3 or more in the last 20 games (c8) |
| Unit | One move | A stretch of 3 to 8 moves |
| Answer | One right move | Any move within 2 points of best is right. Partial credit up to 5 points |
| Hint ladder | Threat, key square, line (today) | Weaknesses, worst piece, opponent's idea (S3) |
| Reveal | The refutation, step by step | Both futures side by side, 6 plies forward, until the gap shows on the board |
| Schedule | Block the new idea, then mix | Interleave 2 or 3 position types from the start (S1) |
| Success target | 70, 80 or 90% (G8 arms) | Mean graded score, same arms |
| Progress proof | The pattern found in real games | Fewer slides per game, more edges converted (S6, S7) |

## Item mix per user
- The share of positional items follows the user's own split: the share of lost win chance from slides in their last 20 games. Clamp it to 15 to 50%.
- Without enough games, use the band share from c8: 25% under 1400, 35% to 1800, 40% above.
- This replaces a fixed tactics-first rule with the user's data. Below 1200 it stays mostly tactics, as most coaches advise.

## PRs (each with its own build plan; split at about 400 lines)
- PR A: graded scoring for flexible positions. No c8 dependency.
  - Offline gate first: on 200 quiet own-game items from the dump, MultiPV 3 at depth 12. Count items where a second move is within 2 points of best.
  - Gate: 30% or more. Pass: the grader gives full credit within 2 points and partial credit to 5 points, behind a flag. Fail: keep binary grades and record the rate.
- PR B: positional hint ladder. No c8 dependency.
  - Each rung shows only a certified fact: weak pawns from `premove_chess.concepts`, the worst piece by fewest safe squares, the opponent's null-move threat in win chance.
  - Gate: Claude reads 30 quiet items. 24 of 30 hints point at something the best move uses.
  - Fail: keep today's ladder for all items.
  - Result (2026-12-17): gate fail, 3 of 30. Weak pawns 3 of 24, worst piece 15 of 30. See `plans/c9b-positional-hints.md`.
- PR C: two-futures reveal. Waits for c8.
  - Play the best line and the played line 6 plies each. Stop early at a 5-point gap or a new detector finding.
  - Gate: 24 of 30 reveals show a visible change: a detector finding, a material change, or a new threat.
  - Result (2026-12-17): gate fail, 8 of 30. 24 of 30 stopped at ply 1. See `plans/c9c-two-futures.md`.
  - Round 2 (2026-12-17): gate fail, 14 of 30. Stops from ply 4 on quiet plies, lasting findings. Next: both lines with engine evals, no named change.
- PR D: item mix and interleaving. Waits for c8 and its TS port.
  - Session planner reads the user's slide share. Positional items rotate across 2 or 3 position types. Randomized arm against the fixed mix, behind a flag.
  - Metric: slides per game after 4 weeks. Needs users, so the arm ships dark until phones return.

- PR E: play-it-out item (T4). Waits for c8 and the H3 Maia-2 flag.
  - The user plays 8 moves from a slide's start against Maia-2 at their rating plus 200. One Stockfish eval scores the end.
  - Offline gate first: Maia-2 at 1600 plays 50 slide starts against Maia-2 at 1800, both sides. The 1800 side's net gain is 5 points or more on average, so the task can be lost slowly.
  - Phones need the H3 device gate. Desktop first.
  - Result (2026-12-18): gate fail, the 1800 side gains 3.8 points (bar 5). Best play holds (+27). Tactics decide a third of playouts. See `plans/c9f-play-it-out.md`.
  - Round 2 (2026-12-18): gate pass, the top-move 1800 side gains 14.6 points (bar 5). Best play holds (+24). Next: plan the play-out session step.

## Files to change (named per PR plan)
- Grader and planner in `api/src/premove/sessions/`, hint ladder in the web session player, facts in `packages/chess-core-py`. Exact paths go in each PR plan.
- Docs: `docs/product/coaching-and-curriculum.md` (new section: two lesson shapes), `docs/product/skill-tree-design.md` (lesson ladder), `docs/product/design-notes.md`, `plans/research-queue.md`.

## Done means
- Each PR plan holds its gate number before the run and its result after.
- `coaching-and-curriculum.md` holds the two-shapes table once PR A or PR B passes.

## Self-review (docs/process/review-checklist.md)
1. Scope: four PRs, each gated. Pass.
2. Fixed decisions: engine facts only, no LLM decides. Pass.
3. Dependencies: none. Pass.
4. License: own annotations only. Master moves are facts. Pass.
5. Security: no new endpoint in PR A or B. Pass.
6. Tests: each PR plan names them before code. Pass.
7. Done means: gates set before each run. Pass.
8. Size: split per PR. Pass.
9. No speculative code: PR C and D wait for c8. Pass.
10. Plain language: pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None now. The item-mix clamp (15 to 50%) is a first guess. PR D's arm tests it.

## Risks and out of scope
- Partial credit could hide a real weakness. The 5-point cap keeps mistakes wrong.
- Three-question hints need certified facts. Without one, the rung is skipped, never invented.
- Out of scope: network concept probes, new detectors, LLM-written lessons.

## New dependencies, services or top-level folders
- None
