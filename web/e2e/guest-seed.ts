import type { Page } from "@playwright/test";

/**
 * Runs in the page: puts or reads the guest record. It opens the app's database at version 2
 * and creates both stores, as `openDb` in lib/report/store.ts does.
 *
 * @param value - The record to put, or undefined to read it.
 * @returns The stored record on a read.
 */
export function guestStore(value: unknown): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open("premove", 2);
    opening.onupgradeneeded = () => {
      for (const name of ["reports", "guest"]) {
        if (!opening.result.objectStoreNames.contains(name)) {
          opening.result.createObjectStore(name);
        }
      }
    };
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const tx = db.transaction("guest", "readwrite");
      const req =
        value === undefined
          ? tx.objectStore("guest").get("current")
          : tx.objectStore("guest").put(value, "current");
      tx.oncomplete = () => {
        db.close();
        resolve(req.result);
      };
      tx.onerror = () => reject(tx.error);
    };
  });
}

/**
 * Opens the app and puts the guest record.
 *
 * @param page - The test page.
 * @param record - The guest record.
 */
export async function seed(page: Page, record: unknown) {
  await page.goto("/");
  await page.evaluate(guestStore, record);
}
