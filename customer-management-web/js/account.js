// Account Page JavaScript

document.addEventListener('DOMContentLoaded', () => {
    initAccountPage();
});

// Initialize account page
async function initAccountPage() {
    // Check if user is logged in
    if (!Auth.isLoggedIn()) {
        window.location.href = 'index.html';
        showToast('Vui lòng đăng nhập để tiếp tục!', 'warning');
        return;
    }

    // Verify token
    const isValid = await Auth.verifyToken();
    if (!isValid) {
        window.location.href = 'index.html';
        showToast('Phiên đăng nhập đã hết hạn!', 'warning');
        return;
    }

    // Load user profile
    await loadProfile();

    // Setup forms
    setupProfileForm();
    setupPasswordForm();
    loadMarketingPreferences();
    loadAccountOrderCount();

    // Check URL hash for tab
    const hash = window.location.hash.replace('#', '');
    if (hash && ['profile', 'orders', 'privacy', 'settings'].includes(hash)) {
        const tab = document.querySelector(`[onclick*="switchTab('${hash}'"]`);
        if (tab) switchTab(hash, tab);
    }

    // Update UI
    updateAuthUI();
}

// Load user profile
async function loadProfile() {
    const result = await Auth.getProfile();
    
    if (result.success) {
        const user = result.data;
        
        // Update sidebar
        document.getElementById('accountUserName').textContent = user.name;
        document.getElementById('accountUsername').textContent = `@${user.username} • Mã CRM #${user.id}`;
        
        // Update profile form
        document.getElementById('profileName').value = user.name || '';
        document.getElementById('profileUsername').value = user.username || '';
        document.getElementById('profileEmail').value = user.email || '';
        document.getElementById('profilePhone').value = user.phone || '';
        document.getElementById('profileAddress').value = user.address || '';
    } else {
        showToast('Không thể tải thông tin tài khoản!', 'error');
    }
}

// Load orders
async function loadOrders() {
    const container = document.getElementById('ordersList');
    if (!container) return;

    container.innerHTML = `
        <div class="loading">
            ${UI_ICONS.spinner}
            <p>Đang tải đơn hàng...</p>
        </div>
    `;

    const result = await Auth.getMyOrders();
    
    if (result.success) {
        const orders = result.data;
        
        if (orders.length === 0) {
            container.innerHTML = `
                <div class="empty-state">
                    ${UI_ICONS.bag}
                    <h3>Chưa có đơn hàng nào</h3>
                    <p>Hãy khám phá các giải pháp phần mềm và đặt hàng ngay.</p>
                    <a href="products.html" class="btn btn-primary">
                        ${UI_ICONS.cartPlus}
                        <span>Khám phá sản phẩm</span>
                    </a>
                </div>
            `;
            return;
        }

        container.innerHTML = orders.map(order => `
            <div class="order-item">
                <div class="order-header">
                    <div class="order-info">
                        <h4>${escapeHtml(order.name)}</h4>
                        <span class="order-date">
                            ${UI_ICONS.calendar}
                            ${escapeHtml(formatDate(order.date_order))}
                        </span>
                    </div>
                    <span class="order-status ${escapeHtml(getStatusClass(order.state))}">
                        ${escapeHtml(getStatusText(order.state))}
                    </span>
                </div>
                <div class="order-products">
                    ${(order.products || []).map(p => `
                        <div class="order-product">
                            <span class="product-name">${escapeHtml(p.name)}${p.quantity > 1 ? ` (x${Number(p.quantity)})` : ''}</span>
                            <span class="product-price">${formatPrice(p.subtotal || p.price)}</span>
                        </div>
                    `).join('')}
                </div>
                <div class="order-footer">
                    <div class="order-delivery" ${order.delivery_date ? '' : 'style="visibility:hidden"'}>
                        ${UI_ICONS.truck}
                        Dự kiến giao: ${order.delivery_date ? escapeHtml(formatDate(order.delivery_date)) : 'N/A'}
                    </div>
                    <div class="order-total">
                        Tổng: <strong>${formatPrice(order.total_amount)}</strong>
                    </div>
                </div>
            </div>
        `).join('');
    } else {
        container.innerHTML = `
            <div class="error-state">
                ${UI_ICONS.alertCircle}
                <p>Không thể tải đơn hàng. Vui lòng thử lại sau.</p>
            </div>
        `;
    }
}

// Setup profile form
function setupProfileForm() {
    const form = document.getElementById('profileForm');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const submitBtn = form.querySelector('button[type="submit"]');
        submitBtn.disabled = true;
        submitBtn.innerHTML = `${UI_ICONS.spinner} Đang lưu...`;

        const data = {
            name: document.getElementById('profileName').value.trim(),
            email: document.getElementById('profileEmail').value.trim(),
            phone: document.getElementById('profilePhone').value.trim(),
            address: document.getElementById('profileAddress').value.trim()
        };

        const result = await Auth.updateProfile(data);

        submitBtn.disabled = false;
        submitBtn.innerHTML = `${UI_ICONS.save} Lưu thay đổi`;

        if (result.success) {
            showToast('Cập nhật thông tin thành công!', 'success');
            document.getElementById('accountUserName').textContent = data.name;
            updateAuthUI();
        } else {
            showToast(result.error || 'Có lỗi xảy ra!', 'error');
        }
    });
}

// Setup password form
function setupPasswordForm() {
    const form = document.getElementById('passwordForm');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const currentPassword = document.getElementById('currentPassword').value;
        const newPassword = document.getElementById('newPassword').value;
        const confirmPassword = document.getElementById('confirmNewPassword').value;

        if (newPassword !== confirmPassword) {
            showToast('Mật khẩu xác nhận không khớp!', 'error');
            return;
        }

        if (newPassword.length < 6) {
            showToast('Mật khẩu mới phải có ít nhất 6 ký tự!', 'error');
            return;
        }

        const submitBtn = form.querySelector('button[type="submit"]');
        submitBtn.disabled = true;
        submitBtn.innerHTML = `${UI_ICONS.spinner} <span>Đang xử lý...</span>`;

        const result = await Auth.changePassword(currentPassword, newPassword);

        submitBtn.disabled = false;
        submitBtn.innerHTML = `${UI_ICONS.lock} <span>Đổi mật khẩu</span>`;

        if (result.success) {
            showToast('Đổi mật khẩu thành công! Vui lòng đăng nhập lại.', 'success');
            form.reset();
            
            // Logout and redirect after 2 seconds
            setTimeout(() => {
                Auth.logout();
                window.location.href = 'index.html';
            }, 2000);
        } else {
            showToast(result.error || 'Có lỗi xảy ra!', 'error');
        }
    });
}

// Switch tab
function switchTab(tabName, element) {
    // Update nav items
    document.querySelectorAll('.account-nav-item').forEach(item => {
        item.classList.remove('active');
    });
    if (element) element.classList.add('active');

    // Update tabs
    document.querySelectorAll('.account-tab').forEach(tab => {
        tab.classList.remove('active');
    });

    const targetTab = document.getElementById(tabName + 'Tab');
    if (targetTab) {
        targetTab.classList.add('active');
    }

    // Load tab data when switching
    if (tabName === 'orders') {
        loadOrders();
    } else if (tabName === 'privacy') {
        loadMarketingPreferences();
    }

    // Update URL hash
    window.history.replaceState(null, null, '#' + tabName);
}

// Toggle password visibility
function togglePasswordVisibility(inputId) {
    const input = document.getElementById(inputId);
    if (!input) return;
    const btn = input.parentElement.querySelector('.toggle-password');
    if (input.type === 'password') {
        input.type = 'text';
        if (btn) btn.innerHTML = UI_ICONS.eyeOff;
    } else {
        input.type = 'password';
        if (btn) btn.innerHTML = UI_ICONS.eye;
    }
}

// Handle logout
function handleLogout() {
    Auth.logout();
    window.location.href = 'index.html';
}

// Helper functions
function formatDate(dateString) {
    if (!dateString) return 'N/A';
    const date = new Date(dateString);
    return date.toLocaleDateString('vi-VN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit'
    });
}

function formatPrice(price) {
    return new Intl.NumberFormat('vi-VN', {
        style: 'currency',
        currency: 'VND'
    }).format(price);
}

function getStatusClass(state) {
    const classes = {
        'draft': 'status-draft',
        'confirmed': 'status-confirmed',
        'shipping': 'status-shipping',
        'done': 'status-done',
        'cancel': 'status-cancelled'
    };
    return classes[state] || 'status-default';
}

function getStatusText(state) {
    const texts = {
        'draft': 'Chờ xác nhận',
        'confirmed': 'Đã xác nhận',
        'shipping': 'Đang giao',
        'done': 'Hoàn thành',
        'cancel': 'Đã hủy'
    };
    return texts[state] || state;
}

// Unified Marketing Hub — Quản lý 5 Kênh Thông Báo, Giờ Yên Lặng & Quyền Riêng Tư (Luật 91/2025)
function updateAccountSummaryTiles() {
    const chEl = document.getElementById('accSumChannels');
    const qEl = document.getElementById('accSumQuiet');
    const ids = ['prefEmailConsent', 'prefSmsConsent', 'prefTelegramEnabled', 'prefWebPushEnabled', 'prefInAppEnabled'];
    if (chEl) {
        const dnc = document.getElementById('prefDnc');
        const active = ids.filter((id) => Boolean(document.getElementById(id)?.checked)).length;
        chEl.textContent = dnc && dnc.checked ? 'Đang bật DNC' : `${active} / 5 kênh`;
    }
    if (qEl) {
        const qs = document.getElementById('prefQuietStart')?.value || '22:00';
        const qe = document.getElementById('prefQuietEnd')?.value || '07:00';
        qEl.textContent = `${qs} – ${qe}`;
    }
}

async function loadAccountOrderCount() {
    const el = document.getElementById('accSumOrders');
    if (!el) return;
    try {
        const result = await Auth.getMyOrders();
        if (result && result.success && Array.isArray(result.data)) {
            el.textContent = `${result.data.length} đơn`;
        }
    } catch (e) {}
}

async function loadMarketingPreferences() {
    const em = document.getElementById('prefEmailConsent');
    const sm = document.getElementById('prefSmsConsent');
    const tg = document.getElementById('prefTelegramEnabled');
    const tgId = document.getElementById('prefTelegramChatId');
    const wp = document.getElementById('prefWebPushEnabled');
    const inapp = document.getElementById('prefInAppEnabled');
    const qs = document.getElementById('prefQuietStart');
    const qe = document.getElementById('prefQuietEnd');
    const dnc = document.getElementById('prefDnc');
    const warnBox = document.getElementById('prefWarningsBox');
    if (!em || !sm) return;
    try {
        const token = Auth.getToken();
        const resp = await fetch('/api/auth/marketing-preferences', {
            headers: token ? { 'Authorization': 'Bearer ' + token } : {}
        });
        const res = await resp.json();
        if (res && res.success && res.data) {
            const d = res.data;
            em.checked = Boolean(d.email_consent);
            sm.checked = Boolean(d.sms_consent);
            if (tg) tg.checked = Boolean(d.telegram_consent ?? d.telegram_enabled);
            if (tgId) tgId.value = d.telegram_chat_id || '';
            if (wp) wp.checked = (d.web_push_consent ?? d.web_push_enabled) !== false;
            if (inapp) inapp.checked = (d.in_app_consent ?? d.in_app_enabled) !== false;
            if (qs) qs.value = d.quiet_hours_start || '22:00';
            if (qe) qe.value = d.quiet_hours_end || '07:00';
            if (dnc) dnc.checked = Boolean(d.dnc);
            updateAccountSummaryTiles();
            if (warnBox) {
                const ws = res.warnings || d.warnings || [];
                if (ws.length) {
                    warnBox.style.display = 'block';
                    warnBox.textContent = ws.join(' ');
                } else {
                    warnBox.style.display = 'none';
                }
            }
        }
    } catch (e) {}
}

async function saveMarketingPreferences() {
    const em = document.getElementById('prefEmailConsent');
    const sm = document.getElementById('prefSmsConsent');
    const tg = document.getElementById('prefTelegramEnabled');
    const tgId = document.getElementById('prefTelegramChatId');
    const wp = document.getElementById('prefWebPushEnabled');
    const inapp = document.getElementById('prefInAppEnabled');
    const qs = document.getElementById('prefQuietStart');
    const qe = document.getElementById('prefQuietEnd');
    const dnc = document.getElementById('prefDnc');
    const warnBox = document.getElementById('prefWarningsBox');
    if (!em || !sm) return;
    try {
        const token = Auth.getToken();
        const resp = await fetch('/api/auth/marketing-preferences', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                ...(token ? { 'Authorization': 'Bearer ' + token } : {})
            },
            body: JSON.stringify({
                email_consent: Boolean(em.checked),
                sms_consent: Boolean(sm.checked),
                telegram_consent: Boolean(tg && tg.checked),
                telegram_chat_id: tgId ? tgId.value.trim() : '',
                web_push_consent: Boolean(!wp || wp.checked),
                in_app_consent: Boolean(!inapp || inapp.checked),
                quiet_hours_start: qs ? qs.value : '22:00',
                quiet_hours_end: qe ? qe.value : '07:00',
                dnc: Boolean(dnc && dnc.checked)
            })
        });
        const res = await resp.json();
        if (res && res.success) {
            if (dnc && res.data && typeof res.data.dnc === 'boolean') {
                dnc.checked = res.data.dnc;
            }
            if (warnBox) {
                const ws = res.warnings || (res.data && res.data.warnings) || [];
                if (ws.length) {
                    warnBox.style.display = 'block';
                    warnBox.textContent = ws.join(' ');
                } else {
                    warnBox.style.display = 'none';
                }
            }
            showToast('Đã đồng bộ tùy chọn 5 kênh & quyền riêng tư lên hệ thống ERP!', 'success');
            updateAccountSummaryTiles();
        } else {
            showToast(res?.error || 'Không thể lưu tùy chọn', 'error');
        }
    } catch (e) {
        showToast('Lỗi kết nối khi lưu quyền riêng tư!', 'error');
    }
}

function _urlBase64ToUint8Array(base64String) {
    const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);
    for (let i = 0; i < rawData.length; ++i) outputArray[i] = rawData.charCodeAt(i);
    return outputArray;
}

async function enableWebPushNotifications() {
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
        showToast('Trình duyệt hiện tại không hỗ trợ Web Push.', 'warning');
        return;
    }
    const btn = document.getElementById('btnSubscribeWebPush');
    if (btn) { btn.disabled = true; btn.textContent = 'Đang kết nối...'; }
    try {
        const perm = await Notification.requestPermission();
        if (perm !== 'granted') {
            showToast('Bạn đã từ chối quyền thông báo trên trình duyệt.', 'warning');
            return;
        }
        const keyResp = await fetch('/api/auth/webpush/public-key');
        const keyData = await keyResp.json();
        const pubKey = (keyData && keyData.data && keyData.data.public_key) || (keyData && keyData.public_key) || '';
        if (!keyData || !keyData.success || !pubKey) {
            showToast(keyData?.error || 'Hệ thống chưa cấu hình khóa Web Push VAPID.', 'warning');
            return;
        }
        const reg = await navigator.serviceWorker.register('/sw.js');
        await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: _urlBase64ToUint8Array(pubKey)
        });
        const subJson = sub.toJSON();
        const token = Auth.getToken();
        const saveResp = await fetch('/api/auth/webpush/subscribe', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                ...(token ? { 'Authorization': 'Bearer ' + token } : {})
            },
            body: JSON.stringify(subJson)
        });
        const saveData = await saveResp.json();
        if (saveData && saveData.success) {
            const wp = document.getElementById('prefWebPushEnabled');
            if (wp) wp.checked = true;
            updateAccountSummaryTiles();
            showToast('Đã đăng ký nhận thông báo Web Push cho thiết bị này!', 'success');
        } else {
            showToast(saveData?.error || 'Không thể lưu đăng ký Web Push.', 'error');
        }
    } catch (err) {
        console.error('Web Push subscribe error:', err);
        showToast('Đăng ký Web Push thất bại: ' + (err.message || err), 'error');
    } finally {
        if (btn) { btn.disabled = false; btn.textContent = 'Đăng ký thiết bị này'; }
    }
}

window.saveMarketingPreferences = saveMarketingPreferences;
window.enableWebPushNotifications = enableWebPushNotifications;
