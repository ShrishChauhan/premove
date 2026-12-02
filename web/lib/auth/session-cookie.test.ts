import { expect, test } from "vitest";

import { sessionCookieHeader } from "@/lib/auth/session-cookie";

function store(values: Record<string, string>) {
  return {
    get: (name: string) => (name in values ? { name, value: values[name] ?? "" } : undefined),
  };
}

test("production cookie gives its header", () => {
  expect(sessionCookieHeader(store({ "__Host-premove_session": "abc" }))).toBe(
    "__Host-premove_session=abc",
  );
});

test("local cookie gives its header", () => {
  expect(sessionCookieHeader(store({ premove_session: "abc" }))).toBe("premove_session=abc");
});

test("production cookie wins when both exist", () => {
  const both = store({ "__Host-premove_session": "prod", premove_session: "local" });

  expect(sessionCookieHeader(both)).toBe("__Host-premove_session=prod");
});

test("no cookie gives undefined", () => {
  expect(sessionCookieHeader(store({}))).toBeUndefined();
});
