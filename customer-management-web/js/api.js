// API Service
class ApiService {
    constructor() {
        this.baseUrl = CONFIG.API_BASE_URL;
    }

    _authHeaders(extra = {}) {
        const headers = { 'Accept': 'application/json', ...extra };
        const token = localStorage.getItem('customer_token');
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }
        return headers;
    }

    async get(endpoint) {
        const response = await fetch(this.baseUrl + endpoint, {
            method: 'GET',
            headers: this._authHeaders()
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(result.error || `HTTP error! status: ${response.status}`);
        }
        return result;
    }

    async post(endpoint, data = {}) {
        const response = await fetch(this.baseUrl + endpoint, {
            method: 'POST',
            headers: this._authHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify(data)
        });
        const result = await response.json().catch(() => ({}));
        if (result.error && typeof result.error === 'object') {
            throw new Error(result.error.data?.message || result.error.message || 'Unknown error');
        }
        const payload = result.result !== undefined ? result.result : result;
        if (!response.ok) {
            throw new Error(payload.error || `HTTP error! status: ${response.status}`);
        }
        return payload;
    }
}

const api = new ApiService();

const ProductsAPI = {
    async getAll() {
        return await api.get(CONFIG.ENDPOINTS.PRODUCTS);
    }
};

const CategoriesAPI = {
    async getAll() {
        return await api.get(CONFIG.ENDPOINTS.PRODUCT_CATEGORIES);
    }
};

const CustomersAPI = {
    async create(data) {
        return await api.post(CONFIG.ENDPOINTS.CUSTOMERS, data);
    }
};

const OrdersAPI = {
    async create(data) {
        return await api.post(CONFIG.ENDPOINTS.ORDERS, data);
    }
};

const FeedbacksAPI = {
    async create(data) {
        return await api.post(CONFIG.ENDPOINTS.FEEDBACKS, data);
    }
};

const PublicContactAPI = {
    async submit(data) {
        return await api.post(CONFIG.ENDPOINTS.PUBLIC_CONTACT, data);
    }
};
