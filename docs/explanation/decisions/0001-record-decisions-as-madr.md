---
status: accepted
date: 2026-10-21
decision-makers: Shrish
---

# Record lasting decisions as MADR files

## Context and problem statement

Phase B decisions sit in long dated lists in `docs/product/design-notes.md` and `docs/product/phase-b-decisions.md`. A new developer cannot easily find why one choice was made. The project must be ready for a team to take over without help.

## Considered options

1. Keep the dated lists only
2. One decision record per decision, in MADR format
3. A wiki outside the repo

## Decision outcome

Chosen option: "One decision record per decision, in MADR format". Each record is short and lives next to the code. The same pull request reviews it.

### Consequences

- Good: a reader finds the reason for a choice in one file.
- Good: MADR is a common format (MIT or CC0), so new developers know it.
- Bad: each lasting choice needs one more file. The review checklist checks for it.
- The dated lists stay as a product log. They link to records for technical choices.

## More information

- MADR: https://github.com/adr/madr
- Style rules: `docs/reference/documentation-style.md`, section 6
