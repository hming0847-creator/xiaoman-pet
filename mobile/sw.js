const CACHE = "xiaoman-v2";
const ASSETS = [
  "/",
  "/mobile/css/mobile.css",
  "/mobile/js/app.js",
  "/mobile/js/chat.js",
  "/mobile/js/character.js",
  "/mobile/js/stream.js",
  "/mobile/manifest.json",
  "/mobile/assets/icon-192.png",
  "/mobile/assets/icon-512.png",
];

self.addEventListener("install", e => {
  e.waitUntil(
    caches.open(CACHE).then(c =>
      Promise.allSettled(ASSETS.map(url =>
        c.add(url).catch(() => console.warn("[SW] cache skip:", url))
      )).then(() => self.skipWaiting())
    )
  );
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", e => {
  // HTML 页面：网络优先，离线时用缓存
  if (e.request.mode === "navigate") {
    e.respondWith(
      fetch(e.request).catch(() => caches.match("/"))
    );
    return;
  }
  // JS/CSS/静态资源：缓存优先，后台更新
  e.respondWith(
    caches.match(e.request).then(cached => {
      const fetched = fetch(e.request).then(resp => {
        if (resp && resp.ok) {
          const clone = resp.clone();
          caches.open(CACHE).then(c => c.put(e.request, clone));
        }
        return resp;
      });
      return cached || fetched;
    })
  );
});
