import type { AttemptBody, CallOutcome, NameBody } from "@/lib/session/api";

/** Waits before each retry of a failed call. After the last one the queue pauses. */
export const RETRY_DELAYS_MS = [1000, 2000, 4000];

/**
 * The save state. `saved` means the queue is empty. `failed` means a call kept failing and the
 * queue waits for `retry()`. `signed-out` and `refused` stop the queue for good.
 */
export type SyncState = "saving" | "saved" | "failed" | "signed-out" | "refused";

/** The session's API calls, with the session id already bound. */
export type SyncCalls = {
  start: () => Promise<CallOutcome>;
  attempt: (body: AttemptBody) => Promise<CallOutcome>;
  complete: () => Promise<CallOutcome>;
  /** Design row D21: the idea named after a correct answer. Daily signed-in sessions only. */
  name?: (body: NameBody) => Promise<CallOutcome>;
};

/** Options for `createSync`. */
export type SyncOptions = {
  /** Gets every state change. */
  onChange?: (state: SyncState) => void;
  /** Replaces `setTimeout` for the retry delays, for example in tests. */
  sleep?: (ms: number) => Promise<void>;
};

/** The queue. Each method returns at once. The save runs in the background. */
export type Sync = {
  start: () => void;
  attempt: (body: AttemptBody) => void;
  complete: () => void;
  /** Queues the named idea after its attempt. Does nothing without a `name` call. */
  name: (body: NameBody) => void;
  /** Runs the failed call again, then the rest of the queue. Does nothing unless `failed`. */
  retry: () => void;
};

type Task = () => Promise<CallOutcome>;

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Creates one serial queue for a session's API calls. Calls run one at a time, in the order they
 * were added. So every attempt follows start, and complete follows every attempt.
 *
 * An `error` retries after each of `RETRY_DELAYS_MS`, then the queue pauses as `failed`. A retry
 * is safe because start, attempts and complete are idempotent.
 *
 * @param calls - The session's API calls.
 * @param options - The state callback and the sleep.
 * @returns The queue.
 */
export function createSync(calls: SyncCalls, options: SyncOptions = {}): Sync {
  const sleep = options.sleep ?? wait;
  const queue: Task[] = [];
  let state: SyncState = "saved";
  let running = false;

  const set = (next: SyncState) => {
    if (next === state) return;
    state = next;
    options.onChange?.(next);
  };

  // Runs one call, with its retries. A throw counts as an error.
  const attempt = async (task: Task): Promise<CallOutcome> => {
    const once = () => task().catch((): CallOutcome => "error");
    let outcome = await once();
    for (const delay of RETRY_DELAYS_MS) {
      if (outcome !== "error") break;
      await sleep(delay);
      outcome = await once();
    }
    return outcome;
  };

  const run = async () => {
    running = true;
    set("saving");
    while (queue.length > 0) {
      const outcome = await attempt(queue[0]!);
      if (outcome === "ok") {
        queue.shift();
        continue;
      }
      // A failed task stays first, so retry() runs it again. A stop drops the rest.
      if (outcome !== "error") queue.length = 0;
      running = false;
      set(outcome === "error" ? "failed" : outcome);
      return;
    }
    running = false;
    set("saved");
  };

  const add = (task: Task) => {
    if (state === "signed-out" || state === "refused") return;
    queue.push(task);
    if (!running && state !== "failed") void run();
  };

  return {
    start: () => add(calls.start),
    attempt: (body) => add(() => calls.attempt(body)),
    complete: () => add(calls.complete),
    // The pick is optional, so a refused one is dropped and never stops the queue.
    name: (body) => {
      const call = calls.name;
      if (!call) return;
      add(async () => {
        const result = await call(body);
        return result === "refused" ? "ok" : result;
      });
    },
    retry: () => {
      if (state === "failed" && !running) void run();
    },
  };
}
