import type { CacheRecord, CacheStore } from "@/lib/engine/cache";
import { ENGINE_DB_NAME, request } from "@/lib/report/store";

const STORE = "results";

/** The most records kept. One report of 50 games writes about 3,000. */
const MAX_RECORDS = 10_000;
/** Eviction deletes down to this count, so it runs at most once every 1,000 new records. */
const KEEP_RECORDS = 9_000;

/**
 * Opens the engine cache in IndexedDB and evicts the least recently used records over the cap.
 *
 * @returns The store, or undefined when IndexedDB is missing or fails, for example in a
 *   private window. The caller then runs without a cache.
 */
export async function openEngineCache(): Promise<CacheStore | undefined> {
  let db: IDBDatabase;
  try {
    const opening = indexedDB.open(ENGINE_DB_NAME, 1);
    opening.onupgradeneeded = () => {
      opening.result.createObjectStore(STORE, { keyPath: "key" }).createIndex("usedAt", "usedAt");
    };
    db = await request(opening);
    await evict(db);
  } catch {
    return undefined;
  }
  // Another tab deleting the device data asks this one to let go.
  db.onversionchange = () => db.close();
  const store = (mode: IDBTransactionMode) => db.transaction(STORE, mode).objectStore(STORE);
  return {
    get: async (key) => (await request(store("readonly").get(key))) as CacheRecord | undefined,
    put: async (record) => {
      await request(store("readwrite").put(record));
    },
  };
}

async function evict(db: IDBDatabase): Promise<void> {
  const count = await request(db.transaction(STORE, "readonly").objectStore(STORE).count());
  if (count <= MAX_RECORDS) return;
  let extra = count - KEEP_RECORDS;
  // The oldest `usedAt` comes first.
  const cursor = db.transaction(STORE, "readwrite").objectStore(STORE).index("usedAt").openCursor();
  await new Promise<void>((resolve, reject) => {
    cursor.onerror = () => reject(cursor.error);
    cursor.onsuccess = () => {
      const at = cursor.result;
      if (!at || extra-- <= 0) return resolve();
      at.delete();
      at.continue();
    };
  });
}
