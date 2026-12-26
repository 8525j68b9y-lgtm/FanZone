const CACHE = "fanzone-v1";
const ASSETS = [
    "/",
    "/index.html",
    "/app.js",
    "/style.css",
    "/manifest.json",
    "/icon.svg",
];

self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE).then((cache) => cache.addAll(ASSETS))
    );
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((keys) =>
            Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
        )
    );
    self.clients.claim();
});

self.addEventListener("fetch", (event) => {
    const url = new URL(event.request.url);

    // API и WebSocket не кешируем — данные должны быть свежими
    if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/ws/")) {
        return;
    }

    if (event.request.method !== "GET") {
        return;
    }

    event.respondWith(
        caches.match(event.request).then((cached) => {
            const network = fetch(event.request)
                .then((res) => {
                    if (res && res.ok) {
                        const clone = res.clone();
                        caches.open(CACHE).then((cache) => cache.put(event.request, clone));
                    }
                    return res;
                })
                .catch(() => cached);

            return cached || network;
        })
    );
});