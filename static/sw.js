const CACHE_NAME = 'ozify-static-v23';
const ASSETS = [
    '/static/manifest.json',
    '/static/css/bootstrap.min.css',
    '/static/css/bootstrap-icon/bootstrap-icons.css',
    '/static/css/bootstrap-icon/fonts/bootstrap-icons.woff',
    '/static/css/bootstrap-icon/fonts/bootstrap-icons.woff2',
    '/static/css/main.css',
    '/static/js/bootstrap.bundle.min.js',
    '/static/js/script.js',
    '/static/icons/icon-192.png',
    '/static/icons/icon-512.png'
];

// File patterns yang jarang berubah (vendor, fonts, icons) - gunakan Cache First
const CACHE_FIRST_PATTERNS = [
    '/static/css/bootstrap',
    '/static/js/bootstrap',
    '/static/icons/',
    '/static/css/remixicon',
    '.woff', '.woff2', '.ttf'
];

// Cek apakah URL harus menggunakan Cache First
function shouldCacheFirst(url) {
    return CACHE_FIRST_PATTERNS.some(pattern => url.includes(pattern));
}

self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(cache => cache.addAll(ASSETS))
            .then(() => self.skipWaiting())
    );
});

self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(keys => Promise.all(
            keys.map(key => {
                if (key !== CACHE_NAME) {
                    return caches.delete(key);
                }
            })
        )).then(() => self.clients.claim())
    );
});

self.addEventListener('fetch', event => {
    // Only cache GET requests
    if (event.request.method !== 'GET') return;

    const url = new URL(event.request.url);

    // Hanya handle request ke /static/
    if (url.pathname.startsWith('/static/')) {

        // Cache First untuk vendor assets (bootstrap, fonts, icons)
        if (shouldCacheFirst(url.pathname)) {
            event.respondWith(
                caches.match(event.request).then(response => {
                    return response || fetch(event.request).then(networkResponse => {
                        if (!networkResponse || networkResponse.status !== 200 || networkResponse.type !== 'basic') {
                            return networkResponse;
                        }
                        return caches.open(CACHE_NAME).then(cache => {
                            cache.put(event.request, networkResponse.clone());
                            return networkResponse;
                        });
                    });
                })
            );
        }
        // Network First untuk file JS/CSS yang sering berubah (main.css, notif.js, dll)
        else {
            event.respondWith(
                fetch(event.request)
                    .then(networkResponse => {
                        // Cache response terbaru untuk offline fallback
                        if (networkResponse && networkResponse.status === 200 && networkResponse.type === 'basic') {
                            const responseClone = networkResponse.clone();
                            caches.open(CACHE_NAME).then(cache => {
                                cache.put(event.request, responseClone);
                            });
                        }
                        return networkResponse;
                    })
                    .catch(() => {
                        // Fallback ke cache jika offline
                        return caches.match(event.request);
                    })
            );
        }
    }
});

self.addEventListener('push', function (event) {
    if (event.data) {
        const data = event.data.json();
        const options = {
            body: data.body,
            icon: data.icon || '/static/icons/icon-192.png',
            badge: '/static/icons/icon-96.png',
            vibrate: [100, 50, 100],
            data: {
                dateOfArrival: Date.now(),
                primaryKey: '2',
                url: data.url
            }
        };
        event.waitUntil(
            self.registration.showNotification(data.title, options)
        );
    }
});

self.addEventListener('notificationclick', function (event) {
    event.notification.close();
    event.waitUntil(
        clients.openWindow(event.notification.data.url)
    );
});
