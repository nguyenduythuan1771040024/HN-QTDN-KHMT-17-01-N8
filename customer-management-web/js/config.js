// API Configuration
const CONFIG = {
    API_BASE_URL: '',

    ENDPOINTS: {
        CUSTOMERS: '/api/customers',
        PRODUCTS: '/api/products',
        PRODUCT_CATEGORIES: '/api/product-categories',
        ORDERS: '/api/orders',
        FEEDBACKS: '/api/feedbacks',
        PUBLIC_CONTACT: '/api/public/contact'
    },

    CURRENCY: {
        symbol: '₫',
        locale: 'vi-VN'
    },

    PAGINATION: {
        defaultLimit: 12,
        maxLimit: 50
    }
};

function escapeHtml(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function formatCurrency(amount) {
    return new Intl.NumberFormat(CONFIG.CURRENCY.locale, {
        style: 'decimal',
        minimumFractionDigits: 0,
        maximumFractionDigits: 0
    }).format(amount || 0) + ' ' + CONFIG.CURRENCY.symbol;
}

function formatDate(dateString) {
    if (!dateString) return '';
    const date = new Date(dateString);
    return new Intl.DateTimeFormat('vi-VN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit'
    }).format(date);
}
