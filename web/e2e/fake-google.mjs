// A fake Google for the Google sign-in e2e test. Test-only, no dependencies.
// It speaks the OAuth PKCE flow and the userinfo endpoint that the API calls.
import { createHash, randomUUID } from "node:crypto";
import { createServer } from "node:http";

const PORT = 8091;
const DEFAULT_SUB = "e2e-google-sub";
// The client the API sends. playwright.config.ts sets the same values on the API.
const CLIENT_ID = "premove-e2e-google";
const CLIENT_SECRET = "premove-e2e-google-secret";
// code -> { challenge, sub }, kept until the token call uses the code once.
const challenges = new Map();
// token -> sub.
const tokens = new Map();

// A test picks a fresh account with a fake_google_sub cookie, so reruns on one database
// start from a new user.
function subFrom(cookie) {
  const match = /(?:^|;\s*)fake_google_sub=([A-Za-z0-9_-]+)/.exec(cookie);
  return match?.[1] ?? DEFAULT_SUB;
}

function base64url(buffer) {
  return buffer.toString("base64").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function json(res, status, body) {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(JSON.stringify(body));
}

async function readForm(req) {
  let body = "";
  for await (const chunk of req) body += chunk;
  return new URLSearchParams(body);
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? "/", `http://127.0.0.1:${PORT}`);

  // The consent screen. It approves at once.
  if (req.method === "GET" && url.pathname === "/auth") {
    const back = new URL(url.searchParams.get("redirect_uri") ?? "");
    back.searchParams.set("state", url.searchParams.get("state") ?? "");
    if (url.searchParams.get("client_id") !== CLIENT_ID) {
      back.searchParams.set("error", "invalid_client");
    } else {
      const code = randomUUID();
      challenges.set(code, {
        challenge: url.searchParams.get("code_challenge"),
        sub: subFrom(req.headers.cookie ?? ""),
      });
      back.searchParams.set("code", code);
    }
    res.writeHead(302, { location: back.toString() });
    res.end();
    return;
  }

  // The token call. It checks the verifier and the client secret, as Google does.
  if (req.method === "POST" && url.pathname === "/token") {
    const form = await readForm(req);
    const code = form.get("code") ?? "";
    const grant = challenges.get(code);
    challenges.delete(code);
    const verifier = form.get("code_verifier") ?? "";
    const actual = base64url(createHash("sha256").update(verifier).digest());
    if (!grant || grant.challenge !== actual || form.get("client_secret") !== CLIENT_SECRET) {
      json(res, 400, { error: "invalid_grant" });
      return;
    }
    const token = `ya29.fake_e2e_${randomUUID()}`;
    tokens.set(token, grant.sub);
    json(res, 200, { token_type: "Bearer", access_token: token, expires_in: 3599 });
    return;
  }

  if (req.method === "GET" && url.pathname === "/userinfo") {
    const sub = tokens.get((req.headers.authorization ?? "").replace(/^Bearer /, ""));
    if (!sub) {
      json(res, 401, { error: "invalid_token" });
      return;
    }
    json(res, 200, { sub, email: `${sub}@example.com`, email_verified: true });
    return;
  }
  json(res, 404, { error: "Not found" });
});

server.listen(PORT, "127.0.0.1");
