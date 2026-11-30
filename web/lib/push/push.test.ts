import { readFileSync } from "node:fs";
// jsdom replaces the global URL. readFileSync needs the Node one for a file URL.
import { URL as NodeUrl } from "node:url";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { enablePush, pushSupport, refreshPush, sameKey } from "@/lib/push/push";

const BASE = "http://api.test";
const KEY = "BAEC"; // base64url of bytes 4, 1, 2.
const SUBSCRIPTION = {
  endpoint: "https://fcm.googleapis.com/fcm/send/abc",
  expirationTime: null,
  keys: { p256dh: "BKeyOne", auth: "authOne" },
};

// A fake fetch: GET /push/key answers `keyStatus`, PUT /push/subscription answers `putStatus`.
function api(keyStatus = 200, putStatus = 204, log: string[] = []) {
  const requests: { method: string; url: string; body: unknown }[] = [];
  const fetch = async (input: Request) => {
    log.push(`fetch ${input.method}`);
    const body = input.method === "PUT" ? await input.json() : null;
    requests.push({ method: input.method, url: input.url, body });
    if (input.method === "GET") {
      const json = keyStatus === 200 ? { public_key: KEY } : { detail: "Push is off" };
      return new Response(JSON.stringify(json), {
        status: keyStatus,
        headers: { "content-type": "application/json" },
      });
    }
    return new Response(null, { status: putStatus });
  };
  return { fetch: fetch as typeof globalThis.fetch, requests };
}

let subscribe: ReturnType<typeof vi.fn>;
let register: ReturnType<typeof vi.fn>;
let requestPermission: ReturnType<typeof vi.fn>;
let unsubscribe: ReturnType<typeof vi.fn>;

// A subscription the browser already holds. `key` is its applicationServerKey.
interface Stored {
  key: ArrayBuffer | null;
  endpoint: string;
}

// Installs the browser push APIs that jsdom lacks. `stored` is the existing subscription.
function installPush(
  permission: NotificationPermission,
  answer = permission,
  stored: Stored | null = null,
  log: string[] = [],
) {
  subscribe = vi.fn(async () => ({ toJSON: () => SUBSCRIPTION }));
  unsubscribe = vi.fn(async () => true);
  const existing = stored && {
    options: { applicationServerKey: stored.key, userVisibleOnly: true },
    unsubscribe,
    toJSON: () => ({ ...SUBSCRIPTION, endpoint: stored.endpoint }),
  };
  const pushManager = { getSubscription: async () => existing, subscribe };
  register = vi.fn(async () => ({ pushManager }));
  requestPermission = vi.fn(async () => {
    log.push("requestPermission");
    return answer;
  });
  vi.stubGlobal("PushManager", function PushManager() {});
  vi.stubGlobal("Notification", { permission, requestPermission });
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: { register, ready: Promise.resolve({ pushManager }) },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
});

describe("pushSupport", () => {
  it("is unsupported without PushManager, as in iOS Safari outside the home screen", () => {
    installPush("default");
    vi.stubGlobal("PushManager", undefined);

    expect(pushSupport()).toBe("unsupported");
  });

  it("is unsupported without a service worker", () => {
    expect(pushSupport()).toBe("unsupported");
  });

  it("gives the permission state otherwise", () => {
    installPush("granted");

    expect(pushSupport()).toBe("granted");
  });
});

describe("enablePush", () => {
  beforeEach(() => installPush("default", "granted"));

  it("subscribes with the server key and PUTs the subscription", async () => {
    const { fetch, requests } = api();

    expect(await enablePush(fetch, BASE)).toBe("on");
    expect(register).toHaveBeenCalledWith("/sw.js");
    expect(subscribe).toHaveBeenCalledWith({
      userVisibleOnly: true,
      applicationServerKey: new Uint8Array([4, 1, 2]),
    });
    expect(requests.map((r) => [r.method, r.url])).toEqual([
      ["GET", `${BASE}/push/key`],
      ["PUT", `${BASE}/push/subscription`],
    ]);
    // Only the fields the API takes. `expirationTime` would be a 422.
    expect(requests[1]!.body).toEqual({ endpoint: SUBSCRIPTION.endpoint, keys: SUBSCRIPTION.keys });
  });

  // R8. Safari drops the user gesture across an await, so the ask comes first.
  it("asks for permission before any network call", async () => {
    const log: string[] = [];
    installPush("default", "granted", null, log);

    expect(await enablePush(api(200, 204, log).fetch, BASE)).toBe("on");
    expect(log).toEqual(["requestPermission", "fetch GET", "fetch PUT"]);
  });

  it("returns denied with no network call when the user blocks notifications", async () => {
    installPush("default", "denied");
    const { fetch, requests } = api();

    expect(await enablePush(fetch, BASE)).toBe("denied");
    expect(requests).toEqual([]);
    expect(subscribe).not.toHaveBeenCalled();
  });

  it("returns dismissed with no network call when the user closes the prompt", async () => {
    installPush("default", "default");
    const { fetch, requests } = api();

    expect(await enablePush(fetch, BASE)).toBe("dismissed");
    expect(requests).toEqual([]);
    expect(subscribe).not.toHaveBeenCalled();
  });

  it("returns off after the ask when the server has no keys", async () => {
    const { fetch, requests } = api(404);

    expect(await enablePush(fetch, BASE)).toBe("off");
    expect(requests.map((r) => r.method)).toEqual(["GET"]);
    expect(subscribe).not.toHaveBeenCalled();
  });

  it.each([409, 500])("returns error when the PUT answers %i", async (status) => {
    expect(await enablePush(api(200, status).fetch, BASE)).toBe("error");
  });

  it("returns error when subscribe throws", async () => {
    subscribe.mockRejectedValueOnce(new DOMException("no", "AbortError"));

    expect(await enablePush(api().fetch, BASE)).toBe("error");
  });
});

describe("refreshPush", () => {
  it("PUTs the subscription again when permission is granted", async () => {
    installPush("granted");
    const { fetch, requests } = api();

    expect(await refreshPush(fetch, BASE)).toBe("on");
    expect(requestPermission).not.toHaveBeenCalled();
    expect(requests.map((r) => r.method)).toEqual(["GET", "PUT"]);
  });

  it("does nothing without permission", async () => {
    installPush("default");
    const { fetch, requests } = api();

    expect(await refreshPush(fetch, BASE)).toBe("off");
    expect(requests).toEqual([]);
  });
});

// R9. A subscription made with an old VAPID key fails every send. Replace it.
describe("stored subscription", () => {
  const OLD_ENDPOINT = "https://fcm.googleapis.com/fcm/send/old";
  const bytes = (...values: number[]) => new Uint8Array(values).buffer;

  it("is reused when its key matches the server key", async () => {
    installPush("granted", "granted", { key: bytes(4, 1, 2), endpoint: OLD_ENDPOINT });
    const { fetch, requests } = api();

    expect(await refreshPush(fetch, BASE)).toBe("on");
    expect(unsubscribe).not.toHaveBeenCalled();
    expect(subscribe).not.toHaveBeenCalled();
    expect(requests[1]!.body).toEqual({ endpoint: OLD_ENDPOINT, keys: SUBSCRIPTION.keys });
  });

  it("is replaced when its key differs from the server key", async () => {
    installPush("granted", "granted", { key: bytes(4, 1, 3), endpoint: OLD_ENDPOINT });
    const { fetch, requests } = api();

    expect(await refreshPush(fetch, BASE)).toBe("on");
    expect(unsubscribe).toHaveBeenCalledOnce();
    expect(subscribe).toHaveBeenCalledOnce();
    expect(subscribe).toHaveBeenCalledWith({
      userVisibleOnly: true,
      applicationServerKey: new Uint8Array([4, 1, 2]),
    });
    expect(requests[1]!.body).toEqual({ endpoint: SUBSCRIPTION.endpoint, keys: SUBSCRIPTION.keys });
  });

  it("is reused when the browser leaves its key out", async () => {
    installPush("granted", "granted", { key: null, endpoint: OLD_ENDPOINT });

    expect(await refreshPush(api().fetch, BASE)).toBe("on");
    expect(unsubscribe).not.toHaveBeenCalled();
    expect(subscribe).not.toHaveBeenCalled();
  });
});

describe("sameKey", () => {
  const key = new Uint8Array([4, 1, 2]);

  it("is true for equal bytes", () => {
    expect(sameKey(new Uint8Array([4, 1, 2]).buffer, key)).toBe(true);
  });

  it("is false when one byte differs", () => {
    expect(sameKey(new Uint8Array([4, 1, 9]).buffer, key)).toBe(false);
  });

  it("is false for a different length", () => {
    expect(sameKey(new Uint8Array([4, 1]).buffer, key)).toBe(false);
  });

  it("is true for a null stored key", () => {
    expect(sameKey(null, key)).toBe(true);
  });
});

// sw.js is plain JavaScript served as is. The test runs the real file against a fake `self`.
describe("sw.js notificationUrl", () => {
  const source = readFileSync(new NodeUrl("../../public/sw.js", import.meta.url), "utf8");
  const fakeSelf = { location: { origin: "https://premove.test" }, addEventListener() {} };
  const notificationUrl = new Function("self", `${source}\nreturn notificationUrl;`)(fakeSelf) as (
    url: unknown,
  ) => string;

  it.each(["/session", "/report?x=1#top"])("keeps the same-site path %s", (url) => {
    expect(notificationUrl(url)).toBe(url);
  });

  it.each([
    "https://evil.example/",
    "//evil.example/",
    "/\\evil.example/",
    "/\t/evil.example/",
    "javascript:alert(1)",
    "session",
    "",
    42,
    undefined,
  ])("opens /session for %j", (url) => {
    expect(notificationUrl(url)).toBe("/session");
  });
});
