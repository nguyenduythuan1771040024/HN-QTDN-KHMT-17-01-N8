/* DaiNam Tech ERP — W3C Web Push Service Worker */
self.addEventListener('push', function (event) {
    let data = {
        title: 'DaiNam Tech — Giải pháp Doanh nghiệp',
        body: 'Bạn có một thông báo mới từ hệ sinh thái DaiNam Tech ERP.',
        url: '/account.html#privacy'
    };
    if (event.data) {
        try {
            const parsed = event.data.json();
            const nestedUrl = parsed && parsed.data && parsed.data.url;
            data = Object.assign(data, parsed, {
                url: nestedUrl || (parsed && parsed.url) || data.url
            });
        } catch (e) {
            data.body = event.data.text() || data.body;
        }
    }
    const options = {
        body: data.body || '',
        tag: data.tag || 'dainam-erp-notif',
        data: { url: data.url || '/account.html#privacy' },
        actions: data.actions || [{ action: 'open', title: 'Xem chi tiết' }],
        requireInteraction: false
    };
    event.waitUntil(self.registration.showNotification(data.title || 'DaiNam Tech — Giải pháp Doanh nghiệp', options));
});

self.addEventListener('notificationclick', function (event) {
    event.notification.close();
    const targetUrl = (event.notification.data && event.notification.data.url) || '/';
    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (clientList) {
            for (const client of clientList) {
                if (client.url.includes(targetUrl) && 'focus' in client) {
                    return client.focus();
                }
            }
            if (clients.openWindow) {
                return clients.openWindow(targetUrl);
            }
        })
    );
});
