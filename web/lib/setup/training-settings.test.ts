import { expect, test } from "vitest";

import {
  getTrainingSettings,
  initialValues,
  saveTrainingSettings,
  type TrainingSettings,
  timezoneOptions,
} from "@/lib/setup/training-settings";

const BASE_URL = "http://api.test";
const COOKIE = "premove_session=abc";
const SAVED: TrainingSettings = {
  cue_time: "07:30",
  session_minutes: 5,
  weekly_target: 3,
  timezone: "Europe/Berlin",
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

const failingFetch: typeof fetch = async () => {
  throw new TypeError("fetch failed");
};

test("200 from GET gives the saved values", async () => {
  expect(await getTrainingSettings(BASE_URL, COOKIE, fakeFetch(200, SAVED))).toEqual(SAVED);
});

test("404 from GET means setup is not done", async () => {
  const fetch = fakeFetch(404, { detail: "Setup not done" });

  expect(await getTrainingSettings(BASE_URL, COOKIE, fetch)).toBe("not-set");
});

test("401 from GET means signed out", async () => {
  const fetch = fakeFetch(401, { detail: "Not signed in" });

  expect(await getTrainingSettings(BASE_URL, COOKIE, fetch)).toBe("signed-out");
});

test("no cookie means signed out without a call", async () => {
  const seen: Request[] = [];

  expect(await getTrainingSettings(BASE_URL, undefined, fakeFetch(200, SAVED, seen))).toBe(
    "signed-out",
  );
  expect(seen).toEqual([]);
});

test("a 500 or a network error on GET means the API is unreachable", async () => {
  expect(await getTrainingSettings(BASE_URL, COOKIE, fakeFetch(500, {}))).toBe("unreachable");
  expect(await getTrainingSettings(BASE_URL, COOKIE, failingFetch)).toBe("unreachable");
});

test("GET sends the cookie to /training-settings", async () => {
  const seen: Request[] = [];

  await getTrainingSettings(BASE_URL, COOKIE, fakeFetch(200, SAVED, seen));

  expect(seen.map((request) => request.url)).toEqual([`${BASE_URL}/training-settings`]);
  expect(seen[0]?.headers.get("cookie")).toBe(COOKIE);
});

test("200 from PUT means saved", async () => {
  expect(await saveTrainingSettings(SAVED, fakeFetch(200, SAVED), BASE_URL)).toBe("saved");
});

test("422 from PUT means the values are invalid", async () => {
  expect(await saveTrainingSettings(SAVED, fakeFetch(422, {}), BASE_URL)).toBe("invalid");
});

test("401 from PUT means signed out", async () => {
  expect(await saveTrainingSettings(SAVED, fakeFetch(401, {}), BASE_URL)).toBe("signed-out");
});

test("a 500 or a network error on PUT is an error", async () => {
  expect(await saveTrainingSettings(SAVED, fakeFetch(500, {}), BASE_URL)).toBe("error");
  expect(await saveTrainingSettings(SAVED, failingFetch, BASE_URL)).toBe("error");
});

test("PUT sends the values as JSON", async () => {
  const seen: Request[] = [];

  await saveTrainingSettings(SAVED, fakeFetch(200, SAVED, seen), BASE_URL);

  expect(seen[0]?.method).toBe("PUT");
  expect(seen[0]?.url).toBe(`${BASE_URL}/training-settings`);
  expect(await seen[0]?.json()).toEqual(SAVED);
});

test("saved values win over the browser timezone", () => {
  expect(initialValues(SAVED, "America/New_York")).toEqual(SAVED);
});

test("a new user gets the browser timezone, 10 minutes, 4 days and no cue time", () => {
  expect(initialValues(null, "America/New_York")).toEqual({
    cue_time: "",
    session_minutes: 10,
    weekly_target: 4,
    timezone: "America/New_York",
  });
});

test("an empty browser timezone falls back to UTC", () => {
  expect(initialValues(null, "").timezone).toBe("UTC");
  expect(initialValues(null, undefined).timezone).toBe("UTC");
});

test("a legacy browser timezone name is kept as it is", () => {
  expect(initialValues(null, "Asia/Calcutta").timezone).toBe("Asia/Calcutta");
});

test("timezone options add the current name when the browser list lacks it", () => {
  expect(timezoneOptions(["UTC", "Europe/Berlin"], "Asia/Kolkata")).toEqual([
    "Asia/Kolkata",
    "Europe/Berlin",
    "UTC",
  ]);
});

test("timezone options do not repeat a listed name", () => {
  expect(timezoneOptions(["UTC", "Europe/Berlin"], "UTC")).toEqual(["Europe/Berlin", "UTC"]);
});
