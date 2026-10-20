---
description: Start a session from HANDOFF.md. Plan only. Never build in the same turn. The plan waits for Cowork review.
---
Start this session from the handoff. This must run in plan mode (Shift+Tab). If plan mode is off, say so and stop.

/pickup writes a plan and nothing else. It never creates a branch, edits files, installs packages or commits.

1. Read HANDOFF.md. Read only the files and docs it names that the next step needs.
2. Summarize in at most 5 bullets: where we stopped, open problems, and the next step.
3. Write the plan for this session's single task using the headings in setup/plan-template.md.
   - Stay inside this session's row in the plan it names. Respect "Fixed decisions" and "Guardrails" in CLAUDE.md.
   - Name every file, command and test. Explain choices in plain language.
   - List every new dependency, service or top-level folder with its reason, or write "None".
   - Put any choice I must make under "Decisions for Shrish", with your recommendation.
4. Present the plan. Then stop and reply only: "Plan saved to plans/<file>. Waiting for Cowork review."
5. Approving the plan in plan mode is NOT permission to build. Leaving plan mode is NOT permission to build.
6. Build gate. Before any build step, open the plan file and check both:
   - a "## Review (Cowork" section exists with verdict "approve" or "approve with changes", and
   - I sent a message containing "Cowork approved" or "apply the review".
   If either is missing, do not build. Reply "Plan needs Cowork review first." and stop.
7. When the gate passes: apply every required change from the Review section, show me what changed, then check out the branch the plan names (create `feat/<task>` from main for a new task) and follow the steps in order.
8. The build ends with /handoff on the feature branch, before merge review. Do not stop after the PR. Do not wait for the merge. The session is finished only when /handoff replies "Ready for merge review."
