// Premove service worker: shows the daily reminder push. No caching, no fetch handler.
// Served with no-cache headers (next.config.ts), so a new version reaches users at once.

const DEFAULT_URL = "/session";

// Returns `url` when it is a path on this site. Anything else opens the session page.
// A push payload is data from the server, so a bad url must never open another site.
function notificationUrl(url) {
  if (typeof url !== "string" || !url.startsWith("/") || url.startsWith("//")) {
    return DEFAULT_URL;
  }
  // The URL parser reads a backslash as a slash and drops tabs. Such a path can name
  // another host, so resolve it and compare origins.
  try {
    const resolved = new URL(url, self.location.origin);
    return resolved.origin === self.location.origin ? url : DEFAULT_URL;
  } catch {
    return DEFAULT_URL;
  }
}

self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch {
    payload = {};
  }
  const title = typeof payload.title === "string" ? payload.title : "Premove";
  const body = typeof payload.body === "string" ? payload.body : "";
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      data: { url: notificationUrl(payload.url) },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = notificationUrl(event.notification.data && event.notification.data.url);
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((tabs) => {
      const target = new URL(url, self.location.origin).href;
      const open = tabs.find((tab) => tab.url === target);
      return open ? open.focus() : self.clients.openWindow(url);
    }),
  );
});
