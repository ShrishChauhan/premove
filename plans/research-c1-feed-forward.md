# Plan: every mistake answer ends with one checkable rule

- Status: approved 2026-12-13 (research cycle 1). Build order in `research-cycle-01-index.md`.
- Field: education science. Shute 2008 (formative feedback should be specific, short, about the task, and say what to do next). Kluger and DeNisi 1996 (over a third of feedback interventions lowered performance, most often when feedback pointed at the person, not the task). Hattie and Timperley: feed up, feed back, feed forward.

## Problem
- The coach states certified facts about the move. It does not tell the player what to check next time.
- Without a next step, a correct explanation can still teach nothing. Feedback that judges the player can do harm.

## Design
- Answer plan gains one slot: `next_time`. It holds a check the player can run on their own board, built in code from a certified fact. Examples:
  - `refutes` fact: "Before you move, look at every capture your opponent gets."
  - `threat` fact on a piece: "Check which of your pieces are attacked after your move."
  - Reach finding (plan 1): "Look for a square your knight reaches in two moves that no pawn can attack."
- A small table maps fact kinds to checks. The LLM phrases the check. It adds no new advice.
- Sentence check rule: no words about the player as a person (careless, bad, lazy). Praise only names the move.

## Check
- Coach eval v3 gains two rubric items: `next_time` present and grounded in a listed fact, and no person-directed words.
- Gate, fixed before the run: both items pass on 95% of answers in the fresh test pairs. The fact error rate stays at its G2f level.

## Size
- About 120 lines: the table, the plan slot, the sentence rule, tests. Prompt version bump.
