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
      refutations: 0,
      punishments_found: 0,
      kind: "better_move",
      role: "warm_up",
      game_id: "AbCd1234",
      ply: 12,
      epd: "4k3/8/8/8/8/8/8/4K2R w K -",
      solution_uci: ["h1h8"],
    },
  ],
};

// A fake fetch that answers with one status and body, and records the request.
function answer(status: number, body: unknown = { client_id: CLIENT_ID, stored: status === 201 }) {
  const requests: Request[] = [];
  const fetch = async (input: Request) => {
    requests.push(input);
    return new Response(JSON.stringify(body), {
      status,
      headers: { "content-type": "application/json" },
    });
  };
  return { fetch: fetch as typeof globalThis.fetch, requests };
}

describe("uploadGuest", () => {
  it("posts the client id, the report with its site and the attempts without item ids", async () => {
    const { fetch, requests } = answer(201);

    await uploadGuest(RECORD, REPORT, fetch, BASE);

    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/guest-upload`);
    expect(await requests[0]!.json()).toEqual({
      client_id: CLIENT_ID,
      // A record saved before Chess.com has no provider. It is a Lichess report.
      report: { ...REPORT, provider: "lichess" },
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
    [401, "signed-out"],
    [500, "error"],
    [413, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await uploadGuest(RECORD, REPORT, answer(status).fetch, BASE)).toBe(expected);
  });

  it("sends the record's site", async () => {
    const { fetch, requests } = answer(201);

    await uploadGuest({ ...RECORD, provider: "chesscom" }, REPORT, fetch, BASE);

    expect(((await requests[0]!.json()) as { report: unknown }).report).toEqual({
      ...REPORT,
      provider: "chesscom",
    });
  });

  it("gives waiting for the API's 409, so the record waits for a link on the report site", async () => {
    const waiting = { detail: "No linked account for this site" };

    expect(await uploadGuest(RECORD, REPORT, answer(409, waiting).fetch, BASE)).toBe("waiting");
  });

  it("gives refused for the API's player mismatch 422", async () => {
    const mismatch = { detail: "The report is for another player" };

    expect(await uploadGuest(RECORD, REPORT, answer(422, mismatch).fetch, BASE)).toBe("refused");
  });

  it("gives error for a validation 422 with a detail list, so the next open retries", async () => {
    const invalid = {
      detail: [{ type: "missing", loc: ["body", "attempts", 0, "kind"], msg: "Field required" }],
    };

    expect(await uploadGuest(RECORD, REPORT, answer(422, invalid).fetch, BASE)).toBe("error");
  });

  it("gives error when the network fails", async () => {
    const failing = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof globalThis.fetch;

    expect(await uploadGuest(RECORD, REPORT, failing, BASE)).toBe("error");
  });
});
