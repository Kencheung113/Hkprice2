const CACHE_NAME = 'hk-price-watch-v1';
const ASSETS = ['/', '/manifest.json', '/static/icon.svg'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', event => {
  if (event.request.url.includes('/api/')) {
    return; // Always fetch live API data from network
  }
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
