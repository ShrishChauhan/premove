import { readFileSync } from "node:fs";
// jsdom replaces the global URL. readFileSync needs the Node one for a file URL.
import { URL as NodeUrl } from "node:url";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { enablePush, pushSupport, refreshPush } from "@/lib/push/push";

const BASE = "http://api.test";
const KEY = "BAEC"; // base64url of bytes 4, 1, 2.
const SUBSCRIPTION = {
  endpoint: "https://fcm.googleapis.com/fcm/send/abc",
  expirationTime: null,
  keys: { p256dh: "BKeyOne", auth: "authOne" },
};

// A fake fetch: GET /push/key answers `keyStatus`, PUT /push/subscription answers `putStatus`.
function api(keyStatus = 200, putStatus = 204) {
  const requests: { method: string; url: string; body: unknown }[] = [];
  const fetch = async (input: Request) => {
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

// Installs the browser push APIs that jsdom lacks.
function installPush(permission: NotificationPermission, answer = permission) {
  subscribe = vi.fn(async () => ({ toJSON: () => SUBSCRIPTION }));
  const pushManager = { getSubscription: async () => null, subscribe };
  register = vi.fn(async () => ({ pushManager }));
  requestPermission = vi.fn(async () => answer);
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

  it("returns denied and sends no PUT when the user blocks notifications", async () => {
    installPush("default", "denied");
    const { fetch, requests } = api();

    expect(await enablePush(fetch, BASE)).toBe("denied");
    expect(requests.map((r) => r.method)).toEqual(["GET"]);
    expect(subscribe).not.toHaveBeenCalled();
  });

  it("returns dismissed when the user closes the browser prompt", async () => {
    installPush("default", "default");

    expect(await enablePush(api().fetch, BASE)).toBe("dismissed");
    expect(subscribe).not.toHaveBeenCalled();
  });

  it("returns off and asks nothing when the server has no keys", async () => {
    expect(await enablePush(api(404).fetch, BASE)).toBe("off");
    expect(requestPermission).not.toHaveBeenCalled();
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
