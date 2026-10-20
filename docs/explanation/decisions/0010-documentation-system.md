---
status: accepted
date: 2026-10-21
decision-makers: Shrish
---

# Use Diátaxis, STE-lite and Vale for documentation

## Context and problem statement

A team of developers must be able to take over the project with no explanation from its author. The docs must be easy to find, short and consistent. Rules that nobody checks are not followed.

## Considered options

1. Free-form Markdown
2. Diátaxis folders, STE-lite sentence rules, Google page format, checked by Vale, ruff and eslint-plugin-jsdoc
3. A docs website (Zensical, Astro Starlight)

## Decision outcome

Chosen option: "Diátaxis, STE-lite and the three linters, in plain Markdown on GitHub". Each rule is short, and a tool checks it. GitHub draws Markdown and Mermaid with no hosting.

### Consequences

- Good: a reader knows where to look. Prose stays short and uses one term for one thing.
- Good: Vale runs with `uvx vale`, so it adds no project dependency.
- Bad: every pull request must update its docs. The review checklist checks it.
- A docs website can come later. Material for MkDocs is in maintenance mode since early 2026, so look at its successor first.

## More information

- `docs/reference/documentation-style.md`
- `docs/product/phase-c-decisions.md`, "Documentation decisions"
