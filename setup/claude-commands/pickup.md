---
description: Start a session from HANDOFF.md. Run in plan mode. The plan is saved to plans/ for Cowork review.
---
Start this session from the handoff. This must run in plan mode (Shift+Tab). If plan mode is off, say so and stop.

1. Read HANDOFF.md. Read only the files and docs it names that the next step needs.
2. Summarize in at most 5 bullets: where we stopped, open problems, and the next step.
3. Write the plan for this session's single task using the headings in setup/plan-template.md.
   - Stay inside this session's row in the plan it names. Respect "Fixed decisions" and "Guardrails" in CLAUDE.md.
   - Name every file, command and test. Explain choices in plain language.
   - List every new dependency, service or top-level folder with its reason, or write "None".
   - Put any choice I must make under "Decisions for Shrish", with your recommendation.
4. Present the plan. I will choose to keep planning, then send it to Cowork for review.
5. When I say "apply the review": read the Review section in the newest file in plans/. Revise the plan to meet every required change. Present it again.
6. After I approve: check out the branch the plan names (create `feat/<task>` from main for a new task) and follow the steps in order.
