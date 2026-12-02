# Data deletion and export

What `POST /me/delete` removes, what `GET /me/export` returns, and what stays. Code: `api/src/premove/privacy/`.

## Table map

Every table is a user table or a shared table. `test_every_table_is_classified` in `api/tests/test_privacy.py` fails when a new table is neither. Add the new table to `USER_TABLES` or `SHARED_TABLES` in `privacy/tables.py`.

| Table | Kind | Owner path | Deletion | Export |
|---|---|---|---|---|
| `users` | User | `id` | Deleted first. The foreign keys cascade to the rows below | Yes |
| `auth_tokens` | User | `email` equals `users.email` | Deleted by email after the user delete | Yes, without `token_hash` |
| `auth_sessions` | User | `user_id` | Cascade | Yes, without `token_hash` |
| `guest_uploads` | User | `user_id` | Cascade | Yes |
| `linked_accounts` | User | `user_id` | Cascade | Yes |
| `games` | User | `linked_account_id` | Cascade through `linked_accounts` | Yes, with the Lichess game id |
| `game_exports` | User | `key` named by the user's `games.game_key` | Deleted after the user delete, unless another user's game names the key | No |
| `move_analysis` | User | `game_id` | Cascade through `games` | No |
| `items` | User | `source = 'user_game'` and `origin_game_id` | Cascade through `games` | Yes |
| `plans` | User | `user_id` | Cascade | Yes |
| `training_settings` | User | `user_id` | Cascade | Yes |
| `sessions` | User | `user_id` | Cascade | Yes |
| `attempts` | User | `user_id` | Cascade | Yes |
| `user_concepts` | User | `user_id` | Cascade | Yes |
| `user_focus` | User | `user_id` | Cascade | Yes |
| `skill_mastery` | User | `user_id` | Cascade | Yes |
| `events` | User | `user_id` | Cascade | Yes |
| `push_subscriptions` | User | `user_id` | Cascade | Yes, without `p256dh` and `auth` |
| `eval_cache` | Shared | none | Kept. Positions and evals only | No |
| `lichess_puzzles` | Shared | none | Kept. Public Lichess puzzles | No |
| `concepts` | Shared | none | Kept. Concept card text | No |

Puzzle rows in `items` (`source = 'lichess_puzzle'`) are shared. Deletion keeps them. The user's attempts on them go with `attempts`.

## Deletion order

`delete_user` in `privacy/store.py` runs on the request's connection, so all steps share one transaction.

1. Read the user's email and the `game_key` of each of the user's games.
2. Delete the `users` row. The cascades remove the user tables above.
3. Delete `auth_tokens` rows with the user's email.
4. Delete `game_exports` rows with the keys from step 1 that no remaining `games` row names.

Step 1 comes first because step 2 removes the `games` rows that name the keys. `test_delete_reads_game_keys_before_user_delete` pins the order.

## Valkey

- The route drops the user's today cache key `session-today:<user_id>` after the delete. A Valkey error only logs.
- The rate limit key `rl:<user_id>:<minute>` and the coach budget key `coach:user:<user_id>:<date>` hold counts only. Their TTLs clear them within 2 days.
- Coach answers are cached by position, not by user.

## Jobs during deletion

An import or analysis job that runs during deletion fails its insert on the missing foreign key. It writes nothing back.

## Lichess and backups

- Deletion removes our copy only. Games stay on Lichess. The user can revoke the app's access in their Lichess settings.
- Deleted data leaves the backups within 8 weeks, when the oldest weekly copy expires. F9 keeps backup retention within that window.

## Request checks

- Both routes need a session cookie. Signed out, they answer 401.
- `POST /me/delete` answers 403 unless the `Origin` header equals `APP_URL`, without a trailing slash. A missing `Origin` also gets 403. Nothing is deleted.
- Local dev: the browser sends the origin shown in the address bar. Opening `localhost:3000` while `APP_URL` is `http://127.0.0.1:3000` gets 403. Use the `APP_URL` host. This 403 is expected, not a bug.
- `GET /me/export` sets no CORS header. Another site can start the download but cannot read it. Keep `/me/*` without CORS.
- On success the delete clears the session cookie and redirects to `{APP_URL}/?deleted=1`.
