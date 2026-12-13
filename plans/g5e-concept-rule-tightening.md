# Plan: G5e, tighten the concept rules from the hand labels

- Status: PR 1 built on `feat/concept-rules` (2026-12-13). PR 2 and PR 3 wait for PR 1 to merge.
- Session: G5e (Phase G). G5d hand labels are scored (`ml/model-cards/concepts.md`).
- Branch: `feat/concept-rules`

## Goal
- Stop holes, outposts, files and structure names that are true by rule but mean nothing, without losing the ones that matter.

## Rules (tests first, Python and TypeScript together)
1. Holes: the square is empty or holds an enemy piece. The enemy has a knight, or a bishop of the square's colour. The side kept a pawn on an adjacent file. Not in pawn-sparse endgames (6 or fewer pawns, or no queens and at most 2 pieces a side).
2. Outposts: the side has a knight, or a bishop of the square's colour. Squares on the a and h files get a `rim` flag, ranked last.
3. Open and half-open files: report only when a rook or queen of the side is on the file or reaches it in one move.
4. Structures: IQP needs no enemy d-pawn. Maroczy needs an enemy d-pawn on d6 or d7. No structure name when queens are off and each side has 2 or fewer pieces.
5. Diagonal detector (STS2 gap): a bishop or queen on a diagonal with no own pawn and at least 4 squares long.

## Check
- Rerun the G5d label folder: every finding Shrish or Claude marked not meaningful should drop. Every finding marked meaningful must stay. Report both counts.
- Rerun STS agreement. STS2 rate with the diagonal detector, gate unchanged.
- Fixtures shared by Python and TypeScript, as in G5a and G5b.

## Files: board facts stay, a new view filters them
- `open_files` and `half_open_files` stay board-only facts. Their G5a fixtures keep their meaning.
- New `usable_open_files` and `usable_half_open_files` (TypeScript `usableOpenFiles`, `usableHalfOpenFiles`) apply rule 3. The finding list uses them.
- Reason: a file with no pawns is still open. Whether it matters depends on the pieces, so that test lives in its own view. No other code reads these detectors today, so nothing else changes.
- Rook-file findings already need a rook on the file. They stay as they are.

## Size and split
- Built size is about 700 lines, mostly shared fixtures. Split by rule, not by language.
- Reason: both test suites read the shared fixtures. A Python-only PR fails the TypeScript fixture tests in CI.
- PR 1 (`feat/concept-rules`): holes, outposts and structures in both languages.
- PR 2 (`feat/concept-files`, from main after PR 1 merges): usable files, the diagonal detector, the STS2 count and the STS rerun.
- PR 3 (`feat/auto-label`, after PR 2): automated label rounds, below.

## Automated label rounds (added at Shrish's request)
- Goal: future label rounds like G5d need about 20 items of Shrish's time, not 150.
- Claude labels every item. An independent rule checker gives each label. It is written apart from the detectors and reuses none of their code. An engine check backs it where useful, such as whether a hole square is ever reached in the main line.
- Shrish reviews a random spot-check of about 20 items per round, drawn with a fixed seed.
- The round reports the agreement rate between Claude's labels and Shrish's on that sample, and lists every disagreement.
- The round fails when agreement is under 90%. Shrish then labels the full set.
- Reason: a model grading its own rules can share their blind spots. The human sample and the independent checker guard against that.
- Build: `sts_agreement --auto-label` writes labels with source `claude` to a separate file. `--spot-check N --seed S` builds a portal folder of N items for Shrish. `--score-audit` scores each source on its own and the agreement on the shared items.
- First use: label the G5d set with the checker and compare with Shrish's 154 labels. They should all match after his fixes. Position 16 Caro-Slav is now correct.
- Size: about 250 lines with tests. It does not fit PR 1, so it is PR 3.

## Self-review (docs/process/review-checklist.md)
1. Scope: G5 follow-up from labels. Pass. 2. Fixed decisions. Pass. 3. Dependencies: none. Pass.
4. License. Pass. 5. Security. Pass. 6. Tests first. Pass. 7. Done means: label and STS reruns. Pass.
8. Size: split in three by rule. Pass. 9. No speculative code. Pass. 10. Plain language. Pass. 11. Docs. Pass.
