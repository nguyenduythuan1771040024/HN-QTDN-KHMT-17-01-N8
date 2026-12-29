// Authentication Service
class AuthService {
    constructor() {
        this.baseUrl = CONFIG.API_BASE_URL;
        this.tokenKey = 'customer_token';
        this.userKey = 'customer_user';
    }

    // Get stored token
    getToken() {
        return localStorage.getItem(this.tokenKey);
    }

    // Get stored user
    getUser() {
        const user = localStorage.getItem(this.userKey);
        return user ? JSON.parse(user) : null;
    }

    // Check if user is logged in
    isLoggedIn() {
        return !!this.getToken();
    }

    // Save auth data
    saveAuth(token, user) {
        localStorage.setItem(this.tokenKey, token);
        localStorage.setItem(this.userKey, JSON.stringify(user));
    }

    // Clear auth data
    clearAuth() {
        localStorage.removeItem(this.tokenKey);
        localStorage.removeItem(this.userKey);
    }

    // API request for REST/JSON endpoints
    async authRequest(endpoint, data = null) {
        const headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        };

        const token = this.getToken();
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const response = await fetch(this.baseUrl + endpoint, {
            method: 'POST',
            headers,
            body: JSON.stringify(data || {})
        });

        const result = await response.json().catch(() => ({}));
        if (result.error && typeof result.error === 'object') {
            return {
                success: false,
                error: result.error.data?.message || result.error.message || 'Có lỗi xảy ra'
            };
        }
        const payload = result.result !== undefined ? result.result : result;
        if (!response.ok && payload.success !== false) {
            return { success: false, error: payload.error || `HTTP ${response.status}` };
        }
        return payload;
    }

    // Register new customer
    async register(userData) {
        try {
            const result = await this.authRequest('/api/auth/register', userData);
            
            if (result.success) {
                this.saveAuth(result.data.token, result.data.customer);
            }
            
            return result;
        } catch (error) {
            console.error('Register error:', error);
            return { success: false, error: error.message };
        }
    }

    // Login
    async login(username, password) {
        try {
            const trackerId = (window.MktTracker && window.MktTracker.getIdentity) ? window.MktTracker.getIdentity() : {};
            const result = await this.authRequest('/api/auth/login', {
                username,
                password,
                visitor_id: trackerId.visitor_id || ''
            });
            
            if (result.success) {
                this.saveAuth(result.data.token, result.data.customer);
            }
            
            return result;
        } catch (error) {
            console.error('Login error:', error);
            return { success: false, error: error.message };
        }
    }

    // Logout
    logout() {
        this.clearAuth();
    }

    // Get profile
    async getProfile() {
        try {
            return await this.authRequest('/api/auth/me', {});
        } catch (error) {
            console.error('Get profile error:', error);
            return { success: false, error: error.message };
        }
    }

    // Update profile
    async updateProfile(data) {
        try {
            const result = await this.authRequest('/api/auth/update-profile', data);
            
            if (result.success) {
                // Update stored user data
                const currentUser = this.getUser();
                const updatedUser = { ...currentUser, ...result.data };
                localStorage.setItem(this.userKey, JSON.stringify(updatedUser));
            }
            
            return result;
        } catch (error) {
            console.error('Update profile error:', error);
            return { success: false, error: error.message };
        }
    }

    // Change password
    async changePassword(oldPassword, newPassword) {
        try {
            return await this.authRequest('/api/auth/change-password', {
                old_password: oldPassword,
                new_password: newPassword
            });
        } catch (error) {
            console.error('Change password error:', error);
            return { success: false, error: error.message };
        }
    }

    // Get my orders
    async getMyOrders() {
        try {
            return await this.authRequest('/api/auth/my-orders', {});
        } catch (error) {
            console.error('Get orders error:', error);
            return { success: false, error: error.message };
        }
    }

    // Verify token
    async verifyToken() {
        try {
            const result = await this.authRequest('/api/auth/verify', {});
            if (!result.success || !result.valid) {
                this.clearAuth();
                return false;
            }
            return true;
        } catch (error) {
            this.clearAuth();
            return false;
        }
    }
}

// Global auth instance
const Auth = new AuthService();

// Update UI based on auth state
function updateAuthUI() {
    const user = Auth.getUser();
    const userBtn = document.getElementById('userBtn') || document.querySelector('.user-btn');
    const headerActions = document.querySelector('.header-actions');
    
    // Remove existing dropdown & notification bell first
    const existingDropdown = document.getElementById('userDropdown');
    if (existingDropdown) {
        existingDropdown.remove();
    }
    const existingBellWrap = document.getElementById('notifBellWrap');
    if (existingBellWrap) {
        existingBellWrap.remove();
    }
    
    if (user && Auth.isLoggedIn()) {
        if (userBtn) {
            userBtn.innerHTML = `
                ${UI_ICONS.user}
                <span class="user-name">${escapeHtml((user.name || '').split(' ').slice(-1)[0])}</span>
            `;
            userBtn.onclick = function(e) {
                e.preventDefault();
                e.stopPropagation();
                toggleUserMenu();
            };
        }
        
        if (headerActions) {
            // Inject crisp In-App Notification Bell before userBtn
            const bellWrap = document.createElement('div');
            bellWrap.id = 'notifBellWrap';
            bellWrap.className = 'notif-bell-wrap';
            bellWrap.innerHTML = `
                <button type="button" class="notif-bell-btn" id="notifBellBtn" aria-label="Thông báo">
                    <svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
                    <span class="notif-badge" id="notifBadge" style="display:none;">0</span>
                </button>
                <div class="notif-dropdown" id="notifDropdown">
                    <div class="notif-dd-head">
                        <strong>Thông báo của bạn</strong>
                        <button type="button" class="notif-mark-all" id="notifMarkAllBtn">Đọc tất cả</button>
                    </div>
                    <div class="notif-dd-list" id="notifList">
                        <div class="notif-empty">Đang tải thông báo...</div>
                    </div>
                    <div class="notif-dd-foot">
                        <a href="account.html#privacy">Cài đặt 5 kênh thông báo →</a>
                    </div>
                </div>
            `;
            headerActions.insertBefore(bellWrap, userBtn || null);
            document.getElementById('notifBellBtn').addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                toggleNotifDropdown();
            });
            document.getElementById('notifMarkAllBtn').addEventListener('click', function(e) {
                e.preventDefault();
                markNotificationsRead();
            });
            loadPortalNotifications();

            const dropdown = document.createElement('div');
            dropdown.id = 'userDropdown';
            dropdown.className = 'user-dropdown';
            dropdown.innerHTML = `
                <div class="dropdown-header">
                    <div class="dropdown-avatar">${UI_ICONS.user}</div>
                    <div>
                        <strong>${escapeHtml(user.name)}</strong>
                        <small>@${escapeHtml(user.username)}</small>
                    </div>
                </div>
                <div class="dropdown-divider"></div>
                <a href="account.html" class="dropdown-item">
                    ${UI_ICONS.user} <span>Tài khoản của tôi</span>
                </a>
                <a href="account.html#orders" class="dropdown-item">
                    ${UI_ICONS.bag} <span>Đơn hàng của tôi</span>
                </a>
                <a href="account.html#privacy" class="dropdown-item">
                    <svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
                    <span>Thông báo &amp; Quyền riêng tư</span>
                </a>
                <a href="account.html#settings" class="dropdown-item">
                    ${UI_ICONS.lock} <span>Đổi mật khẩu</span>
                </a>
                <div class="dropdown-divider"></div>
                <a href="#" class="dropdown-item text-danger" id="logoutBtn">
                    ${UI_ICONS.logout} <span>Đăng xuất</span>
                </a>
            `;
            headerActions.appendChild(dropdown);
            
            document.getElementById('logoutBtn').addEventListener('click', function(e) {
                e.preventDefault();
                handleLogout();
            });
        }
    } else {
        if (userBtn) {
            userBtn.innerHTML = UI_ICONS.user;
            userBtn.onclick = function(e) {
                e.preventDefault();
                openAuthModal();
            };
        }
    }
}

// Handle logout
function handleLogout() {
    Auth.clearAuth();
    updateAuthUI();
    showToast('Đăng xuất thành công!', 'success');
    
    // Redirect to home if on account page
    if (window.location.pathname.includes('account.html')) {
        window.location.href = 'index.html';
    }
}

// Toggle user dropdown menu
function toggleUserMenu() {
    const notifDd = document.getElementById('notifDropdown');
    if (notifDd) notifDd.classList.remove('show');
    const dropdown = document.getElementById('userDropdown');
    if (dropdown) {
        dropdown.classList.toggle('show');
    }
}

// In-App Notification Bell Dropdown
function toggleNotifDropdown() {
    const userDd = document.getElementById('userDropdown');
    if (userDd) userDd.classList.remove('show');
    const dd = document.getElementById('notifDropdown');
    if (dd) {
        const opening = !dd.classList.contains('show');
        dd.classList.toggle('show');
        if (opening) loadPortalNotifications();
    }
}

async function loadPortalNotifications() {
    const token = Auth.getToken();
    const listEl = document.getElementById('notifList');
    const badgeEl = document.getElementById('notifBadge');
    if (!token || !listEl) return;
    try {
        const resp = await fetch(CONFIG.API_BASE_URL + '/api/auth/notifications', {
            headers: { 'Authorization': 'Bearer ' + token }
        });
        const res = await resp.json();
        if (!res || !res.success || !res.data) return;
        const unread = Number(res.data.unread_count || 0);
        if (badgeEl) {
            if (unread > 0) {
                badgeEl.textContent = unread > 99 ? '99+' : String(unread);
                badgeEl.style.display = 'inline-flex';
            } else {
                badgeEl.style.display = 'none';
            }
        }
        const items = res.data.items || [];
        const ddHead = document.querySelector('#notifDropdown .notif-dd-head span, #notifDropdown .notif-dd-head strong');
        if (ddHead) {
            ddHead.innerHTML = `Thông báo DaiNam Tech ${unread > 0 ? `<span class="notif-head-pill">${unread > 99 ? '99+' : unread} mới</span>` : ''}`;
        }
        if (!items.length) {
            listEl.innerHTML = '<div class="notif-empty">Bạn chưa có thông báo nào từ DaiNam Tech.</div>';
            return;
        }
        const fmtNotifTime = (iso) => {
            if (!iso) return '';
            const raw = String(iso).endsWith('Z') || /[+-]\d\d:\d\d$/.test(String(iso)) ? iso : (String(iso) + 'Z');
            const d = new Date(raw);
            if (isNaN(d.getTime())) return iso;
            return d.toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
        };
        const getNotifMeta = (it) => {
            const code = String(it.event_code || '').toLowerCase();
            const txt = `${it.title || ''} ${it.content || ''}`.toLowerCase();
            if (code === 'order' || txt.includes('đơn hàng') || txt.includes('hóa đơn') || txt.includes('gia hạn')) {
                return {
                    cls: 'is-order',
                    label: 'Đơn hàng',
                    icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1"><path d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"/></svg>',
                };
            }
            if (code === 'campaign' || txt.includes('ưu đãi') || txt.includes('đặc quyền') || txt.includes('webinar') || txt.includes('demo') || txt.includes('vip')) {
                return {
                    cls: 'is-vip',
                    label: 'Đặc quyền B2B',
                    icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>',
                };
            }
            return {
                cls: 'is-system',
                label: 'Cập nhật',
                icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>',
            };
        };
        listEl.innerHTML = items.map(it => {
            const meta = getNotifMeta(it);
            const hasCta = Boolean(it.cta_url);
            return `
            <div class="notif-item ${it.is_read ? '' : 'unread'}" onclick="openPortalNotification(${Number(it.id)}, '${escapeHtml(it.cta_url || '')}')">
                <div class="notif-item-icon ${meta.cls}">${meta.icon}</div>
                <div class="notif-item-main">
                    <div class="notif-item-top">
                        <span class="notif-cat-pill ${meta.cls}">${meta.label}</span>
                        ${it.is_read ? '' : '<span class="notif-unread-dot" aria-label="Chưa đọc"></span>'}
                    </div>
                    <div class="notif-item-title">${escapeHtml(it.title)}</div>
                    <div class="notif-item-body">${escapeHtml(it.content || '')}</div>
                    <div class="notif-item-foot">
                        <span class="notif-item-time">${escapeHtml(fmtNotifTime(it.created_at || ''))}</span>
                        ${hasCta ? '<span class="notif-item-cta">Xem chi tiết &rarr;</span>' : ''}
                    </div>
                </div>
            </div>`;
        }).join('');
    } catch (e) {}
}

async function markNotificationsRead(id = null) {
    const token = Auth.getToken();
    if (!token) return;
    try {
        await fetch(CONFIG.API_BASE_URL + '/api/auth/notifications/read', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + token
            },
            body: JSON.stringify(id ? { notification_id: id, id } : {})
        });
        await loadPortalNotifications();
    } catch (e) {}
}

async function openPortalNotification(id, ctaUrl) {
    await markNotificationsRead(id);
    if (ctaUrl) {
        const isSafeRelative = /^[a-zA-Z0-9_./#-]+$/.test(ctaUrl) && !ctaUrl.startsWith('//');
        if (ctaUrl.startsWith('/') || ctaUrl.startsWith('http://') || ctaUrl.startsWith('https://') || isSafeRelative) {
            window.location.href = ctaUrl.startsWith('account.html') ? ('/' + ctaUrl) : ctaUrl;
        }
    }
}
window.openPortalNotification = openPortalNotification;

// Close dropdowns when clicking outside
document.addEventListener('click', (e) => {
    const dropdown = document.getElementById('userDropdown');
    if (dropdown && !e.target.closest('.user-btn') && !e.target.closest('.user-dropdown')) {
        dropdown.classList.remove('show');
    }
    const notifDd = document.getElementById('notifDropdown');
    if (notifDd && !e.target.closest('#notifBellWrap')) {
        notifDd.classList.remove('show');
    }
});

// Auth Modal Functions
let isLoginMode = true;

function openAuthModal() {
    if (Auth.isLoggedIn()) {
        window.location.href = 'account.html';
        return;
    }
    
    const modal = document.getElementById('authModal');
    if (modal) {
        modal.classList.add('active');
        isLoginMode = true;
        updateAuthModalUI();
    }
}

function closeAuthModal() {
    const modal = document.getElementById('authModal');
    if (modal) {
        modal.classList.remove('active');
        // Reset form
        const form = document.getElementById('authForm');
        if (form) form.reset();
    }
}

function toggleAuthMode(e) {
    if (e) e.preventDefault();
    isLoginMode = !isLoginMode;
    updateAuthModalUI();
}

function updateAuthModalUI() {
    const title = document.getElementById('authModalTitle');
    const btnText = document.getElementById('authBtnText');
    const switchText = document.getElementById('authSwitchText');
    const switchLink = document.querySelector('.auth-switch a');
    const nameGroup = document.getElementById('nameGroup');
    const phoneGroup = document.getElementById('phoneGroup');
    const emailGroup = document.getElementById('emailGroup');
    const usernameGroup = document.getElementById('usernameGroup');
    const passwordGroup = document.getElementById('passwordGroup');
    const confirmPasswordGroup = document.getElementById('confirmPasswordGroup');
    let consentGroup = document.getElementById('authConsentGroup');
    if (!consentGroup && confirmPasswordGroup && confirmPasswordGroup.parentNode) {
        consentGroup = document.createElement('div');
        consentGroup.id = 'authConsentGroup';
        consentGroup.className = 'form-group';
        consentGroup.style.cssText = 'display:none;background:#f8fafc;border:1px solid #e2ebf3;border-radius:8px;padding:9px 11px;';
        consentGroup.innerHTML = `
            <label style="display:flex;align-items:flex-start;gap:9px;margin:0;font-size:12.5px;color:#475569;cursor:pointer;line-height:1.45;">
                <input type="checkbox" id="authMarketingConsent" style="width:16px;height:16px;margin-top:2px;flex-shrink:0;">
                <span>Tôi chủ động đồng ý nhận tin ưu đãi &amp; giải pháp từ DaiNam Tech qua Email/SMS (Luật 91/2025/QH15 — có thể tắt bất cứ lúc nào).</span>
            </label>
        `;
        confirmPasswordGroup.insertAdjacentElement('afterend', consentGroup);
    }
    
    if (isLoginMode) {
        if (title) title.textContent = 'Đăng Nhập';
        if (btnText) btnText.textContent = 'Đăng Nhập';
        if (switchText) switchText.textContent = 'Chưa có tài khoản?';
        if (switchLink) switchLink.textContent = 'Đăng ký';
        if (nameGroup) nameGroup.style.display = 'none';
        if (phoneGroup) phoneGroup.style.display = 'none';
        if (emailGroup) emailGroup.style.display = 'none';
        if (confirmPasswordGroup) confirmPasswordGroup.style.display = 'none';
        if (consentGroup) consentGroup.style.display = 'none';
    } else {
        if (title) title.textContent = 'Đăng Ký';
        if (btnText) btnText.textContent = 'Đăng Ký';
        if (switchText) switchText.textContent = 'Đã có tài khoản?';
        if (switchLink) switchLink.textContent = 'Đăng nhập';
        if (nameGroup) nameGroup.style.display = 'block';
        if (phoneGroup) phoneGroup.style.display = 'block';
        if (emailGroup) emailGroup.style.display = 'block';
        if (confirmPasswordGroup) confirmPasswordGroup.style.display = 'block';
        if (consentGroup) consentGroup.style.display = 'block';
    }
}

// Handle auth form submission
async function handleAuthSubmit(e) {
    e.preventDefault();
    
    const username = document.getElementById('authUsername')?.value?.trim();
    const password = document.getElementById('authPassword')?.value;
    const btnText = document.getElementById('authBtnText');
    const submitBtn = e.target.querySelector('button[type="submit"]');
    
    if (!username || !password) {
        showToast('Vui lòng nhập đầy đủ thông tin!', 'error');
        return;
    }
    
    // Disable button
    if (submitBtn) submitBtn.disabled = true;
    if (btnText) btnText.innerHTML = `${UI_ICONS.spinner} Đang xử lý...`;
    
    let result;
    
    if (isLoginMode) {
        // Login
        result = await Auth.login(username, password);
    } else {
        // Register
        const name = document.getElementById('authName')?.value?.trim();
        const email = document.getElementById('authEmail')?.value?.trim();
        const phone = document.getElementById('authPhone')?.value?.trim();
        const confirmPassword = document.getElementById('authConfirmPassword')?.value;
        const consentMarketing = Boolean(document.getElementById('authMarketingConsent')?.checked);
        const utm = (typeof window.getUtmAttribution === 'function') ? window.getUtmAttribution() : {};
        const trackerId = (window.MktTracker && window.MktTracker.getIdentity) ? window.MktTracker.getIdentity() : {};
        
        if (!name) {
            showToast('Vui lòng nhập họ và tên!', 'error');
            if (submitBtn) submitBtn.disabled = false;
            if (btnText) btnText.textContent = 'Đăng Ký';
            return;
        }
        
        if (password !== confirmPassword) {
            showToast('Mật khẩu xác nhận không khớp!', 'error');
            if (submitBtn) submitBtn.disabled = false;
            if (btnText) btnText.textContent = 'Đăng Ký';
            return;
        }
        
        result = await Auth.register({
            username,
            password,
            name,
            email,
            phone,
            consent_marketing: consentMarketing,
            visitor_id: trackerId.visitor_id || '',
            ...utm
        });
        if (result && result.success && window.MktTracker) {
            window.MktTracker.track('register');
        }
    }
    
    // Enable button
    if (submitBtn) submitBtn.disabled = false;
    if (btnText) btnText.textContent = isLoginMode ? 'Đăng Nhập' : 'Đăng Ký';
    
    if (result.success) {
        showToast(result.message || (isLoginMode ? 'Đăng nhập thành công!' : 'Đăng ký thành công!'), 'success');
        closeAuthModal();
        updateAuthUI();
    } else {
        showToast(result.error || 'Có lỗi xảy ra!', 'error');
    }
}

// Initialize auth on page load
document.addEventListener('DOMContentLoaded', () => {
    // Check token validity
    if (Auth.isLoggedIn()) {
        Auth.verifyToken().then(valid => {
            if (valid) {
                updateAuthUI();
            }
        });
    }
    
    // Setup auth form
    const authForm = document.getElementById('authForm');
    if (authForm) {
        authForm.addEventListener('submit', handleAuthSubmit);
    }
    
    updateAuthUI();
});
