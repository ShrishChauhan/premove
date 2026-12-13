# Design queue

Design tasks from the design loop, waiting for the build loop. The design loop appends. The build loop marks a row taken when it starts the task and adds the result when it ends. Screens, evidence and measures: the "Premove design loop" artifact, section named in the Goal column.

| Task | Goal | Done means | Slot | State |
|---|---|---|---|---|
| D1 Checkable coach claims | Each certified-fact sentence in "Why not my move" becomes a phrase that marks its squares (#claims) | Every certified-fact sentence has a chip with squares. A test enforces it | One per two G/H sessions | blocked 2026-12-14: the panel shows no coach text yet. Needs D1a, wiring the coach answer into the panel (screen, LLM spend, coach-on setting). Plan on branch feat/checkable-claims |
| D2 Focus and game receipt | Session end shows one if-then focus. After the next import, Today shows the move where it came up, whether it held, and the sample. Hanging pieces first (#proof) | An audit of 50 receipts finds 2 or fewer wrong | After D1 | queued |
| D3 Find the punishment first | On own-game mistakes, the user plays the best reply before the refutation shows. Randomize per item, log both arms (#predict) | Both arms logged. Gate in Phase I: predict wins by 5+ points on a re-test 3+ days later, else remove | After D2 | queued |
| D4 Weekly rhythm | Keep the Design System v1 knight journey. Extra session is one more hop, a missed day costs nothing, fresh-start line after a short week, weeks kept count. No day streak (#week) | Guard: sessions under 3 minutes do not rise | After D3 | queued |
| D5 Comeback | After 7+ days away, Today shows what the break games say and a 3-item level check. No loss copy (#back) | Shows only after 7 days. Items come from the placement bank | Last | queued |
