/* DaiNam Tech ERP — 1st-Party Web Telemetry Tracker (Law 91/2025/QH15 Privacy-Safe)
 * - Generates anonymous visitor_id (localStorage) & 30-min session_id.
 * - Preserves UTM + fbclid / gclid / _fbc / _fbp for 30 days.
 * - Sends non-blocking events via navigator.sendBeacon to /mkt/t/event.
 */
(function () {
    const VISITOR_KEY = 'dainam_visitor_id';
    const SESSION_KEY = 'dainam_session';
    const ATTR_KEY = 'dainam_utm_attribution';
    const SESSION_TTL_MS = 30 * 60 * 1000;

    function _randId(prefix) {
        return prefix + '_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 10);
    }

    function _getCookie(name) {
        const m = document.cookie.match(new RegExp('(?:^|; )' + name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '=([^;]*)'));
        return m ? decodeURIComponent(m[1]) : '';
    }

    function getVisitorId() {
        try {
            let vid = localStorage.getItem(VISITOR_KEY);
            if (!vid) {
                vid = _randId('v');
                localStorage.setItem(VISITOR_KEY, vid);
            }
            return vid;
        } catch (e) {
            return _randId('v');
        }
    }

    function getSessionId() {
        try {
            const now = Date.now();
            const raw = localStorage.getItem(SESSION_KEY);
            if (raw) {
                const parsed = JSON.parse(raw);
                if (parsed.id && (now - (parsed.ts || 0)) < SESSION_TTL_MS) {
                    parsed.ts = now;
                    localStorage.setItem(SESSION_KEY, JSON.stringify(parsed));
                    return parsed.id;
                }
            }
            const sid = _randId('s');
            localStorage.setItem(SESSION_KEY, JSON.stringify({ id: sid, ts: now }));
            return sid;
        } catch (e) {
            return _randId('s');
        }
    }

    function captureClickIdsAndUtm() {
        try {
            const params = new URLSearchParams(window.location.search);
            const fbclid = params.get('fbclid') || '';
            const gclid = params.get('gclid') || '';
            const utmSource = params.get('utm_source') || '';
            const utmMedium = params.get('utm_medium') || '';
            const utmCampaign = params.get('utm_campaign') || '';
            const fbc = _getCookie('_fbc') || (fbclid ? ('fb.1.' + Date.now() + '.' + fbclid) : '');
            const fbp = _getCookie('_fbp') || '';

            if (utmSource || utmMedium || utmCampaign || fbclid || gclid) {
                const existing = JSON.parse(localStorage.getItem(ATTR_KEY) || '{}');
                localStorage.setItem(ATTR_KEY, JSON.stringify({
                    utm_source: utmSource || existing.utm_source || (fbclid ? 'facebook' : (gclid ? 'google' : '')),
                    utm_medium: utmMedium || existing.utm_medium || (fbclid ? 'paid_social' : (gclid ? 'cpc' : '')),
                    utm_campaign: utmCampaign || existing.utm_campaign || '',
                    fbclid: fbclid || existing.fbclid || '',
                    gclid: gclid || existing.gclid || '',
                    fbc: fbc || existing.fbc || '',
                    fbp: fbp || existing.fbp || '',
                    mkt_tk: params.get('mkt_tk') || existing.mkt_tk || '',
                    captured_at: Date.now()
                }));
            }
        } catch (e) {}
    }

    function getIdentity() {
        let attr = {};
        try {
            const raw = localStorage.getItem(ATTR_KEY);
            if (raw) {
                const parsed = JSON.parse(raw);
                if (Date.now() - (parsed.captured_at || 0) <= 30 * 86400 * 1000) {
                    attr = parsed;
                }
            }
        } catch (e) {}
        return {
            visitor_id: getVisitorId(),
            session_id: getSessionId(),
            utm_source: attr.utm_source || '',
            utm_medium: attr.utm_medium || '',
            utm_campaign: attr.utm_campaign || '',
            fbclid: attr.fbclid || '',
            gclid: attr.gclid || '',
            fbc: attr.fbc || _getCookie('_fbc') || '',
            fbp: attr.fbp || _getCookie('_fbp') || ''
        };
    }

    function track(eventType, extra = {}) {
        try {
            const idInfo = getIdentity();
            const payload = Object.assign({
                event_id: _randId('ev'),
                event_type: eventType,
                page_path: window.location.pathname || '/',
                referrer: document.referrer || '',
                device_type: window.innerWidth <= 768 ? 'mobile' : (window.innerWidth <= 1024 ? 'tablet' : 'desktop')
            }, idInfo, extra || {});

            const body = JSON.stringify(payload);
            const url = '/mkt/t/event';
            if (navigator.sendBeacon) {
                const blob = new Blob([body], { type: 'text/plain;charset=UTF-8' });
                navigator.sendBeacon(url, blob);
            } else {
                fetch(url, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: body,
                    keepalive: true
                }).catch(() => {});
            }
        } catch (e) {}
    }

    captureClickIdsAndUtm();
    window.MktTracker = { track, getIdentity, getVisitorId };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => track('page_view'));
    } else {
        track('page_view');
    }
})();
