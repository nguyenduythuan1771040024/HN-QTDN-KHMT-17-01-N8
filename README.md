<h2 align="center">
    <a href="https://dainam.edu.vn/vi/khoa-cong-nghe-thong-tin">
    🎓 Faculty of Information Technology (DaiNam University)
    </a>
</h2>
<h2 align="center">
    HỆ THỐNG QUẢN TRỊ DOANH NGHIỆP ERP — NHÓM 8 (HN-QTDN-KHMT-17-01-N8)
</h2>
<div align="center">
    <p align="center">
        <img src="docs/logo/aiotlab_logo.png" alt="AIoTLab Logo" width="170"/>
        <img src="docs/logo/fitdnu_logo.png" alt="FIT Logo" width="180"/>
        <img src="docs/logo/dnu_logo.png" alt="DaiNam University Logo" width="200"/>
    </p>

[![AIoTLab](https://img.shields.io/badge/AIoTLab-green?style=for-the-badge)](https://www.facebook.com/DNUAIoTLab)
[![Faculty of Information Technology](https://img.shields.io/badge/Faculty%20of%20Information%20Technology-blue?style=for-the-badge)](https://dainam.edu.vn/vi/khoa-cong-nghe-thong-tin)
[![DaiNam University](https://img.shields.io/badge/DaiNam%20University-orange?style=for-the-badge)](https://dainam.edu.vn)

</div>

---

## 📖 1. Giới thiệu

Dự án **Hệ thống Quản trị Doanh nghiệp ERP (Nhóm 8 — Lớp KHMT 17-01)** được xây dựng, nâng cấp và tích hợp toàn diện trên nền tảng **Odoo 20.0 (OWL 3)** trong học phần **Thực tập doanh nghiệp** tại Khoa Công Nghệ Thông Tin — Trường Đại học Đại Nam.

### 🎯 Mục tiêu dự án
- Chuẩn hóa và nâng cấp toàn bộ hệ thống quản trị khách hàng, công việc, nhân sự và văn bản lên **Odoo 20.0**.
- Liên thông nghiệp vụ tự động giữa **Đơn hàng – Tồn kho – Hóa đơn/Công nợ – Văn bản hợp đồng – Giao việc KPI**.
- Xây dựng **Trung Tâm Điều Hành ERP (Executive Bento Dashboard)** theo thời gian thực bằng OWL 3.
- Tích hợp **Trợ lý AI & OCR** kèm tầng **Quản trị Bảo mật AI (AI Governance: DLP/PII Masking, Audit Log, Backup & Restore, Domain Gate)**.
- Cung cấp **Cổng Web Khách hàng** (`customer-management-web`) kết nối trực tiếp tới Odoo 20.

---

## 🏗️ 2. Kiến trúc hệ thống

### 2.1. Các phân hệ ERP cốt lõi (Odoo 20)

#### 📊 **Customer Management** (`addons/customer_management`)
Module CRM & bán hàng cốt lõi, tự động hóa quy trình từ đơn hàng đến công nợ và kho vận.
- ✅ Quản lý Khách hàng, Khách hàng tiềm năng, Danh mục & Sản phẩm (cảnh báo tồn kho thấp `is_low_stock`)
- ✅ Quản lý Chi tiết dòng đơn hàng (`khach_hang.order.line`), Hóa đơn & Công nợ (`khach_hang.invoice`)
- ✅ Gán Nhân viên phụ trách (`salesperson_id` liên kết `nhan_vien`)
- ✅ **Tự động hóa khi xác nhận đơn (`action_confirm`)**: kiểm tra & trừ tồn kho (hoàn kho khi hủy), sinh Văn bản hợp đồng đi (`van_ban_di`), tự động tạo Công việc giao cho nhân viên
- ✅ Bảo mật API: **JWT Secret** lưu trong `ir.config_parameter` & **401 Auth Guard** cho các route `/api/*` nhạy cảm

#### 📋 **Task Management** (`addons/task_management`)
Module quản lý công việc, tiến độ dự án và KPI nhân sự chuẩn Odoo 20.
- ✅ Giao diện Kanban (`<t t-name="card">`), List, Form (`<chatter/>`), Graph & Pivot
- ✅ Theo dõi giờ dự kiến/thực tế (`estimated_hours`, `actual_hours`), cảnh báo quá hạn (`is_overdue`)
- ✅ Tự động tạo Task khi đơn hàng được xác nhận

#### 👥 **Quản lý Nhân sự & Văn bản** (`addons/nhan_su`, `addons/quan_ly_van_ban`)
- ✅ Bộ dữ liệu mẫu **1.000 nhân viên** (`NV0001`–`NV1000`) phục vụ thống kê và kiểm thử tải
- ✅ Liên kết tài khoản đăng nhập (`user_id` → `res.users`), tạo tài khoản nhân viên 1-click (`nv0001`, `nv0002`)
- ✅ Quản lý Văn bản đến / Văn bản đi và lưu trữ tự động hợp đồng phát sinh từ đơn hàng

#### 📈 **Trung Tâm Điều Hành ERP** (`addons/erp_dashboard`)
- ✅ Giao diện **Executive Bento Dashboard** (OWL 3) với Hero Banner & Quick Launch Dock 6 phím tắt
- ✅ 6 thẻ KPI bấm mở trực tiếp từng phân hệ (Doanh thu, Công nợ, CRM, Công việc, Nhân sự/Văn bản, Tồn kho)
- ✅ Biểu đồ Donut SVG phân bổ trạng thái đơn hàng, thanh thu hồi công nợ, tiến độ công việc & thống kê bảo mật AI

#### 🤖 **Trợ lý AI, OCR & Quản trị Bảo mật AI** (`addons/ai_assistant`, `addons/ai_governance`, `addons/chatbot_support`)
- ✅ Chatbot AI toàn màn hình & nút chat nổi, vẽ biểu đồ Chart.js, xuất Excel/CSV, OCR tài liệu ra thẻ xem trước
- ✅ Local ERP Fallback Engine truy xuất trực tiếp dữ liệu ORM khi không dùng API ngoài
- ✅ **AI Governance**: Che dữ liệu nhạy cảm PII/DLP, nhật ký bất biến (`ai.audit.log`), sao lưu & khôi phục 1-click kèm xác thực mật khẩu Admin (`ai.audit.backup`), cổng lọc chủ đề ERP 3 lớp, Cache 10 phút, Daily Quota & Kill Switch

---

### 2.2. Cổng Web Khách hàng (`customer-management-web/`)
- 🌐 Giao diện web cho khách hàng (`index.html`, `products.html`, `account.html`, `contact.html`, `about.html`)
- 🔗 Kết nối trực tiếp với Odoo 20 qua `py_proxy.py` (cổng `3000`)

---

## 🔧 3. Công nghệ sử dụng

<div align="center">

### Hệ điều hành & Cơ sở dữ liệu
[![Ubuntu](https://img.shields.io/badge/Ubuntu-E95420?style=for-the-badge&logo=ubuntu&logoColor=white)](https://ubuntu.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-316192?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)

### Backend Framework
[![Odoo](https://img.shields.io/badge/Odoo_20-714B67?style=for-the-badge&logo=odoo&logoColor=white)](https://www.odoo.com/)
[![Python](https://img.shields.io/badge/Python_3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)

### Frontend
[![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)
[![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)](https://html.spec.whatwg.org/)
[![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=for-the-badge&logo=css3&logoColor=white)](https://www.w3.org/Style/CSS/)

</div>

---

## 🚀 4. Hướng dẫn chạy nhanh (Ubuntu / WSL)

### 4.1. Khởi động Odoo 20 ERP (`http://localhost:8069`)
```bash
./start.sh
```
- **Tài khoản quản trị:** `admin` / `admin`
- **Tài khoản nhân viên mẫu:** `nv0001` / `123456` hoặc `nv0002` / `123456`

### 4.2. Khởi động Cổng Web Khách hàng (`http://localhost:3000`)
```bash
cd customer-management-web
python3 py_proxy.py
```

---

<div align="center">
    <sub>Thực hiện bởi <b>Nhóm 8 — Lớp KHMT 17-01</b> · Khoa Công nghệ Thông tin · Trường Đại học Đại Nam</sub>
</div>
