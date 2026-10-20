import { expect, test } from "vitest";

import { getApiHealth } from "@/app/status/health";

const BASE_URL = "http://api.test";

function fakeFetch(status: number, body: unknown): typeof fetch {
  return async () =>
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
}

test("200 from /healthz means ok", async () => {
  const fetch = fakeFetch(200, { status: "ok", postgres: "up" });

  expect(await getApiHealth(BASE_URL, fetch)).toBe("ok");
});

test("503 with a body means Postgres is down", async () => {
  const fetch = fakeFetch(503, { status: "unavailable", postgres: "down" });

  expect(await getApiHealth(BASE_URL, fetch)).toBe("postgres-down");
});

test("a network error means the API is unreachable", async () => {
  const fetch: typeof globalThis.fetch = async () => {
    throw new TypeError("fetch failed");
  };

  expect(await getApiHealth(BASE_URL, fetch)).toBe("unreachable");
});

test("the client calls /healthz on the given base URL", async () => {
  const urls: string[] = [];
  const fetch: typeof globalThis.fetch = async (input) => {
    urls.push(input instanceof Request ? input.url : String(input));
    return new Response(JSON.stringify({ status: "ok", postgres: "up" }), {
      headers: { "Content-Type": "application/json" },
    });
  };

  await getApiHealth(BASE_URL, fetch);

  expect(urls).toEqual([`${BASE_URL}/healthz`]);
});
