# Test the app locally by hand

This guide starts the whole app on the laptop with one command, tests every user flow, and stops it again. Use it before a deploy or after a large change.

## Before you start

1. Quit the Claude desktop app. Docker and the desktop app together run the laptop out of memory.
2. Start Docker Desktop.
3. Copy `.env.example` to `.env` once. Placeholder values work locally. The script never writes `.env`.
4. Check free memory. The script refuses to start below 2000 MB available and warns below 3000 MB.

## Start and stop

Start the stack from the repo root:

```
powershell -ExecutionPolicy Bypass -File tools/dev-up.ps1
```

The script checks Docker, RAM, the desktop app and the ports. Then it starts Postgres and Valkey, migrates the database and starts api, worker, scheduler and web as hidden processes. It prints `Ready: http://127.0.0.1:3000` when the app answers. The first compile takes up to 3 minutes.

Stop everything:

```
powershell -ExecutionPolicy Bypass -File tools/dev-down.ps1
```

The stop script keeps the containers and their volumes, so your test accounts survive a restart.

Switches for `dev-up.ps1`:

| Switch | Effect |
|---|---|
| `-FakeGoogle` | Starts the e2e fake Google and points Google sign-in at it. Laptop only |
| `-Lan` | Serves the app to your Wi-Fi network for a phone. Sets `APP_URL` to the LAN URL |
| `-LanIp <ip>` | Uses this address instead of the detected one. Implies `-Lan` |
| `-AppUrl <https url>` | Sets `APP_URL` to a tunnel URL and turns on Secure cookies |

Switch values go into the started processes only. Your `.env` stays unchanged.

## What works with placeholder values

| Works | Off until real values go into `.env` |
|---|---|
| Lichess sign-in (real lichess.org, no app registration) | Google sign-in. Use `-FakeGoogle` on the laptop |
| Chess.com reports | Push reminders (needs VAPID keys) |
| Guest report and guest session | Live LLM coach answers. Template answers still show |
| Signed-in sessions, setup, export, delete, sign-out | |

## Checklist

Tick each line. Note anything that differs from the expected result.

1. Landing: open `http://127.0.0.1:3000`. The landing page shows the sign-in buttons and the report form.
2. Lichess sign-in: tick the age box and choose the Lichess button. Approve on lichess.org. You land on the home page, signed in.
3. Google sign-in (needs `-FakeGoogle` or real keys): choose the Google button. You land on the home page, signed in, with no consent screen on the fake.
4. Report on Lichess: enter a Lichess username. The partial report appears, then the full report with cards.
5. Report on Chess.com: enter a Chess.com username. The report appears the same way.
6. Full session: start today's session and play every item. The end screen names the concepts met.
7. Setup: open setup and change the time and the days. Reload. The new values stay.
8. Export: on the account page, export your data. A JSON file downloads.
9. Delete: on the account page, delete the account. You land on the landing page, signed out. Signing in again starts a new account.
10. Sign-out: sign in, then sign out. You land on the landing page and the home page asks you to sign in.

## Fake Google

`-FakeGoogle` runs `web/e2e/fake-google.mjs` on `127.0.0.1:8091`. It signs in one fixed test account and shows no consent screen. It works on the laptop only, because a phone cannot reach the laptop's `127.0.0.1`.

## Phone over Wi-Fi

1. Start with `-Lan`. The script finds the private IPv4 address on the network that holds the default route and prints `Phone: http://<ip>:3000`.
2. Join the phone to the same network and open that URL.
3. Open the same URL on the laptop too. Cookies and the delete check follow `APP_URL`, so `127.0.0.1` fails sign-in while `-Lan` runs.
4. Windows asks whether node may accept connections. Allow it on the network type you are on.

Limits:

- Google sign-in does not work over the LAN. Google refuses redirect URIs on private addresses.
- Plain http has no service worker and no push.
- `-Lan` shows the dev app to everyone on the network. Use your home Wi-Fi or your phone's hotspot only.

If the phone cannot load the page:

- Check the network profile: run `Get-NetConnectionProfile` and read `NetworkCategory`. A Public network blocks node when you allowed it on Private only. Switch a trusted network to Private in Settings, Network and internet, then the network's properties.
- Campus Wi-Fi often blocks traffic between devices. Turn on the phone's hotspot, join the laptop to it and rerun with `-Lan`.
- The script picked the wrong address: pass `-LanIp <ip>` with the address from `ipconfig`.

## Optional quick tunnel

A Cloudflare quick tunnel gives the dev app an https URL. Use it to test on a phone off your network.

1. Install `cloudflared` once: `winget install Cloudflare.cloudflared`. It is a laptop tool, not a repo dependency.
2. Run `cloudflared tunnel --url http://127.0.0.1:3000` in its own terminal. It prints a `https://<name>.trycloudflare.com` URL.
3. Start the stack with `-AppUrl https://<name>.trycloudflare.com`.

Risk: anyone with the URL reaches the dev app. That includes the API docs at `/api/docs` and the local-only job check at `/api/jobs/ping`. The URL is not secret. Use placeholder secrets only. Never run a tunnel with real `.env` values. Stop the tunnel when you finish.

## Troubleshooting

- Logs live in `.dev/logs/`: one `.log` and one `.err.log` per process, plus `compose.log` and `alembic.log`.
- "Port 3000 is in use": a previous run is still up. Run `tools/dev-down.ps1`, then start again.
- "Not started: under 2000 MB RAM available": close apps, starting with browsers and the desktop app.
- "Start Docker Desktop, then rerun": Docker Desktop is closed or still starting.
- A freeze or reboot is most likely the hardware. Check free RAM before you debug code.
