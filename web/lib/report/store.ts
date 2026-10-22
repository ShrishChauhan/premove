import type { Report } from "@premove/chess-core";

/** The record shape. A new shape needs a new number, so old records are ignored. */
export const STORE_VERSION = 1;

const DB_NAME = "premove";
const STORE = "reports";

/** One saved report, on the visitor's device only (Phase C decision "Report storage"). */
export type SavedReport = {
  version: number;
  /** The username as the visitor typed it. */
  username: string;
  kind: "partial" | "full";
  /** ISO 8601 time of the save. */
  savedAt: string;
  report: Report;
};

/**
 * Gives the storage key for a username. Lichess usernames ignore case.
 *
 * @param username - The username, any case.
 * @returns The lowercase username.
 */
export function reportKey(username: string): string {
  return username.trim().toLowerCase();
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
    const db = await open();
    await request(
      db.transaction(STORE, "readwrite").objectStore(STORE).put(record, reportKey(record.username)),
    );
    db.close();
    return true;
  } catch {
    return false;
  }
}

/**
 * Reads the saved report for a username.
 *
 * @param username - The username, any case.
 * @returns The record, or undefined when there is none, it has an old shape or storage fails.
 */
export async function loadReport(username: string): Promise<SavedReport | undefined> {
  try {
    const db = await open();
    const value = await request(
      db.transaction(STORE, "readonly").objectStore(STORE).get(reportKey(username)),
    );
    db.close();
    return isCurrent(value) ? value : undefined;
  } catch {
    return undefined;
  }
}

function open(): Promise<IDBDatabase> {
  const opening = indexedDB.open(DB_NAME, 1);
  opening.onupgradeneeded = () => opening.result.createObjectStore(STORE);
  return request(opening);
}

function request<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
