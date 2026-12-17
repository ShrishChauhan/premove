// The typed Maia-2 client. Callers get move odds, or "unavailable" and carry on without them.
// No screen uses it yet. G12 is the first caller (plans/h3-maia-browser.md, part 2).
import type { MoveOdds } from "@/lib/maia/encode";
import type { MaiaReply, MaiaRequest } from "@/lib/maia/worker-core";

// The first call also downloads the model, so the wait is long. A crashed worker (for
// example out of memory) sends no error event. The timeout ends the wait.
const TIMEOUT_MS = 120_000;

/** Build settings. `enabled` is the kill switch. */
export type MaiaConfig = { enabled: boolean; modelUrl: string };

/**
 * Reads the build settings. Only `NEXT_PUBLIC_MAIA_ENABLED=true` turns Maia-2 on.
 *
 * @returns The settings.
 */
export function maiaConfig(): MaiaConfig {
  return {
    enabled: process.env.NEXT_PUBLIC_MAIA_ENABLED === "true",
    modelUrl: process.env.NEXT_PUBLIC_MAIA_MODEL_URL ?? "",
  };
}

/** Why Maia-2 gave no answer: the flag is off, no model URL is set, or it failed. */
export type MaiaUnavailable = { status: "unavailable"; reason: "off" | "no-model" | "failed" };

/** Move odds for the side to move, highest first, or unavailable. */
export type MaiaResult = { status: "ok"; moves: MoveOdds[]; ms: number } | MaiaUnavailable;

/** The worker as the client uses it. Tests pass a fake. */
export type MaiaPort = {
  postMessage(request: MaiaRequest): void;
  terminate(): void;
  onmessage: ((event: MessageEvent<MaiaReply>) => void) | null;
  onerror: ((event: ErrorEvent) => void) | null;
};

/** A Maia-2 client. `close` ends the worker. Later calls answer unavailable. */
export type Maia = {
  predict(fen: string, eloSelf: number, eloOppo: number): Promise<MaiaResult>;
  close(): void;
};

const spawnWorker = (): MaiaPort =>
  new Worker(new URL("./maia.worker.ts", import.meta.url), { type: "module" });

const unavailable = (reason: MaiaUnavailable["reason"]): MaiaUnavailable => ({
  status: "unavailable",
  reason,
});

/**
 * Makes a Maia-2 client. The worker starts on the first call, and only when Maia-2 is on.
 * After a load failure, a crash or a timeout, every call answers unavailable.
 *
 * @param config - The build settings.
 * @param spawn - Starts the worker.
 * @returns The client.
 */
export function createMaia(config: MaiaConfig = maiaConfig(), spawn = spawnWorker): Maia {
  let port: MaiaPort | null = null;
  let failed = false;
  let nextId = 0;
  const pending = new Map<number, (reply: MaiaReply | null) => void>();

  function fail() {
    failed = true;
    port?.terminate();
    port = null;
    for (const done of pending.values()) done(null);
    pending.clear();
  }

  function open(): MaiaPort {
    if (port) return port;
    port = spawn();
    port.onmessage = ({ data }) => {
      const done = pending.get(data.id);
      pending.delete(data.id);
      done?.(data);
    };
    port.onerror = fail;
    return port;
  }

  async function predict(fen: string, eloSelf: number, eloOppo: number): Promise<MaiaResult> {
    if (!config.enabled) return unavailable("off");
    if (!config.modelUrl) return unavailable("no-model");
    if (failed) return unavailable("failed");
    const id = nextId++;
    const reply = await new Promise<MaiaReply | null>((resolve) => {
      const timer = setTimeout(() => {
        pending.delete(id);
        fail();
        resolve(null);
      }, TIMEOUT_MS);
      pending.set(id, (got) => {
        clearTimeout(timer);
        resolve(got);
      });
      open().postMessage({ id, url: config.modelUrl, fen, eloSelf, eloOppo });
    });
    if (reply?.ok) return { status: "ok", moves: reply.moves, ms: reply.ms };
    if (!reply || reply.fatal) fail();
    return unavailable("failed");
  }

  return { predict, close: fail };
}
