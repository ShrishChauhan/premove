# Documentation style

These rules apply to all project writing: docs, READMEs, docstrings, code comments, commit messages, pull requests and error messages. The goal: a developer who is new to the project understands the code and the docs without help.

The rules come from three sources:
- **ASD-STE100 Simplified Technical English, Issue 9:** how to write sentences. We use a short subset, "STE-lite".
- **Google developer documentation style guide:** how to format pages.
- **Diátaxis:** where each page goes.

STE itself says it "is intended to be used with" other style guides. That is why we use all three.

## 1. Sentences (STE-lite)

| Rule | STE source | Example |
|---|---|---|
| Write 20 words or fewer in an instruction | Rule 5.1 | "Run the migration before you start the API." |
| Write 25 words or fewer in a description | Rule 6.3 | "The worker runs slow jobs from a queue in Valkey." |
| Write one instruction per sentence | Rule 5.2 | Not: "Copy the file and edit the port and restart." |
| Write steps in the imperative | Rule 5.3 | "Copy `.env.example` to `.env`." |
| Put a condition first, then a comma | Rule 5.4 | "If the test database does not exist, create it." |
| Write one topic per paragraph | Rule 6.5 | |
| Write six sentences or fewer per paragraph | Rule 6.6 | |
| Use a verb for an action, not a noun | Rule 3.7 | "Analyze the games", not "perform an analysis of the games" |
| Do not use phrasal verbs | Rule 9.3 | "remove", not "take out". "start", not "fire up" |
| Use one term for one thing | Rule 9.4 | Always "training session". Never "lesson" or "drill" for the same thing |
| Do not leave out words or use contractions | Rule 4.2 | "do not", not "don't" |
| Use the active voice | Rule 3.6 | "The API rejects the request", not "the request is rejected" |

Also:
- No semicolons. No em dashes. Write two sentences.
- No marketing words: seamless, robust, powerful, blazing, effortless, leverage.
- No hedging stacks: "may potentially help to". State the fact or state what is not known.
- Write numbers as digits, with units: "3 s", "400 lines", "2 MiB".

## 2. Terms

- Look up each project term in `docs/reference/glossary.md`. Use it exactly.
- A new term goes into the glossary in the same pull request.
- Use the code name in code font when you mean the code object: "`TrainingSession` stores one row per day."

## 3. Page format (Google style)

- One H1 per page. It names the page.
- Headings in sentence case: "Run the tests", not "Run The Tests".
- Code, file names, commands, variables and routes go in code font.
- Steps are numbered lists. Facts are bullet lists or tables.
- Link text says where the link goes: "see the schema reference", not "click here".
- File names in `docs/` use lowercase words with hyphens: `add-an-endpoint.md`.
- Put a command in a code block when the reader must copy it whole.
- Diagrams use Mermaid in the Markdown file. GitHub draws them.

## 4. Where a page goes (Diátaxis)

Ask what the reader needs. The answer picks the folder.

| The reader wants to | Page type | Folder | Write it as |
|---|---|---|---|
| Learn the project by doing | Tutorial | `docs/tutorials/` | A lesson with a guaranteed result. Every step works as written |
| Do one known task | How-to guide | `docs/how-to/` | Numbered steps to a goal. Title starts with a verb: "Add an endpoint" |
| Look up a fact | Reference | `docs/reference/` | Tables and lists. Complete and dry. No opinions |
| Understand why | Explanation | `docs/explanation/` | Context, options and reasons. Decision records live here |

Do not mix types on one page. If a how-to needs background, link to the explanation.

`docs/product/` holds product plans and research. `docs/process/` holds how we plan, review and log work.

## 5. Code documentation

### What to document
- Every module, and every public function, class, method, type and component, gets a docstring or a TSDoc comment.
- A comment inside a function states a reason that the code cannot show: a chess rule, a Lichess quirk, a workaround and its issue link.
- Do not comment what the code already says. Names and types tell what. Comments tell why.
- Private helpers with a clear name and types need no docstring.

### Python: Google-style docstrings
ruff checks them with the `D` rules and `convention = "google"`.

```python
def win_chance(eval_cp: int) -> float:
    """Convert an eval to the chance to win for White.

    Uses a logistic curve on centipawns, so a 100 cp edge in a level
    position counts more than the same edge when one side is already winning.

    Args:
        eval_cp: Eval in centipawns, from White's view.

    Returns:
        The win chance, from 0 to 100.
    """
```

### TypeScript: TSDoc comments
`eslint-plugin-jsdoc` checks exported items.

```ts
/**
 * Convert an eval to the chance to win for White.
 *
 * @param evalCp - Eval in centipawns, from White's view.
 * @returns The win chance, from 0 to 100.
 */
export function winChance(evalCp: number): number {
```

### API routes
Every FastAPI route has a `summary`, a `description` and response models for each status code. `openapi.json` is the API reference, so this text is what readers see.

### Tests
A test name states the behavior: `test_protected_route_returns_401_without_token`. A reader can learn the rules from the test names alone.

## 6. Decision records

Write a decision record for a choice that is hard to reverse or that a new developer would question. Examples: a library, a data rule, a security rule, a change to an invariant.

- Copy `docs/explanation/decisions/0000-template.md` to the next number: `0011-short-title.md`.
- Format: MADR (Markdown Architectural Decision Records).
- Never edit an accepted record to change the decision. Write a new record and set the old one to "Superseded by 00NN".

## 7. Folder READMEs

Each code folder (`api/`, `workers/`, `web/`, each `packages/*`) has a `README.md` with these headings:
1. What it is (one or two sentences)
2. Entry points
3. How to run it
4. How to test it
5. Where to read more

## 8. Checks

- Vale checks prose in Markdown files against `.vale/styles/Premove/`.
- ruff checks Python docstrings. `eslint-plugin-jsdoc` checks TSDoc comments.
- A pull request review checks that the docs match the change. See `CONTRIBUTING.md`.
