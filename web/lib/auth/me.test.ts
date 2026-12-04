import { expect, test } from "vitest";

import { getMe, signedInText } from "@/lib/auth/me";

const BASE_URL = "http://api.test";
const COOKIE = "premove_session=abc";
const ME = {
  user_id: "0199f0a6-0000-7000-8000-000000000001",
  username: "FakeUser",
  email: null,
};

function fakeFetch(status: number, body: unknown, seen?: Request[]): typeof fetch {
  return async (input) => {
    if (input instanceof Request) seen?.push(input);
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  };
}

test("200 from /me gives the user", async () => {
  expect(await getMe(BASE_URL, COOKIE, fakeFetch(200, ME))).toEqual(ME);
});

test("401 from /me means signed out", async () => {
  const fetch = fakeFetch(401, { detail: "Not signed in" });

  expect(await getMe(BASE_URL, COOKIE, fetch)).toBe("signed-out");
});

test("no cookie means signed out without a call", async () => {
  const seen: Request[] = [];

  expect(await getMe(BASE_URL, undefined, fakeFetch(200, ME, seen))).toBe("signed-out");
  expect(seen).toEqual([]);
});

test("a network error means the API is unreachable", async () => {
  const fetch: typeof globalThis.fetch = async () => {
    throw new TypeError("fetch failed");
  };

  expect(await getMe(BASE_URL, COOKIE, fetch)).toBe("unreachable");
});

test("a 500 means the API is unreachable", async () => {
  const fetch = fakeFetch(500, { detail: "boom" });

  expect(await getMe(BASE_URL, COOKIE, fetch)).toBe("unreachable");
});

test("the call sends the cookie to /me", async () => {
  const seen: Request[] = [];

  await getMe(BASE_URL, COOKIE, fakeFetch(200, ME, seen));

  expect(seen.map((request) => request.url)).toEqual([`${BASE_URL}/me`]);
  expect(seen[0]?.headers.get("cookie")).toBe(COOKIE);
});

test("signedInText shows the username first", () => {
  expect(signedInText({ ...ME, email: "fake@example.com" })).toBe("Signed in as FakeUser");
});

test("signedInText falls back to the email for a Google user", () => {
  expect(signedInText({ ...ME, username: null, email: "fake@example.com" })).toBe(
    "Signed in as fake@example.com",
  );
});

test("signedInText needs neither name", () => {
  expect(signedInText({ ...ME, username: null, email: null })).toBe("Signed in");
});
