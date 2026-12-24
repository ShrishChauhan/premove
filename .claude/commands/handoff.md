---
description: End the session. Write HANDOFF.md, log the session, commit, then tell me to /clear.
---
Wrap up this session for a clean handoff:

1. Overwrite HANDOFF.md using its existing headings. Fill in the branch name. Keep it under 40 lines. Be specific: file paths, function names, the exact stopping point, failing test names. No narrative.
2. Update Status in this session's plan file in plans/: done, or in progress with the last finished step number.
3. Append one line to docs/process/session-log.md: `YYYY-MM-DD | task | outcome | next step`.
4. Append every issue raised this session to docs/process/issues-log.md (bugs, workarounds, doubts, questions for the other account). Write "none" in HANDOFF.md if there were none.
5. If a plan or settled decision changed, update the matching doc in docs/ and add a dated line to docs/product/design-notes.md.
6. If you learned something that would save re-explaining next time, add one line (under 15 words) to "Lessons learned" in CLAUDE.md.
7. Run the tests for the code touched this session and record the result in HANDOFF.md.
8. Commit to the feature branch `feat/<task>`. Never commit task work directly to main.
9. Push the branch with `git push origin feat/<task>`. Never push to main. If any test fails, list the failing tests in HANDOFF.md.
10. If the task is done and all tests pass: ask the other account to review `git diff main...feat/<task>` in talk/. Merge with tools/merge-pr.ps1 after its review, with CI green and no open flaw. Then run `python talk/loop.py finish`.
11. Reply with the HANDOFF.md content and the line "Ready for /clear."
