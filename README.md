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

Dự án **Hệ thống Quản trị Doanh nghiệp ERP (Nhóm 8 — Lớp KHMT 17-01)** được xây dựng, chuẩn hóa và nâng cấp toàn diện lên nền tảng **Odoo 20.0 (OWL 3)** trong học phần **Thực tập doanh nghiệp** tại Khoa Công nghệ Thông tin — Trường Đại học Đại Nam.

### 🎯 Mục tiêu dự án
- Chuẩn hóa toàn bộ hệ thống quản trị khách hàng, công việc, nhân sự và văn bản lên **Odoo 20.0** (`ir.access.csv`, `models.Constraint`, `ir.config_parameter` mới, OWL 3).
- Liên thông nghiệp vụ tự động giữa **Đơn hàng – Tồn kho – Hóa đơn/Công nợ – Văn bản hợp đồng – Giao việc KPI**.
- Xây dựng **Trung Tâm Điều Hành ERP (Executive Bento Dashboard)** theo thời gian thực bằng OWL 3.
- Tích hợp **Trợ lý AI & OCR** kèm tầng **Quản trị Bảo mật AI (AI Governance: DLP/PII Masking, Audit Log bất biến, Backup & Restore, Domain Gate, Kill Switch)**.
- Cung cấp **Cổng Web Khách hàng** (`customer-management-web`) kết nối trực tiếp tới Odoo 20 qua REST API có phân tách quyền JWT / Nhân viên ERP.

---

## 🏗️ 2. Kiến trúc hệ thống

### 2.1. Các phân hệ ERP cốt lõi (Odoo 20)

- **📊 Customer Management (`addons/customer_management`):** Khách hàng, Khách hàng tiềm năng, Sản phẩm & cảnh báo tồn kho thấp, Đơn hàng chi tiết (`khach_hang.order.line`), Hóa đơn/Công nợ (`khach_hang.invoice`), Phản hồi phân tích cảm xúc, Phát hiện rủi ro rời bỏ (`Churn Detection`), và REST API bảo mật JWT PBKDF2-SHA256 tách quyền Khách hàng / Nhân viên.
- **📋 Task Management (`addons/task_management`):** Kanban (`<t t-name="card">`), List, Form (`<chatter/>`), Graph & Pivot, theo dõi giờ dự kiến/thực tế, tự động tạo & đồng bộ trạng thái Task theo Đơn hàng, Cron Escalation & cảnh báo Telegram.
- **👥 Quản lý Nhân sự (`addons/nhan_su`):** Phòng ban, Chức vụ, Chứng chỉ, Lịch sử công tác, tự động nạp sẵn **1.000 nhân viên thật** khi cài đặt (tên người Việt tự nhiên khớp giới tính, số **CCCD 12 chữ số** chuẩn Bộ Công An khớp mã tỉnh/thế kỷ/giới tính/năm sinh VD `031205018890`, ngày sinh định dạng Việt Nam **`dd/MM/yyyy`** VD `28/11/2005`, SĐT & email riêng), kèm tài khoản đăng nhập mẫu (`nv0001`, `nv0002`) và script mở rộng quy mô (`scripts/seed_bulk_employees.py`).
- **📄 Quản lý Văn bản (`addons/quan_ly_van_ban`):** Loại văn bản, Văn bản đến / Văn bản đi kèm quy trình duyệt, tệp đính kèm, chatter và tự động sinh hợp đồng đi khi xác nhận đơn hàng.
- **📈 Trung Tâm Điều Hành ERP (`addons/erp_dashboard`):** Executive Bento Dashboard (OWL 3) tổng hợp doanh thu, công nợ, khách hàng/churn, tiến độ công việc, nhân sự/văn bản, tồn kho và thống kê AI Governance.
- **🤖 Trợ lý AI, OCR, Quản trị Bảo mật AI & Chatbot CSKH (`addons/ai_assistant`, `addons/ai_governance`, `addons/chatbot_support`):**
  - Chatbot AI nội bộ hỗ trợ Tool Calling, Chart.js, xuất Excel/CSV, Vision OCR và Local ERP ORM Engine (hoạt động ngay cả khi chưa nhập API key ngoài).
  - Quản trị AI (DLP che SĐT/Email, Audit Log bất biến, Backup & Restore kèm xác thực mật khẩu Admin, Domain Gate, Cache 10 phút, Quota & Kill Switch).
  - Cấu hình LLM ngay tại **Cài đặt → Trợ lý AI & OCR** (hoặc biến môi trường `AI_ASSISTANT_API_KEY`).
  - Chatbot RAG hỗ trợ khách hàng công khai theo nguyên tắc Zero-Trust (chỉ truy xuất Knowledge Base, danh mục sản phẩm công khai và đơn hàng của chính khách đăng nhập JWT).

### 2.2. Cổng Web Khách hàng (`customer-management-web/`)
- Giao diện khách hàng (`index.html`, `products.html`, `account.html`, `contact.html`, `about.html`) kết nối Odoo 20 qua `py_proxy.py` (cổng `3000`).

---

## 🚀 3. Hướng dẫn chạy nhanh trên Ubuntu / WSL2 (Database mặc định: `erp_nhom8`)

### 3.1. Khởi động Odoo 20 ERP (`http://localhost:8069`)
```bash
./start.sh
```
Script `./start.sh` sẽ tự động:
1. Cài đặt các gói hệ thống, khởi động PostgreSQL 16+, tạo môi trường ảo `venv` (Python 3.12) và cài `requirements.txt` (bao gồm `PyJWT`).
2. Tạo cấu hình `odoo-wsl.conf` trỏ về database mặc định **`erp_nhom8`** *(nếu máy đã từng chạy bản cũ `ttdn_odoo20` rồi `git pull`, script tự động chuyển cấu hình sang `erp_nhom8` mà không xóa DB cũ)*.
3. Tự động cài đủ cả **10 module**, chuẩn hóa định dạng ngày **`dd/MM/yyyy`** trên toàn hệ thống và nạp sẵn toàn bộ dữ liệu mẫu chân thực (bao gồm **1.000 nhân viên** với số CCCD 12 chữ số chuẩn).

- **Quản lý server:** `./status.sh` · `./stop.sh` · `./restart.sh`
- **Tài khoản quản trị ERP:** `admin` / `admin`
- **Tài khoản nhân viên ERP mẫu:** `nv0001` / `123456` (Nguyễn Minh Quang) · `nv0002` / `123456` (Trần Thị Thu Hà)
- **Tùy chọn mở rộng quy mô nhân sự cao hơn (VD: lên 2.000 nhân viên để test tải):**
```bash
venv/bin/python scripts/seed_bulk_employees.py --target 2000
```

### 3.2. Khởi động Cổng Web Khách hàng (`http://localhost:3000`)
```bash
cd customer-management-web
./start.sh
# hoặc: python3 py_proxy.py
```
- **Tài khoản khách hàng mẫu (Web Portal):** `techstartup` / `123456` · `huongviet` / `123456` · `vinaland` / `123456` · `fashionhub` / `123456` (hoặc tự đăng ký mới trực tiếp trên web).

---

<div align="center">
    <sub>Thực hiện bởi <b>Nhóm 8 — Lớp KHMT 17-01</b> · Khoa Công nghệ Thông tin · Trường Đại học Đại Nam</sub>
</div>
