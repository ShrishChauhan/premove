# Set up Google sign-in

Do this once, before the F8 deploy. Production refuses to start while `GOOGLE_CLIENT_ID` or `GOOGLE_CLIENT_SECRET` holds `changeme`. Locally, the Google button redirects to `/?signin=unavailable` until both hold real values.

## Steps

1. Open the Google Cloud console and create a project named Premove.
2. Open "Google Auth Platform" and set up the consent screen:
   - App name: Premove. User support email: your own.
   - Audience: External.
   - Data access: add the `openid` and `.../auth/userinfo.email` scopes only. Do not add `profile`.
3. Open "Clients" and create a client of type "Web application".
4. Under "Authorized redirect URIs", add both:
   - `http://127.0.0.1:3000/api/auth/google/callback` for local dev.
   - `https://<production domain>/api/auth/google/callback` for production.
5. Copy the client id and the client secret. Put them into `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Never paste the secret into chat or git.
6. Open "Audience" and choose "Publish app". In Testing mode, only listed test users can sign in. The `openid` and `email` scopes need no Google verification review.

## Check

1. Run the API and the web app. Open `http://127.0.0.1:3000`.
2. Tick "I am 18 or older" and choose "Sign in with Google" (the button ships in PR 1b). Approve the consent screen.
3. The browser lands on the home page, signed in.
4. Run `uv run python -m premove.config_check` before production. It must not name the Google fields.
