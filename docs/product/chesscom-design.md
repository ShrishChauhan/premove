# Chess.com Support: Sign-up and Import

- Status: decided, Dec 5, 2026 (section 10).
- Date: 2026-12-01
- Builds on: `coach-and-scale-design.md` 5.3 (browser import) and the D3 follow-up (PRs #101 to #104).

## 1. Goal
A Chess.com player signs up, links their Chess.com username, and gets the same report and daily sessions as a Lichess player. A player can link both sites.

## 2. What we know (checked 2026-12-01)
- Chess.com Legal answered on 2026-11-30 by pointing to the PubAPI support article. That article allows use "including for commercial purposes" if we do not spam users, do not harm the service, do not copy Chess.com features or IP, and state that we are not affiliated.
- The article sends apps that want to authenticate Chess.com users to a Google Form. There is no public sign-in for third-party apps.
- Serial requests are unlimited. Parallel requests may get 429. Endpoints refresh at most every 12 to 24 hours.
- Server scripts must send a user-agent with contact details, or they get 403.
- A browser test from a neutral web page (Chrome 158) succeeded with no special headers:
  - `GET /pub/player/{username}` returned the profile.
  - `GET /pub/player/{username}/games/archives` listed the monthly archives.
  - `GET` on the latest monthly archive returned the games.
- Each game carries `pgn` with `%clk` clock comments, `time_control`, `time_class`, `rated`, `end_time`, `white`, `black`, `eco`, `uuid` and Chess.com's own `accuracies`.
- Cowork re-tested browser access on 2026-12-05 from a neutral page, before the CC2 build:
  - The profile, the archive list (234 archives) and the latest archive each returned 200.
  - The browser sent no special headers.
  - One game's keys: `accuracies`, `black`, `end_time`, `fen`, `initial_setup`, `pgn`, `rated`, `rules`, `start_time`, `tcn`, `time_class`, `time_control`, `url`, `uuid`, `white`.
  - Its `pgn` held `%clk` comments.

## 3. Identity and sign-up
Lichess sign-in proves who the user is. Chess.com offers no such sign-in, so a Chess.com player needs another way to sign in.

- Premove accounts get a second sign-in method. Recommended: Google sign-in. It is free, most target players have a Google account, and it avoids running an email service.
- Email magic links can follow later. They need an email provider and deliverability work.
- The Chess.com username is a games source linked to the account, not a login.

## 4. Proving the username is yours
Chess.com games are public, and Premove only reads public games. Training on another player's public games harms no one.

- Recommended: no proof at first. One username may link to several Premove accounts, so nobody can block the real owner by linking first.
- A profile-code check (the user puts a code in their Chess.com Location field) is possible, but the profile endpoint can lag up to 12 to 24 hours. That breaks a sign-up flow.
- Apply through the Chess.com Google Form for official authentication when Chess.com support starts. Use it if they approve.
- Share cards and anything public show only data the player chose to share.

## 5. Import
Same shape as the Lichess browser import.

- The browser reads the archive list, then the newest monthly archives until it has 100 games on the first import. Later imports read the current month and, near a month start, the previous one.
- The browser uploads raw games to a Chess.com variant of `POST /games/import`. The server maps each game to a `games` row with `provider = chesscom` and the per-account store key.
- The same 5-minute throttle and the same game caps apply.
- The server makes no Chess.com call. If it ever must, it sends the contact user-agent and uses serial requests.
- We ignore Chess.com's `accuracies` and never show their move classifications. Our own engine analysis replaces them.

## 6. Ratings
The planner, the puzzle difficulty and the planned style axes all use Lichess rating bands. Chess.com ratings sit on a different scale.

- Map a Chess.com rating to a Lichess-scale band per time class before the planner reads it.
- Start with a published comparison table, then refit the map from players who link both sites.
- Show players their own Chess.com rating. Use the mapped value only inside the planner.
- Source (CC2): the ChessGoals rating comparison (chessgoals.com/rating-comparison), page updated July 2026, copied on 2026-12-05.
  - It is built from almost 20,000 active players. Its own spread is about 70 to 135 points per column.
  - Both of its tables key on Chess.com blitz. Joining them pairs Chess.com bullet, blitz and rapid with the same Lichess speeds.
  - The copy lives in `api/src/premove/sessions/chesscom_ratings.json`. `rating_map.py` interpolates between its rows.
- Daily games use the rapid pairs. The source has no daily column, and an unmapped rating would skew the median.

## 7. Changes by area
- Auth: Google sign-in, an account without Lichess, linking a second site.
- Data: `linked_accounts.provider` gains `chesscom`. `games` rows carry the provider. No new tables expected.
- Import: a Chess.com game mapper in Python and a browser fetcher in TypeScript.
- Analysis: PGN parsing in the browser. The chess-core packages already parse PGN.
- Report and setup: a site choice on the landing page.
- Planner: the rating map.
- Copy: a "not affiliated with Chess.com" line wherever the name appears.

## 8. Build order (draft)
1. Google sign-in and accounts without Lichess.
2. Chess.com link and browser import, with the rating map.
3. The guest report for Chess.com usernames. Built in #137.
4. Linking both sites on one account.

## 9. Risks
- Chess.com can change the API or its terms. Keep the import behind the same interface as Lichess.
- Browser access works today but is not documented as a promise. Test it again before building.
- Rating mapping errors make puzzles too easy or too hard at first. Refit early.
- The Maia and style-axis references come from Lichess data. Chess.com players use the mapped band.

## 10. Decisions for Shrish
1. Second sign-in method: Google (recommended), email magic link, or both.
2. Username proof: none at first, with shared links allowed (recommended), or a profile-code check.
3. When: after Phase D and before the soft launch, or after the soft launch (recommended, so the launch tests one site well).
4. Fill in the Chess.com authentication form now, or when this work starts (recommended).

Answers (Shrish, Dec 5, 2026):
1. Google sign-in. The Google identity lives in `users.google_sub`, not in `linked_accounts`.
2. No username proof. Shared links are allowed.
3. Before the soft launch: build order items 1 to 3. Item 4 waits until after it.
4. Fill in the form now, since this work starts.

Note for part 2: the `linked_accounts` unique key on `(provider, provider_user_id)` blocks shared usernames. Part 2 replaces it with a partial unique index for Lichess only.

## 11. Correspondence
- 2026-11-30: Premove asked legal@chess.com about acceptable use, account proof and limits.
- 2026-11-30: Chess.com Legal replied with a pointer to the PubAPI support article, and no further detail. The thread stays in Shrish's BITS inbox. Save it as a PDF in the repo when this work starts.
