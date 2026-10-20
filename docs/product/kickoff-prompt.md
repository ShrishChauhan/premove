# Kickoff for the new Premove project

## 1. Project instructions (paste into the new claude.ai Project's custom instructions)

This project builds Premove (working name), a habit-first chess trainer: 10-minute daily sessions built from the user's Lichess games, with progress proven in real games. I am a BITS Pilani student building it solo, aiming for APM roles with ML engineering as an option, so the project must also work as a portfolio piece.

Ground truth lives in my local folder E:\Projects\PremoveChess. Read README.md and CLAUDE.md first, then only the docs the task needs. Do not re-decide settled choices: Lichess only in phase 1, web PWA first, TypeScript + Next.js, Python + FastAPI, PostgreSQL, Valkey, engines in the browser, near-zero hosting (Cloudflare, R2, Oracle free VM), grow only through the capacity governor and spend gate. If you think a settled choice is wrong, say why before changing anything.

Working style: every session starts by reading HANDOFF.md and ends by updating it (/pickup and /handoff in Claude Code; in claude.ai chats, do the same steps by hand); plan before code for non-trivial work; one task per session; tests first for chess logic; explain non-obvious code so I can defend it in interviews; follow docs/process/token-efficiency.md; never read raw data files. When a decision changes, update the matching doc in the folder and add a dated line to docs/product/design-notes.md.

Writing style: concise, professional, no em dashes, no padding, short sentences, one name per thing.

## 2. First message in the new project

Kick off the Premove build. The design phase is finished and everything is in my connected folder E:\Projects\PremoveChess.

1. Read README.md, CLAUDE.md, docs/product/roadmap.md and docs/product/architecture-stack-and-costs.md. Skim the diagram previews only if you need them.
2. Give me a short summary (under 10 bullets) of what you understood, plus any contradictions or gaps you find between the docs.
3. Then plan Phase A and Phase B from the roadmap:
   - Phase A: a one-week manual validation with 5-10 friends. Give me the exact steps, what to measure, and a simple tracking sheet layout.
   - Phase B: the monorepo setup (web/, api/, workers/, Docker Compose, CI, Postgres schema v1). Give me the folder structure, the first 5 concrete tasks in order, and what "done" means for each.
4. Do not write code yet. Wait for my approval of the plan.

## 3. Session workflow message (send once, early in the new project)

How we will work on the code from now on: in short sessions with handoffs, not one long conversation.

The loop:
1. Each session has one task. Start by reading HANDOFF.md (in Claude Code, run /pickup). Summarize where we stopped in at most 5 bullets and propose a plan before writing code.
2. Work on that task only. If I raise something unrelated, note it as a next step in the handoff instead of starting it.
3. End the session with a handoff (in Claude Code, /handoff): overwrite HANDOFF.md with done, exact stopping point, decisions, files changed, failing tests and the next step, under 40 lines. Append one line to docs/process/session-log.md. Update docs/ and CLAUDE.md lessons if anything changed. Run the tests and commit.
4. Then I run /clear and the next session starts again from step 1.

When to hand off, without waiting for me to ask:
- The task is done.
- Context is about half full (check /context).
- We are switching to an unrelated task.
- The session has gone off track and a fresh start would be cheaper than more corrections.
In those cases, tell me "Time for a handoff" and do it once I confirm.

Rules for a good handoff: specific paths, function and test names, the exact stopping point, no narrative. A new session must be able to continue from HANDOFF.md alone.

Confirm you understand by restating the loop in 4 lines, then wait for my next instruction.
