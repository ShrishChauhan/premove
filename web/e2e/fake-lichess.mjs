// A fake Lichess for the sign-in e2e test. Test-only, no dependencies.
// It speaks the OAuth PKCE flow and the account endpoint that the API calls.
import { createHash, randomUUID } from "node:crypto";
import { createServer } from "node:http";

const PORT = 8090;
const DEFAULT_USER = "FakeUser";
// code -> { challenge, user }, kept until the token call uses the code once.
const challenges = new Map();
// token -> username. Revoking a token keeps it here, as other sign-ins reuse it.
const tokens = new Map();

// One token per account, so /api/account answers by token.
function tokenFor(user) {
  return `lio_fake_e2e_token_${user.toLowerCase()}`;
}

// A test that deletes its account signs in as another user with a fake_lichess_user cookie.
// Other specs run in parallel as FakeUser, so their sessions survive the delete.
function userFrom(cookie) {
  const match = /(?:^|;\s*)fake_lichess_user=([A-Za-z0-9_-]+)/.exec(cookie);
  return match?.[1] ?? DEFAULT_USER;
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

  // The consent screen. It approves at once, or denies when the test set a cookie.
  if (req.method === "GET" && url.pathname === "/oauth") {
    const back = new URL(url.searchParams.get("redirect_uri") ?? "");
    back.searchParams.set("state", url.searchParams.get("state") ?? "");
    if ((req.headers.cookie ?? "").includes("fake_lichess_deny=1")) {
      back.searchParams.set("error", "access_denied");
    } else {
      const code = randomUUID();
      challenges.set(code, {
        challenge: url.searchParams.get("code_challenge"),
        user: userFrom(req.headers.cookie ?? ""),
      });
      back.searchParams.set("code", code);
    }
    res.writeHead(302, { location: back.toString() });
    res.end();
    return;
  }

  // The token call. It checks the verifier against the challenge, as Lichess does.
  if (req.method === "POST" && url.pathname === "/api/token") {
    const form = await readForm(req);
    const code = form.get("code") ?? "";
    const grant = challenges.get(code);
    challenges.delete(code);
    const verifier = form.get("code_verifier") ?? "";
    const actual = base64url(createHash("sha256").update(verifier).digest());
    if (!grant || grant.challenge !== actual || form.has("client_secret")) {
      json(res, 400, { error: "invalid_grant" });
      return;
    }
    const token = tokenFor(grant.user);
    tokens.set(token, grant.user);
    json(res, 200, { token_type: "Bearer", access_token: token, expires_in: 31536000 });
    return;
  }

  const user = tokens.get((req.headers.authorization ?? "").replace(/^Bearer /, ""));
  if (!user) {
    json(res, 401, { error: "No such token" });
    return;
  }
  if (req.method === "GET" && url.pathname === "/api/account") {
    json(res, 200, { id: user.toLowerCase(), username: user });
    return;
  }
  if (req.method === "DELETE" && url.pathname === "/api/token") {
    res.writeHead(204);
    res.end();
    return;
  }
  json(res, 404, { error: "Not found" });
});

server.listen(PORT, "127.0.0.1");
