import type { Report } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import type { GuestRecord } from "@/lib/session/guest-store";
import { uploadGuest } from "@/lib/session/guest-upload";

const BASE = "http://api.test";
const CLIENT_ID = "6f1c2a3b-4d5e-4f60-8a7b-9c0d1e2f3a4b";
const REPORT = { username: "FakeUser", sample: { games: 2 } } as unknown as Report;

const RECORD: GuestRecord = {
  version: 1,
  clientId: CLIENT_ID,
  username: "FakeUser",
  createdAt: "2026-11-27T10:00:00.000Z",
  status: "completed",
  upload: "pending",
  items: [],
  attempts: [
    {
      item_id: "AbCd1234:12:better_move",
      correct: false,
      hints_used: 1,
      skipped: false,
      time_ms: 5000,
      kind: "better_move",
      role: "warm_up",
      game_id: "AbCd1234",
      ply: 12,
      epd: "4k3/8/8/8/8/8/8/4K2R w K -",
      solution_uci: ["h1h8"],
    },
  ],
};

// A fake fetch that answers with one status, and records the request.
function answer(status: number) {
  const requests: Request[] = [];
  const fetch = async (input: Request) => {
    requests.push(input);
    return new Response(JSON.stringify({ client_id: CLIENT_ID, stored: status === 201 }), {
      status,
      headers: { "content-type": "application/json" },
    });
  };
  return { fetch: fetch as typeof globalThis.fetch, requests };
}

describe("uploadGuest", () => {
  it("posts the client id, the report and the attempts without item ids", async () => {
    const { fetch, requests } = answer(201);

    await uploadGuest(RECORD, REPORT, fetch, BASE);

    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/guest-upload`);
    expect(await requests[0]!.json()).toEqual({
      client_id: CLIENT_ID,
      report: REPORT,
      attempts: [
        {
          correct: false,
          hints_used: 1,
          skipped: false,
          time_ms: 5000,
          kind: "better_move",
          role: "warm_up",
          game_id: "AbCd1234",
          ply: 12,
          epd: "4k3/8/8/8/8/8/8/4K2R w K -",
          solution_uci: ["h1h8"],
        },
      ],
    });
  });

  it.each([
    [201, "done"],
    [200, "done"],
    [422, "refused"],
    [401, "signed-out"],
    [500, "error"],
    [413, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await uploadGuest(RECORD, REPORT, answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    const failing = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof globalThis.fetch;

    expect(await uploadGuest(RECORD, REPORT, failing, BASE)).toBe("error");
  });
});
