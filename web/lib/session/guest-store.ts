import type { components } from "@premove/api-client";

import { openDb, type Provider, providerOf, reportKey, request } from "@/lib/report/store";
import type { AttemptBody, CallOutcome } from "@/lib/session/api";
import type { GuestKind, PlannedGuestItem } from "@/lib/session/guest-plan";
import type { SyncCalls } from "@/lib/session/sync";

type TodayItem = components["schemas"]["TodayItem"];

/** The record shape. A new shape needs a new number, so old records are ignored. */
export const GUEST_VERSION = 1;

const STORE = "guest";
const KEY = "current";

/** A guest item: a `TodayItem` the player takes, plus the game and ply the upload sends. */
export type GuestItem = TodayItem & { game_id: string; ply: number };

/** One saved result. The fields of `AttemptBody`, plus what the upload stores per attempt. */
export type GuestAttempt = AttemptBody & {
  kind: GuestKind;
  role: PlannedGuestItem["role"];
  game_id: string;
  ply: number;
  epd: string;
  solution_uci: string[];
};

/**
 * The guest session, on the visitor's device only. One record at a time, named by the report
 * site and username.
 */
export type GuestRecord = {
  version: number;
  /** The upload key. A repeat upload with the same key stores nothing new. */
  clientId: string;
  /** The report site. A record saved before Chess.com has none and is a Lichess record. */
  provider?: Provider;
  /** The username of the report, as the visitor typed it. */
  username: string;
  /** ISO 8601 time the record was built. */
  createdAt: string;
  status: "scheduled" | "started" | "completed";
  /** `pending` until sign-in uploads the record. */
  upload: "pending" | "done" | "refused";
  items: GuestItem[];
  /** At most one per item. */
  attempts: GuestAttempt[];
};

/** The order a guest session moves through. It never moves back. */
const STATUS_ORDER: GuestRecord["status"][] = ["scheduled", "started", "completed"];

/**
 * Builds a new guest record from a plan.
 *
 * @param username - The username of the report.
 * @param items - The plan, from `withGuestClose(planGuest(...))`.
 * @param clientId - A new UUID, from `newClientId`.
 * @param now - The build time.
 * @param provider - The report site. Lichess by default.
 * @returns A scheduled record with a pending upload and no attempts.
 */
export function newGuestRecord(
  username: string,
  items: PlannedGuestItem[],
  clientId: string,
  now: Date,
  provider: Provider = "lichess",
): GuestRecord {
  return {
    version: GUEST_VERSION,
    clientId,
    provider,
    username,
    createdAt: now.toISOString(),
    status: "scheduled",
    upload: "pending",
    items: items.map((item) => ({
      item_id: item.id,
      epd: item.epd,
      kind: item.kind,
      role: item.role,
      rating: null,
      solution_uci: item.solutionUci,
      source: "user_game",
      themes: [],
      // Guest sessions unlock no concept cards.
      concepts: [],
      game_id: item.gameId,
      ply: item.ply,
    })),
    attempts: [],
  };
}

/**
 * Adds an item's result. The first result per item wins, as the server keeps the first row.
 *
 * @param record - The guest record.
 * @param body - The result from the item player.
 * @returns A new record, or the same record when the item has a result or is not in the record.
 */
export function withAttempt(record: GuestRecord, body: AttemptBody): GuestRecord {
  const item = record.items.find((i) => i.item_id === body.item_id);
  if (!item || record.attempts.some((a) => a.item_id === body.item_id)) return record;
  const attempt: GuestAttempt = {
    ...body,
    kind: item.kind as GuestKind,
    role: item.role as GuestAttempt["role"],
    game_id: item.game_id,
    ply: item.ply,
    epd: item.epd,
    solution_uci: item.solution_uci,
  };
  return { ...record, attempts: [...record.attempts, attempt] };
}

/**
 * Moves the status one step: scheduled to started, or started to completed.
 *
 * @param record - The guest record.
 * @param status - The next status.
 * @returns A new record, or the same record for any other move.
 */
export function withStatus(record: GuestRecord, status: GuestRecord["status"]): GuestRecord {
  const step = STATUS_ORDER.indexOf(status) - STATUS_ORDER.indexOf(record.status);
  return step === 1 ? { ...record, status } : record;
}

/**
 * Decides whether a new report replaces the guest record. A started session never changes,
 * as on the server.
 *
 * @param record - The saved record, if any.
 * @param username - The username of the new report.
 * @param provider - The site of the new report. Lichess by default.
 * @returns True with no record, for another site or username, or for a scheduled record with
 *   no attempts.
 */
export function shouldRebuild(
  record: GuestRecord | undefined,
  username: string,
  provider: Provider = "lichess",
): boolean {
  if (!record) return true;
  const saved = reportKey(record.username, providerOf(record));
  if (saved !== reportKey(username, provider)) return true;
  return record.status === "scheduled" && record.attempts.length === 0;
}

/**
 * Tells whether the report can link to the guest session. A completed session only opens the
 * finished screen, so it gets no link.
 *
 * @param record - The saved record, if any.
 * @param username - The username of the report on screen.
 * @param provider - The site of the report on screen.
 * @returns True for a record of the same site and username with items left to open.
 */
export function canPlayGuest(
  record: GuestRecord | undefined,
  username: string,
  provider: Provider,
): boolean {
  if (!record || record.items.length === 0 || record.status === "completed") return false;
  return reportKey(record.username, providerOf(record)) === reportKey(username, provider);
}

/**
 * Makes a version 4 UUID for the upload key. `crypto.randomUUID` needs a secure origin, and
 * a phone on the dev server over Wi-Fi has none. `getRandomValues` works on every origin.
 *
 * @returns The UUID, lowercase.
 */
export function newClientId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6]! & 0x0f) | 0x40;
  bytes[8] = (bytes[8]! & 0x3f) | 0x80;
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** Reads and writes the guest record. `guestCalls` takes fakes in tests. */
export type GuestIo = {
  load: () => Promise<GuestRecord | undefined>;
  save: (record: GuestRecord) => Promise<boolean>;
};

/**
 * Gives the session calls for a guest. Each call reads the record, changes it and saves it.
 *
 * @param io - The record's load and save. IndexedDB by default.
 * @returns The calls for `createSync`. Each gives `ok`, or `error` when storage fails.
 */
export function guestCalls(io: GuestIo = { load: loadGuest, save: saveGuest }): SyncCalls {
  const update = async (change: (record: GuestRecord) => GuestRecord): Promise<CallOutcome> => {
    const record = await io.load();
    if (!record) return "error";
    const next = change(record);
    if (next === record) return "ok";
    return (await io.save(next)) ? "ok" : "error";
  };
  return {
    start: () => update((r) => withStatus(r, "started")),
    attempt: (body) => update((r) => withAttempt(r, body)),
    complete: () => update((r) => withStatus(r, "completed")),
  };
}

/**
 * Checks that a stored value is a record this code can read.
 *
 * @param value - A value from IndexedDB.
 * @returns True for a record with the current `GUEST_VERSION`. A record without a provider
 *   reads as Lichess.
 */
export function isGuestRecord(value: unknown): value is GuestRecord {
  const record = value as GuestRecord;
  return (
    typeof value === "object" &&
    value !== null &&
    record.version === GUEST_VERSION &&
    [undefined, "lichess", "chesscom"].includes(record.provider) &&
    Array.isArray(record.items) &&
    Array.isArray(record.attempts)
  );
}

/**
 * Reads the guest record from IndexedDB.
 *
 * @returns The record, or undefined when there is none, it has an old shape or storage fails.
 */
export async function loadGuest(): Promise<GuestRecord | undefined> {
  try {
    const db = await openDb();
    const value = await request(db.transaction(STORE, "readonly").objectStore(STORE).get(KEY));
    db.close();
    return isGuestRecord(value) ? value : undefined;
  } catch {
    return undefined;
  }
}

/**
 * Saves the guest record in IndexedDB. It replaces the one before.
 *
 * @param record - The record.
 * @returns False when the browser blocks or lacks IndexedDB.
 */
export async function saveGuest(record: GuestRecord): Promise<boolean> {
  try {
    const db = await openDb();
    await request(db.transaction(STORE, "readwrite").objectStore(STORE).put(record, KEY));
    db.close();
    return true;
  } catch {
    return false;
  }
}
