const CACHE = "panel-meteo-v26";
const SHELL = ["./dashboard.html", "./manifest.json", "./icons/icon.svg", "./vendor/leaflet.js", "./vendor/leaflet.css", "./app.js"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // Solo interceptar mismo origen; APIs externas y tiles van directo a la red
  if (url.origin !== self.location.origin) return;

  // Network-first: siempre intenta traer de disco/red; caché solo si estás offline
  e.respondWith(
    fetch(req)
      .then(res => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(req, copy));
        }
        return res;
      })
      .catch(() =>
        caches.match(req).then(hit =>
          hit || new Response(JSON.stringify({ error: "offline" }), {
            status: 503,
            headers: { "Content-Type": "application/json" }
          })
        )
      )
  );
});
