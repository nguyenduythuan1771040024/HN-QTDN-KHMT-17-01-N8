<div align="center">
    <p>
        <img src="docs/logo/aiotlab_logo.png" alt="AIoTLab Logo" width="150"/>
        &nbsp;&nbsp;&nbsp;
        <img src="docs/logo/fitdnu_logo.png" alt="Faculty of IT - DaiNam University" width="160"/>
        &nbsp;&nbsp;&nbsp;
        <img src="docs/logo/dnu_logo.png" alt="DaiNam University Logo" width="180"/>
    </p>
    <h2>HỆ THỐNG QUẢN TRỊ DOANH NGHIỆP ERP &amp; UNIFIED MARKETING HUB — NHÓM 8 (HN-QTDN-KHMT-17-01-N8)</h2>
    <p>
        <strong>Học phần:</strong> Hội nhập và Quản trị Phần mềm Doanh nghiệp ·
        <strong>Lớp:</strong> KHMT 17-01 ·
        <a href="https://dainam.edu.vn/vi/khoa-cong-nghe-thong-tin">Khoa Công nghệ Thông tin — Trường Đại học Đại Nam</a>
    </p>
    <p>
        <img src="https://img.shields.io/badge/Odoo-20.0%20Community-3B6790?style=flat-square" alt="Odoo 20"/>
        <img src="https://img.shields.io/badge/Frontend-OWL%203-2D8A7E?style=flat-square" alt="OWL 3"/>
        <img src="https://img.shields.io/badge/Flagship-Unified%20Marketing%20Hub%205--in--1-1F6B4E?style=flat-square" alt="Unified Marketing Hub"/>
        <img src="https://img.shields.io/badge/Python-3.12-3B6790?style=flat-square" alt="Python 3.12"/>
        <img src="https://img.shields.io/badge/PostgreSQL-16%2B-4B6075?style=flat-square" alt="PostgreSQL 16+"/>
        <img src="https://img.shields.io/badge/OS-Ubuntu%20%2F%20WSL2%20%2F%20Arch-243742?style=flat-square" alt="Linux / WSL2"/>
        <img src="https://img.shields.io/badge/License-LGPL--3-2E7D63?style=flat-square" alt="LGPL-3"/>
    </p>
</div>

---

## 1. Tổng quan hệ thống

**DaiNam Tech ERP** là hệ thống hoạch định nguồn lực doanh nghiệp tổng thể gồm **11 phân hệ tích hợp** xây dựng trên nền tảng **Odoo 20.0 Community (OWL 3)** kết hợp **Cổng Web Khách hàng độc lập (`:3000`)**, trong đó **Unified Marketing Hub (`unified_marketing_hub`)** là **phân hệ chủ lực (flagship)** dẫn dắt toàn bộ hành trình tăng trưởng từ thu hút khách hàng đa kênh đến chốt đơn, chăm sóc, quản trị nhân sự, văn bản và báo cáo điều hành.

### Điểm nâng cấp nổi bật của toàn hệ thống
- **Phân hệ chủ lực — Unified Marketing Hub (Hợp nhất 5-trong-1):** Tích hợp trọn vẹn **Email Marketing**, **SMS Brandname / Zalo ZNS**, **Dynamic Marketing Card (Pillow tiếng Việt + OpenGraph)**, **Social Marketing & Omnichannel Inbox** và **Visual Workflow Automation kéo-thả** trong một giao diện thống nhất trên nền **OWL 3**, giữ chuẩn **Single Source of Truth** trực tiếp với dữ liệu khách hàng CRM (`khach_hang.customer`, `khach_hang.potential_customer`).
- **Liên thông nghiệp vụ 2 chiều khép kín trên cả 11 phân hệ:**
  - Khách bấm link UTM / Marketing Card → Web Portal tự ghi nhận UTM → gửi Liên hệ / Đặt đơn → tạo Lead / Đơn hàng gắn Chiến dịch → trừ kho, sinh Hóa đơn, lập Hợp đồng (`van_ban_di`), giao Task KPI (`task.management.task`) cho `nhan_vien` ít việc nhất → tự động ghi nhận ROI quy kết và **dừng khẩn cấp (Exit Criteria)** các luồng Automation giục mua hàng.
  - Khách có nguy cơ rời bỏ cao (`Churn Risk`) tự kích hoạt chiến dịch **Win-back**; khách có khiếu nại mở ở **Chatbot CSKH** hoặc phản hồi tiêu cực chưa xử lý tự động được **tạm dừng tin quảng cáo**.
  - Duyệt ngân sách chiến dịch Marketing tự động lưu Quyết định/Tờ trình sang **Quản lý Văn bản (`van_ban_di`)**.
- **An toàn kỹ thuật & Tuân thủ pháp lý Việt Nam (Production-Grade):**
  - **Outbox Pattern (`SELECT ... FOR UPDATE SKIP LOCKED`)** + Lease Lock + Staleness TTL + **Dead-Letter Queue (`mkt.dlq`)** chống gửi trùng khi crash/retry.
  - **Flow Versioning** khóa đồ thị khi đang chạy (drain khách cũ an toàn), **Idempotency** cứng `UNIQUE(participant_id, node_id)`, **Anti-Infinite Loop** (`skip_mkt_automation`, `max_entry_per_record`, `cooldown`).
  - **Bot Click Filter** (lọc Mail Scanner UA & click `< 2s`), **State Priority Hierarchy** (chống webhook trễ ghi đè ngược), **Attribution Model** (`Last-Touch` / `First-Touch` / `Linear` chống đếm trùng doanh thu).
  - **Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 & NĐ 356/2025/NĐ-CP** (lưu bằng chứng `mkt.consent.log`, im lặng không phải là đồng ý, khử nhận dạng PII) và **NĐ 91/2020/NĐ-CP** (khung giờ `07:00–22:00 Asia/Ho_Chi_Minh`, tối đa `3 SMS / 3 Email` quảng cáo mỗi 24h, loại trừ DNC, bắt buộc chân trang từ chối).
- **Trí tuệ nhân tạo có kiểm soát (AI Governance):** Hỗ trợ cả LLM API ngoài lẫn Local ERP ORM Engine (chạy mượt không cần API Key); tích hợp 12 AI Tools (gồm 3 tool Marketing ROI/Funnel/DLQ), DLP che SĐT/Email, Domain Gate, Cache 10 phút, Audit Log bất biến, Backup/Restore xác thực Admin và bắt buộc **Human-in-the-loop (`draft`)** cho nội dung Marketing do AI tạo.
- **Dữ liệu & Giao diện chuẩn Việt Nam:** Tự động nạp **1.000 nhân viên** chuẩn **CCCD 12 chữ số Bộ Công An**, chuẩn hóa ngày **`dd/MM/yyyy`**, bảng màu **Calm Nordic Slate** (`#F6F8FB`, `#3B6790`, `#2D8A7E`) đồng bộ toàn bộ Backend Odoo & 5 trang Web Portal.

---

## 2. Kiến trúc tổng thể & Liên thông dữ liệu

```mermaid
flowchart TB
    subgraph PORTAL["Cổng Web Khách hàng (:3000)"]
        WUI["5 trang Web Portal (DaiNam Tech)<br/>Auto-capture UTM · Consent Checkbox · Account Privacy"]
        WIDGET["Chatbot CSKH Widget (Zero-Trust)"]
        PROXY["py_proxy.py<br/>Proxy /api/* · /chatbot/* · /mkt/*"]
        WUI --> PROXY
        WIDGET --> PROXY
    end

    subgraph ODOO["Odoo 20.0 ERP Core (:8069)"]
        subgraph MKT["★ UNIFIED MARKETING HUB (Phân hệ chính)"]
            CMD["Command Center ROI & Funnel 5 tầng"]
            WF["Visual Workflow Builder (OWL 3 + Versioning)"]
            STU["Content · SMS GSM-7/UCS-2 · Pillow Card · Social Inbox"]
            OUT["Outbox Queue (SKIP LOCKED) · DLQ · Luật 91/2025 & NĐ 91/2020"]
        end

        DASH["Tổng quan ERP<br/>(Executive Bento Dashboard)"]
        CRM["Bán hàng & CRM<br/>Customer · Lead · Order · Invoice<br/>Kho · Feedback · Churn Risk"]
        TASK["Quản lý Công việc KPI<br/>(Kanban · Auto-assign · Escalation)"]
        HR["Quản lý Nhân sự<br/>(1.000 Hồ sơ CCCD 12 số · Phòng ban)"]
        DOC["Quản lý Văn bản<br/>(Văn bản đến / đi · Tờ trình · Hợp đồng)"]
        AI["Trợ lý AI & OCR + Kiểm soát AI<br/>(12 Tools · DLP · Audit · Kill Switch)"]
        BOT["Chatbot CSKH<br/>(Zero-Trust RAG · Complaint Guard · Daily Summary)"]
    end

    subgraph STORE["Lưu trữ & Tích hợp ngoài"]
        PG[("PostgreSQL 16+<br/>DB: erp_nhom8 + Auto Backup")]
        GW["Channel Gateways<br/>(Sandbox / SMTP · eSMS · Zalo ZNS · Meta API)"]
        LLM["LLM API ngoài (Tùy chọn)<br/>OpenAI / Gemini Vision"]
    end

    PROXY <-->|"UTM / Contact / Order / Privacy / Card OG"| MKT
    PROXY <-->|"JWT REST API"| CRM
    PROXY <-->|"Zero-Trust RAG"| BOT

    MKT <-->|"CDP · Lead Score · Convert Remap · ROI · Exit Criteria"| CRM
    MKT -->|"Auto-create Task KPI"| TASK
    MKT <-->|"Trưởng CD · Phê duyệt · Phòng ban"| HR
    MKT -->|"Quyết định duyệt CD (van_ban_di)"| DOC
    MKT <-->|"AI Copy Draft (DLP) & 3 Marketing Tools"| AI
    MKT <-->|"Social → CSKH & Chặn QC khi khiếu nại mở"| BOT
    MKT -->|"KPI Marketing & ROI"| DASH
    CRM <--> TASK
    CRM --> DOC
    CRM --> DASH
    OUT --> GW
    MKT & CRM & HR & DOC & AI & BOT --> PG
    AI -.->|"Khi cấu hình Key"| LLM
```

---

## 3. Danh mục 11 phân hệ ERP & Cổng Web Khách hàng

| STT | Phân hệ | Thư mục | Vai trò & Tính năng cốt lõi |
|---:|---|---|---|
| **1** | **★ Unified Marketing Hub (Chính)** | `addons/unified_marketing_hub` | **Phân hệ chủ lực 5-trong-1:** Command Center ROI & Phễu 5 tầng, Visual Workflow Builder kéo-thả (Flow Versioning + Dry-Run), Email/SMS-ZNS/Pillow Marketing Card Studio, Social Publisher & Omnichannel Inbox, Outbox `SKIP LOCKED` + DLQ, Bot Filter, Attribution (`Last/First/Linear`), Luật 91/2025/QH15 & NĐ 91/2020/NĐ-CP. *(Chi tiết xem [addons/unified_marketing_hub/README.md](addons/unified_marketing_hub/README.md))* |
| 2 | **Tổng quan ERP** | `addons/erp_dashboard` | Executive Bento Dashboard thời gian thực (OWL 3): Doanh thu, Công nợ, **Marketing Hub ROI**, Công việc KPI, Tồn kho thấp, Nhân sự, Bảo mật AI Governance & thanh Quick Launch. |
| 3 | **Bán hàng & CRM** | `addons/customer_management` | Khách hàng, Lead, Sản phẩm & Tồn kho, Đơn hàng, Hóa đơn công nợ, Phản hồi phân tích cảm xúc, Churn Detection Cron, REST API JWT, tab **Hành trình Marketing & Consent** & khử nhận dạng PII. |
| 4 | **Quản lý Công việc** | `addons/task_management` | Kanban kéo-thả, Graph/Pivot; tự tạo & đồng bộ Task từ Đơn hàng và từ **Automation / Chiến dịch Marketing**; phân bổ cân bằng tải nhân sự & Cron Escalation quá hạn. |
| 5 | **Quản lý Nhân sự** | `addons/nhan_su` | Phòng ban, Chức vụ, Chứng chỉ, Lịch sử công tác; tự động nạp **1.000 nhân viên** chuẩn CCCD 12 chữ số, ngày sinh `dd/MM/yyyy`; gắn Trưởng chiến dịch & Người duyệt ngân sách Marketing. |
| 6 | **Quản lý Văn bản** | `addons/quan_ly_van_ban` | Loại văn bản, Văn bản đến & Văn bản đi; tự động lưu Hợp đồng đơn hàng và **Quyết định phê duyệt chiến dịch/ngân sách Marketing (`QĐ-MKT/*`)**. |
| 7 | **Trợ lý AI & OCR** | `addons/ai_assistant` | Chatbot AI toàn trang & nổi hỗ trợ 12 Tool Calling (gồm 3 tool Marketing ROI, Funnel, DLQ/Compliance), vẽ Chart.js, xuất Excel/CSV, Vision OCR tạo Nhân viên / Văn bản đến; tích hợp sinh nội dung Draft trong Marketing Studio. |
| 8 | **Kiểm soát AI** | `addons/ai_governance` | Chính sách bảo mật, Kill Switch, Domain Gate (nhận diện đầy đủ nghiệp vụ ERP + Marketing), DLP che SĐT/Email, Cache 10 phút, Audit Log bất biến & Backup/Restore xác thực mật khẩu Admin. |
| 9 | **Chatbot CSKH** | `addons/chatbot_support` | Chatbot Zero-Trust RAG (KB + sản phẩm + đơn hàng cá nhân JWT), cờ `has_open_complaint` tự động tạm dừng tin quảng cáo khi khách khiếu nại, Cron AI Daily Summary tích hợp KPI Marketing. |
| 10 | **Sao lưu tự động** | `addons/auto_backup` | Tự động sao lưu toàn bộ CSDL `erp_nhom8` (gồm cả 15 bảng `mkt_*`) định kỳ cục bộ hoặc SFTP. |
| 11 | **Giao diện Backend** | `addons/muk_web_theme` | Thanh điều hướng AppsBar đồng bộ Calm Nordic Slate trên Odoo 20 Community. |

---

## 4. Quy trình Marketing & Nghiệp vụ liên thông chuẩn (End-to-End)

```mermaid
flowchart LR
    S1["1. Thiết lập CDP & Consent<br/>Chuẩn hóa E.164/Email<br/>Khử trùng & Luật 91/2025"] --> S2["2. Tạo Chiến dịch & Nội dung<br/>UTM · Email A/B · SMS GSM-7<br/>Pillow Card · AI Draft (DLP)"]
    S2 --> S3["3. Guardrail & Phê duyệt<br/>Kiểm tra Tồn kho · Ngân sách<br/>Duyệt 2 lớp → Lưu QLVB"]
    S3 --> S4["4. Phát hành & Automation<br/>Outbox SKIP LOCKED · Quiet Hours<br/>Freq Cap 3/24h · Visual Flow"]
    S4 --> S5["5. Tương tác & Lọc Bot<br/>Open · Click (<2s lọc Bot)<br/>Share Card OG · Social Inbox"]
    S5 --> S6["6. Chuyển đổi & Chốt đơn ERP<br/>Lead Score · Task KPI Sale<br/>Order → Trừ kho · Hóa đơn · HĐ"]
    S6 --> S7["7. Exit Criteria & ROI<br/>Dừng Automation khi đã mua<br/>Quy kết Doanh thu (Không đếm trùng)"]
```

1. **Chuẩn hóa & Tuân thủ (CDP):** Gom khách từ `khach_hang.customer` và `khach_hang.potential_customer`, chuẩn hóa SĐT về E.164 (`+84...`) và Email chữ thường, khử trùng theo địa chỉ chuẩn hóa, đối chiếu bằng chứng `mkt.consent.log` (Luật 91/2025) và loại trừ Opt-out/DNC.
2. **Sáng tạo nội dung có kiểm soát (Studio):** Thiết kế Email HTML (cảnh báo >102KB), soạn SMS/Zalo ZNS (cảnh báo nhảy bảng mã `UCS-2` 70 ký tự & ước tính chi phí), render thẻ **Dynamic Marketing Card** (Pillow tiếng Việt 1200×630, link UUID chống IDOR), đăng bài Social đa kênh hoặc nhờ **Trợ lý AI** viết nháp (che PII qua DLP, khóa `draft` chờ duyệt).
3. **Chốt chặn Ngân sách & Pháp lý (Guardrail):** Kiểm tra tồn kho sản phẩm quảng bá, kiểm tra `estimated_cost > budget` (nếu vượt tự khóa `pending_approval` chờ Quản lý duyệt 2 lớp). Khi duyệt/chạy, tự động sinh Quyết định sang `van_ban_di`.
4. **Phát hành an toàn & Tự động hóa:** Đẩy vào Outbox `mkt.dispatch.queue` (bốc job bằng `FOR UPDATE SKIP LOCKED`, giữ lease chống gửi trùng, tự dời lịch ngoài khung `07:00–22:00` sang `07:00` sáng hôm sau, chặn vượt 3 tin/24h, lỗi vượt retry đẩy sang `mkt.dlq`), hoặc chạy qua **Visual Workflow Automation** có Flow Versioning & Idempotency.
5. **Thu thập tương tác & Chốt đơn liên thông:** Mọi lượt mở/click (đã lọc Bot `< 2s`/scanner), chia sẻ Card hay bình luận Social đều tăng `lead_score`, 1-click tạo Lead CRM / Task KPI Sale / đẩy sang Chatbot CSKH.
6. **Exit Criteria & Đo lường ROI thực:** Khi khách xác nhận đơn hàng (hoặc Opt-out / mở khiếu nại ở Chatbot CSKH), hệ thống **tự động hủy các bước nhắc mua đang chờ**, đồng thời quy kết chính xác 100% doanh thu theo mô hình `Last-Touch` / `First-Touch` / `Linear` lên **Command Center** và **Tổng quan ERP**.

---

## 5. Hướng dẫn cài đặt, khởi chạy & vận hành

### 5.1. Trên Ubuntu / WSL2 (Tự động 1 lệnh)
```bash
git clone https://github.com/nguyenduythuan1771040024/HN-QTDN-KHMT-17-01-N8.git
cd HN-QTDN-KHMT-17-01-N8
./start.sh
```
Script `./start.sh` tự động cài gói hệ thống, khởi động PostgreSQL, tạo `venv` Python 3.12 qua `uv`, sinh `odoo-wsl.conf` trỏ về database **`erp_nhom8`** và cài đủ **11 module ERP** kèm dữ liệu mẫu.

### 5.2. Trên Arch Linux
```bash
sudo pacman -S --needed postgresql cyrus-sasl uv
sudo -u postgres initdb -D /var/lib/postgres/data
sudo systemctl enable --now postgresql
sudo -u postgres createuser --createdb "$USER"

cd HN-QTDN-KHMT-17-01-N8
uv venv --python 3.12 venv
uv pip install --python venv/bin/python -r requirements.txt
venv/bin/python odoo-bin.py -c odoo-wsl.conf -d erp_nhom8 \
  -i nhan_su,quan_ly_van_ban,customer_management,task_management,ai_governance,ai_assistant,erp_dashboard,chatbot_support,auto_backup,muk_web_theme,unified_marketing_hub \
  --without-demo --stop-after-init
venv/bin/python odoo-bin.py -c odoo-wsl.conf
```

### 5.3. Khởi chạy Cổng Web Khách hàng (`http://localhost:3000`)
Mở terminal thứ hai:
```bash
cd HN-QTDN-KHMT-17-01-N8/customer-management-web
./start.sh   # hoặc: python3 py_proxy.py
```

---

## 6. Thông tin truy cập & Thao tác cơ bản nhanh

### 6.1. Địa chỉ truy cập & Tài khoản mặc định

| Hệ thống | URL | Vai trò | Tài khoản | Mật khẩu |
|---|---|---|---|---|
| **Odoo 20 ERP & Marketing Hub** | `http://127.0.0.1:8069` | Quản trị viên / Quản lý MKT | `admin` | `admin` |
| **Odoo 20 ERP** | `http://127.0.0.1:8069` | Nhân viên nội bộ (DLP) | `nv0001` / `nv0002` | `123456` |
| **Cổng Web Khách hàng** | `http://localhost:3000` | Khách hàng doanh nghiệp | `techstartup` / `huongviet` / `vinaland` / `fashionhub` | `123456` |

### 6.2. Lộ trình thao tác nhanh trong 5 phút
1. **Xem toàn cảnh ROI & Phễu 5 tầng:** Đăng nhập `admin` → Sidebar chọn **Marketing Hub** (`Command Center & ROI`) → thử chuyển bộ chọn Attribution (`Last-Touch` / `First-Touch` / `Linear`) để xem doanh thu `130 Tr ₫` phân bổ lại theo thời gian thực mà không đếm trùng.
2. **Thiết kế & Mô phỏng luồng tự động:** Menu **Automation & Social → Visual Workflow Builder** → kéo-thả vị trí node trên Canvas → bấm **▶ Dry-Run Simulator** → bấm **+ Tạo Version mới** để xem cơ chế Flow Versioning khóa cấu trúc bản đang chạy và mở Draft bản mới.
3. **Thử nghiệm 4-trong-1 Studio & Inbox:** Menu **Chiến dịch & Nội dung → Studio**:
   - **Tab Email:** bấm **✨ AI Soạn (DLP → Draft)** → xem nội dung tạo ra bị khóa ở `draft` → bấm **✓ Duyệt phát hành**.
   - **Tab SMS/ZNS:** gõ thử chữ tiếng Việt có dấu hoặc dấu ngoặc cong `“` → thấy ngay cảnh báo `UCS-2 (70 ký tự)` & chi phí tăng → bấm **🧹 Chuẩn hóa ký tự Word**.
   - **Tab Dynamic Card:** nhập tên dài 42 ký tự tiếng Việt có dấu + `<script>` → bấm **🎴 Render Live Preview PNG** → bấm **Mở trang OG ↗** để xem trang chia sẻ công khai `/mkt/card/<slug>`.
   - **Tab Social & Inbox:** bấm **+ Tạo Lead CRM** hoặc **🤖 Đẩy Chatbot CSKH** trên bình luận khách hàng.
4. **Kiểm chứng Guardrail & Liên thông ERP:**
   - Mở chiến dịch **`MKT-FLASH-GUARD`** đang ở trạng thái **Chờ duyệt Ngân sách** → bấm **Phê duyệt Ngân sách (2 lớp)** → xem quyết định tự động tạo sang **Quản lý Văn bản (`van_ban_di`)**.
   - Mở **Trợ lý AI & OCR** → gõ *"Thống kê ROI các chiến dịch Marketing"* hoặc *"Kiểm tra hàng đợi lỗi DLQ và consent opt-out"* để nhận bảng, biểu đồ và file Excel.
   - Mở Cổng Web Khách hàng `http://localhost:3000/mkt/r/erp2026` → tự redirect sang `products.html` kèm UTM → đặt đơn hàng hoặc vào `account.html` mục **Quyền riêng tư** để bật/tắt Consent Email/SMS đồng bộ tức thời sang ERP.

---

## 7. Danh mục REST API & Public Marketing Routes

| Nhóm | Phương thức & Đường dẫn | Mô tả |
|---|---|---|
| **Marketing Public** | `GET /mkt/r/<short_code>` | Link Tracker rút gọn gắn UTM, lọc Bot Click, Fallback URL chống 404 |
| **Marketing Public** | `GET /mkt/px/<token>.gif` | Tracking pixel 1×1 GIF ghi nhận lượt mở Email (lọc Mail Scanner) |
| **Marketing Public** | `GET /mkt/card/<slug>` & `/image.png` | Trang chia sẻ Dynamic Marketing Card có OpenGraph `?v=<ts>` & ảnh PNG |
| **Marketing Public** | `POST /mkt/card/<slug>/share`, `GET /go` | Ghi nhận Share (cộng +15 Lead Score, kích hoạt Automation) & redirect CTA |
| **Marketing Public** | `GET/POST /mkt/preferences/<token>` | Trung tâm Quyền riêng tư & Hủy đăng ký 1 chạm (Luật 91/2025 & NĐ 91/2020) |
| **Marketing Public** | `POST /mkt/webhook/<provider>` | Webhook HMAC-SHA256 chống Retry Storm (`external_event_id` UNIQUE) |
| **Web Portal Public** | `GET /api/products`, `POST /api/public/contact` | Sản phẩm công khai & form Liên hệ tự nhận UTM + Consent opt-in chủ động |
| **Customer JWT** | `POST /api/auth/register`, `/login`, `/my-orders`, `POST /api/orders` | Xác thực JWT PBKDF2-SHA256, đặt đơn gắn UTM attribution |
| **Customer JWT** | `GET/POST /api/auth/marketing-preferences` | Khách hàng tự bật/tắt đồng ý nhận Email & SMS/ZNS theo từng kênh |
| **Chatbot Zero-Trust** | `POST /chatbot/api/chat/v2`, `/welcome`, `/rate` | Chatbot CSKH RAG (đánh giá 1–2 sao tự bật cờ khiếu nại tạm dừng QC) |
| **Staff Odoo** | `/api/customers`, `/api/orders`, `/api/statistics/overview` | Quản trị nghiệp vụ nội bộ (chặn `403` với JWT khách hàng) |

---

## 8. Kiểm thử tự động (13/13 PASS)

Chạy toàn bộ bộ kiểm thử lõi ERP và **6 Negative Test Case bắt buộc của Unified Marketing Hub**:

```bash
venv/bin/python odoo-bin.py -c odoo-wsl.conf -d erp_nhom8 \
  --test-tags unified_marketing_hub,erp_nhom8 --stop-after-init
```

Bao phủ đầy đủ:
- **6 kiểm thử lõi ERP (`customer_management`):** luồng Đơn hàng – Tồn kho – Hóa đơn – Văn bản đi – Hoàn kho, Churn Detection, Convert Lead, PBKDF2-SHA256, 1.000 nhân viên CCCD 12 số & `dd/MM/yyyy`, AI Governance DLP.
- **7 kiểm thử Unified Marketing Hub (gồm đủ 6 Negative Test Case):**
  1. Khử trùng SĐT liên nguồn (`09...`, `+849...`, `84 9...`) → đúng 1 dòng Outbox.
  2. Dừng khẩn cấp Automation khi Opt-out, xác nhận Đơn hàng (Goal Met) hoặc Khiếu nại CSKH.
  3. Chống vòng lặp vô hạn (`skip_mkt_automation` + `max_entry_per_record`) & khóa cấu trúc Flow Version đang chạy.
  4. Chịu lỗi Worker (`SKIP LOCKED` + lease lock không gửi trùng) & đẩy lỗi vượt ngưỡng vào DLQ.
  5. Biên nội dung: Card tiếng Việt 42 ký tự + `<script>` không lỗi font/XSS, fallback NULL không ra `None`, detect `GSM-7 ↔ UCS-2`.
  6. Quiet Hours `23:30 → 07:00` giờ VN, Frequency Cap `3/24h` (NĐ 91/2020) & Budget Guardrail khóa `pending_approval`.
  7. Bot Filter (`< 2s`), State Priority Hierarchy, Attribution không đếm trùng doanh thu, Convert Remap, AI Copy khóa `draft` & tự sinh `van_ban_di`.

---

## 9. Cấu trúc thư mục dự án

```text
HN-QTDN-KHMT-17-01-N8/
├── addons/
│   ├── unified_marketing_hub/   # ★ Phân hệ chính: Marketing Hub 5-in-1 (15 models, 6 services, 3 OWL 3 apps)
│   ├── erp_dashboard/           # Trung Tâm Điều Hành ERP (OWL 3) & Calm Nordic Slate Theme
│   ├── customer_management/     # CRM, Đơn hàng, Kho, Hóa đơn, Churn AI & JWT REST API
│   ├── task_management/         # Quản lý Công việc Kanban, KPI & Escalation Cron
│   ├── nhan_su/                 # Quản lý Nhân sự (1.000 hồ sơ CCCD 12 số & dd/MM/yyyy)
│   ├── quan_ly_van_ban/         # Quản lý Văn bản đến / đi, Hợp đồng & QĐ chiến dịch
│   ├── ai_assistant/            # Trợ lý Chatbot AI (12 Tools), Chart.js, Excel & Vision OCR
│   ├── ai_governance/           # Kiểm soát Bảo mật AI (DLP, Domain Gate, Audit, Backup, Kill Switch)
│   ├── chatbot_support/         # Chatbot CSKH Zero-Trust RAG & AI Daily Summary
│   ├── auto_backup/             # Sao lưu cơ sở dữ liệu tự động
│   └── muk_web_theme/           # Giao diện Odoo 20 Community & AppsBar
├── customer-management-web/     # Cổng Web Khách hàng độc lập (5 trang + py_proxy.py hỗ trợ /mkt/*)
├── scripts/                     # Công cụ vận hành & seed nhân sự
├── odoo/                        # Lõi mã nguồn Odoo 20.0
├── odoo-bin.py                  # Điểm khởi chạy Odoo server
├── start.sh / stop.sh / status.sh / restart.sh
└── README.md
```

---

<div align="center">
    <sub>Thực hiện bởi <b>Nhóm 8 — Lớp KHMT 17-01</b> · Học phần <b>Hội nhập và Quản trị Phần mềm Doanh nghiệp</b><br/>Khoa Công nghệ Thông tin · Trường Đại học Đại Nam</sub>
</div>
