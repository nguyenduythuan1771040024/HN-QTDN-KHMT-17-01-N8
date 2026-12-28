// Main Application JavaScript

// Capture UTM parameters from URL for Unified Marketing Hub attribution (30-day window)
function captureUtmAttribution() {
    try {
        const params = new URLSearchParams(window.location.search);
        const utmCampaign = params.get('utm_campaign');
        const utmSource = params.get('utm_source');
        const utmMedium = params.get('utm_medium');
        if (utmCampaign || utmSource || utmMedium) {
            localStorage.setItem('dainam_utm_attribution', JSON.stringify({
                utm_source: utmSource || '',
                utm_medium: utmMedium || '',
                utm_campaign: utmCampaign || '',
                mkt_tk: params.get('mkt_tk') || '',
                captured_at: Date.now()
            }));
        }
    } catch (e) {}
}

function getUtmAttribution() {
    try {
        const raw = localStorage.getItem('dainam_utm_attribution');
        if (!raw) return {};
        const parsed = JSON.parse(raw);
        if (Date.now() - (parsed.captured_at || 0) > 30 * 86400 * 1000) return {};
        return {
            utm_source: parsed.utm_source || '',
            utm_medium: parsed.utm_medium || '',
            utm_campaign: parsed.utm_campaign || ''
        };
    } catch (e) {
        return {};
    }
}
window.getUtmAttribution = getUtmAttribution;

// DOM Ready
document.addEventListener('DOMContentLoaded', () => {
    captureUtmAttribution();
    initApp();
});

// Initialize Application
function initApp() {
    initPortalThemeToggle();
    loadFeaturedProducts();
    loadCategories();
    initAnimations();
    initMobileMenu();
    initAuthForm();
}

// Web Portal Light / Royal Dark Mode Toggle (synced across all 5 portal pages)
function initPortalThemeToggle() {
    const THEME_KEY = 'dn_portal_dark_mode';
    const apply = (dark) => {
        document.body.classList.toggle('dn-dark-mode', !!dark);
        const btn = document.getElementById('portalThemeBtn');
        if (btn) {
            btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
            btn.title = dark ? 'Chuyển sang Giao diện Sáng (Fintech Sáng)' : 'Chuyển sang Giao diện Tối (Royal Dark)';
            btn.innerHTML = dark
                ? '<svg class="icon" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41"/></svg>'
                : '<svg class="icon" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
        }
    };
    const isDark = (() => {
        try { return localStorage.getItem(THEME_KEY) === '1'; } catch (_) { return false; }
    })();
    apply(isDark);
    const actions = document.querySelector('.header-actions, .nav-actions');
    if (actions && !document.getElementById('portalThemeBtn')) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.id = 'portalThemeBtn';
        btn.className = 'user-btn portal-theme-btn';
        btn.setAttribute('aria-label', 'Chuyển đổi giao diện sáng / tối');
        btn.addEventListener('click', () => {
            const next = !document.body.classList.contains('dn-dark-mode');
            try { localStorage.setItem(THEME_KEY, next ? '1' : '0'); } catch (_) {}
            apply(next);
        });
        actions.insertBefore(btn, actions.firstChild);
        apply(isDark);
    }
}

// Load Featured Products
async function loadFeaturedProducts() {
    const container = document.getElementById('featuredProducts');
    if (!container) return;

    try {
        const response = await ProductsAPI.getAll();

        if (response.success && response.data && response.data.length > 0) {
            const products = response.data.slice(0, 6); // Get first 6 products
            renderProducts(container, products);
        } else {
            // Show demo products if API fails or returns empty
            renderDemoProducts(container);
        }
    } catch (error) {
        console.error('Error loading products:', error);
        renderDemoProducts(container);
    }
}

let featuredProductsCache = [];

// Render Products
function renderProducts(container, products) {
    featuredProductsCache = products || [];
    container.innerHTML = featuredProductsCache.map(product => `
        <div class="product-card" data-id="${Number(product.id)}">
            <div class="product-image">
                <img src="${getProductImage(product.category_id?.name)}" alt="${escapeHtml(product.name)}" class="product-img">
                ${product.stock_quantity < 5 ? '<span class="product-badge">Phổ biến</span>' : ''}
            </div>
            <div class="product-content">
                <span class="product-category">${escapeHtml(product.category_id?.name || 'Giải pháp CNTT')}</span>
                <h3 class="product-title">${escapeHtml(product.name)}</h3>
                <p class="product-description">${escapeHtml(product.description || 'Giải pháp công nghệ thông tin tiêu chuẩn doanh nghiệp.')}</p>
                <div class="product-footer">
                    <div class="product-price">
                        ${formatCurrency(product.price)}
                    </div>
                    <button class="add-to-cart-btn" onclick="addFeaturedProductById(${Number(product.id)})">
                        ${UI_ICONS.cartPlus}
                        <span>Thêm</span>
                    </button>
                </div>
            </div>
        </div>
    `).join('');
}

function addFeaturedProductById(id) {
    const product = featuredProductsCache.find(p => Number(p.id) === Number(id));
    if (product) addToCart(product);
}

// Demo Products (fallback)
function renderDemoProducts(container) {
    const demoProducts = [
        {
            id: 1,
            name: 'Hệ Thống Quản Lý Bán Hàng POS',
            description: 'Giải pháp quản lý bán hàng toàn diện với tính năng thanh toán, quản lý kho, báo cáo doanh thu.',
            price: 15000000,
            category_id: { name: 'Website' },
            stock_quantity: 10
        },
        {
            id: 2,
            name: 'Website Thương Mại Điện Tử',
            description: 'Website bán hàng trực tuyến với giỏ hàng, thanh toán online, quản lý đơn hàng.',
            price: 25000000,
            category_id: { name: 'E-Commerce' },
            stock_quantity: 5
        },
        {
            id: 3,
            name: 'Ứng Dụng Mobile App',
            description: 'Ứng dụng di động đa nền tảng iOS/Android với UI/UX hiện đại.',
            price: 35000000,
            category_id: { name: 'Mobile App' },
            stock_quantity: 3
        },
        {
            id: 4,
            name: 'Hệ Thống ERP Doanh Nghiệp',
            description: 'Giải pháp quản lý tổng thể doanh nghiệp: nhân sự, kế toán, kho, sản xuất.',
            price: 50000000,
            category_id: { name: 'ERP' },
            stock_quantity: 2
        },
        {
            id: 5,
            name: 'CRM Quản Lý Khách Hàng',
            description: 'Phần mềm quản lý quan hệ khách hàng, tự động hóa bán hàng và marketing.',
            price: 20000000,
            category_id: { name: 'CRM' },
            stock_quantity: 8
        },
        {
            id: 6,
            name: 'Hệ Thống Đặt Lịch Hẹn',
            description: 'Giải pháp đặt lịch online cho spa, salon, phòng khám, dịch vụ.',
            price: 12000000,
            category_id: { name: 'Booking' },
            stock_quantity: 15
        }
    ];

    renderProducts(container, demoProducts);
}

// Get Product Icon based on category
function getProductIcon(category) {
    const icons = {
        'Website': 'fas fa-globe',
        'E-Commerce': 'fas fa-shopping-cart',
        'Mobile App': 'fas fa-mobile-alt',
        'ERP': 'fas fa-building',
        'CRM': 'fas fa-users',
        'Booking': 'fas fa-calendar-check',
        'API': 'fas fa-plug',
        'Database': 'fas fa-database',
        'AI/ML': 'fas fa-brain',
        'Cloud': 'fas fa-cloud'
    };
    return icons[category] || 'fas fa-project-diagram';
}

// Get Product Image based on category
function getProductImage(category) {
    const low = String(category || '').toLowerCase();
    if (low.includes('erp')) return 'images/products/erp.png';
    if (low.includes('crm')) return 'images/products/crm.png';
    if (low.includes('marketing') || low.includes('ai')) return 'images/products/crm.png';
    if (low.includes('hrm') || low.includes('văn bản')) return 'images/products/erp.png';
    if (low.includes('commerce') || low.includes('pos')) return 'images/products/ecommerce.png';
    if (low.includes('mobile') || low.includes('cloud')) return 'images/products/mobile-app.png';
    return 'images/products/website.png';
}

// Add to Cart
function addToCart(product) {
    cart.addItem(product);
}

// Load Categories
async function loadCategories() {
    const container = document.getElementById('categoriesGrid');
    if (!container) return;

    try {
        const response = await CategoriesAPI.getAll();

        if (response.success && response.data && response.data.length > 0) {
            renderCategories(container, response.data);
        } else {
            renderDemoCategories(container);
        }
    } catch (error) {
        console.error('Error loading categories:', error);
        renderDemoCategories(container);
    }
}

// Render Categories
function renderCategories(container, categories) {
    container.innerHTML = categories.map(category => `
        <div class="category-card" onclick="filterByCategory('${escapeHtml(category.name)}')">
            <div class="category-icon">
                ${getCategorySvg(category.name)}
            </div>
            <h4>${escapeHtml(category.name)}</h4>
            <span class="category-count">${escapeHtml(category.description || 'Xem giải pháp')}</span>
        </div>
    `).join('');
}

// Demo Categories
function renderDemoCategories(container) {
    const demoCategories = [
        { name: 'ERP', description: 'Hệ thống ERP, Kho vận & Kế toán' },
        { name: 'CRM', description: 'Quản trị Khách hàng 360° & Bán hàng' },
        { name: 'Marketing & AI', description: 'Facebook Ads, Hub 6 Kênh & Trợ lý AI' },
        { name: 'HRM & Văn bản số', description: 'Nhân sự 1.000+ NV, KPI & Văn bản QLVB' },
        { name: 'E-Commerce & POS', description: 'Cổng B2B & Chuỗi POS liên thông ERP' },
        { name: 'Mobile & Cloud', description: 'Ứng dụng Điều hành & Hạ tầng Cloud' }
    ];
    renderCategories(container, demoCategories);
}

// Filter by Category
function filterByCategory(category) {
    window.location.href = `products.html?category=${encodeURIComponent(category)}`;
}

// Toast Notification
function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const icons = {
        success: UI_ICONS.checkCircle,
        error: UI_ICONS.alertCircle,
        warning: UI_ICONS.alertCircle,
        info: UI_ICONS.info
    };

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
        ${icons[type] || UI_ICONS.info}
        <span>${escapeHtml(message)}</span>
    `;

    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateY(8px)';
        toast.style.transition = 'all 0.25s ease';
        setTimeout(() => toast.remove(), 260);
    }, 3200);
}

// Animations (Phase 5 Style C Scroll Reveal + KPI Count-Up)
function initAnimations() {
    // Animate stats on scroll
    const stats = document.querySelectorAll('.stat-number');
    if (stats.length > 0) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    animateNumber(entry.target);
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.5 });

        stats.forEach(stat => observer.observe(stat));
    }

    // Subtle scroll-reveal across all portal pages
    const prefersReduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const targets = document.querySelectorAll(
        '.feature-card, .product-card, .category-card, .cta-box, ' +
        '.value-card, .team-card, .faq-item, .contact-card, .contact-form-card, .account-card'
    );
    if (!targets.length) return;

    if (prefersReduced || !('IntersectionObserver' in window)) {
        targets.forEach(el => el.classList.add('is-visible'));
        return;
    }

    const revealObserver = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('is-visible');
                revealObserver.unobserve(entry.target);
            }
        });
    }, { threshold: 0.01, rootMargin: '0px 0px 60px 0px' });

    targets.forEach((el, idx) => {
        el.classList.add('dn-reveal');
        el.style.transitionDelay = `${Math.min((idx % 4) * 45, 135)}ms`;
        const rect = el.getBoundingClientRect();
        if (rect.top < window.innerHeight + 60 && rect.bottom > 0) {
            el.classList.add('is-visible');
        } else {
            revealObserver.observe(el);
        }
    });
}

function animateNumber(element) {
    const target = parseInt(element.dataset.count);
    const suffix = element.closest('.stat-item')?.querySelector('.stat-label')?.textContent.includes('%') ? '%' : '+';
    const duration = 650;
    const step = target / (duration / 16);
    let current = 0;

    const timer = setInterval(() => {
        current += step;
        if (current >= target) {
            element.textContent = target + suffix;
            clearInterval(timer);
        } else {
            element.textContent = Math.floor(current) + suffix;
        }
    }, 16);
}

// Mobile Menu
function initMobileMenu() {
    // Create mobile menu if needed
}

function toggleMobileMenu() {
    const nav = document.querySelector('.nav');
    if (nav) {
        nav.classList.toggle('active');
    }
}

// Auth form is now handled by auth.js
function initAuthForm() {
    // Auth form setup is handled in auth.js
}

// Close modals on escape
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        closeCart();
        closeAuthModal();
        closeCheckoutModal();
    }
});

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

// Scroll Header Effect
window.addEventListener('scroll', () => {
    const header = document.querySelector('.header');
    if (!header) return;
    if (window.scrollY > 24) {
        header.style.boxShadow = 'var(--shadow-md)';
    } else {
        header.style.boxShadow = 'none';
    }
});
