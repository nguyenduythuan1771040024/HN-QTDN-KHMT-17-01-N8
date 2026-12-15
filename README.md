<div align="center">
    <p>
        <img src="docs/logo/aiotlab_logo.png" alt="AIoTLab Logo" width="150"/>
        &nbsp;&nbsp;&nbsp;
        <img src="docs/logo/fitdnu_logo.png" alt="Faculty of IT - DaiNam University" width="160"/>
        &nbsp;&nbsp;&nbsp;
        <img src="docs/logo/dnu_logo.png" alt="DaiNam University Logo" width="180"/>
    </p>
    <h2>HỆ THỐNG QUẢN TRỊ DOANH NGHIỆP ERP — NHÓM 8 (HN-QTDN-KHMT-17-01-N8)</h2>
    <p>
        <strong>Học phần:</strong> Hội nhập và Quản trị Phần mềm Doanh nghiệp ·
        <strong>Lớp:</strong> KHMT 17-01 ·
        <a href="https://dainam.edu.vn/vi/khoa-cong-nghe-thong-tin">Khoa Công nghệ Thông tin — Trường Đại học Đại Nam</a>
    </p>
    <p>
        <img src="https://img.shields.io/badge/Odoo-20.0%20Community-3B6790?style=flat-square" alt="Odoo 20"/>
        <img src="https://img.shields.io/badge/Frontend-OWL%203-2D8A7E?style=flat-square" alt="OWL 3"/>
        <img src="https://img.shields.io/badge/Python-3.12-3B6790?style=flat-square" alt="Python 3.12"/>
        <img src="https://img.shields.io/badge/PostgreSQL-16%2B-4B6075?style=flat-square" alt="PostgreSQL 16+"/>
        <img src="https://img.shields.io/badge/OS-Ubuntu%20%2F%20WSL2-243742?style=flat-square" alt="Ubuntu / WSL2"/>
        <img src="https://img.shields.io/badge/License-LGPL--3-2E7D63?style=flat-square" alt="LGPL-3"/>
    </p>
</div>

---

## 1. Tổng quan dự án

**DaiNam Tech ERP** là hệ thống hoạch định nguồn lực doanh nghiệp tổng thể được xây dựng, chuẩn hóa và tích hợp hoàn chỉnh trên nền tảng **Odoo 20.0 Community (OWL 3)** trong khuôn khổ học phần **Hội nhập và Quản trị Phần mềm Doanh nghiệp** tại Khoa Công nghệ Thông tin — Trường Đại học Đại Nam.

Hệ thống kết hợp giữa **lõi ERP doanh nghiệp 10 phân hệ** (Khách hàng & Bán hàng, Kho & Hóa đơn công nợ, Quản lý Công việc KPI, Quản lý Nhân sự 1.000 hồ sơ thực tế, Quản lý Văn bản hành chính, Trung Tâm Điều Hành Executive Dashboard, Trợ lý AI & Vision OCR, Kiểm soát Bảo mật AI Governance, Chatbot CSKH Zero-Trust và Sao lưu tự động) với **Cổng Web Khách hàng độc lập** giao tiếp qua REST API bảo mật JWT.

### Điểm nổi bật chính
- **Chuẩn hóa hoàn toàn Odoo 20.0 & OWL 3:** Sử dụng `ir.access.csv`, `models.Constraint`, API mới của `ir.config_parameter` (`get_str`/`get_bool`/`set_str`), OWL 3 (`proxy`, `signal`, `useProps`), thẻ `<list>`, `<chatter/>` và Kanban `<t t-name="card">`.
- **Liên thông nghiệp vụ tự động khép kín:** Xác nhận đơn hàng tự động kiểm tra & trừ tồn kho, sinh hóa đơn công nợ, tạo văn bản hợp đồng đi và giao việc KPI tới nhân sự phụ trách; hủy đơn tự động hoàn kho và hủy hóa đơn chưa thanh toán.
- **Dữ liệu chuẩn Việt Nam thực tế:**
  - Tự động khởi tạo **1.000 nhân viên thật** kèm số **CCCD 12 chữ số chuẩn Bộ Công An** (Thông tư 07/2016/TT-BCA: khớp chính xác mã tỉnh, thế kỷ + giới tính, năm sinh và 6 số định danh duy nhất), lịch sử công tác và chứng chỉ bằng cấp.
  - Chuẩn hóa định dạng ngày **`dd/MM/yyyy`** (VD: `28/11/2005`) đồng bộ trên toàn bộ giao diện Odoo 20, Dashboard, AI Assistant, xuất báo cáo Excel/CSV và Cổng Web Khách hàng.
- **Thiết kế giao diện đồng bộ Calm Nordic Slate:** Bảng màu sáng dịu mắt (`#F6F8FB` nền, `#3B6790` nhấn chính, `#2D8A7E` nhấn phụ), bộ 8 icon ứng dụng riêng biệt sắc nét và icon vector nét mảnh thống nhất giữa Odoo Backend và toàn bộ 5 trang Web Portal.
- **Trí tuệ nhân tạo có kiểm soát (AI Governance):** Hoạt động trực tiếp qua Local ERP ORM Engine ngay cả khi chưa nhập API Key ngoài; hỗ trợ mở rộng OpenAI/Gemini cho Vision OCR; trang bị đầy đủ DLP che SĐT/Email, Domain Gate, Cache 10 phút, Nhật ký bất biến, Sao lưu/Khôi phục xác thực mật khẩu Admin và Kill Switch.

---

## 2. Kiến trúc tổng thể hệ thống

```mermaid
flowchart LR
    subgraph Portal["Cổng Web Khách hàng (:3000)"]
        WebUI["5 trang Web Portal<br/>(DaiNam Tech)"]
        ChatWidget["Chatbot CSKH Widget<br/>(Zero-Trust)"]
        Proxy["py_proxy.py<br/>(Chặn tệp nguồn .py/.sh)"]
        WebUI --> Proxy
        ChatWidget --> Proxy
    end

    subgraph Odoo["Odoo 20.0 ERP Core (:8069)"]
        API["REST API & JWT PBKDF2-SHA256<br/>(Tách quyền Khách hàng / Nhân viên)"]
        Dash["Trung Tâm Điều Hành ERP<br/>(Executive Bento Dashboard - OWL 3)"]
        CoreERP["Nghiệp vụ cốt lõi<br/>CRM · Đơn hàng · Kho · Hóa đơn<br/>Công việc KPI · Nhân sự · Văn bản"]
        AILayer["Trợ lý AI & Vision OCR<br/>+ AI Governance (DLP / Audit / Backup)"]
        BotRAG["Chatbot Support RAG<br/>+ AI Daily Summary Cron"]
    end

    subgraph Data["Lưu trữ & Hệ thống"]
        PG[("PostgreSQL 16+<br/>DB mặc định: erp_nhom8")]
        LLM["LLM API bên ngoài (Tùy chọn)<br/>OpenAI / Gemini Vision"]
    end

    Proxy -->|HTTP / JSON-RPC| API
    Proxy -->|Zero-Trust RAG| BotRAG
    API --> CoreERP
    Dash --> CoreERP
    Dash --> AILayer
    AILayer --> CoreERP
    AILayer -.->|Khi cấu hình Key| LLM
    CoreERP --> PG
    BotRAG --> PG
    AILayer --> PG
```

---

## 3. Danh mục phân hệ ERP & Cổng Web Khách hàng

### 3.1. Các phân hệ Odoo 20 (`addons/`)

| STT | Phân hệ | Thư mục | Chức năng & Dữ liệu chính |
|---:|---|---|---|
| 1 | **Tổng quan ERP** | `addons/erp_dashboard` | Executive Bento Dashboard thời gian thực (OWL 3): doanh thu, công nợ đã thu/chờ thu, biểu đồ donut trạng thái đơn hàng, tiến độ công việc, tồn kho thấp, thống kê AI Governance và stylesheet đồng bộ toàn hệ thống. |
| 2 | **Khách hàng & Bán hàng** | `addons/customer_management` | Khách hàng, Khách hàng tiềm năng, Danh mục & Sản phẩm (cảnh báo tồn kho thấp), Đơn hàng chi tiết (`order.line`), Hóa đơn/Công nợ (`invoice`), Phản hồi phân tích cảm xúc, dự đoán rủi ro rời bỏ (`Churn Detection` Cron), REST API JWT. |
| 3 | **Quản lý Công việc** | `addons/task_management` | Kanban kéo-thả, List, Form (`<chatter/>`), Graph & Pivot; tự động tạo & đồng bộ trạng thái Task khi xác nhận/giao/hoàn thành đơn hàng; Cron Escalation cảnh báo & tự động tái phân công task quá hạn (hỗ trợ Telegram). |
| 4 | **Quản lý Nhân sự** | `addons/nhan_su` | Phòng ban, Chức vụ, Chứng chỉ bằng cấp, Lịch sử công tác; tự động nạp **1.000 nhân viên thật** qua `post_init_hook` với **CCCD 12 chữ số** chuẩn Bộ Công An, giới tính, ngày sinh `dd/MM/yyyy`, SĐT/Email duy nhất và tài khoản mẫu (`nv0001`, `nv0002`). |
| 5 | **Quản lý Văn bản** | `addons/quan_ly_van_ban` | Loại văn bản, Văn bản đến & Văn bản đi kèm luồng tiếp nhận/phê duyệt/phát hành/lưu trữ, tệp đính kèm, chatter và tự động sinh văn bản hợp đồng đi từ đơn hàng xác nhận. |
| 6 | **Trợ lý AI & OCR** | `addons/ai_assistant` | Chatbot AI dạng toàn trang & cửa sổ nổi hỗ trợ Tool Calling, vẽ biểu đồ Chart.js, xuất Excel/CSV, Vision OCR tạo nhanh Nhân viên (CCCD 12 số, ngày sinh `dd/MM/yyyy`) hoặc Văn bản đến; hoạt động sẵn qua Local ERP ORM Engine. |
| 7 | **Kiểm soát AI** | `addons/ai_governance` | Chính sách bảo mật & Kill Switch, Domain Gate chặn câu hỏi ngoài lề ERP, DLP tự động che SĐT/Email với người dùng thường, Cache 10 phút, Nhật ký kiểm toán bất biến (`ai.audit.log`) và Sao lưu/Khôi phục dữ liệu có xác thực mật khẩu Admin. |
| 8 | **Chatbot CSKH** | `addons/chatbot_support` | Chatbot hỗ trợ khách hàng công khai theo nguyên tắc Zero-Trust (Knowledge Base, sản phẩm & đơn hàng cá nhân của khách đã đăng nhập JWT), Cron tổng hợp báo cáo kinh doanh AI hàng ngày và tự động đề xuất bài viết KB từ đánh giá thấp. |
| 9 | **Sao lưu tự động** | `addons/auto_backup` | Cấu hình lịch sao lưu cơ sở dữ liệu tự động định kỳ (hỗ trợ lưu cục bộ và SFTP). |
| 10 | **Giao diện Backend** | `addons/muk_web_theme` | Thanh điều hướng ứng dụng (AppsBar), bộ màu Calm Nordic Slate, tương thích đa thiết bị cho Odoo 20 Community. |

### 3.2. Cổng Web Khách hàng (`customer-management-web/`)
- **5 trang giao diện thống nhất (DaiNam Tech):** `index.html` (Trang chủ), `products.html` (Danh mục giải pháp & tìm kiếm/lọc), `about.html` (Giới thiệu & đội ngũ), `contact.html` (Liên hệ tư vấn gửi trực tiếp vào CRM & FAQ), `account.html` (Quản lý hồ sơ, theo dõi đơn hàng, đổi mật khẩu).
- **Tính năng tích hợp:** Giỏ hàng & đặt hàng trực tiếp sang Odoo ERP, đăng ký/đăng nhập JWT an toàn, Chatbot CSKH nổi trên cả 5 trang và proxy Python (`py_proxy.py`) có cơ chế chặn truy cập tệp mã nguồn (`.py`, `.sh`, `.js` server).

---

## 4. Luồng nghiệp vụ liên thông tự động

```mermaid
flowchart TD
    A["Khách gửi form Liên hệ trên Web Portal"] --> B["Tạo Khách hàng tiềm năng (Lead)"]
    B --> C["Chuyển đổi thành Khách hàng CRM"]
    C --> D["Tạo Đơn hàng (Web Portal JWT hoặc Odoo)"]
    D --> E["Xác nhận Đơn hàng (action_confirm)"]
    E --> F["Kiểm tra & Trừ tồn kho sản phẩm"]
    E --> G["Tự động sinh Hóa đơn & Công nợ"]
    E --> H["Tự động sinh Văn bản Hợp đồng đi"]
    E --> I["Tự động giao Task KPI cho nhân sự"]
    I --> J["Cron Escalation kiểm tra quá hạn & tái phân công"]
    G --> K["Trung Tâm Điều Hành ERP cập nhật KPI thời gian thực"]
    F --> K
    J --> K
```

---

## 5. Kiến trúc Bảo mật & Quản trị AI

| Lớp bảo vệ | Cơ chế triển khai |
|---|---|
| **Phân tách quyền API (RBAC)** | Các route nội bộ (`/api/customers`, `/api/orders`, `/api/statistics/*`, thao tác quản trị) yêu cầu phiên đăng nhập nhân viên Odoo; khách hàng đăng nhập JWT bị chặn `403 Forbidden` khi gọi route nhân viên. |
| **Mã hóa mật khẩu & JWT** | Mật khẩu khách hàng Web Portal băm bằng `PBKDF2-HMAC-SHA256` kèm salt ngẫu nhiên; token ký bằng `PyJWT` (`HS256`) có thời hạn và kiểm tra hợp lệ ở mỗi yêu cầu. |
| **Chatbot CSKH Zero-Trust** | Khách vãng lai chỉ truy cập Knowledge Base và danh mục sản phẩm công khai; tuyệt đối không truy vấn dữ liệu nhân sự, danh sách khách hàng hay đơn hàng người khác. |
| **Bảo vệ API Key LLM** | Không hardcode API Key trong mã nguồn; lưu tại `ir.config_parameter` (chỉ Admin cấu hình trong **Cài đặt → Trợ lý AI & OCR**) hoặc biến môi trường `AI_ASSISTANT_API_KEY`. |
| **DLP & Kiểm soát AI** | Tự động che SĐT/Email với tài khoản không phải Admin, chặn câu hỏi ngoài phạm vi ERP (Domain Gate), kiểm tra magic bytes ảnh OCR, giới hạn số dòng xuất Excel/CSV và giới hạn tần suất (Rate Limit / Quota / Kill Switch). |
| **Audit Log & Backup** | Mọi truy vấn AI, xuất dữ liệu và thao tác ghi/xóa đều lưu nhật ký bất biến không cho phép sửa/xóa; mọi thao tác ghi/xóa qua AI đều tự động tạo bản sao lưu kèm xác thực mật khẩu Admin để khôi phục 1 chạm. |

---

## 6. Hướng dẫn cài đặt và vận hành (Ubuntu / WSL2)

Hệ thống sử dụng database PostgreSQL mặc định **`erp_nhom8`** cho toàn bộ thành viên khi `git clone` hoặc `git pull`.

### 6.1. Yêu cầu môi trường
- **Hệ điều hành:** Ubuntu 22.04 / 24.04 LTS (hoặc Windows WSL2 Ubuntu)
- **Công cụ nền:** Python 3.12+, PostgreSQL 16+, Git

### 6.2. Cài đặt và khởi chạy Odoo 20 ERP (`http://localhost:8069`)
```bash
git clone https://github.com/nguyenduythuan1771040024/HN-QTDN-KHMT-17-01-N8.git
cd HN-QTDN-KHMT-17-01-N8
./start.sh
```

Script `./start.sh` tự động thực hiện toàn bộ quy trình:
1. Kiểm tra/cài đặt các gói hệ thống, khởi động PostgreSQL 16+, tạo môi trường ảo `venv` và cài `requirements.txt` (bao gồm `PyJWT`).
2. Tạo file cấu hình `odoo-wsl.conf` trỏ về database mặc định **`erp_nhom8`** *(nếu máy từng chạy cấu hình cũ `ttdn_odoo20` trước khi `git pull`, script tự động cập nhật sang `erp_nhom8` mà không xóa dữ liệu cũ)*.
3. Tự động cài đặt đủ **10 module ERP**, chuẩn hóa định dạng ngày **`dd/MM/yyyy`** và khởi tạo sẵn toàn bộ dữ liệu mẫu (bao gồm **1.000 nhân viên** chuẩn CCCD 12 số).

**Lệnh quản lý tiến trình Odoo:**
```bash
./status.sh    # Kiểm tra trạng thái server & cổng 8069
./stop.sh      # Dừng Odoo an toàn
./restart.sh   # Khởi động lại Odoo
```

### 6.3. Khởi chạy Cổng Web Khách hàng (`http://localhost:3000`)
Mở một cửa sổ terminal khác trong thư mục dự án:
```bash
cd customer-management-web
./start.sh
# Hoặc chạy trực tiếp:
python3 py_proxy.py
```

### 6.4. Các cấu hình tùy chọn
- **Kích hoạt LLM API ngoài & Vision OCR:** Đăng nhập `admin` → vào **Cài đặt → Trợ lý AI & OCR** để nhập `Base URL`, `API Key` và `Model` (hoặc đặt biến môi trường `AI_ASSISTANT_API_KEY` trước khi chạy `./start.sh`). Khi chưa cấu hình API Key ngoài, Trợ lý AI vẫn truy vấn dữ liệu ERP bình thường qua Local ERP ORM Engine.
- **Mở rộng thêm nhân sự để kiểm thử tải (tùy chọn):**
  ```bash
  venv/bin/python scripts/seed_bulk_employees.py --target 2000
  ```

---

## 7. Tài khoản mẫu mặc định

| Hệ thống | Vai trò | Tài khoản | Mật khẩu | Ghi chú |
|---|---|---|---|---|
| **Odoo 20 ERP** (`:8069`) | Quản trị viên (Admin) | `admin` | `admin` | Toàn quyền quản trị ERP & AI Governance |
| **Odoo 20 ERP** (`:8069`) | Nhân viên nội bộ | `nv0001` | `123456` | Nguyễn Minh Quang (áp dụng DLP che PII) |
| **Odoo 20 ERP** (`:8069`) | Nhân viên nội bộ | `nv0002` | `123456` | Trần Thị Thu Hà (áp dụng DLP che PII) |
| **Cổng Web Khách hàng** (`:3000`) | Khách hàng doanh nghiệp | `techstartup` | `123456` | Công ty TNHH Công nghệ Khởi nghiệp Việt |
| **Cổng Web Khách hàng** (`:3000`) | Khách hàng doanh nghiệp | `huongviet` | `123456` | Công ty CP Thực phẩm Hương Việt |
| **Cổng Web Khách hàng** (`:3000`) | Khách hàng doanh nghiệp | `vinaland` | `123456` | Công ty CP Đầu tư BĐS VinaLand |
| **Cổng Web Khách hàng** (`:3000`) | Khách hàng doanh nghiệp | `fashionhub` | `123456` | Hệ thống Thời trang FashionHub |

---

## 8. Kiểm thử tự động

Chạy bộ kiểm thử tích hợp của dự án (`addons/customer_management/tests/test_erp_flows.py`) để xác minh luồng đơn hàng – tồn kho – hóa đơn – văn bản đi – hoàn kho, Churn Detection, mã hóa PBKDF2, bảo mật DLP AI, đủ 1.000 nhân viên chuẩn CCCD 12 chữ số và định dạng ngày `dd/MM/yyyy`:

```bash
venv/bin/python odoo-bin.py -c odoo-wsl.conf -d erp_nhom8 --test-tags erp_nhom8 --stop-after-init
```

---

## 9. Tài liệu REST API Cổng Khách hàng

| Nhóm quyền | Phương thức & Đường dẫn | Mô tả |
|---|---|---|
| **Public** | `GET /api/products`, `GET /api/product-categories` | Lấy danh sách giải pháp phần mềm và danh mục |
| **Public** | `POST /api/public/contact` | Gửi yêu cầu tư vấn từ trang Liên hệ tạo Lead CRM |
| **Public** | `POST /api/auth/register`, `POST /api/auth/login` | Đăng ký tài khoản và đăng nhập nhận JWT token |
| **Public / JWT** | `POST /chatbot/api/chat/v2`, `POST /chatbot/api/welcome` | Chatbot CSKH Zero-Trust (kèm tra cứu đơn hàng riêng nếu có JWT) |
| **Customer JWT** | `POST /api/auth/me`, `/api/auth/update-profile`, `/api/auth/change-password` | Xem, cập nhật hồ sơ cá nhân và đổi mật khẩu |
| **Customer JWT** | `POST /api/auth/my-orders`, `POST /api/orders` | Xem lịch sử đơn hàng và đặt đơn hàng mới |
| **Staff Odoo** | `GET/POST/PUT/DELETE /api/customers`, `/api/orders`, `/api/products`, `/api/statistics/overview` | Quản trị nghiệp vụ nội bộ (yêu cầu phiên nhân viên ERP) |

---

## 10. Cấu trúc thư mục dự án

```text
HN-QTDN-KHMT-17-01-N8/
├── addons/
│   ├── erp_dashboard/           # Trung Tâm Điều Hành ERP (OWL 3) & Theme Polish
│   ├── customer_management/     # CRM, Đơn hàng, Kho, Hóa đơn, Churn AI & REST API
│   ├── task_management/         # Quản lý Công việc Kanban, KPI & Escalation Cron
│   ├── nhan_su/                 # Quản lý Nhân sự (1.000 hồ sơ CCCD 12 số & dd/MM/yyyy)
│   ├── quan_ly_van_ban/         # Quản lý Văn bản đến / đi & Hợp đồng tự động
│   ├── ai_assistant/            # Trợ lý Chatbot AI, Tool Calling, Chart & Vision OCR
│   ├── ai_governance/           # Quản trị Bảo mật AI (DLP, Audit, Backup, Kill Switch)
│   ├── chatbot_support/         # Chatbot CSKH Zero-Trust RAG & AI Daily Summary
│   ├── auto_backup/             # Sao lưu cơ sở dữ liệu tự động
│   └── muk_web_theme/           # Giao diện Odoo 20 Community & AppsBar
├── customer-management-web/     # Cổng Web Khách hàng độc lập (5 trang + py_proxy.py)
├── scripts/
│   └── seed_bulk_employees.py   # Công cụ đồng bộ / mở rộng quy mô nhân sự
├── odoo/                        # Lõi mã nguồn Odoo 20.0
├── odoo-bin.py                  # Điểm khởi chạy Odoo server
├── odoo.conf.template           # Mẫu cấu hình mặc định (db_name = erp_nhom8)
├── requirements.txt             # Danh sách thư viện Python (bao gồm PyJWT)
├── start.sh / stop.sh / status.sh / restart.sh
└── README.md
```

---

<div align="center">
    <sub>Thực hiện bởi <b>Nhóm 8 — Lớp KHMT 17-01</b> · Học phần <b>Hội nhập và Quản trị Phần mềm Doanh nghiệp</b><br/>Khoa Công nghệ Thông tin · Trường Đại học Đại Nam</sub>
</div>
