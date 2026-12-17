import type { Report } from "@premove/chess-core";

/** The record shape. A new shape needs a new number, so old records are ignored. */
export const STORE_VERSION = 1;

const DB_NAME = "premove";
/** The engine cache database (G11), apart so the `premove` version stays as the e2e seeds open it. */
export const ENGINE_DB_NAME = "premove-engine";
/** The database version. Version 2 adds the `guest` store. */
const DB_VERSION = 2;
const STORE = "reports";
/** Every object store. An upgrade creates the missing ones and keeps the rest. */
const STORES = [STORE, "guest"];

/** The site a guest report reads games from. */
export type Provider = "lichess" | "chesscom";

/** One saved report, on the visitor's device only (Phase C decision "Report storage"). */
export type SavedReport = {
  version: number;
  /** The report site. A record saved before Chess.com has none and is a Lichess report. */
  provider?: Provider;
  /** The username as the visitor typed it. */
  username: string;
  kind: "partial" | "full";
  /** ISO 8601 time of the save. */
  savedAt: string;
  report: Report;
};

/**
 * Gives the site of a saved report or guest record.
 *
 * @param record - A record that may name its site.
 * @param record.provider - The site, if the record names one.
 * @returns The site. Lichess for a record saved before Chess.com.
 */
export function providerOf(record: { provider?: Provider }): Provider {
  return record.provider ?? "lichess";
}

/**
 * Gives the storage key for a username on a site. Usernames ignore case on both sites.
 *
 * A Lichess key is the bare lowercase name, so reports saved before Chess.com still load.
 *
 * @param username - The username, any case.
 * @param provider - The report site. Lichess by default.
 * @returns The lowercase username, prefixed with `chesscom:` for Chess.com.
 */
export function reportKey(username: string, provider: Provider = "lichess"): string {
  const name = username.trim().toLowerCase();
  return provider === "lichess" ? name : `${provider}:${name}`;
}

/**
 * Checks that a stored value is a record this code can read.
 *
 * @param value - A value from IndexedDB.
 * @returns True for a record with the current `STORE_VERSION`.
 */
export function isCurrent(value: unknown): value is SavedReport {
  return (
    typeof value === "object" &&
    value !== null &&
    (value as SavedReport).version === STORE_VERSION &&
    typeof (value as SavedReport).report === "object"
  );
}

/**
 * Saves a report in IndexedDB, under its username. A later save replaces it.
 *
 * @param record - The report with its kind and save time.
 * @returns False when the browser blocks or lacks IndexedDB, for example in a private window.
 */
export async function saveReport(record: SavedReport): Promise<boolean> {
  try {
    const db = await openDb();
    await request(
      db
        .transaction(STORE, "readwrite")
        .objectStore(STORE)
        .put(record, reportKey(record.username, providerOf(record))),
    );
    db.close();
    return true;
  } catch {
    return false;
  }
}

/**
 * Reads the saved report for a username on a site.
 *
 * @param username - The username, any case.
 * @param provider - The report site. Lichess by default.
 * @returns The record, or undefined when there is none, it has an old shape or storage fails.
 */
export async function loadReport(
  username: string,
  provider: Provider = "lichess",
): Promise<SavedReport | undefined> {
  try {
    const db = await openDb();
    const value = await request(
      db.transaction(STORE, "readonly").objectStore(STORE).get(reportKey(username, provider)),
    );
    db.close();
    return isCurrent(value) ? value : undefined;
  } catch {
    return undefined;
  }
}

/**
 * Opens the `premove` database. A version 1 database keeps its reports on the upgrade.
 *
 * @returns The open database. The caller closes it.
 */
export function openDb(): Promise<IDBDatabase> {
  const opening = indexedDB.open(DB_NAME, DB_VERSION);
  opening.onupgradeneeded = () => {
    const db = opening.result;
    for (const name of STORES) if (!db.objectStoreNames.contains(name)) db.createObjectStore(name);
  };
  return request(opening);
}

/**
 * Waits for an IndexedDB request.
 *
 * @param req - The request.
 * @returns Its result. Rejects with its error.
 */
export function request<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

/**
 * Deletes the `premove` database, so every report and guest record on this device goes.
 * It also deletes the engine cache, without waiting for it.
 *
 * Resolves on success, error or blocked. Blocked means another tab holds the database open.
 * The browser finishes the delete when that tab closes, so the caller does not wait.
 *
 * @returns A promise that never rejects.
 */
export function deleteDeviceData(): Promise<void> {
  return new Promise((resolve) => {
    try {
      indexedDB.deleteDatabase(ENGINE_DB_NAME);
      const deleting = indexedDB.deleteDatabase(DB_NAME);
      deleting.onsuccess = () => resolve();
      deleting.onerror = () => resolve();
      deleting.onblocked = () => resolve();
    } catch {
      // No IndexedDB, for example in some private windows. Nothing to delete.
      resolve();
    }
  });
}
