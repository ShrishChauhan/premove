# Growth, Retention, Metrics and Monetization

See diagrams 01 (journey), 05 (measurement), 06 (monetization), 07 (capacity governor).

## Target user
People who want to get better at chess but won't sit through lectures or long study. Mostly young, social-media-native players; Lichess users first.

## Avoiding the Duolingo problem
Critics say Duolingo users maintain streaks instead of learning and mistake the app for the goal. Chess forums report the same with puzzles (50 puzzles a day for 58 days, no improvement). Our rules:
1. **Check transfer to real games** and count progress only from real games.
2. **Train decisions,** including positions with nothing to find and tempting tactics that fail.
3. **Train with a clock.**
4. **Build from the user's own mistakes, explain before drilling.**
5. **Introduce new ideas in blocks, then mix** (switching too often hurts new learning).
6. **End each session with one focus for the next real game.**
7. **Make master games active** (guess-the-move, "what's the plan?").
8. **Reward quality, not attendance** (weekly target, real-event notifications).

## Retention techniques with evidence
| Technique | Evidence | In Premove |
|---|---|---|
| If-then plans (implementation intentions) | Meta-analysis of 94 studies, d = 0.65 | Onboarding cue: "After X, I do my session"; notifications at that moment |
| Tiny first step | Duolingo: one lesson counts toward streak raised D14 retention 3.3%, new learners on a streak +19% (but fewer full daily goals) | One tap opens a ready position; minimum must still be real practice |
| Habits take time | Lally 2010: median 66 days (18-254); one missed day doesn't break it | Plan for an 8-week risk window; missed days cost nothing |
| ~85% success | Wilson et al. 2019 (theory/simulation) | Adaptive difficulty |
| Peak-end rule | Kahneman | End every session on a win |
| Short varied items | Attention research | 30-90 s items, alternating formats |
| Endowed progress | Nunes and Dreze 2006: 34% vs 19% redemption | "Your profile is 20% built"; weekly goal starts slightly filled |
| Goal gradient | Kivetz et al. 2006 | Short cycles ("3 sessions left this week") |
| Fresh start effect | Dai, Milkman and Riis 2014 | New focus blocks on Mondays / 1st of month; comeback framed as a new start |
| Notification discipline | Duolingo protected the channel | Notify only on real events |

**Avoid:** fear-of-loss streaks, loot-box style random rewards, early leaderboards (Duolingo's leaderboards raised learning time 17% but can discourage beginners; add later, optional, friends-only, comparing improvement).

## Measurement system
**User-facing pyramid** (lead with process: 2024 sport goal-setting meta-analysis, process goals d = 1.36, performance d = 0.44, outcome d = 0.09):
- Process (every session): sessions done, blunder check used in real games, focus cue applied, calculation claims verified.
- Performance (weekly, real games): blunders per game, blunders under time pressure, winning positions converted, time use score, accuracy in focus structure.
- Outcome (monthly): rating, 30-game rolling.

**Week-1 visible win:** free pieces given away per game (changes fastest at club level, measurable in 5-10 games).

**When users see progress:** in session (right/wrong only); after a real game ("you used it", only when true); Monday recap (1 process + 1 performance metric, only if the change beats noise, min 5 games); milestones (threshold held for 10 games); monthly before/after positions + rating.

**Team-facing:**
- North Star: weekly learning-active users (practiced AND played a real game).
- Activation: report + first session within 24 h.
- Retention: D1/D7/D30 cohorts; week-over-week returning users (Duolingo's CURR idea). Benchmark: consumer social M6 retention good ~25%, great ~45%.
- Product-market fit: Sean Ellis test, 40%+ "very disappointed".
- Transfer rate: share of trained ideas later applied correctly in real games (our moat).

**Guard for the weekly knight journey (D4):** each completed session is one hop, so a hop could reward rushing. Watch the weekly share of short sessions. A short session is a completed session with under 3 minutes of item time. `attempts.time_ms` already holds each item's time, so nothing new is logged. Compare 4 weeks before and after D4 ships. The guard fails when the share rises past its pre-release week-to-week range. Then a hop needs a minimum, such as one solved item.

Card sessions (D10) hold 4 positions, so they are short by design. The query splits them out.

```sql
SELECT date_trunc('week', s.completed_at) AS week,
       s.concept_key IS NOT NULL AS card,
       count(*) AS sessions,
       round(avg((t.ms < 180000)::int), 3) AS short_share
FROM sessions s
CROSS JOIN LATERAL (
  SELECT coalesce(sum(a.time_ms), 0) AS ms FROM attempts a WHERE a.session_id = s.id
) t
WHERE s.status = 'completed'
GROUP BY 1, 2
ORDER BY 1, 2;
```

**Choice against assigned for today's focus (D13):** each user gets one arm for 14 days from their first offer. `focus_offers.arm` logs it on every offered day. Completion is the share of offered days with a completed daily session. Next-week return is the share of users with a completed session in the 7 days after their 14-day window. Only users whose return week has ended count. The row sets no gate, so this table informs the choice of arm.

```sql
WITH enrolled AS (
  SELECT user_id, min(arm) AS arm, min(day) AS first_day, count(*) AS offered_days
  FROM focus_offers
  GROUP BY user_id
  HAVING min(day) + 21 <= current_date
),
done AS (
  SELECT o.user_id, count(*) AS completed_days
  FROM focus_offers o
  JOIN sessions s ON s.user_id = o.user_id AND s.scheduled_for = o.day
   AND s.guest_upload_id IS NULL AND s.concept_key IS NULL AND s.status = 'completed'
  GROUP BY o.user_id
)
SELECT e.arm,
       count(*) AS users,
       sum(e.offered_days) AS offered_days,
       round(sum(coalesce(d.completed_days, 0)) / sum(e.offered_days), 3) AS completion,
       round(avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = e.user_id AND s.guest_upload_id IS NULL
           AND s.concept_key IS NULL AND s.status = 'completed'
           AND s.scheduled_for >= e.first_day + 14
           AND s.scheduled_for < e.first_day + 21
       ))::int), 3) AS next_week_return
FROM enrolled e
LEFT JOIN done d ON d.user_id = e.user_id
GROUP BY e.arm
ORDER BY e.arm;
```

**Find the punishment first (D3):** each own-game item gets an arm per user, predict or show. Every new own-game attempt writes one `punish_first` event with the arm, the refutations shown and, in the predict arm, the punishments found. Exposure is the first event per user and item with a refutation. The re-test is the next unskipped attempt on that item 3 or more days later. Gate in Phase I: the predict arm's re-test correct share beats the show arm by 5 points or more, else remove the ask. Guard: the median completed session stays under 11 minutes of item time, as the D4 query sums it. Arms mix within a session, so the guard reads all sessions.

```sql
WITH exposed AS (
  SELECT DISTINCT ON (e.user_id, e.props->>'item_id')
         e.user_id, (e.props->>'item_id')::uuid AS item_id,
         e.props->>'arm' AS arm, e.created_at
  FROM events e
  WHERE e.name = 'punish_first' AND (e.props->>'refutations')::int > 0
  ORDER BY e.user_id, e.props->>'item_id', e.created_at
)
SELECT x.arm,
       count(DISTINCT x.user_id) AS users,
       count(*) AS retests,
       round(100 * avg(r.correct::int), 1) AS retest_correct_pct
FROM exposed x
CROSS JOIN LATERAL (
  SELECT a.correct FROM attempts a
  WHERE a.user_id = x.user_id AND a.item_id = x.item_id
    AND NOT a.skipped AND a.created_at >= x.created_at + interval '3 days'
  ORDER BY a.created_at
  LIMIT 1
) r
GROUP BY x.arm
ORDER BY x.arm;
```

**Random hold of the daily reminder (D7):** at the cue the reminder goes out on 70% of user-days and is held on the rest. The draw is seeded by the user and the local day. `cue_reminders` logs every due user-day with its arm and the message it drew: `plain`, or a fresh receipt moment, `held` or `missed`. A session starts at its first attempt, which is the attempt's save time minus its item time. The outcome is a daily session started within 2 hours after the cue. The risk ratio is the send rate over the hold rate, per message and overall. Keep rule from the row: keep a reminder type only when its risk ratio is above 1.03 and weekly opt-outs stay under 2%. Judge it later, on enough user-days.

```sql
WITH days AS (
  SELECT r.arm, r.message,
         EXISTS (
           SELECT 1 FROM sessions s
           CROSS JOIN LATERAL (
             SELECT min(a.created_at - a.time_ms * interval '1 millisecond') AS started
             FROM attempts a WHERE a.session_id = s.id
           ) f
           WHERE s.user_id = r.user_id AND s.guest_upload_id IS NULL
             AND s.concept_key IS NULL
             AND s.scheduled_for BETWEEN r.day AND r.day + 1
             AND f.started >= r.cue_at AND f.started < r.cue_at + interval '2 hours'
         ) AS near
  FROM cue_reminders r
  WHERE r.cue_at < now() - interval '2 hours'
),
rates AS (
  SELECT coalesce(message, 'all') AS message, arm, count(*) AS user_days, avg(near::int) AS rate
  FROM days
  GROUP BY GROUPING SETS ((message, arm), (arm))
)
SELECT s.message,
       s.user_days AS send_days, round(s.rate, 3) AS send_rate,
       h.user_days AS hold_days, round(h.rate, 3) AS hold_rate,
       round(s.rate / nullif(h.rate, 0), 3) AS risk_ratio
FROM rates s
JOIN rates h ON h.message = s.message AND h.arm = 'hold'
WHERE s.arm = 'send'
ORDER BY s.message;
```

An opt-out has two signals. A send whose push service answers `gone` and leaves the user with no subscription sets `opted_out_at`. A turn-off from the end screen control logs a `control` `off` row in `reminder_choices` (D14). A stop from the fade ask is not an opt-out: it is the habit holding. The weekly rate counts users with either signal that week over users sent a reminder that week.

```sql
WITH sent AS (
  SELECT DISTINCT date_trunc('week', cue_at) AS week, user_id
  FROM cue_reminders WHERE arm = 'send'
),
opt_outs AS (
  SELECT date_trunc('week', opted_out_at) AS week, user_id
  FROM cue_reminders WHERE opted_out_at IS NOT NULL
  UNION
  SELECT date_trunc('week', chosen_at), user_id
  FROM reminder_choices WHERE source = 'control' AND choice = 'off'
)
SELECT s.week,
       count(*) AS users_sent,
       count(o.user_id) AS opted_out,
       round(count(o.user_id)::numeric / count(*), 4) AS opt_out_rate
FROM sent s
LEFT JOIN opt_outs o ON o.week = s.week AND o.user_id = s.user_id
GROUP BY s.week
ORDER BY s.week;
```

**Reminders that fade (D14):** after 5 local days in a row with a session started in the hour before the cue, the end screen offers to stop the reminder. A stop logs a `fade` `off` row in `reminder_choices`. Done means sessions near the cue stay level after a stop. Near means a session started from 1 hour before to 2 hours after the cue. The query compares the share of near days in the 14 local days before each stop with the 14 days after it. The stop day is left out. Only stops older than 15 days count. The cue comes from today's `cue_time`, so a later cue change blurs the user's rows. Read a ratio under 0.9 as a fall.

```sql
WITH stops AS (
  SELECT rc.user_id, rc.chosen_at, u.timezone, ts.cue_time,
         CAST(rc.chosen_at AT TIME ZONE u.timezone AS date) AS stop_day
  FROM reminder_choices rc
  JOIN users u ON u.id = rc.user_id
  JOIN training_settings ts ON ts.user_id = rc.user_id
  WHERE rc.source = 'fade' AND rc.choice = 'off'
    AND rc.chosen_at < now() - interval '15 days'
),
days AS (
  SELECT st.user_id, st.chosen_at, o < 0 AS before,
         (st.stop_day + o + st.cue_time) AT TIME ZONE st.timezone AS cue_at
  FROM stops st
  CROSS JOIN generate_series(-14, 14) AS o
  WHERE o <> 0
),
starts AS (
  SELECT s.user_id, min(a.created_at - a.time_ms * interval '1 millisecond') AS started
  FROM sessions s JOIN attempts a ON a.session_id = s.id
  WHERE s.guest_upload_id IS NULL AND s.concept_key IS NULL
  GROUP BY s.id, s.user_id
),
near AS (
  SELECT d.user_id, d.chosen_at, d.before,
         EXISTS (
           SELECT 1 FROM starts x
           WHERE x.user_id = d.user_id
             AND x.started >= d.cue_at - interval '1 hour'
             AND x.started < d.cue_at + interval '2 hours'
         ) AS near
  FROM days d
)
SELECT count(DISTINCT (user_id, chosen_at)) AS stops,
       round(avg(near::int) FILTER (WHERE before), 3) AS rate_before,
       round(avg(near::int) FILTER (WHERE NOT before), 3) AS rate_after,
       round(
         avg(near::int) FILTER (WHERE NOT before)
         / nullif(avg(near::int) FILTER (WHERE before), 0), 3
       ) AS ratio
FROM near;
```

**End on a solve, tomorrow's question (D18):** each user gets one arm for 14 local days from their first end card, card or plain. The first completion of a daily session writes one `end_card` event with the arm, the day and, in the card arm, tomorrow's item. Target: the last-item solve rate stays above 80%. A solve is a first try with no skip and no hint. Compare next-day and 7-day return per arm. Only end cards whose 7 days have passed count.

```sql
SELECT a.role = 'close' AS close_item,
       count(*) AS sessions,
       round(100 * avg(a.correct::int), 1) AS last_item_solved_pct
FROM sessions s
CROSS JOIN LATERAL (
  SELECT s.item_roles[cardinality(s.item_roles)] AS role, t.correct
  FROM attempts t
  WHERE t.session_id = s.id AND t.item_id = s.item_ids[cardinality(s.item_ids)]
) a
WHERE s.status = 'completed' AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
GROUP BY 1
ORDER BY 1;
```

```sql
SELECT e.props->>'arm' AS arm,
       count(*) AS end_cards,
       round(avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = e.user_id AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.status = 'completed'
           AND s.scheduled_for = (e.props->>'day')::date + 1
       ))::int), 3) AS next_day_return,
       round(avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = e.user_id AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.status = 'completed'
           AND s.scheduled_for > (e.props->>'day')::date
           AND s.scheduled_for <= (e.props->>'day')::date + 7
       ))::int), 3) AS seven_day_return
FROM events e
WHERE e.name = 'end_card' AND (e.props->>'day')::date + 7 < current_date
GROUP BY 1
ORDER BY 1;
```

End rating guard (D18b): about 1 in 5 sessions with an end card ask "How was today's session?" with Good, Fine and Hard. The pick hangs on SHA-256 of the session, so both arms ask at one rate. One tap writes one `end_rating` event with the session's arm. Card and guest sessions never ask. Target: the card arm's good share is not more than 5 points under the plain arm's, and its hard share not more than 5 points over. The query keeps the first rating per session.

```sql
WITH firsts AS (
  SELECT DISTINCT ON (props->>'session_id') props->>'arm' AS arm, props->>'rating' AS rating
  FROM events
  WHERE name = 'end_rating'
  ORDER BY props->>'session_id', created_at
)
SELECT arm,
       count(*) AS ratings,
       round(100 * avg((rating = 'good')::int), 1) AS good_pct,
       round(100 * avg((rating = 'fine')::int), 1) AS fine_pct,
       round(100 * avg((rating = 'hard')::int), 1) AS hard_pct
FROM firsts
GROUP BY arm
ORDER BY arm;
```

The asked sessions per arm give the response rate: `end_card` events whose session the rule picks. Read it by hand when the rating count looks low.

**Train a card (D10):** a met card's "Train this, 3 minutes" builds a card session of 4 positions. The row sets `sessions.concept_key`, so card sessions are told apart from daily rows. A daily row has `guest_upload_id IS NULL AND concept_key IS NULL`. Every daily query above reads that way. Guard: the daily completion rate does not fall. A daily row exists once the user opens the app that day. The rate is completed daily rows over all daily rows. Compare 4 weeks before and after D10 ships. Then compare each card user's rate in the 14 days before and after their first card session. The card day is left out. Only users whose 14 days after have passed count. The guard fails when the weekly rate falls past its pre-release week-to-week range, or the per-user rate falls by more than 5 points. Then card sessions may be replacing daily ones.

```sql
SELECT date_trunc('week', s.scheduled_for) AS week,
       count(*) AS daily_rows,
       round(avg((s.status = 'completed')::int), 3) AS daily_completion,
       (SELECT count(*) FROM sessions c
        WHERE c.concept_key IS NOT NULL AND c.status = 'completed'
          AND date_trunc('week', c.scheduled_for) = date_trunc('week', s.scheduled_for)
       ) AS card_sessions
FROM sessions s
WHERE s.guest_upload_id IS NULL AND s.concept_key IS NULL
GROUP BY 1
ORDER BY 1;
```

```sql
WITH first_card AS (
  SELECT user_id, min(scheduled_for) AS day
  FROM sessions
  WHERE concept_key IS NOT NULL
  GROUP BY user_id
  HAVING min(scheduled_for) + 14 < current_date
)
SELECT count(DISTINCT f.user_id) AS users,
       round(avg((s.status = 'completed')::int) FILTER (WHERE s.scheduled_for < f.day), 3)
         AS rate_before,
       round(avg((s.status = 'completed')::int) FILTER (WHERE s.scheduled_for > f.day), 3)
         AS rate_after
FROM first_card f
JOIN sessions s ON s.user_id = f.user_id
 AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
 AND s.scheduled_for BETWEEN f.day - 14 AND f.day + 14;
```

**Ghost of your past move (D11):** after a correct answer on an own-game item, the ghost arm shows the move the user played in the game as a faint piece with the game's date. The none arm shows nothing. The arm hangs on the user and the item, salted apart from D3. Every correct attempt on an item whose game move differs from the answer writes one `ghost_move` event with its arm, in both arms. Arms mix inside a session. Within sessions with the same number of events, the number of ghosts is random. So the query groups sessions by events (1, 2, 3 or more) and compares sessions with one or more ghosts against sessions with none. Outcome: a session with an attempt on the next local day. Guard: the skip share of own-game items in the user's next session, the re-tests of game positions. Read a rise of 2 points or more in any group as a fail.

```sql
WITH exposed AS (
  SELECT (e.props->>'session_id')::uuid AS session_id,
         least(count(*), 3) AS stratum,
         bool_or(e.props->>'arm' = 'ghost') AS any_ghost
  FROM events e
  WHERE e.name = 'ghost_move'
  GROUP BY 1
),
per_session AS (
  SELECT x.stratum, x.any_ghost,
         EXISTS (
           SELECT 1 FROM sessions n JOIN attempts a ON a.session_id = n.id
           WHERE n.user_id = s.user_id AND n.guest_upload_id IS NULL
             AND n.concept_key IS NULL
             AND n.scheduled_for = s.scheduled_for + 1
         ) AS returned,
         nx.skip_share
  FROM exposed x
  JOIN sessions s ON s.id = x.session_id
  LEFT JOIN LATERAL (
    SELECT avg(a.skipped::int) AS skip_share
    FROM attempts a JOIN items i ON i.id = a.item_id
    WHERE i.source = 'user_game' AND a.session_id = (
      SELECT n.id FROM sessions n
      WHERE n.user_id = s.user_id AND n.guest_upload_id IS NULL
        AND n.concept_key IS NULL
        AND n.scheduled_for > s.scheduled_for
      ORDER BY n.scheduled_for
      LIMIT 1
    )
  ) nx ON true
  WHERE s.scheduled_for < current_date - 1
)
SELECT stratum, any_ghost,
       count(*) AS sessions,
       round(avg(returned::int), 3) AS next_day_return,
       round(avg(skip_share), 3) AS next_session_skip_share
FROM per_session
GROUP BY stratum, any_ghost
ORDER BY stratum, any_ghost;
```

**How sure? (D20):** each user gets one arm for 21 local days from their first logged attempt, sure or plain. Daily sessions only. Every new attempt in the trial writes one `how_sure` event with the arm, the day and, in the sure arm, the confidence. `attempts.confidence` holds `sure` or `guess` in the sure arm. Re-test accuracy: per arm, misses in the trial (not correct, not skipped) and the user's next attempt on the same item. The sure arm counts sure misses only. The plain arm has no labels, so it counts every miss. Its misses have no scheduled return. So fewer of them re-test, and later. Target: the sure arm 5 or more points higher. Count only misses older than 14 days.

```sql
WITH misses AS (
  SELECT e.user_id, e.props->>'arm' AS arm, a.item_id, a.created_at
  FROM events e
  JOIN attempts a
    ON a.session_id = (e.props->>'session_id')::uuid
   AND a.item_id = (e.props->>'item_id')::uuid
  WHERE e.name = 'how_sure' AND NOT a.correct AND NOT a.skipped
    AND (e.props->>'arm' = 'plain' OR a.confidence = 'sure')
    AND a.created_at < now() - interval '14 days'
)
SELECT m.arm,
       count(*) AS misses,
       count(r.correct) AS retested,
       round(100 * avg(r.correct::int), 1) AS retest_correct_pct
FROM misses m
LEFT JOIN LATERAL (
  SELECT a.correct FROM attempts a
  WHERE a.user_id = m.user_id AND a.item_id = m.item_id AND a.created_at > m.created_at
    AND NOT a.skipped
  ORDER BY a.created_at
  LIMIT 1
) r ON true
GROUP BY m.arm
ORDER BY m.arm;
```

Label shares (D20b): the toggle starts with neither button pressed. An untouched first try stores NULL and keeps the normal return. The calibration line counts tapped answers only. Per sure-arm `how_sure` event, the share of sure, guessing and untouched first tries. Under 5% guessing suggests users ignore the toggle.

```sql
SELECT count(*) AS first_tries,
       round(100 * avg((props->>'confidence' = 'sure')::int), 1) AS sure_pct,
       round(100 * avg((props->>'confidence' = 'guess')::int), 1) AS guessing_pct,
       round(100 * avg((props->>'confidence' IS NULL)::int), 1) AS untouched_pct
FROM events
WHERE name = 'how_sure' AND props->>'arm' = 'sure';
```

Session time: the mean summed `time_ms` of completed daily sessions in the trial, per arm. Target: the sure arm adds under 20 s.

```sql
SELECT e.arm,
       count(*) AS sessions,
       round(avg(t.total_ms) / 1000.0, 1) AS mean_session_s
FROM (
  SELECT DISTINCT (props->>'session_id')::uuid AS session_id, props->>'arm' AS arm
  FROM events WHERE name = 'how_sure'
) e
JOIN sessions s ON s.id = e.session_id AND s.status = 'completed'
CROSS JOIN LATERAL (
  SELECT sum(a.time_ms) AS total_ms FROM attempts a WHERE a.session_id = s.id
) t
GROUP BY e.arm
ORDER BY e.arm;
```

**Your rule in your words (D17):** after a correct answer on a practised card, the prompt arm asks "In one line, what is the rule?". The none arm asks nothing. The arm hangs on the user and the card, salted apart from D3 and D11. Each card is offered once per user, in either arm. The offer writes one `rule_prompt` event with its arm and sets `user_concepts.rule_offered_at`. Every later attempt on an item that shows an offered card writes `rule_retest` with `correct` and `skipped`. A skip counts as not correct. Run the trial for 3 weeks, then read both queries.

Re-test accuracy: the first `rule_retest` 3 or more days after each offer. The arm rows are the randomized read. The saved split inside the prompt arm is descriptive only, since users choose to save. Beta target: the prompt arm 5+ points higher.

```sql
WITH offers AS (
  SELECT user_id, props->>'concept_key' AS card, props->>'arm' AS arm, created_at AS offered_at
  FROM events
  WHERE name = 'rule_prompt'
),
first_retest AS (
  SELECT DISTINCT ON (o.user_id, o.card)
         o.user_id, o.card, o.arm, (r.props->>'correct')::boolean AS correct
  FROM offers o
  JOIN events r ON r.user_id = o.user_id AND r.name = 'rule_retest'
   AND r.props->>'concept_key' = o.card
   AND r.created_at >= o.offered_at + interval '3 days'
  ORDER BY o.user_id, o.card, r.created_at
)
SELECT f.arm,
       (u.rule_text IS NOT NULL) AS saved,
       count(*) AS cards,
       round(avg(f.correct::int), 3) AS retest_accuracy
FROM first_retest f
JOIN user_concepts u ON u.user_id = f.user_id AND u.concept_key = f.card
GROUP BY GROUPING SETS ((f.arm), (f.arm, saved))
ORDER BY f.arm, saved NULLS FIRST;
```

Session time: wall time from the first attempt's start to `completed_at`, for daily sessions with exactly one offer. Pass when the prompt arm's median is under 45 s above the none arm's.

```sql
WITH one_offer AS (
  SELECT (props->>'session_id')::uuid AS session_id, min(props->>'arm') AS arm
  FROM events
  WHERE name = 'rule_prompt'
  GROUP BY 1
  HAVING count(*) = 1
),
timed AS (
  SELECT o.arm,
         extract(epoch FROM s.completed_at
           - min(a.created_at - a.time_ms * interval '1 millisecond')) AS seconds
  FROM one_offer o
  JOIN sessions s ON s.id = o.session_id AND s.status = 'completed'
   AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
  JOIN attempts a ON a.session_id = s.id
  GROUP BY o.arm, s.id, s.completed_at
)
SELECT arm, count(*) AS sessions,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds)::numeric, 1) AS median_seconds
FROM timed
GROUP BY arm;
```

**Name the idea after a solve (D21):** each user gets one arm for 21 local days from their first `idea_seen` event, name or plain. Daily sessions only. Every new attempt on an item with a tactics card writes `idea_seen` with the asked card, the arm, `new` (the card was not met before), `correct` and `skipped`. Each pick in the name arm writes `idea_named` with `picked` and `right`. Run the trial for 3 weeks, then read the three queries.

Re-test accuracy on new cards: the first `idea_seen` with `new` true per user and card, then the first unskipped `idea_seen` on that card 3 or more days later.

```sql
WITH first_seen AS (
  SELECT DISTINCT ON (user_id, props->>'concept_key')
         user_id, props->>'concept_key' AS card, props->>'arm' AS arm, created_at
  FROM events
  WHERE name = 'idea_seen' AND (props->>'new')::boolean
  ORDER BY user_id, props->>'concept_key', created_at
),
retest AS (
  SELECT DISTINCT ON (f.user_id, f.card) f.arm, (r.props->>'correct')::boolean AS correct
  FROM first_seen f
  JOIN events r ON r.user_id = f.user_id AND r.name = 'idea_seen'
   AND r.props->>'concept_key' = f.card
   AND NOT (r.props->>'skipped')::boolean
   AND r.created_at >= f.created_at + interval '3 days'
  ORDER BY f.user_id, f.card, r.created_at
)
SELECT arm, count(*) AS cards, round(100 * avg(correct::int), 1) AS retest_correct_pct
FROM retest
GROUP BY arm
ORDER BY arm;
```

Completion and hint step-3 share: daily sessions scheduled inside each user's trial. Guard: the name arm completes at most 3 points fewer, and reaches step 3 on at most 3 points more unskipped attempts.

```sql
WITH trial AS (
  SELECT user_id, min(props->>'arm') AS arm, min((props->>'day')::date) AS first_day
  FROM events
  WHERE name = 'idea_seen'
  GROUP BY user_id
),
daily AS (
  SELECT t.arm, s.id, s.status
  FROM trial t
  JOIN sessions s ON s.user_id = t.user_id
   AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
   AND s.scheduled_for >= t.first_day AND s.scheduled_for < t.first_day + 21
)
SELECT d.arm,
       count(DISTINCT d.id) AS sessions,
       round(100.0 * count(DISTINCT d.id) FILTER (WHERE d.status = 'completed')
             / count(DISTINCT d.id), 1) AS completed_pct,
       round(100.0 * count(a.id) FILTER (WHERE a.hints_used = 3)
             / nullif(count(a.id), 0), 1) AS step3_pct
FROM daily d
LEFT JOIN attempts a ON a.session_id = d.id AND NOT a.skipped
GROUP BY d.arm
ORDER BY d.arm;
```

**Watch the first one (D23):** each user and tactics card gets one arm, example or plain. A card can start in the 21 local days from the user's first `worked_item` event. It starts on its first item in a daily session when the user has not met it and the rating is at or under its band. That item writes `worked_item` with `n` 1 and `mode`: `watched`, `known` ("I know this one") or `played`. Later attempts on the card write `n` 2, 3 and on, for 14 days. Each event holds the arm, `correct` and `skipped`. Run the trial for 3 weeks, then read the three queries.

Solve rate on items 2 and 3 of a card. Target: the example arm solves more.

```sql
SELECT props->>'arm' AS arm, (props->>'n')::int AS n, count(*) AS attempts,
       round(100 * avg((props->>'correct')::boolean::int), 1) AS solved_pct
FROM events
WHERE name = 'worked_item' AND (props->>'n')::int IN (2, 3)
  AND NOT (props->>'skipped')::boolean
GROUP BY 1, 2
ORDER BY 1, 2;
```

Re-test: per user and card, the first unskipped later attempt 3 or more days after the card's first item.

```sql
WITH first_item AS (
  SELECT user_id, props->>'concept_key' AS card, props->>'arm' AS arm,
         (props->>'day')::date AS day
  FROM events
  WHERE name = 'worked_item' AND (props->>'n')::int = 1
),
retest AS (
  SELECT DISTINCT ON (f.user_id, f.card) f.arm, (r.props->>'correct')::boolean AS correct
  FROM first_item f
  JOIN events r ON r.user_id = f.user_id AND r.name = 'worked_item'
   AND r.props->>'concept_key' = f.card AND (r.props->>'n')::int > 1
   AND NOT (r.props->>'skipped')::boolean
   AND (r.props->>'day')::date >= f.day + 3
  ORDER BY f.user_id, f.card, (r.props->>'n')::int
)
SELECT arm, count(*) AS cards, round(100 * avg(correct::int), 1) AS retest_correct_pct
FROM retest
GROUP BY arm
ORDER BY arm;
```

"I know this one" taps: the share of example-arm first items with `mode` `known`. Guard: under 30%. Above it, the band is too high for that card.

```sql
SELECT props->>'concept_key' AS card, count(*) AS examples,
       round(100.0 * count(*) FILTER (WHERE props->>'mode' = 'known') / count(*), 1)
         AS known_pct
FROM events
WHERE name = 'worked_item' AND (props->>'n')::int = 1 AND props->>'arm' = 'example'
GROUP BY ROLLUP (1)
ORDER BY 1;
```

**Seams on old games (D22):** each user gets one arm for 28 local days from their first `games_listed` event, seams or plain. The first list page of a local day writes `games_listed` with the arm, `shown` and the seams on the page. Each open of a game writes `game_opened` with `age_days` and the seams on that game. Seams are stored in both arms. Run the trial for 4 weeks, then read the three queries.

Opens of games older than a week, per user inside the trial. Target: the seams arm opens more.

```sql
WITH trial AS (
  SELECT user_id, min(props->>'arm') AS arm, min((props->>'day')::date) AS first_day
  FROM events
  WHERE name = 'games_listed'
  GROUP BY user_id
),
opens AS (
  SELECT t.user_id, t.arm, count(e.id) AS old_opens
  FROM trial t
  LEFT JOIN events e ON e.user_id = t.user_id AND e.name = 'game_opened'
   AND (e.props->>'age_days')::int >= 7
   AND (e.props->>'day')::date < t.first_day + 28
  GROUP BY t.user_id, t.arm
)
SELECT arm, count(*) AS users, round(avg(old_opens), 2) AS old_opens_per_user,
       round(100.0 * count(*) FILTER (WHERE old_opens > 0) / count(*), 1) AS any_old_open_pct
FROM opens
GROUP BY arm
ORDER BY arm;
```

4-week retention: the share of users with a completed daily session on days 21 to 27 after their first `games_listed` day. Count only users whose first day is 28 or more days ago.

```sql
WITH trial AS (
  SELECT e.user_id, min(e.props->>'arm') AS arm, min((e.props->>'day')::date) AS first_day
  FROM events e
  WHERE e.name = 'games_listed'
  GROUP BY e.user_id
  HAVING min((e.props->>'day')::date) <= current_date - 28
)
SELECT t.arm, count(*) AS users,
       round(100.0 * count(*) FILTER (WHERE EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = t.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for BETWEEN t.first_day + 21 AND t.first_day + 27
       )) / count(*), 1) AS week4_retained_pct
FROM trial t
GROUP BY t.arm
ORDER BY t.arm;
```

Imports do not drop: games stored per user inside the trial. Guard: the seams arm stores at most 10% fewer games per user.

```sql
WITH trial AS (
  SELECT user_id, min(props->>'arm') AS arm, min((props->>'day')::date) AS first_day
  FROM events
  WHERE name = 'games_listed'
  GROUP BY user_id
),
stored AS (
  SELECT t.user_id, t.arm, count(g.id) AS games
  FROM trial t
  LEFT JOIN linked_accounts a ON a.user_id = t.user_id
  LEFT JOIN games g ON g.linked_account_id = a.id
   AND g.created_at >= t.first_day AND g.created_at < t.first_day + 28
  GROUP BY t.user_id, t.arm
)
SELECT arm, count(*) AS users, round(avg(games), 1) AS games_per_user
FROM stored
GROUP BY arm
ORDER BY arm;
```

**Thin data feels like a start (D24):** with under 5 imported games, Today leads with one certified moment, the bank positions and a 5-step bar. The first start writes one `thin_start` event with `games`. The first start with a moment writes one more with `concept_key`. A user with any `thin_start` row is in the cohort. No arm: the row asks for logging only. Compare the cohort with users who never saw the start. Count only users whose first completed daily session is 8 or more days old. Second-session rate: the share with 2 or more completed daily sessions. First-week return: the share with a completed daily session 1 to 7 days after the first.

```sql
WITH firsts AS (
  SELECT user_id, min(scheduled_for) AS first_day, count(*) AS sessions
  FROM sessions
  WHERE status = 'completed' AND guest_upload_id IS NULL AND concept_key IS NULL
  GROUP BY user_id
  HAVING min(scheduled_for) + 8 <= current_date
)
SELECT EXISTS (
         SELECT 1 FROM events e WHERE e.user_id = f.user_id AND e.name = 'thin_start'
       ) AS thin,
       count(*) AS users,
       round(avg((f.sessions >= 2)::int), 3) AS second_session,
       round(avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for BETWEEN f.first_day + 1 AND f.first_day + 7
       ))::int), 3) AS first_week_return
FROM firsts f
GROUP BY 1
ORDER BY 1;
```

**Monday column (D25):** on Monday in the user's timezone, Today opens with last week's best certified held move in a rated game. A week without one shows an earlier held moment. Each user gets one arm for 28 local days from their first `monday_column` event, column or plain. The first column call of a local Monday writes `monday_column` with `day`, `arm`, `in_trial`, `shown`, `kind` (`headline`, `quiet` or null), `games`, `came_up` and `held`. Both arms are logged, and the column is built in both, so `kind` says what the plain arm would have seen. Run the trial for 4 weeks, then read both queries. Read them on all logged Mondays and on those with a `kind`.

Monday starts: the share of logged Mondays with a daily session started that local day. Target: the column arm starts more.

```sql
SELECT e.props->>'arm' AS arm, e.props->>'kind' IS NOT NULL AS has_column,
       count(*) AS mondays,
       round(100.0 * count(*) FILTER (WHERE EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = e.user_id AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for = (e.props->>'day')::date
           AND (s.status IN ('started', 'completed')
                OR EXISTS (SELECT 1 FROM attempts a WHERE a.session_id = s.id))
       )) / count(*), 1) AS monday_start_pct
FROM events e
WHERE e.name = 'monday_column' AND (e.props->>'in_trial')::boolean
GROUP BY 1, 2
ORDER BY 1, 2;
```

Weeks with 3 or more sessions: the share of logged Mondays whose local week, Monday to Sunday, has 3 or more completed daily sessions. Count only weeks that have ended. Target: the column arm keeps more weeks.

```sql
SELECT e.props->>'arm' AS arm, e.props->>'kind' IS NOT NULL AS has_column,
       count(*) AS weeks,
       round(100.0 * count(*) FILTER (WHERE (
         SELECT count(*) FROM sessions s
         WHERE s.user_id = e.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for BETWEEN (e.props->>'day')::date AND (e.props->>'day')::date + 6
       ) >= 3) / count(*), 1) AS weeks_3plus_pct
FROM events e
WHERE e.name = 'monday_column' AND (e.props->>'in_trial')::boolean
  AND (e.props->>'day')::date + 7 <= current_date
GROUP BY 1, 2
ORDER BY 1, 2;
```

**Transfer recap order (G10):** the Monday column's watch line names the first leak family of the transfer recap: fork, pin or free piece. Leaks rank by misses since the first completed daily session. When the top two are 1 miss apart or closer, SHA-256 of `g10/<user>/<Monday>` keeps or swaps them. The `monday_column` event logs `transfer` with `week`, `order` (`fixed`, `ranked` or `swapped`), `games` per window and each family's `verdict` and found and chance counts. Outcome: the miss rate of the named family and the other close family 4 weeks later. One user proves nothing (H2). Read it only with 500 or more drawn users per side.

```sql
WITH drawn AS (
  SELECT e.user_id, (e.props->>'day')::date AS day, e.props#>>'{transfer,order}' AS draw,
         e.props#>>'{transfer,families,0,family}' AS named,
         e.props#>>'{transfer,families,1,family}' AS other
  FROM events e
  WHERE e.name = 'monday_column' AND e.props#>>'{transfer,order}' IN ('ranked', 'swapped')
), later AS (
  SELECT d.draw, d.named, f->>'family' AS family,
         100.0 * ((f->'after'->>1)::int - (f->'after'->>0)::int)
           / nullif((f->'after'->>1)::int, 0) AS miss_pct
  FROM drawn d
  JOIN events l ON l.user_id = d.user_id AND l.name = 'monday_column'
    AND (l.props->>'day')::date = d.day + 28
  CROSS JOIN jsonb_array_elements(l.props->'transfer'->'families') f
  WHERE f->>'family' IN (d.named, d.other)
)
SELECT draw, family = named AS was_named, count(*) AS users,
       round(avg(miss_pct), 1) AS miss_pct_4_weeks_later
FROM later
GROUP BY 1, 2
ORDER BY 1, 2;
```

**Why check before the answer (G4):** each item gets an arm, on or off, from the user and the item. Which-blunder and worked items get none. Both arms build the check before the first try. `attempts.why_arm` holds the arm when a check was built, and `why_right` the on-arm pick. Solve rate per arm on those items: correct and not skipped. Read it after two weeks. Target: the on arm 3 or more points higher.

```sql
SELECT why_arm, count(*) AS attempts,
       round(100.0 * count(*) FILTER (WHERE correct) / count(*), 1) AS solved_pct,
       round(100.0 * count(*) FILTER (WHERE why_right) / count(*), 1) AS right_pick_pct
FROM attempts
WHERE why_arm IS NOT NULL AND NOT skipped
GROUP BY 1
ORDER BY 1;
```

**Success target (G8):** each user gets one arm from SHA-256 of `g8/<user>`. Core puzzles aim at 70, 80 or 90% predicted success. The arm holds while the rule runs, with no trial window. Every rated first try in a daily session writes one `success_target` event with `day`, `arm`, `chance` and `solved`. `chance` is the predicted success before the rating update. Per arm: the solve rate, the mean predicted success and next-day return. Next-day return is the share of training days followed by a completed daily session the next local day. Read it after 3 weeks. Target: pick the arm with the best next-day return whose solve rate stays within 5 points of its arm.

```sql
WITH days AS (
  SELECT user_id, props->>'arm' AS arm, (props->>'day')::date AS day,
         count(*) AS tries,
         count(*) FILTER (WHERE (props->>'solved')::boolean) AS solved,
         sum((props->>'chance')::float) AS chance
  FROM events
  WHERE name = 'success_target' AND (props->>'day')::date + 1 < current_date
  GROUP BY 1, 2, 3
)
SELECT arm, count(DISTINCT user_id) AS users, sum(tries) AS tries,
       round(100.0 * sum(solved) / sum(tries), 1) AS solved_pct,
       round(100.0 * sum(chance) / sum(tries), 1) AS predicted_pct,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = d.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for = d.day + 1
       ))::int), 1) AS next_day_return_pct
FROM days d
GROUP BY arm
ORDER BY arm;
```

**Loss review (G13):** each user gets one arm from SHA-256 of `g13/<user>`, review or control. The setting `loss_review_enabled` hides the offer when false. An offer needs the newest game on the first `/games` page to be a loss with a mistake or blunder. One `loss_review_offer` event per game logs `day`, `arm`, `flag`, `shown`, `game_id` and the critical ply. It logs in both arms and with the flag off. Only `shown` offers see the link. Outcome: the share of users with a completed daily session in the 7 local days after their first flagged offer. Uptake: review-arm offers whose `loss-review:<game>` session completed. Guard: the review arm's return is not 3 or more points under control. Read it after 3 weeks.

```sql
WITH first AS (
  SELECT DISTINCT ON (user_id) user_id, props->>'arm' AS arm,
         (props->>'day')::date AS day, props->>'game_id' AS game_id
  FROM events
  WHERE name = 'loss_review_offer' AND (props->>'flag')::boolean
  ORDER BY user_id, created_at
)
SELECT f.arm, count(*) AS users,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for BETWEEN f.day + 1 AND f.day + 7
       ))::int), 1) AS return_7d_pct,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.concept_key = 'loss-review:' || f.game_id
       ))::int), 1) AS uptake_pct
FROM first f
WHERE f.day + 7 < current_date
GROUP BY f.arm
ORDER BY f.arm;
```

**Slide items (G14, c8 PR 4):** each user gets one arm from SHA-256 of `g14/<user>`, slide or control. The setting `slide_items_enabled` keeps slide items out when false. A daily build looks for a slow slide in the newest 20 analyzed games. Its candidate is the worst own move of the newest slide, unused for 14 days and unsolved. A build with a candidate logs one `slide_item` event with `day`, `arm`, `flag`, `shown`, `game_id` and `ply`. It logs in both arms and with the flag off. Only `shown` builds put the item in the session, as one own-game core item. Exposure: the first flagged event per user. Outcome: the share of users with a completed daily session in the 7 local days after it. Guard: the slide arm's completion of that day's daily session is not 3 or more points under control. Read it after 3 weeks.

```sql
WITH first AS (
  SELECT DISTINCT ON (user_id) user_id, props->>'arm' AS arm, (props->>'day')::date AS day
  FROM events
  WHERE name = 'slide_item' AND (props->>'flag')::boolean
  ORDER BY user_id, created_at
)
SELECT f.arm, count(*) AS users,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for BETWEEN f.day + 1 AND f.day + 7
       ))::int), 1) AS return_7d_pct,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for = f.day
       ))::int), 1) AS same_day_pct
FROM first f
WHERE f.day + 7 < current_date
GROUP BY f.arm
ORDER BY f.arm;
```

**Item mix by slide share (G15, c9 shape D):** each user gets one arm from SHA-256 of `g15/<user>`, mix or fixed. The setting `slide_items_enabled` turns it on with G14. A daily build reads the newest 20 analyzed games. Slide games have a slow slide. Sudden games have an own mistake or blunder. In the mix arm, positional sources take slide games over slide plus sudden games of the own-game slots, clamped to 15 to 50%. Positional sources are the slide item and quiet `anything_here` items. A chosen focus wins over the mix. A build with analyzed games logs one `slide_mix` event with `day`, `arm`, `flag`, `applied`, `games`, `slide_games`, `sudden_games` and `positional`. It logs in both arms and with the flag off. Exposure: the first flagged event per user. Outcome: the change in slide share from that event to the first event 28 days or more later. Guard: the mix arm's completion of that day's daily session is not 3 or more points under fixed. Read it after 4 weeks of flagged builds.

```sql
WITH e AS (
  SELECT user_id, props->>'arm' AS arm, (props->>'day')::date AS day, created_at,
         (props->>'slide_games')::numeric / (props->>'games')::numeric AS share
  FROM events
  WHERE name = 'slide_mix' AND (props->>'flag')::boolean
),
first AS (
  SELECT DISTINCT ON (user_id) user_id, arm, day, share FROM e ORDER BY user_id, created_at
),
later AS (
  SELECT DISTINCT ON (e.user_id) e.user_id, e.share
  FROM e JOIN first f USING (user_id)
  WHERE e.day >= f.day + 28
  ORDER BY e.user_id, e.created_at
)
SELECT f.arm, count(*) AS users,
       round(avg(f.share), 3) AS share_start,
       round(avg(l.share), 3) AS share_4w,
       round(avg(l.share - f.share), 3) AS share_change,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for = f.day
       ))::int), 1) AS same_day_pct
FROM first f JOIN later l USING (user_id)
GROUP BY f.arm
ORDER BY f.arm;
```

**Human-optimal hint (G12):** each own-game item gets an arm per user from SHA-256 of `g12/<user>/<item>`, human or engine. In the human arm the hint ladder points at a move Maia-2 proposes at the user's rating and Stockfish confirms within 50 cp. The engine hint stands in on any fallback: the kill switch, no model, the H3 device gate, a slow or failed Maia-2, or no confirmed move. One `human_hint` event per new own-game attempt logs `arm`, `source`, `fallback`, `hints_used` and `skipped`. Both arms log. Exposure is the first hinted attempt per user and item. Outcomes: the share finished without a skip, and the re-test correct share 3 or more days later. Also read the human source share in the human arm. Guard: the human arm's finish share is not 3 or more points under the engine arm. Read it only after H3 part 3 lets devices pass the gate.

```sql
WITH exposed AS (
  SELECT DISTINCT ON (e.user_id, e.props->>'item_id')
         e.user_id, (e.props->>'item_id')::uuid AS item_id, e.props->>'arm' AS arm,
         e.props->>'source' AS source, (e.props->>'skipped')::boolean AS skipped, e.created_at
  FROM events e
  WHERE e.name = 'human_hint' AND e.props->>'source' IS NOT NULL
  ORDER BY e.user_id, e.props->>'item_id', e.created_at
)
SELECT x.arm,
       count(*) AS hinted,
       round(100.0 * avg((x.source = 'human')::int), 1) AS human_source_pct,
       round(100.0 * avg((NOT x.skipped)::int), 1) AS finished_pct,
       round(100.0 * avg(r.correct::int), 1) AS retest_correct_pct
FROM exposed x
LEFT JOIN LATERAL (
  SELECT a.correct FROM attempts a
  WHERE a.user_id = x.user_id AND a.item_id = x.item_id
    AND NOT a.skipped AND a.created_at >= x.created_at + interval '3 days'
  ORDER BY a.created_at
  LIMIT 1
) r ON true
GROUP BY x.arm
ORDER BY x.arm;
```

**Play it out (G16, c9 shape E):** the session's slide item (G14) gets an arm per user from SHA-256 of `g16/<user>/<item>`, play or control. In the play arm the browser offers the user 8 moves from the slide start against Maia-2 at their rating plus 200, on its top move. Stockfish scores the start, the end and the end of the best line, as the user's win chance. The build flag `NEXT_PUBLIC_PLAY_IT_OUT_ENABLED`, the Maia-2 kill switch and the H3 device gate keep it off. One `play_it_out` event per new attempt of the slide item logs `arm`, `outcome`, `moves`, `start_win`, `end_win` and `best_win`. Both arms log. Outcomes `control`, `declined`, `failed` and `done` mark an eligible user. Exposure: the first eligible event per user. Outcomes: the share with a completed daily session in the 7 local days after it, and in the play arm the done share and the mean of `end_win - best_win`. Guard: the play arm's completion of that day's daily session is not 3 or more points under control. Read it only after H3 part 3 lets devices pass the gate.

```sql
WITH first AS (
  SELECT DISTINCT ON (user_id) user_id, props->>'arm' AS arm, created_at::date AS day
  FROM events
  WHERE name = 'play_it_out'
    AND props->>'outcome' IN ('control', 'declined', 'failed', 'done')
  ORDER BY user_id, created_at
),
play AS (
  SELECT count(*) AS offered,
         round(100.0 * avg((props->>'outcome' = 'done')::int), 1) AS done_pct,
         round(avg((props->>'end_win')::numeric - (props->>'best_win')::numeric), 1)
           AS end_minus_best
  FROM events
  WHERE name = 'play_it_out' AND props->>'arm' = 'play'
    AND props->>'outcome' IN ('declined', 'failed', 'done')
)
SELECT f.arm, count(*) AS users,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for BETWEEN f.day + 1 AND f.day + 7
       ))::int), 1) AS return_7d_pct,
       round(100.0 * avg((EXISTS (
         SELECT 1 FROM sessions s
         WHERE s.user_id = f.user_id AND s.status = 'completed'
           AND s.guest_upload_id IS NULL AND s.concept_key IS NULL
           AND s.scheduled_for = f.day
       ))::int), 1) AS same_day_pct,
       max(p.offered) AS play_offered, max(p.done_pct) AS play_done_pct,
       max(p.end_minus_best) AS play_end_minus_best
FROM first f CROSS JOIN play p
WHERE f.day + 7 < current_date
GROUP BY f.arm
ORDER BY f.arm;
```

## Validation before building the full app
Run a week of 10-minute sessions by hand with friends (positions chosen with Stockfish and Claude). If they don't return when run personally, an app won't fix it.

## Monetization roadmap
- **Phase 0:** build and test with friends/campus. No monetization.
- **Phase 1: free + AdSense,** but ads only on public SEO pages (opening guides, master game pages, theme pages), never inside training or the report. Reasons: Pandora 21-month experiment (35M users; each extra ad per hour cut listening ~2% and active days ~1.9%, effect kept growing for a year); ~25% of Indian traffic blocks ads; Lichess is ad-free; AdSense bans ads on navigation/behavioral and low-content screens. Revenue will be small (Indian education RPM estimated ~Rs 165-415 per 1,000 pageviews). AdSense requires the applicant to be 18+ and to own the site.
- **Switch gate (suggested):** WLAU 2,000+, week-4 retention curve flattening, Ellis 40%+.
- **Phase 2: freemium with a 14-21 day reverse trial** (full Pro, then free). Freemium median trial-to-paid 2.1% vs hard paywall 10.7% with similar 1-year retention (RevenueCat 2026); top freemium ~5% (Elena Verna).
- **Free forever:** one daily session, instant report, weekly recap, in-browser "why not my move". Never gate the habit.
- **Pro:** unlimited extra sessions, deep LLM coach chat, opening lab and trials, full deep reviews, monthly report, no ads.
- **Pricing principles:** regional pricing (India vs global), monthly + discounted annual, founding-member price, student plan, upgrade prompts at value moments, one-click cancel. Decoy pricing works (Economist experiment) but use carefully.
- Chess.com precedent: free tier gets 1 full game review per day.

## Capacity governor and waitlist
Principle: run free; pay only when demand is proven. If demand never comes, it stays a zero-cost portfolio project.
- **Free-tier limits (estimates):** onboarding deep profiles on the free VM (~200/day at 200 games, ~400/day at 100 games); PostHog 1M events/month; Resend 3k emails/month. Starting cap ~500 active coaching seats.
- **Never gated:** instant report (runs in the browser), SEO pages, ads.
- **Modes:** Open (<70% seats), Batched (70-90%: profiles ready next morning), Waitlist (>90%), Expand (after spend gate).
- **Cheap savings first:** overnight batching, 100-game profiles, client-assisted analysis, analytics sampling, dormant seats (inactive 21+ days release their seat, data kept, priority on return).
- **Waitlist mechanics:** join after the free report; 2 short questions + Lichess activity check give a priority score; referral bump with a cap (Robinhood grew a few hundred to ~1M this way); 3 skip-the-line invites per active user; Monday batch releases; invites expire after 7 days; value while waiting; honest copy. Keep waits under ~30 days (~50% convert within a month, under 20% after 90 days).
- **Spend gate (all must hold):** 200+ waiting and projected wait > 30 days; week-4 retention ~25%+ (our threshold); invite acceptance 40%+; monthly spend <= ad revenue + a personal cap.
- **Expand:** smallest paid step first (cheap analysis worker, Cloudflare $5 plan), drain the waitlist ~25% per week, pause if retention or system health drops.
- **Implementation:** `capacity_config` (seat_cap, daily_onboarding_slots, mode), `waitlist_entries` (priority_score, referral_code, referred_by, invites_left, status, invited_at), weekly invite job, mode switch as a config flag, small admin page.

## Sources
- Implementation intentions: https://cancercontrol.cancer.gov/brp/research/constructs/implementation-intentions
- Duolingo streak experiment: https://blog.duolingo.com/improving-the-streak
- How Duolingo reignited growth: https://lennysnewsletter.com/p/how-duolingo-reignited-user-growth
- Endowed progress, goal gradient: https://en.wikipedia.org/wiki/Goal_pursuit
- 85% rule: https://pmc.ncbi.nlm.nih.gov/articles/PMC6831579
- Fresh start effect: https://faculty.wharton.upenn.edu/wp-content/uploads/2014/06/Dai_Fresh_Start_2014_Mgmt_Sci.pdf
- Goal setting in sport meta-analysis: https://lida.sport-iat.de/svd/Record/4090395?lng=en
- What is good retention: https://www.lennysnewsletter.com/p/what-is-good-retention-issue-29
- Pandora ad-load experiment: https://arxiv.org/html/2412.05516v1
- Ad blocking report 2026: https://eyeo.com/wp-content/uploads/2026/05/eyeo_2026-ad-blocking-report.pdf
- AdSense India estimates: https://upgrowth.in/how-to-calculate-google-adsense-earnings-india/
- AdSense screens policy: https://support.google.com/publisherpolicies/answer/11112688
- AdSense eligibility: https://support.google.com/adsense/answer/9724
- RevenueCat benchmarks 2026: https://www.revenuecat.com/blog/growth/subscription-app-trends-benchmarks-2026.md
- Reverse trials: https://www.elenaverna.com/p/reverse-trials-examples
- Decoy effect: https://thinkinsights.net/strategy/decoy-effect
- Chess.com tiers: https://support.chess.com/article/442-what-is-the-difference-between-gold-vs-platinum-vs-diamond-memberships
- Robinhood waitlist: https://thegrowthplaybook.substack.com/p/how-robinhood-turned-a-landing-page
- Waitlist conversion: https://theventurecrew.substack.com/p/whats-a-good-waitlist-conversion
- Duolingo critique: https://mathiasbarra.substack.com/p/duolingo-is-ruining-language-learning
- Puzzles not transferring: https://chess.com/forum/view/general/i-do-since-58-days-50-puzzles-per-day-but-i-dont-improve-what-do-i-wrong
