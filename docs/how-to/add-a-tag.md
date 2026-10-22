# Add a tag

This guide adds a move or board tag to `packages/chess-core`. A tag is a pure function that reads a position or a move and returns one fact. Report cards count tags, so each value must match a hand check.

## Steps

1. Define the tag in `docs/reference/glossary.md` first. Give each value one name and its code value.
2. Pick the file. Tags from engine evals or clocks go in `src/move-tags.ts` or `src/clock.ts`. Tags that read only the board go in `src/board-tags.ts`.
3. Write the cases in `fixtures/move-tags.json` or `fixtures/board-tags.json`. Each case has `name`, the inputs, `expected` and a `note` with the hand check. Leave `expected` out when the answer is undefined.
4. Check every FEN with chess.js before you trust it. chess.js rejects a FEN without both kings.
5. Add the case shape to the `TagCases` or `BoardCases` type in `src/test-fixtures.ts`.
6. Write the test with `it.each` over the cases, like `src/board-tags.test.ts`. Run it and watch it fail:

   ```
   npm test -w @premove/chess-core
   ```

7. Write the function. Give it TSDoc with every parameter and the return value. Put each threshold in a named, exported constant.
8. Export the function, its constants and its types from `src/index.ts`.
9. Run the checks from the repo root:

   ```
   npm test -w @premove/chess-core
   npm run typecheck --workspaces
   npm run lint -w @premove/chess-core
   npm run format:check -w @premove/chess-core
   ```

10. Add the tag to `MoveFacts` and `moveFacts` in `src/report-facts.ts`, with a case in `fixtures/report-facts.json`. Report cards count only what `moveFacts` returns.
11. Port the tag to `packages/chess-core-py` in the same PR. Follow the port rules in its README. Run `uv run pytest packages/chess-core-py/tests -q`. `test_fixture_coverage.py` fails until the Python tests run your new cases.
12. List the tag under "Entry points" in `packages/chess-core/README.md`. Add a result line for your session to `docs/product/phase-c-decisions.md`.

## Rules

- Inputs are plain data: FEN strings, UCI moves, evals and clocks. A tag never calls the engine or the network.
- The engine is the source of truth. A board fact (a motif) explains an error. It never grades a move by itself.
- Use chess.js for chess rules. Never copy code from Lichess lila, chessground or chessops.
- `packages/chess-core-py` ports the tags to Python and passes the same fixture files. Keep rules simple enough to port line by line.
- Write a known limit as its own fixture case, with the correct answer in the note.
