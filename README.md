# Hệ Thống Quản Trị Doanh Nghiệp ERP — Nhóm 8 (`HN-QTDN-KHMT-17-01-N8`)

Hệ thống ERP hoàn chỉnh xây dựng và nâng cấp trên nền tảng **Odoo 20.0 (OWL 3)**, tích hợp liên thông giữa **Quản lý Khách hàng (CRM & Đơn hàng)**, **Quản lý Công việc & KPI**, **Quản lý Nhân sự (1.000+ nhân viên)**, **Quản lý Văn bản**, **Bảng điều hành Executive Dashboard**, **Trợ lý AI & OCR**, **Kiểm soát Bảo mật AI (AI Governance)** và **Cổng Web Khách hàng (`customer-management-web`)**.

---

## 1. Kiến trúc các phân hệ (Modules)

### Phân hệ Nghiệp vụ Cốt lõi (Odoo 20)
- **`addons/customer_management`**: Quản lý khách hàng, danh mục & sản phẩm tồn kho (`is_low_stock`), chi tiết dòng đơn hàng (`khach_hang.order.line`), hóa đơn & công nợ (`khach_hang.invoice`), phân công nhân viên phụ trách (`salesperson_id`). Tự động kiểm tra/trừ tồn kho khi xác nhận đơn, tự động tạo hợp đồng văn bản đi (`van_ban_di`) và giao việc (`task.management.task`), bảo vệ API bằng JWT & 401 Auth Guard.
- **`addons/task_management`**: Quản lý công việc theo Kanban (`<t t-name="card">`), List, Form, Graph, Pivot; theo dõi giờ dự kiến/thực tế (`estimated_hours`, `actual_hours`), cảnh báo quá hạn (`is_overdue`) và KPI tiến độ.
- **`addons/nhan_su`**: Quản lý hồ sơ nhân sự (dữ liệu mẫu 1.000 nhân viên `NV0001`–`NV1000`), liên kết tài khoản người dùng (`user_id`), trạng thái làm việc và tạo tài khoản đăng nhập trực tiếp từ hồ sơ nhân viên.
- **`addons/quan_ly_van_ban`**: Quản lý văn bản đến, văn bản đi và tự động lưu trữ hợp đồng sinh ra từ đơn hàng.
- **`addons/chatbot_support`**: Cơ sở tri thức (`chatbot.knowledge_base`) và lịch sử hội thoại hỗ trợ khách hàng.

### Phân hệ Điều hành & Trí tuệ nhân tạo
- **`addons/erp_dashboard`**: Trung Tâm Điều Hành ERP (`Executive Bento Dashboard`) xây dựng bằng OWL 3 — tổng hợp doanh thu, công nợ, đơn hàng, khách hàng có nguy cơ rời bỏ, công việc quá hạn, cảnh báo tồn kho và thống kê AI theo thời gian thực.
- **`addons/ai_assistant`**: Trợ lý AI & OCR đa năng (giao diện toàn màn hình + nút chat nổi), hỗ trợ vẽ biểu đồ Chart.js, xuất báo cáo Excel/CSV, nhận diện tài liệu OCR thành thẻ xem trước và Local ERP Fallback Engine đọc trực tiếp dữ liệu ORM.
- **`addons/ai_governance`**: Tầng quản trị & bảo mật AI — che dữ liệu nhạy cảm PII/DLP, nhật ký kiểm toán bất biến (`ai.audit.log`), sao lưu & khôi phục 1-click kèm xác thực mật khẩu Admin (`ai.audit.backup`), cổng lọc chủ đề ERP 3 lớp, Cache 10 phút, hạn mức ngày (Daily Quota) và công tắc ngắt khẩn cấp (Kill Switch).

### Cổng Web Khách hàng (`customer-management-web/`)
- Giao diện web riêng cho khách hàng (`index.html`, `products.html`, `account.html`, `contact.html`, `about.html`) kết nối trực tiếp tới Odoo 20 qua `py_proxy.py` (cổng `3000`).

---

## 2. Hướng dẫn chạy nhanh (Ubuntu / WSL)

### Khởi động Odoo 20 ERP (`http://localhost:8069`)
```bash
./start.sh
```
- Đăng nhập quản trị: `admin` / `admin`
- Tài khoản nhân viên mẫu: `nv0001` / `123456` hoặc `nv0002` / `123456`

### Khởi động Cổng Web Khách hàng (`http://localhost:3000`)
```bash
cd customer-management-web
python3 py_proxy.py
```
