// Hält die Servicepartner-App offline verfügbar, im Servermodus und auf GitHub Pages.
// Servermodus: /sw.js, Dateien unter /static/. Pages: .../static/sw.js. Die Engine (Pyodide, app/*.py)
// wird beim ersten Laden mit Netz zwischengespeichert; danach startet die App auch ohne Netz.
const C = 'minol-shell-v7';
const DIR = self.location.pathname.replace(/[^/]*$/, '');
const BASE = DIR.endsWith('/static/') ? DIR : DIR + 'static/';
const SHELL = ['mobile.html', 'i18n.js', 'mobile.js', 'engine.js', 'style.css', 'manifest.webmanifest', 'icon.svg', 'logo.svg'].map(p => BASE + p);
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || (u.origin === self.location.origin && u.pathname.startsWith('/api'))) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); } return r; })
    .catch(() => caches.match(e.request, {ignoreSearch: u.origin === self.location.origin && u.pathname.endsWith('.html')})
      .then(r => r || (e.request.mode === 'navigate' ? caches.match(BASE + 'mobile.html') : Response.error()))));
});
