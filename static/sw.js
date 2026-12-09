// Hält die App-Hülle offline verfügbar. Daten liegen in localStorage, Aktionen in der Warteschlange.
const C = 'minol-shell-v1', SHELL = ['/mobil', '/static/mobile.js', '/static/style.css', '/static/manifest.webmanifest', '/static/icon.svg'];
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.pathname.startsWith('/api')) return;
  e.respondWith(fetch(e.request).then(r => { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); return r; })
    .catch(() => caches.match(e.request).then(r => r || caches.match('/mobil'))));
});
