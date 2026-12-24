import { describe, expect, it, vi } from "vitest";

import type { AttemptBody } from "@/lib/session/api";
import type { PlannedGuestItem } from "@/lib/session/guest-plan";
import {
  canPlayGuest,
  type GuestRecord,
  guestCalls,
  isGuestRecord,
  newClientId,
  newGuestRecord,
  shouldRebuild,
  withAttempt,
  withStatus,
} from "@/lib/session/guest-store";

const NOW = new Date("2026-11-27T10:00:00Z");
const CLIENT = "6f1c1a52-6a43-4a6e-9a39-6e1f6f0c2b11";

function planned(n: number, fields: Partial<PlannedGuestItem> = {}): PlannedGuestItem {
  return {
    id: `game000${n}:${n * 2}:better_move`,
    role: "core",
    kind: "better_move",
    epd: `8/8/8/8/8/8/${n}/K6k w - -`,
    solutionUci: ["a1b1"],
    gameId: `game000${n}`,
    ply: n * 2,
    ...fields,
  };
}

const PLAN = [planned(1, { role: "warm_up" }), planned(2)];

function body(itemId: string, fields: Partial<AttemptBody> = {}): AttemptBody {
  return {
    item_id: itemId,
    correct: true,
    hints_used: 0,
    skipped: false,
    time_ms: 900,
    refutations: 0,
    punishments_found: 0,
    ...fields,
  };
}

const record = (): GuestRecord => newGuestRecord("FakeUser", PLAN, CLIENT, NOW);

// A record saved before Chess.com: no provider key.
function withoutProvider(r: GuestRecord): GuestRecord {
  const old = { ...r };
  delete old.provider;
  return old;
}

describe("newGuestRecord", () => {
  it("starts scheduled with a pending upload and no attempts", () => {
    const r = record();
    expect(r).toMatchObject({
      clientId: CLIENT,
      username: "FakeUser",
      createdAt: NOW.toISOString(),
      status: "scheduled",
      upload: "pending",
      attempts: [],
    });
  });

  it("names the report site, Lichess by default", () => {
    expect(record().provider).toBe("lichess");
    expect(newGuestRecord("FakeUser", PLAN, CLIENT, NOW, "chesscom").provider).toBe("chesscom");
  });

  it("turns each planned item into a user-game TodayItem with its game and ply", () => {
    expect(record().items).toEqual([
      {
        item_id: "game0001:2:better_move",
        epd: PLAN[0]!.epd,
        kind: "better_move",
        role: "warm_up",
        rating: null,
        solution_uci: ["a1b1"],
        source: "user_game",
        themes: [],
        concepts: [],
        game_id: "game0001",
        ply: 2,
      },
      expect.objectContaining({ item_id: "game0002:4:better_move", role: "core" }),
    ]);
  });
});

describe("withAttempt", () => {
  it("stores the attempt with the item's kind, role, game, ply and solution", () => {
    const r = withAttempt(
      record(),
      body("game0002:4:better_move", { hints_used: 1, correct: false }),
    );
    expect(r.attempts).toEqual([
      {
        item_id: "game0002:4:better_move",
        correct: false,
        hints_used: 1,
        skipped: false,
        time_ms: 900,
        refutations: 0,
        punishments_found: 0,
        kind: "better_move",
        role: "core",
        game_id: "game0002",
        ply: 4,
        epd: PLAN[1]!.epd,
        solution_uci: ["a1b1"],
      },
    ]);
  });

  it("keeps the first attempt per item, as the server does", () => {
    const id = "game0001:2:better_move";
    const first = withAttempt(record(), body(id));
    const second = withAttempt(first, body(id, { correct: false, skipped: true }));
    expect(second).toBe(first);
    expect(second.attempts).toHaveLength(1);
    expect(second.attempts[0]!.correct).toBe(true);
  });

  it("ignores an attempt for an item the record does not hold", () => {
    const r = record();
    expect(withAttempt(r, body("other"))).toBe(r);
  });
});

describe("withStatus", () => {
  it("moves scheduled to started to completed", () => {
    const started = withStatus(record(), "started");
    expect(started.status).toBe("started");
    expect(withStatus(started, "completed").status).toBe("completed");
  });

  it.each([
    ["scheduled", "completed"],
    ["started", "scheduled"],
    ["started", "started"],
    ["completed", "started"],
  ] as const)("keeps %s on a move to %s", (from, to) => {
    const r = { ...record(), status: from };
    expect(withStatus(r, to)).toBe(r);
  });
});

describe("canPlayGuest", () => {
  it("accepts a scheduled or started record of the same player", () => {
    expect(canPlayGuest(record(), " fakeuser ", "lichess")).toBe(true);
    expect(canPlayGuest(withStatus(record(), "started"), "FakeUser", "lichess")).toBe(true);
  });

  it("refuses no record, no items, a completed record, another name and another site", () => {
    const completed = withStatus(withStatus(record(), "started"), "completed");
    expect(canPlayGuest(undefined, "FakeUser", "lichess")).toBe(false);
    expect(canPlayGuest({ ...record(), items: [] }, "FakeUser", "lichess")).toBe(false);
    expect(canPlayGuest(completed, "FakeUser", "lichess")).toBe(false);
    expect(canPlayGuest(record(), "OtherUser", "lichess")).toBe(false);
    expect(canPlayGuest(record(), "FakeUser", "chesscom")).toBe(false);
  });
});

describe("shouldRebuild", () => {
  it("rebuilds with no record", () => {
    expect(shouldRebuild(undefined, "FakeUser")).toBe(true);
  });

  it("rebuilds for another username, case aside", () => {
    expect(shouldRebuild(record(), "OtherUser")).toBe(true);
    expect(shouldRebuild(record(), " fakeuser ")).toBe(true);
  });

  it("rebuilds a started record for the same name on another site", () => {
    const started = withStatus(record(), "started");
    expect(shouldRebuild(started, "FakeUser", "chesscom")).toBe(true);
    expect(shouldRebuild(started, "FakeUser", "lichess")).toBe(false);
  });

  it("reads a record saved before Chess.com as Lichess", () => {
    const old = withoutProvider(withStatus(record(), "started"));
    expect(shouldRebuild(old, "FakeUser")).toBe(false);
    expect(shouldRebuild(old, "FakeUser", "chesscom")).toBe(true);
  });

  it("rebuilds a scheduled record with no attempts", () => {
    expect(shouldRebuild(record(), "FakeUser")).toBe(true);
  });

  it("keeps a started record or one with attempts", () => {
    expect(shouldRebuild(withStatus(record(), "started"), "fakeuser")).toBe(false);
    expect(shouldRebuild(withAttempt(record(), body("game0001:2:better_move")), "FakeUser")).toBe(
      false,
    );
  });
});

describe("newClientId", () => {
  it("gives a version 4 UUID", () => {
    expect(newClientId()).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
  });
});

describe("guestCalls", () => {
  function io(initial: GuestRecord | undefined) {
    const saved: GuestRecord[] = [];
    let current = initial;
    return {
      saved,
      load: vi.fn(async () => current),
      save: vi.fn(async (r: GuestRecord) => {
        saved.push(r);
        current = r;
        return true;
      }),
    };
  }

  it("saves start, each attempt and complete in the record", async () => {
    const store = io(record());
    const calls = guestCalls(store);
    expect(await calls.start()).toBe("ok");
    expect(await calls.attempt(body("game0001:2:better_move"))).toBe("ok");
    expect(await calls.complete()).toBe("ok");
    expect(store.saved.map((r) => r.status)).toEqual(["started", "started", "completed"]);
    expect(store.saved.at(-1)!.attempts).toHaveLength(1);
  });

  it("gives error when the record is missing or a save fails", async () => {
    expect(await guestCalls(io(undefined)).start()).toBe("error");
    const store = io(record());
    store.save.mockResolvedValue(false);
    expect(await guestCalls(store).attempt(body("game0001:2:better_move"))).toBe("error");
  });

  it("gives ok without a save when nothing changes", async () => {
    const store = io(withStatus(record(), "started"));
    expect(await guestCalls(store).start()).toBe("ok");
    expect(store.save).not.toHaveBeenCalled();
  });
});

describe("isGuestRecord", () => {
  it("accepts the current shape and rejects others", () => {
    expect(isGuestRecord(record())).toBe(true);
    expect(isGuestRecord({ ...record(), version: 0 })).toBe(false);
    expect(isGuestRecord({ ...record(), items: undefined })).toBe(false);
    expect(isGuestRecord(undefined)).toBe(false);
  });

  it("accepts a record without a provider and rejects an unknown one", () => {
    const old = withoutProvider(record());
    expect(isGuestRecord(old)).toBe(true);
    expect(isGuestRecord({ ...record(), provider: "fics" })).toBe(false);
  });
});
