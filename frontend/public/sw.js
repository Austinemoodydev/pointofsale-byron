const VERSION = "dukaos-pwa-__BUILD_VERSION__";
const STATIC_CACHE = `${VERSION}-static`;
const RUNTIME_CACHE = `${VERSION}-runtime`;
const OFFLINE_URL = "/offline.html";
const PRECACHE = [
  "/",
  OFFLINE_URL,
  "/offline.css",
  "/offline.js",
  "/print-reports.css",
  "/print-on-load.js",
  "/manifest.webmanifest",
  "/fonts/inter-latin.woff2",
  "/fonts/inter-latin-ext.woff2",
  "/icons/dukaos-192.png",
  "/icons/dukaos-512.png",
  "/icons/dukaos-maskable-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => cache.addAll(PRECACHE)),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith("dukaos-pwa-") && ![STATIC_CACHE, RUNTIME_CACHE].includes(key))
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("message", (event) => {
  if (event.data?.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

self.addEventListener("fetch", (event) => {
  const request = event.request;

  if (request.method !== "GET") return;

  const url = new URL(request.url);

  if (url.origin !== self.location.origin || url.pathname.startsWith("/api/")) {
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      (async () => {
        const cache = await caches.open(RUNTIME_CACHE);
        try {
          const response = await fetch(request);
          if (response.ok && response.type === "basic") {
            if (url.pathname === "/") {
              await cache.put(new URL("/__dukaos_app_shell__", self.location.origin), response.clone());
            } else if (url.pathname === "/pos" || url.pathname === "/pos/") {
              await cache.put(new URL("/__dukaos_last_pos__", self.location.origin), response.clone());
            }
          }
          return response;
        } catch {
          if (url.pathname === "/pos" || url.pathname === "/pos/") {
            const lastPos = await cache.match(new URL("/__dukaos_last_pos__", self.location.origin));
            if (lastPos) return lastPos;
          }
          const shell = await cache.match(new URL("/__dukaos_app_shell__", self.location.origin));
          return shell || (await caches.match(OFFLINE_URL)) || Response.error();
        }
      })(),
    );
    return;
  }

  const cacheableDestination = ["style", "script", "font", "image"].includes(
    request.destination,
  );

  if (!cacheableDestination) return;

  event.respondWith(
    caches.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response.ok && response.type === "basic") {
            const copy = response.clone();
            caches.open(RUNTIME_CACHE).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(() => cached || Response.error());

      return cached || network;
    }),
  );
});
