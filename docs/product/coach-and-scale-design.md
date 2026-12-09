# Coach and Scale Design

- Status: accepted by Shrish on Nov 24, 2026. Decisions in section 8. Nothing here is built yet.
- Written by Cowork on Nov 24, 2026, before D4 part 3.
- Replaces, once accepted: "Precompute" in `architecture-stack-and-costs.md`, the D4 part 3 sketch, and Phase D decision 4 ("No LLM in Phase D") in part.

## 1. Why this document

Phase D, as planned, builds a prescribed daily session. That is the habit layer. The product Shrish described is larger. A coach tells the user where they lose games and proposes what to train. The user trains what they agree to. A sandbox teaches new ideas. The docs mention this only as "deep LLM coach chat" under Pro.

This document sets two things before more code lands:

1. The coach loop, and where the daily session sits inside it.
2. An architecture that holds under real traffic from day 1. It costs near zero while traffic is small, and it scales out without a rewrite.

## 2. The coach loop

The coach runs one loop per user. The daily session is the entry point to it, not the whole product.

| Step | What happens | Who decides |
|---|---|---|
| Diagnose | The report and move facts show where the user loses points: conversion, missed tactics, time, a structure | Engine and rules |
| Propose | The coach names one weakness with evidence and proposes a focus. Example: "You threw away 4 winning positions this week. Train conversion for 7 days?" | Coach proposes |
| Agree | The user accepts, picks another proposal, or names their own goal | User |
| Train | Daily sessions draw most core items from the agreed focus. Socratic prompts run inside the items | Planner |
| Measure | The transfer check (D7) compares the focus in real games before and after | Engine and rules |
| Review | Once a week the coach reports the measure and proposes the next focus | Coach proposes, user agrees |

Rules for the loop:

- **Propose, do not interrogate.** The coach brings evidence and a concrete offer. It never asks an open "what do you want to work on?" before showing anything.
- **One focus at a time.** One agreed focus per week. A user can change it at any time.
- **A flat measure changes the method, not the blame.** If the focus does not improve in real games, the coach changes the item mix and says so.
- **No debt.** A missed day is never carried forward or shown as overdue.

## 3. Five ways the user meets the coach

| Mode | What it is | Phase |
|---|---|---|
| Daily session | 5 or 10 minutes, built from the user's games and the agreed focus. Structured and focused. Ends on a win. "One more set" is offered, never pushed | D4 to D6 |
| Socratic items | Inside an item, the coach asks before it tells. After a correct move on a critical position, it asks why, with choices built from engine facts. The hint ladder asks questions first | D5 |
| Position chat | Inside any session item, the user asks about the position in free text. The coach answers on the board (section 4.1) | After D5 |
| Focus check-in | A short dialogue: diagnosis, proposals, agreement. Weekly, and on demand | After position chat |
| Sandbox | An open board with the coach. The user picks a collected concept card and studies it in depth (section 4.2) | New phase after Phase D |

### 3.1 Concept cards

- When the coach explains a move through a named idea, such as an outpost, the idea becomes a **concept card** the user has collected.
- The coach introduces the idea briefly in the session: the concrete lines first, then the pattern, then 1 or 2 practice positions.
- A **Collection** tab shows the cards collected out of the whole library, by category: openings, middlegame ideas, endgames, mating patterns, tactics, time and decisions.
- The library is the concept library in `coaching-and-curriculum.md`. Each card is written once and verified line by line by engine or tablebase.
- Collected cards feed the sandbox. The coach recommends which card to study next. The user chooses.

## 4. The LLM's role and its limits

The engine is the source of truth. The LLM only verbalizes engine facts. This is a fixed decision and stays.

E7 measured the grounded pipeline at 10.8 % incorrect claims. G0 (coach eval v2, fresh pairs) measured 5.4 %, so the 3 % gate still fails (`ml/model-cards/coach-eval.md`). That is acceptable for a one-line hint that the user can check on the board. It is not acceptable for a tutor that teaches openings and theory. So:

- **The check-in and the Socratic prompts are a dialogue state machine:** propose, ask, hint, confirm, explain. Each turn fills a template from engine facts.
- **The LLM has two jobs only.** It maps the user's free text to a question type (section 4.1), and it rephrases fact-built answers into natural language. It never decides a chess fact.
- **The claim check runs on every LLM sentence.** A failed check falls back to the template sentence.
- **Before the sandbox opens, the E7 follow-ups must land.** They are a deeper facts search (10k nodes caused most grounded errors) and claim types for reasoning. Then the coach eval runs again, with a target under 3 % incorrect claims.
- **Design (accepted Dec 9):** `plans/coach-verified-fact-graph-design-2026-12-09.md`. Code builds certified engine facts and an answer plan. The LLM only phrases the plan. Sessions G1 to G3d carry it out.
- **Teaching content comes from the concept library**, written once and verified line by line, not generated on the fly.

### 4.1 Position chat

The user types a question about the current position. The pipeline:

1. **Map the question.** The LLM maps the text to one question type: why is this move better, what if I play this move, what is the threat, what is the idea, or out of scope.
2. **Compute the facts.** The browser engine searches the position deeper than the session pass, about 1 to 2 seconds. Code extracts lines, threats, hanging pieces, the eval change and tags.
3. **Answer on the board.** The coach plays the lines step by step on the board. A "what if" move is made on the board and the engine answers it.
4. **Phrase and check.** The LLM phrases the facts. The claim check verifies each sentence. A failed sentence falls back to its template.
5. **Stay in scope.** An out-of-scope question gets "I can answer about this position" and the question types. In a quiet position the coach says it is not sure.

Quality gate before release: a coach eval on position-chat answers with under 3 % incorrect claims.

The five question types above grow to the typed queries in `plans/coach-verified-fact-graph-design-2026-12-09.md` section 5, including vague questions such as "what should I have done differently in this game". Each type runs as engine probes. The coach may ask up to two clarifying questions, then always answers.

Cost control: answers are cached by (position, question type, move). Each user has a daily question budget on the free tier. The budget size is decided with the monetization plan.

### 4.2 Sandbox

The user picks a concept card. The coach teaches it in depth with verified card content, positions from master games and practice positions. The sandbox opens only after the E7 follow-ups land and the coach eval passes the 3 % gate.

### 4.3 Long session (proposed)

Status: proposed in `skill-tree-design.md` section 6, not decided.

- After the core session ends on a win, the coach offers 10 more minutes.
- The player picks one of three choices: go deeper on today's themes, learn one new card, or stop for today.
- "Done for today" has equal weight and no guilt line.
- The long session block runs 10 minutes with a clear end. Then the sandbox (section 4.2) opens.
- The weekly target counts core sessions only. Extra time is a bonus.

## 5. Architecture for traffic

### 5.1 Principle: compute follows demand, shared content is computed once

| Kind of work | Rule | Example |
|---|---|---|
| Per-user work | Compute when the user needs it, cache the result, never for inactive users | Today's session |
| Shared work | Compute once, offline, reuse for every user | Explanations for Lichess puzzle items |
| Interactive engine work | Run in the user's browser | Analysis, hints, "why not my move" |
| Third-party calls | Spread across users, never funnel through one server queue | Lichess game import |

### 5.2 Daily session: build on demand, prewarm before the cue

The current plan builds tomorrow's session for every user at 03:00 UTC. It is the wrong shape for traffic:

- Its cost grows with all users, not with active users. Typical DAU/MAU is 20 to 40 %, so most of the work is thrown away.
- It runs as one batch. Its load does not spread, and one run must finish inside a time window.
- It goes stale. Games analyzed later that day and a focus the user agrees to after 03:00 are not in the session.

Proposed design:

1. **Build on open.** `GET /sessions/today` returns today's session. If none exists, the API builds it in the request, saves it and caches it. Building is six indexed queries and a pure planner call, estimated at 20 to 50 ms. A unique key on `(user_id, scheduled_for)` makes two parallel builds safe: the second one reads the first one's row.
2. **Prewarm before the cue.** D6's reminder job already runs every 15 minutes and selects users whose cue time falls in the next window. It enqueues one build task per user about 30 minutes before their reminder. Users who will be reminded find the session ready. Load spreads over 96 windows a day across time zones.
3. **Invalidate on new inputs.** A new analysis upload or a newly agreed focus marks today's unstarted session stale. The next open rebuilds it. A started session never changes.
   D4 part 3b checks staleness on open against `games.analyzed_at`, so no write happens on upload.
4. **Cache.** Today's session for each active user sits in Valkey with a TTL of one day. The database row is the source of truth. The cache absorbs repeat opens.

Estimates (benchmark before trusting): at 1 million daily users, opens spread over waking hours give about 20 builds per second on average and about 200 at peak. One Postgres primary with a read replica handles that. The nightly batch for the same product would build 2.5 to 5 million sessions in a few hours, mostly for users who never open the app.

### 5.3 Game import: from the user's browser first

This is the real scale wall, larger than sessions. Lichess asks for one request at a time per client. The current nightly sync runs accounts one by one with a 2 s pause. One server IP can sync roughly 30,000 to 80,000 accounts a day at best. That limit holds no matter how much hardware we add.

Proposed design:

1. **Browser import first.** When a signed-in user opens the app, the browser fetches their new games from Lichess, as the report already does. It uploads the raw lines to our API in one request. Each user's requests come from their own IP, so the Lichess limit no longer stacks up on our server. This matches the "push compute to the client" principle.
2. **Server import as a fallback, for reminded users only.** The prewarm step in 5.2 imports games for a user about to get a reminder. It runs only when their last import is older than a day. One shared Lichess rate limiter covers every worker.
3. **No nightly sync of all accounts.**

Decided (Shrish, Dec 1): the server fallback in step 2 waits until server-side analysis exists. Analysis runs only in the browser, so a server import adds games that stay unanalyzed until the player opens the app. A prewarmed session cannot use them. Every app open imports and analyzes anyway. The nightly sync is removed. `sync_account` and `export_lines` stay for the fallback.

The D3 code stays useful: the store, the export client, the row mapping and the upload endpoints. Only the trigger changes.

Built Dec 2026: browser import in #101 and #102, nightly sync removed in #103, guest attempts as rows in #104.

### 5.4 The rest of the stack, by stage

| Stage | Users | Shape |
|---|---|---|
| 0 | up to 1k | One free VM: API, worker, Postgres, Valkey. All of the above already runs here |
| 1 | 1k to 50k | 2+ stateless API servers behind a load balancer, autoscaled workers, Postgres read replica, CDN for the app and engine files, explanation cache |
| 2 | 50k+ | Partition `attempts` and `move_analysis` by month, split the coach gateway into its own service, analytics warehouse |

The capacity governor (D8) and the spend gate decide when each stage starts. The code does not change between stages. Only the deployment does.

## 6. What changes in the roadmap

| Item | Change |
|---|---|
| D4 part 3a (store) | Keep the store, `games.rating`, the item columns and the roles. Add a nullable `focus` input to the planner |
| D4 part 3b (job) | Replace the 03:00 batch with `GET /sessions/today` (build on open), invalidation, and the cache |
| D3 follow-up (new) | Browser import on open, a raw-lines upload endpoint, a shared Lichess limiter. Remove the nightly all-accounts cron |
| D5 session player | Add the Socratic "why" check on critical positions and question-first hints |
| D5 guest (new, after D5) | The guest first session in the browser: a planner port, IndexedDB storage and the attempts path of `POST /guest-upload` |
| Coach gateway (new, after D5) | Deeper browser search, the E7 follow-ups (reasoning claim types), the LLM gateway with claim check, cache and budget, and the position-chat eval |
| Position chat (new) | Free-text questions inside session items, answered on the board (4.1) |
| Concept cards (new) | `concepts` and `user_concepts` tables, the Collection tab, the first verified cards for the tags we already detect. Show a "concept met" card when an item carries a tagged idea (moved from D5) |
| D6 web push | The reminder job also enqueues the prewarm build and the fallback import |
| Focus check-in (new) | `user_focus` table, the check-in state machine, weekly proposal |
| Phase G sandbox (new, after Phase D) | Starts with the E7 follow-ups, then the concept library, then the sandbox |

## 7. Order of work

1. D4 part 3a: the session store, plus a nullable focus input to the planner.
2. D4 part 3b: `GET /sessions/today` with build on open, invalidation and the cache.
3. D5: the session player, with Socratic items.
4. D5 guest, then the D3 follow-up: browser import on open and the shared Lichess limiter. The nightly all-accounts sync goes. It must land before any public traffic (5.3).
5. Coach gateway, then position chat, then concept cards and the Collection tab.
6. D6 web push with prewarm, then the focus check-in, D7 and D8.
7. Phase G: the sandbox.

## 8. Decisions (accepted Nov 24, 2026)

1. **Session build:** build on open, prewarm before the cue, invalidate on new inputs. The 03:00 batch is dropped.
2. **Game import:** the browser imports on open. The server imports only before a reminder, through one shared limiter.
3. **Coach:** the session stays structured from the user's games. Inside it, the user asks about a position in free text from the start of position chat. The coach answers on the board with engine-built facts, LLM phrasing and the claim check (4.1).
4. **Explanation depth:** concrete lines first, then the named idea with a short verified card. Each idea met becomes a collected concept card. Cards feed the sandbox and a Collection tab with categories (3.1).
5. **Order:** rework now, as in section 7.
