# Token Efficiency Playbook (Claude Code)

Distilled from four project resources (two Claude Code token guides, a video on Simplified Technical English, and the ASD-STE100 standard), checked against the official Claude Code cost documentation (Oct 2026). Only practices that hold up are kept.

## How usage actually works
- Every request resends the whole conversation (history, tool results, CLAUDE.md, tool listings). Prompt caching re-reads it at the cheaper cached rate, but it still counts against plan limits, so long sessions get expensive.
- Cache lifetime: 1 hour on a subscription; 5 minutes once you draw on usage credits or use an API key. The first message after a longer break reprocesses everything at full rate.
- Switching models mid-session breaks the cache.
- `/compact` is itself a large request (it reads what it summarizes). `/clear` costs nothing.
- Thinking tokens bill as output and can be tens of thousands per request.

## The rules for this project

### Sessions
1. **One task per session.** Example tasks: "Lichess import worker", "report card UI", "theme classifier baseline". When the task is done: merge to main once tests pass, add any lesson to CLAUDE.md, `/rename`, then `/clear`.
2. **Hand off instead of dragging a long session.** The loop:
   - **Work** on one task.
   - **`/handoff`** at task end, or when `/context` shows the window about half full. It overwrites `HANDOFF.md` (under 40 lines: done, exact stopping point, decisions, files changed, failing tests, next step), appends one line to `docs/process/session-log.md`, updates docs and CLAUDE.md lessons if needed, runs tests and commits.
   - **Branches:** every task runs on `feat/<task>`. Main only receives work with passing tests. A mid-task handoff commits to the feature branch and lists failing tests in `HANDOFF.md`.
   - **`/clear`** (free, unlike `/compact`).
   - **`/pickup`** in the new session: reads `HANDOFF.md` and only the files it names, summarizes in 5 bullets, proposes a plan.
   A 40-line handoff replaces thousands of tokens of history, and the next session starts with the important facts at the top of a small context. Use `/compact` only when you must keep the conversation itself.
3. **Plan mode first** (Shift+Tab), then `/pickup`. `plansDirectory` in the project's `.claude/settings.json` saves each plan to `plans/`. The other account reviews it with `docs/process/review-checklist.md` before code. Wrong-path code is the most expensive waste.
4. **Correct by rewinding, not by follow-ups.** Press Esc as soon as it goes off track; use `/rewind` (or double Esc) to drop the failed attempt, then restate the instruction.
5. **Don't leave a session idle for long mid-task**, especially on usage credits (5-minute cache). Finish, or hand off and clear.
6. **Pick the model once per session.** Sonnet for normal coding; Opus only for big design decisions, at the start of a fresh session. Lower `/effort` for simple edits.

### Prompts
7. **Be specific and point at files:** "Add retry with backoff to `@api/import/lichess.py`", not "fix the import".
8. **Batch related asks in one message** (implement + test + update docs) instead of several follow-ups.
9. **Give a verification target:** the test to pass or expected output, so Claude checks its own work.

### Context hygiene
10. **Keep CLAUDE.md under ~60 lines here** (official guidance: under 200). It is an index that points to `docs/`, not a dump. Move workflow-specific instructions into skills, which load only when used.
11. **Never let large data enter context.** Lichess dumps, Parquet files, puzzle CSVs, model weights, `node_modules`, lockfiles, build output and notebook outputs must not be read. Query data with DuckDB and print small summaries (`LIMIT 5`, counts). Strip notebook outputs before committing (nbstripout).
12. **Quiet commands:** `git log --oneline -n 15`, `pytest -q --tb=short`, `npm ci --silent`, pipe long output through `head`/`tail`. Optionally a PreToolUse hook that filters test output to failures only.
13. **Send noisy work to subagents** (test runs, log digging, doc lookups); only the summary returns. Use a small model for them.
14. **Prefer CLIs over MCP servers** (`gh`, `gcloud`, Cloudflare `wrangler`). Disable MCP servers you aren't using with `/mcp`; MCP tools are deferred by default now, so the cost is smaller than the guides claim, but not zero.
15. **Install code intelligence (language server) plugins** for TypeScript and Python: "go to definition" replaces grep plus reading several files.

### Visibility
16. Check `/context` at the start of a session and `/usage` when usage feels high (it flags long context and cache misses). Optionally show context use in the status line.

### Timing
17. **Peak hours burn session limits faster:** weekdays 5-11am Pacific. In India that is about 5:30-11:30pm IST while US daylight time is on, and 6:30pm-12:30am IST after early November. Do big refactors or long ML sessions outside that window when you can.

### Writing output (docs, PRs, commit messages, error messages)
18. **Use a short checkable writing system, not a banned-word list.** The video's test: a banned-word list cut "slop" by 3% on Claude; a Simplified Technical English rule set cut it by 74%, and roughly halved it on another model. The rules we keep (STE-lite):
   - One name per thing; no synonym rotation.
   - Active voice; a verb for an action ("analyze", not "perform an analysis").
   - Max ~20 words per instruction, ~25 per descriptive sentence; no semicolons.
   - No marketing adjectives (seamless, robust, powerful).
   - No phrasal verbs where a single verb exists ("remove", not "take off").
   - No hedging stacks ("may potentially help to").
   This also shortens output. It fixes form, not substance; don't use it for marketing copy.

## Claims from the guides we dropped
| Claim | Verdict |
|---|---|
| "10th message costs 11x", "98.5% of tokens wasted" | Ignores prompt caching; history is re-read at the cached rate |
| "Each MCP server adds 18,000 tokens per message" | Outdated; tool definitions are deferred by default now |
| "Reasoning degrades at exactly 60% capacity", "/compact at 60%", "clear every 20 messages" | Arbitrary numbers; clear on task boundaries instead |
| "95% confidence rule" | The number is made up; plan mode is the real practice |
| "6 AM cron ping to start the 5-hour window early" | Gaming the limit window; not worth relying on |
| "Caveman" style cuts tokens 65% | Unverified; output is a small share of usage next to context and thinking. Concise style (rule 18) is enough |
| Opus $15 / Sonnet $3 per million input tokens | Outdated prices |
| Pasting the full STE standard into the model | Wasteful and copyrighted; use the short rule list |

## Sources
- Claude Code: manage costs: https://code.claude.com/docs/en/costs
- Peak-hour limits (TechRadar): https://www.techradar.com/ai-platforms-assistants/claude/claude-is-limiting-usage-more-aggressively-during-peak-hours-heres-what-changed
- Project resources: "The Claude Code Token Efficiency Manual", "The Claude Code Efficiency & Token Optimization Master Report", "Technical English for AI Generated Content", ASD-STE100 Issue 9
