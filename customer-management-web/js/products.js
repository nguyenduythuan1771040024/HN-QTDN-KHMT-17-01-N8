// Products Page JavaScript

let allProducts = [];
let currentFilter = 'all';

// Initialize Products Page
document.addEventListener('DOMContentLoaded', () => {
    loadAllProducts();
    checkUrlParams();
});

// Check URL parameters for filtering
function checkUrlParams() {
    const params = new URLSearchParams(window.location.search);
    const category = params.get('category');
    if (category) {
        setTimeout(() => {
            filterProducts(category);
            // Update active filter button
            document.querySelectorAll('.filter-btn').forEach(btn => {
                btn.classList.remove('active');
                if (btn.textContent.trim() === category ||
                    (category === 'all' && btn.textContent.trim() === 'Tất cả')) {
                    btn.classList.add('active');
                }
            });
        }, 500);
    }
}

// Load All Products
async function loadAllProducts() {
    const container = document.getElementById('productsGrid');
    if (!container) return;

    try {
        const response = await ProductsAPI.getAll();

        if (response.success && response.data && response.data.length > 0) {
            allProducts = response.data;
            renderProductsGrid(allProducts);
        } else {
            allProducts = getDemoProducts();
            renderProductsGrid(allProducts);
        }
    } catch (error) {
        console.error('Error loading products:', error);
        allProducts = getDemoProducts();
        renderProductsGrid(allProducts);
    }
}

// Get Demo Products
function getDemoProducts() {
    return [
        {
            id: 1,
            name: 'DaiNam Enterprise ERP Suite 2026',
            description: 'Hệ thống ERP tổng thể hợp nhất Bán hàng, Kho vận, Công nợ, Nhân sự, Văn bản QLVB và Trợ lý AI DLP.',
            price: 45000000,
            category_id: { name: 'ERP' },
            stock_quantity: 12
        },
        {
            id: 2,
            name: 'ERP Quản Trị Kho Vận & Chuỗi Cung Ứng (WMS)',
            description: 'Quản lý xuất nhập tồn theo lô/mã vạch, cảnh báo định mức tồn kho và dự báo hết hàng AI 90 ngày.',
            price: 22000000,
            category_id: { name: 'ERP' },
            stock_quantity: 2
        },
        {
            id: 3,
            name: 'Phần Mềm Kế Toán & Hóa Đơn Điện Tử (TT200)',
            description: 'Kế toán doanh nghiệp chuẩn Thông tư 200/133, đối chiếu công nợ tự động và kết nối hóa đơn điện tử.',
            price: 28000000,
            category_id: { name: 'ERP' },
            stock_quantity: 8
        },
        {
            id: 4,
            name: 'DaiNam CRM 360° & Dự Báo Rời Bỏ AI',
            description: 'Quản lý phễu khách hàng B2B, chấm điểm Lead tự động, dự báo rủi ro rời bỏ (Churn Risk) và bán chéo AI.',
            price: 18000000,
            category_id: { name: 'CRM' },
            stock_quantity: 10
        },
        {
            id: 5,
            name: 'Unified Marketing Hub & Facebook Ads Automation',
            description: 'Quản lý Facebook Ads 3 tầng, Auto-Post Fanpage, 6 kênh chăm sóc tự động và đo lường ROAS/MER thời gian thực.',
            price: 26000000,
            category_id: { name: 'Marketing & AI' },
            stock_quantity: 9
        },
        {
            id: 6,
            name: 'Trợ Lý AI Doanh Nghiệp, Vision OCR & Bảo Mật DLP',
            description: 'Chatbot AI nội bộ tra cứu ERP, quét giấy tờ OCR, chặn Prompt Injection và che dữ liệu nhạy cảm tự động.',
            price: 32000000,
            category_id: { name: 'Marketing & AI' },
            stock_quantity: 6
        }
    ];
}

// Render Products Grid
function renderProductsGrid(products) {
    const container = document.getElementById('productsGrid');
    if (!container) return;

    if (products.length === 0) {
        container.innerHTML = `
            <div class="loading">
                ${UI_ICONS.search}
                <p>Không tìm thấy giải pháp phù hợp với từ khóa của bạn.</p>
            </div>
        `;
        return;
    }

    container.innerHTML = products.map(product => `
        <div class="product-card" data-id="${Number(product.id)}" data-category="${escapeHtml(product.category_id?.name || '')}">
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
                    <button class="add-to-cart-btn" onclick="addCatalogProductById(${Number(product.id)})">
                        ${UI_ICONS.cartPlus}
                        <span>Thêm</span>
                    </button>
                </div>
            </div>
        </div>
    `).join('');
}

function addCatalogProductById(id) {
    const product = allProducts.find(p => Number(p.id) === Number(id));
    if (product) addToCart(product);
}

// Filter Products
function filterProducts(category, buttonElement) {
    currentFilter = category;

    // Update active button
    if (buttonElement) {
        document.querySelectorAll('.filter-btn').forEach(btn => btn.classList.remove('active'));
        buttonElement.classList.add('active');
    }

    let filteredProducts;
    if (category === 'all') {
        filteredProducts = allProducts;
    } else {
        const key = category.toLowerCase();
        filteredProducts = allProducts.filter(p => {
            const name = (p.category_id?.name || '').toLowerCase();
            return name === key || name.includes(key);
        });
    }

    renderProductsGrid(filteredProducts);
}

// Search Products
function searchProducts() {
    const searchTerm = document.getElementById('searchInput').value.toLowerCase().trim();

    let filteredProducts = allProducts.filter(product => {
        const matchesSearch =
            product.name.toLowerCase().includes(searchTerm) ||
            (product.description || '').toLowerCase().includes(searchTerm) ||
            (product.category_id?.name || '').toLowerCase().includes(searchTerm);

        const matchesFilter = currentFilter === 'all' ||
            (product.category_id?.name || '').toLowerCase().includes(currentFilter.toLowerCase());

        return matchesSearch && matchesFilter;
    });

    renderProductsGrid(filteredProducts);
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
    const images = {
        'Website': 'images/products/website.png',
        'E-Commerce': 'images/products/ecommerce.png',
        'Mobile App': 'images/products/mobile-app.png',
        'ERP': 'images/products/erp.png',
        'CRM': 'images/products/crm.png'
    };
    return images[category] || 'images/products/website.png';
}
