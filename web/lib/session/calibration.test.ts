import { expect, test, vi } from "vitest";

import { calibrationLine, getCalibration } from "@/lib/session/calibration";

test("calibrationLine waits for 20 answers", () => {
  expect(calibrationLine({ answers: 19, sure: 10, sure_right: 8 })).toBeNull();
  expect(calibrationLine({ answers: 20, sure: 10, sure_right: 8 })).toBe(
    "When you were sure, you were right 8 of 10 times.",
  );
});

test("calibrationLine needs a sure answer and says time for one", () => {
  expect(calibrationLine({ answers: 25, sure: 0, sure_right: 0 })).toBeNull();
  expect(calibrationLine({ answers: 25, sure: 1, sure_right: 1 })).toBe(
    "When you were sure, you were right 1 of 1 time.",
  );
});

test("getCalibration returns the body, and null for an error or a network failure", async () => {
  const body = { answers: 20, sure: 10, sure_right: 8 };
  const ok = vi.fn(async (input: RequestInfo | URL) => {
    const url = input instanceof Request ? input.url : String(input);
    expect(new URL(url).pathname).toBe("/sessions/calibration");
    return Response.json(body);
  });
  expect(await getCalibration(ok, "http://api.test")).toEqual(body);

  const signedOut = vi.fn(async () => Response.json({ detail: "x" }, { status: 401 }));
  expect(await getCalibration(signedOut, "http://api.test")).toBeNull();

  const down = vi.fn(async () => {
    throw new TypeError("offline");
  });
  expect(await getCalibration(down, "http://api.test")).toBeNull();
});
