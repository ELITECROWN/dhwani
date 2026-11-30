const CACHE_NAME = "dhwani-shell-v4";
const APP_ASSETS = [
  "/",
  "/manifest.json",
  "/static/css/styles.css",
  "/static/js/app.js",
  "/static/js/i18n.js",
  "/static/js/audioQueue.js",
  "/static/js/guidanceClient.js",
  "/static/js/sceneBuilders.js",
  "/static/js/simulator.js",
  "/static/js/liveCamera.js",
  "/static/js/voiceInput.js",
  "/static/vendor/three/three.module.js",
  "/static/vendor/three/three.core.js"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET" || event.request.url.includes("/api/")) {
    return;
  }
  event.respondWith(
    caches.match(event.request).then(
      (cached) => cached || fetch(event.request)
    )
  );
});
