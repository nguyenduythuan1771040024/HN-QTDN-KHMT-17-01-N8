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
        <img src="https://img.shields.io/badge/Marketing%20Engine-6%2B2%20Channels%20CQRS-1F6B4E?style=flat-square" alt="6+2 Channels"/>
        <img src="https://img.shields.io/badge/Tests-34%2F34%20PASS-166547?style=flat-square" alt="34/34 Tests PASS"/>
        <img src="https://img.shields.io/badge/Facebook%20Ads-3--Tier%20%2B%20Auto--Post%20%2B%20Sim%20%3A3002-1877F2?style=flat-square" alt="Facebook Ads 3-Tier & Simulator :3002"/>
        <img src="https://img.shields.io/badge/Hybrid%20AI-12%20ERP%20Capabilities-214E78?style=flat-square" alt="12 Hybrid AI Capabilities"/>
        <img src="https://img.shields.io/badge/Python-3.12-3B6790?style=flat-square" alt="Python 3.12"/>
        <img src="https://img.shields.io/badge/PostgreSQL-16%2B-4B6075?style=flat-square" alt="PostgreSQL 16+"/>
        <img src="https://img.shields.io/badge/OS-Ubuntu%20%2F%20WSL2%20%2F%20Arch-243742?style=flat-square" alt="Linux / WSL2"/>
        <img src="https://img.shields.io/badge/License-LGPL--3-2E7D63?style=flat-square" alt="LGPL-3"/>
    </p>
    <p>
        <strong>Tài liệu hướng dẫn chuyên sâu:</strong>
        <a href="docs/HUONG_DAN_MARKETING_HUB.md"><code>docs/HUONG_DAN_MARKETING_HUB.md</code></a>
        &nbsp;&bull;&nbsp;
        <a href="docs/HUONG_DAN_HE_SINH_THAI_AI.md"><code>docs/HUONG_DAN_HE_SINH_THAI_AI.md</code></a>
    </p>
</div>

---

## 1. Tổng quan hệ thống

**DaiNam Tech ERP** là hệ thống hoạch định nguồn lực doanh nghiệp tổng thể gồm **11 phân hệ tích hợp** xây dựng trên nền tảng **Odoo 20.0 Community (OWL 3)** kết hợp **kiến trúc 3 cổng đồng bộ thời gian thực**: **Odoo 20 ERP (`:8069`)**, **Cổng Web Khách hàng B2B (`:3000`)** và **Nền tảng Facebook Giả lập (`:3002`)** — cả 3 đều tự động khởi chạy bằng **1 lệnh `./start.sh`**. Trong đó **Marketing & Facebook Ads (`unified_marketing_hub`)** là **phân hệ chủ lực (flagship)** ưu tiên **Facebook Ads 3 Tầng & Auto-Post Engine ở vị trí số 1 trước 6+2 kênh chăm sóc**.

### Các trụ cột nâng cấp nổi bật (Đã kiểm định 34/34 bài test tự động)

- **Ưu tiên số 1 — Facebook Ads 3 Tầng, Auto-Post Engine & Nền tảng Facebook Giả lập (`:3002`):**
  - Kiến trúc chuẩn Meta Ads Manager 3 tầng: **Chiến dịch (`mkt.campaign`) → Nhóm Quảng cáo (`mkt.fb.adset` — 10 trạng thái phân phối, targeting B2B) → Bài đăng / Mẫu QC (`mkt.social.publication`)** cùng **4 Quy tắc Tự động bảo vệ ngân sách & tăng trưởng (`mkt.fb.automated.rule`)**: tự tắt CPA vượt trần, cảnh báo Mỏi QC (`Frequency > 3.5–4.0x`), tự tắt CTR thấp, tự Boost bài tự nhiên tương tác cao (`Auto-Boost`) và tự tắt khi hết tồn kho.
  - Màn hình OWL 3 **Trình Quản lý Facebook Ads & Auto-Post** (`fb_ads_manager`) gồm 4 tab: **Quản lý 3 Tầng & Live Preview Facebook**, **Tự động Đăng bài / Hẹn giờ & AI Lên Chuỗi 3 Bài**, **Hộp thư Bình luận 2 chiều (trả lời đồng bộ ngay lên `:3002`)**, và **Quy tắc Bảo vệ & Bảng Giả lập Nhanh**.
  - **Nền tảng Facebook Giả lập độc lập (`facebook-simulator-web/` — `http://localhost:3002`)** đồng bộ Webhook/REST 2 chiều về Odoo `:8069`: Feed Fanpage **DaiNam Tech**, nhãn **Được tài trợ**, ảnh `1200×630` động, **Thích / Yêu thích / Chia sẻ / Bình luận**, **Lead Form tức thì** (tạo thẳng CRM Lead + sự kiện Meta CAPI `Lead`), click CTA gắn **`fbclid`** dẫn sang Web `:3000` đặt hàng và **quy kết ngược đơn hàng / doanh thu / ROAS** về đúng bài đăng & Ad Set + gửi CAPI `Purchase`.
  - Tích hợp **Closed-Loop Growth Optimizer** (tối ưu traffic Web `:3000`, đề xuất tăng/giảm ngân sách chờ duyệt, nhật ký học hỏi & chẩn đoán AI).
- **Đồng bộ 100% Dữ liệu B2B Phần mềm Doanh nghiệp & Tối ưu UX 9 Ứng dụng:**
  - Thống nhất hoàn toàn **6 nhóm giải pháp B2B** (`ERP`, `CRM`, `Marketing & AI`, `HRM & Văn bản số`, `E-Commerce & POS`, `Mobile & Cloud`) và **15 giải pháp phần mềm doanh nghiệp** xuyên suốt Odoo `:8069` ↔ Web Portal `:3000` ↔ Chatbot KB ↔ QLVB ↔ Công việc ↔ Facebook `:3002`; loại bỏ hoàn toàn dữ liệu bán lẻ cũ (`clothing`/`food`/`electronics`).
  - Bổ sung **`Phòng Marketing & Tăng trưởng Số`** và trường lưu trữ `Phòng ban hiện tại` / `Chức vụ hiện tại` trên **1.000 hồ sơ nhân viên**.
  - Ẩn gọn các menu gốc tiếng Anh không dùng (`Discuss`, `Website`, `Link Tracker`, `Tests`) vào chế độ Debug; sắp xếp lại **9 ứng dụng tiếng Việt** logic trên AppsBar kèm **`<searchpanel>`** lọc trái, progressbar, biểu đồ **`<graph>` / `<pivot>`** trên CRM, Kho, Đơn hàng, Hóa đơn, Nhân sự, Văn bản và Công việc.
- **Động cơ 6+2 Kênh Chịu lỗi & Marketing Pro (sau Facebook Ads):**
  - Hỗ trợ **6 kênh chủ lực** (**Email SMTP STARTTLS HTML Card**, **Telegram Bot API**, **Zalo ZNS OpenAPI v2**, **Web Push W3C VAPID + Service Worker**, **In-App Inbox thời gian thực**, **Discord/Slack Webhook**) cùng **+2 kênh mở rộng** (**SMS Brandname GSM-7/UCS-2**, **Dynamic Marketing Card 1200×630 & Social Omnichannel Inbox**).
  - Kế thừa kiến trúc chịu lỗi doanh nghiệp: **Outbox `FOR UPDATE SKIP LOCKED`**, **Token Bucket Rate Limiter**, **Circuit Breaker (CLOSED / OPEN / HALF-OPEN)**, **Smart Channel Fallback** (`Email → Telegram → In-App`), **Waterfall Trace Logs (ms)**, **Phòng gửi thử 6 kênh & Giả lập lỗi**, **Dead-Letter Queue (`mkt.dlq`) xử lý hàng loạt**.
  - **Bộ công cụ Marketing Pro thực chiến cho đội B2B IT:** Bảng kiểm **Pre-Flight** trước phát sóng (bắt biến `{{ }}` gõ sai, link `href="#"`, Email > 102 KB, ví cước, **cảnh báo trùng tệp ≥ 30% trong 48h**), **Kill Switch** Pause/Cancel khẩn cấp, hẹn giờ `start_date` & tự khép chiến dịch quá `end_date`, **Phân loại Quảng bá vs Giao dịch**, **Weekly Fatigue Cap (4 tin/7 ngày)**, tôn trọng **5 nút tắt/mở kênh & Giờ yên lặng cá nhân**, **Phân khúc No-Code & Phân khúc loại trừ**, **12 Preset B2B IT**, **Auto-UTM Link Rewriting**, **A/B Testing Holdout & Chốt bản thắng cuộc**, **Gửi bản xem thử `[BẢN XEM THỬ]` không làm bẩn KPI**, **Thư viện 5 Kịch bản mẫu B2B IT**, **Lịch Calendar Chiến dịch/Social**, **Trình tạo Link UTM & Mã QR PNG sự kiện**, **Xuất báo cáo Excel `.xlsx` 3 Sheet** và **Banner đỏ cảnh báo Hard Bounce** cho Sales.
  - Xem hướng dẫn chi tiết toàn bộ chức năng, luồng hoạt động và cách vận hành từng bước tại **[docs/HUONG_DAN_MARKETING_HUB.md](docs/HUONG_DAN_MARKETING_HUB.md)**.
- **Liên thông nghiệp vụ 2 chiều khép kín trên cả 11 phân hệ:**
  - Khách bấm Link UTM / quét Mã QR / xem Thẻ VIP → Web Portal tự ghi nhận UTM → gửi Liên hệ hoặc Đặt đơn → tạo Lead / Đơn hàng gắn Chiến dịch → trừ kho, sinh Hóa đơn, lập Hợp đồng (`van_ban_di`), giao Task KPI (`task.management.task`) cho `nhan_vien` ít việc nhất → ghi nhận ROI quy kết và tự kích hoạt **Exit Criteria** dừng ngay kịch bản giục mua hàng.
  - Khách có nguy cơ rời bỏ cao (`Churn Risk`) tự kích hoạt luồng **Win-back**; khách có khiếu nại mở ở **Chatbot CSKH**, bình luận tiêu cực tiếng Việt trên **Social Inbox** hoặc phản hồi 1–2 sao tự động được **tạm dừng tin quảng cáo**.
  - Phê duyệt ngân sách chiến dịch Marketing 2 lớp tự động lưu Quyết định/Tờ trình (`QĐ-MKT/*`) sang **Quản lý Văn bản (`van_ban_di`)**.
- **An toàn kỹ thuật, Bảo mật & Tuân thủ Pháp lý Việt Nam:**
  - **Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 & NĐ 356/2025/NĐ-CP:** lưu nhật ký đồng ý bất biến `mkt.consent.log`, khử nhận dạng PII an toàn, trang Quyền riêng tư có CSRF & che địa chỉ.
  - **NĐ 91/2020/NĐ-CP:** khung giờ yên lặng `22:00–07:00 Asia/Ho_Chi_Minh` (và giờ riêng của khách), giới hạn tần suất `3 SMS / 3 Email` mỗi 24h, loại trừ DNC, bắt buộc chân trang hủy đăng ký 1 chạm.
  - Vá triệt để bảo mật P0/P1: RBAC chuẩn trên toàn bộ API Marketing, chống Open Redirect / SSRF (`_NoRedirect`), xác thực Webhook HMAC-SHA256 fail-closed, khớp chính xác `access_token` không dùng wildcard SQL `LIKE`, mã hóa mật khẩu khách hàng PBKDF2-SHA256, tách biệt tuyệt đối bí mật kết nối kênh trong file cục bộ `.mkt.env.local` (được `.gitignore` chặn đẩy lên Git).
- **Trí tuệ nhân tạo Thực chiến Hybrid 2 tầng (Đợt 4 — 12 Năng lực AI phủ 8 phân hệ, chạy 100% không cần API Key & nâng cấp tự động khi có LLM):**
  - **Bảo mật AI thế hệ 2 (`ai_governance`):** Chặn **Prompt Injection / Secret Exfiltration (`0đ`)**, kiểm soát **Ngân sách Token theo tháng** (tự hạ cánh về Local Engine khi chạm ngưỡng), DLP che SĐT/Email/CCCD, Audit Log bất biến.
  - **Marketing AI (`unified_marketing_hub`):** Chấm điểm **Chống Spam & Tuân thủ NĐ 91 (`0–100`)**, **AI Tạo Biến thể B** (1-click, khóa `draft`), **Phân loại Ý định Social Inbox & Gợi ý trả lời 1-click**, **Tạo phân khúc No-Code bằng tiếng Việt tự nhiên**, **Gợi ý Khung giờ Vàng (STO)** & **Z-Test độ tin cậy A/B Testing**.
  - **CRM, Kho, Công việc, Văn bản & Điều hành:** F4 cảm xúc phản hồi chạy Hybrid Offline + **AI Soạn câu trả lời**, **Gợi ý bán chéo Next-Best-Product**, **Dự báo số ngày hết hàng & Đề xuất nhập kho 90 ngày**, **AI Phân công đa tiêu chí & Cảnh báo sớm nguy cơ trễ hạn (`Delay Risk`)**, **AI Trích xuất tệp PDF (`PyPDF2`) & Tạo công việc xử lý 1-click** trên Văn bản đến, **Vòng lặp tự học F9** tự soạn nháp KB + tự đồng bộ giá/tồn kho SP, **Thẻ Xác nhận Thao tác Quản trị kèm Mật khẩu & Sao lưu tự động** trên Trợ lý AI và **Bản tin Điều hành AI + Radar Bất thường** ngay trên Tổng quan ERP.
- **Giao diện Human-First Calm Nordic Slate & Dashboard Tinh gọn (Progressive Disclosure):** Thiết kế đồng bộ bảng màu dịu mắt, icon SVG sắc nét xuyên suốt Backend Odoo 20 & 5 trang Web Portal; **4–5 thẻ KPI nằm gọn trên 1 hàng ngang**, chia **3 Tab góc nhìn**, gom nút phụ vào menu **`Công cụ & Kiểm thử ▾`** / **`Tự động hóa AI ▾`** (giữ 100% tính năng, giảm ~65% nút thừa trên mặt trang), tắt popup 3s tự nhảy (giữ `Shift` + di chuột hoặc nút `?`); tự động nạp **1.000 nhân viên** chuẩn **CCCD 12 chữ số Bộ Công An** và chuẩn hóa ngày **`dd/MM/yyyy`**.

---

## 2. Kiến trúc tổng thể & Liên thông dữ liệu

```mermaid
flowchart TB
    subgraph PORTAL["Cổng Web Khách hàng (:3000)"]
        WUI["5 trang Web Portal (DaiNam Tech)<br/>Auto-capture UTM · Hộp thư In-App · Web Push (sw.js)<br/>Tùy chọn 5 kênh & Giờ yên lặng cá nhân"]
        WIDGET["Chatbot CSKH Widget (Zero-Trust)"]
        PROXY["py_proxy.py<br/>Proxy /api/* · /chatbot/* · /mkt/*"]
        WUI --> PROXY
        WIDGET --> PROXY
    end

    subgraph FBSIM["Nền tảng Facebook Giả lập (:3002)"]
        FBUI["Fanpage DaiNam Tech (@dainamtecherp)<br/>Feed · Nhãn Được tài trợ · Ảnh 1200×630<br/>Like/Love/Comment · Lead Form · Simulator Dock"]
        FBSRV["fb_sim_server.py<br/>Proxy 2 chiều /mkt/fb_sim/*"]
        FBUI --> FBSRV
    end

    subgraph ODOO["Odoo 20.0 ERP Core (:8069)"]
        subgraph MKT["MARKETING & FACEBOOK ADS (Phân hệ chủ lực)"]
            FBADS["★ Ưu tiên #1: Facebook Ads 3 Tầng & Auto-Post<br/>Campaign → Ad Set → Bài đăng/Ads · Guardrail Rules<br/>AI Chuỗi 3 bài · Auto-Boost · Meta CAPI & fbclid"]
            CMD["Command Center ROI · Phễu 5 tầng · Pre-Flight<br/>5 Mẫu B2B IT · A/B Winner · Trace Drawer · Excel 3 Sheet"]
            WF["Visual Workflow Builder (OWL 3 + Flow Versioning + Dry-Run)"]
            STU["Studio 5 Tab: Email · SMS/ZNS · Thẻ VIP 1200×630 · Social Inbox · Link UTM & QR"]
            OUT["Outbox SKIP LOCKED · Rate Limiter · Circuit Breaker<br/>Smart Fallback · DLQ Bulk · Luật 91/2025 & NĐ 91/2020"]
        end

        DASH["Tổng quan ERP<br/>(Executive Bento Dashboard)"]
        CRM["Bán hàng & CRM<br/>Customer · Lead · Order · Invoice<br/>Kho · Feedback · Churn Risk · Hard Bounce Alert"]
        TASK["Quản lý Công việc KPI<br/>(Kanban · Auto-assign · Escalation)"]
        HR["Quản lý Nhân sự<br/>(1.000 Hồ sơ CCCD 12 số · Phòng ban)"]
        DOC["Quản lý Văn bản<br/>(Văn bản đến / đi · Tờ trình · Hợp đồng)"]
        AI["Trợ lý AI & OCR + Kiểm soát AI<br/>(12 Tools · Entity Resolver · DLP · Audit · Kill Switch)"]
        BOT["Chatbot CSKH<br/>(Zero-Trust RAG · Complaint Guard · Daily Summary)"]
    end

    subgraph STORE["Lưu trữ & Cổng phát tán 6+2 Kênh"]
        PG[("PostgreSQL 16+<br/>DB: erp_nhom8 + Auto Backup")]
        GW["Channel Gateways (.mkt.env.local / Sandbox)<br/>SMTP · Telegram · Zalo ZNS · Web Push · Discord/Slack · SMS"]
        LLM["LLM API ngoài (Tùy chọn)<br/>OpenAI / Gemini Vision"]
    end

    FBSRV <-->|"Feed · Webhook · Lead Form · Comments · ROAS"| FBADS
    FBUI -.->|"CTA kèm fbclid + UTM"| WUI
    PROXY <-->|"UTM / Contact / Order / In-App / Web Push / Privacy / Card"| MKT
    PROXY <-->|"JWT REST API"| CRM
    PROXY <-->|"Zero-Trust RAG"| BOT

    MKT <-->|"CDP No-Code · Lead Score · Remap · Hard Bounce · ROI · Exit"| CRM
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
| **1** | **Marketing & Facebook Ads (Chính)** | `addons/unified_marketing_hub` | **Ưu tiên #1 — Facebook Ads 3 Tầng & Auto-Post:** `fb_ads_manager` OWL 3 (4 tab), `mkt.fb.adset`, `mkt.fb.automated.rule`, AI chuỗi 3 bài, Auto-Boost, Meta CAPI, quy kết `fbclid`, đồng bộ 2 chiều với Facebook Giả lập `:3002`. **+ Động cơ 6+2 kênh & Marketing Pro:** Command Center ROI + Phễu 5 tầng + Pre-Flight + 5 Mẫu B2B IT + Trace Waterfall + Xuất Excel 3 Sheet; Workflow Builder; Studio 5 Tab; Phân khúc No-Code; Closed-Loop Optimizer; Luật 91/2025 & NĐ 91/2020. *(Xem chi tiết [docs/HUONG_DAN_MARKETING_HUB.md](docs/HUONG_DAN_MARKETING_HUB.md))* |
| 2 | **Tổng quan ERP** | `addons/erp_dashboard` | Executive Bento Dashboard thời gian thực (OWL 3): Doanh thu, Công nợ, Marketing Hub ROI, Công việc KPI, Tồn kho thấp, Nhân sự, Bảo mật AI Governance & thanh lối tắt. |
| 3 | **Bán hàng & CRM** | `addons/customer_management` | Khách hàng, Lead, Sản phẩm & Tồn kho, Đơn hàng, Hóa đơn công nợ, Phản hồi phân tích cảm xúc, Churn Detection Cron, REST API JWT, tab **Marketing & Quyền riêng tư** (tùy chọn 6 kênh, giờ yên lặng, khử nhận dạng PII & banner cảnh báo **Hard Bounce**). |
| 4 | **Quản lý Công việc** | `addons/task_management` | Kanban kéo-thả, Graph/Pivot; tự tạo & đồng bộ Task từ Đơn hàng và từ Automation / Chiến dịch Marketing; phân bổ cân bằng tải nhân sự & Cron Escalation quá hạn. |
| 5 | **Quản lý Nhân sự** | `addons/nhan_su` | Phòng ban, Chức vụ, Chứng chỉ, Lịch sử công tác; tự động nạp **1.000 nhân viên** chuẩn CCCD 12 chữ số, ngày sinh `dd/MM/yyyy`; gắn Trưởng chiến dịch & Người duyệt ngân sách Marketing. |
| 6 | **Quản lý Văn bản** | `addons/quan_ly_van_ban` | Loại văn bản, Văn bản đến & Văn bản đi; tự động lưu Hợp đồng đơn hàng và Quyết định phê duyệt chiến dịch/ngân sách Marketing (`QĐ-MKT/*`). |
| 7 | **Trợ lý AI & OCR** | `addons/ai_assistant` | Chatbot AI toàn trang & nổi hỗ trợ 12 Tool Calling (gồm 3 tool Marketing), bộ phân giải thực thể tiếng Việt chống trùng tên + nút chọn nhanh kèm CCCD, Chart.js, xuất Excel/CSV, Vision OCR. |
| 8 | **Kiểm soát AI** | `addons/ai_governance` | Chính sách bảo mật, Kill Switch, Domain Gate, DLP che SĐT/Email, Cache 10 phút, Audit Log bất biến & Backup/Restore xác thực mật khẩu Admin. |
| 9 | **Chatbot CSKH** | `addons/chatbot_support` | Chatbot Zero-Trust RAG (KB + sản phẩm + đơn hàng cá nhân JWT), cờ `has_open_complaint` tự động tạm dừng tin quảng cáo khi khách khiếu nại, Cron AI Daily Summary tích hợp KPI Marketing. |
| 10 | **Sao lưu tự động** | `addons/auto_backup` | Tự động sao lưu toàn bộ CSDL `erp_nhom8` định kỳ cục bộ hoặc SFTP. |
| 11 | **Giao diện Backend** | `addons/muk_web_theme` | Thanh điều hướng AppsBar đồng bộ Calm Nordic Slate trên Odoo 20 Community. |

---

## 4. Hướng dẫn cài đặt, khởi chạy & cấu hình kênh thật

### 4.1. Trên Ubuntu / WSL2 (Tự động 1 lệnh)
```bash
git clone https://github.com/nguyenduythuan1771040024/HN-QTDN-KHMT-17-01-N8.git
cd HN-QTDN-KHMT-17-01-N8
./start.sh
```
Script `./start.sh` tự động cài gói hệ thống, khởi động PostgreSQL, tạo `venv` Python 3.12 qua `uv`, sinh `odoo-wsl.conf` trỏ về database **`erp_nhom8`**, đảm bảo giá trị mặc định SQL an toàn cho `ir_ui_view.visibility`, cài/nâng cấp đủ **11 module ERP**, rồi **tự động khởi chạy đồng thời cả 3 dịch vụ**: **Web Khách hàng (`:3000`)**, **Facebook Giả lập (`:3002`)** và **Odoo 20 ERP (`:8069`)**.

> **Đồng bộ dữ liệu B2B chuẩn (tùy chọn idempotent khi kéo từ DB cũ):**
> ```bash
> venv/bin/python odoo-bin.py shell -c odoo-wsl.conf -d erp_nhom8 --no-http < scripts/sync_b2b_enterprise_data.py
> ```

### 4.2. Trên Arch Linux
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

### 4.3. Khởi chạy riêng lẻ từng cổng phụ (khi cần debug)
`./start.sh` đã tự bật sẵn `:3000` và `:3002`. Nếu cần chạy thủ công ở terminal riêng:
```bash
# Cổng Web Khách hàng B2B (:3000)
cd HN-QTDN-KHMT-17-01-N8/customer-management-web && python3 py_proxy.py

# Nền tảng Facebook Giả lập (:3002)
cd HN-QTDN-KHMT-17-01-N8/facebook-simulator-web && python3 fb_sim_server.py
```

### 4.4. Bật gửi thật qua SMTP / Telegram / Discord / Web Push (Tùy chọn, cục bộ)
Hệ thống chạy hoàn hảo mặc định ở chế độ **Sandbox + In-App thật** mà không cần cấu hình thêm. Để kích hoạt gửi thật trên máy cá nhân mà không lộ khóa bí mật lên Git, tạo file cục bộ `.mkt.env.local` (đã nằm trong `.gitignore`) theo hướng dẫn tại [Mục 8 — `docs/HUONG_DAN_MARKETING_HUB.md`](docs/HUONG_DAN_MARKETING_HUB.md#8-cấu-hình-kết-nối-kênh-thật-an-toàn-qua-mktenvlocal).

---

## 5. Thông tin truy cập & Trải nghiệm nhanh trong 5 phút

| Hệ thống | URL | Vai trò | Tài khoản | Mật khẩu |
|---|---|---|---|---|
| **Odoo 20 ERP & Marketing Hub** | `http://127.0.0.1:8069` | Quản trị viên / Quản lý MKT | `admin` | `admin` |
| **Odoo 20 ERP** | `http://127.0.0.1:8069` | Nhân viên nội bộ (DLP) | `nv0001` / `nv0002` | `123456` |
| **Cổng Web Khách hàng B2B** | `http://localhost:3000` | Khách hàng doanh nghiệp | `techstartup` / `huongviet` / `vinaland` / `fashionhub` | `123456` |
| **Facebook Giả lập (Ads & Auto-Post)** | `http://localhost:3002` | Fanpage DaiNam Tech & Simulator | *(Không cần đăng nhập)* | — |

### Lộ trình trải nghiệm nhanh
0. **Facebook Ads 3 Tầng & Facebook Giả lập (`:3002`):** Mở **Marketing & Facebook Ads → Trình Quản lý Ads & Auto-Post** → bấm **AI Lên Chuỗi 3 Bài** hoặc tự soạn bài ở Tab 2 và bấm **Đăng bài ngay** → mở **`http://localhost:3002`** thấy bài viết hiện ngay trên Feed kèm nhãn **Được tài trợ** & ảnh `1200×630` → thử **Thích / Bình luận / Bơm +2.000 Hiển thị & Click / Giả lập Mỏi QC** rồi quay lại Odoo xem **KPI, Hộp thư bình luận, Quy tắc bảo vệ & ROAS** cập nhật tức thì.
1. **Trung tâm Marketing (`Command Center`):** Đăng nhập `admin` → mở **Marketing Hub** → thử đổi mô hình quy kết doanh thu (`Điểm chạm cuối` / `Điểm chạm đầu` / `Chia đều`), bấm **Pre-Flight** trên 1 chiến dịch để xem bảng phân rã tệp khách & cảnh báo trùng lịch 48h, bấm **Mẫu B2B IT** xem 5 kịch bản mẫu, bấm **Gửi thử 6 kênh** kiểm chứng chuyển kênh dự phòng & xem **Truy vết hành trình (Waterfall)**, bấm **Xuất Excel** tải báo cáo 3 Sheet, và bấm **Lịch Chiến dịch** xem Calendar tháng.
2. **Xưởng Nội dung 5 Tab (`Studio`):**
   - **Tab Email:** thử thanh **Gửi bản xem thử (`Gửi thử cho tôi`)**, xem trước Sandbox Máy tính/Điện thoại, bấm **AI Soạn nháp** và **Phê duyệt phát hành**.
   - **Tab SMS/ZNS:** kiểm tra cảnh báo `GSM-7 ↔ UCS-2`, ước tính cước và nút **Chuẩn hóa ký tự**.
   - **Tab Thẻ chia sẻ động:** render ảnh PNG `1200×630` tiếng Việt và mở trang công khai `/mkt/card/<slug>`.
   - **Tab Social & Hộp thư:** đăng bài độc lập từng kênh và bấm **+ Tạo khách tiềm năng** / **Chuyển CSKH**.
   - **Tab Link UTM & Mã QR Sự kiện:** tạo nhanh link rút gọn gắn UTM chuẩn hóa và tải ảnh **Mã QR PNG**.
3. **Kịch bản Tự động (`Visual Workflow Builder`):** Kéo-thả node trên canvas, bấm **+ Tạo Version mới**, chỉnh tham số bằng form không cần JSON, bấm **Chạy mô phỏng (Dry-Run)** kiểm tra đồ thị.
4. **Phân khúc No-Code (`Phân khúc khách hàng`):** Thử 12 preset B2B IT hoặc tick **Dùng bộ lọc trực quan (Không cần viết code)** và bấm **Xem trước tệp khách hàng**.
5. **Cổng Web Khách hàng (`http://localhost:3000`):** Đăng nhập `techstartup / 123456` → vào `account.html` xem **Hộp thư In-App**, bật **Web Push trình duyệt**, tự cài đặt **tắt/mở 5 kênh & Giờ yên lặng cá nhân** và kiểm chứng đồng bộ ngược về Hồ sơ Khách hàng trên Odoo.

---

## 6. Danh mục API & Public Marketing Routes

| Nhóm | Phương thức & Đường dẫn | Mô tả |
|---|---|---|
| **Facebook Simulator (`:3002`)** | `GET /mkt/fb_sim/feed`, `GET /mkt/fb_sim/card_image/<id>` | Đồng bộ Feed bài đăng Fanpage & ảnh thẻ động `1200×630` |
| **Facebook Simulator (`:3002`)** | `POST /mkt/fb_sim/interact`, `POST /mkt/fb_sim/simulate_traffic` | Nhận cảm xúc, bình luận, Lead Form (`CAPI Lead`) & bơm traffic / giả lập sự cố QC |
| **Facebook Ads Manager (Auth)** | `POST /mkt_hub/fb_ads/{overview,create_post,post_action,adset_toggle,ai_generate_series,run_rules,reply_comment,simulate}` | API cho màn hình OWL 3 **Trình Quản lý Facebook Ads & Auto-Post** |
| **Marketing Public** | `GET /mkt/r/<short_code>` | Link Tracker rút gọn gắn UTM, lọc Bot Click, Fallback URL chống 404 |
| **Marketing Public** | `GET /mkt/px/<token>.gif` | Tracking pixel 1×1 GIF ghi nhận lượt mở Email (lọc Mail Scanner) |
| **Marketing Public** | `GET /mkt/card/<slug>` & `/image.png` | Trang chia sẻ Thẻ VIP OpenGraph `?v=<ts>` & ảnh PNG 1200×630 |
| **Marketing Public** | `POST /mkt/card/<slug>/share`, `GET /go` | Ghi nhận Share (+15 Lead Score, kích hoạt Automation) & redirect CTA |
| **Marketing Public** | `GET/POST /mkt/preferences/<token>` | Trung tâm Quyền riêng tư & Hủy đăng ký 1 chạm (có CSRF & che PII) |
| **Marketing Public** | `POST /mkt/webhook/<provider>` | Webhook HMAC-SHA256 fail-closed chống Retry Storm |
| **Marketing Pro API** | `GET /mkt_hub/report/export?fmt=xlsx\|csv` | Xuất báo cáo Excel 3 Sheet / CSV UTF-8 BOM cho Ban Giám Đốc |
| **Marketing Pro API** | `POST /mkt_hub/campaign/{preflight,ab_stats,pick_winner,create_blueprint}` | Pre-Flight Audit, thống kê A/B, chốt bản thắng Holdout, khởi tạo 5 mẫu B2B |
| **Marketing Pro API** | `POST /mkt_hub/studio/{send_test,create_utm_qr}`, `/mkt_hub/dlq/bulk_retry` | Gửi thử `[BẢN XEM THỬ]`, tạo Link UTM + QR PNG, thử lại hàng loạt DLQ |
| **Customer Portal JWT** | `GET/POST /api/auth/marketing-preferences`, `/notifications`, `/webpush/subscribe` | Tùy chọn 5 kênh, giờ yên lặng cá nhân, hộp thư In-App & đăng ký Web Push |
| **Web Portal & CRM** | `GET /api/products`, `POST /api/public/contact`, `POST /api/orders` | Sản phẩm công khai, Liên hệ tự bắt UTM + Consent, Đặt đơn quy kết doanh thu |
| **Chatbot Zero-Trust** | `POST /chatbot/api/chat/v2`, `/welcome`, `/rate` | Chatbot CSKH RAG (đánh giá 1–2 sao tự bật cờ khiếu nại tạm dừng QC) |

---

## 7. Kiểm thử tự động (34/34 PASS)

Chạy toàn bộ **34 bài kiểm thử tự động** của `unified_marketing_hub` (**17 test**) và `ai_assistant` (**7 test truy xuất/disambiguation + 10 test Đợt 4 AI toàn hệ thống**):

```bash
venv/bin/python odoo-bin.py -c odoo-wsl.conf -d erp_nhom8 \
  --test-tags unified_marketing_hub,ai_assistant --stop-after-init
```

Bao phủ đầy đủ:
- **17 bộ kiểm thử `unified_marketing_hub`:**
  1–13. Khử trùng SĐT E.164, Exit Criteria, Chống lặp & Flow Versioning, Worker `SKIP LOCKED` & DLQ, Biên XSS/UCS-2/Card, Quiet Hours & Budget Guardrail, Bot Filter & Attribution, Bảo mật RBAC/SSRF/HMAC + Circuit Breaker/Fallback, Kill Switch & Hẹn giờ, Tắt 5 kênh/Giờ yên lặng cá nhân/Weekly Fatigue/Hard Bounce/Social Guard, Bộ lọc No-Code & Loại trừ & Overlap 48h, Auto-UTM & A/B Holdout/Winner & Workflow Sync, Pre-Flight/Clone/5 Blueprint/QR PNG/Bulk DLQ/Excel.
  14. `test_14_marketing_audit_regressions` — Kiểm tra hồi quy sau audit phân hệ Marketing.
  15. `test_15_closed_loop_traffic_optimizer_and_meta_ads` — Closed-Loop Traffic Web Rollup, Optimizer AI & Meta Ads/CAPI.
  16. `test_16_enterprise_ai_marketing_integration` — Tích hợp Trợ lý AI Doanh nghiệp & Marketing Copilot.
  17. `test_17_facebook_ads_3tier_autopost_simulator_and_b2b_sync` — Facebook Ads 3 tầng, Auto-Post, Guardrail Rules, Webhook Facebook Giả lập `:3002`, quy kết `fbclid` & đồng bộ B2B 6 danh mục.
- **17 bộ kiểm thử `ai_assistant` (7 truy xuất thực thể + 10 bộ Đợt 4 AI toàn hệ thống):**
  - 7 test truy xuất tiếng Việt: ranh giới từ, chống đoán mò khi trùng tên (`An`), phân giải đa thực thể, khớp chính xác CCCD, xếp hạng toàn công ty, Hybrid RAG và che dữ liệu DLP đa lượt.
  - 10 test Đợt 4 AI (`test_wave4_ai_suite.py`): Prompt Injection & Ngân sách Token tháng (AI-01), Biến thể B & Điểm chống Spam NĐ 91 (AI-02), Ý định Social Inbox & Gợi ý trả lời (AI-03), Tiếng Việt → Phân khúc No-Code (AI-04), Giờ vàng STO & Z-Test A/B (AI-05), F4 cảm xúc Offline + Soạn thư phản hồi (AI-06), Upsell Next-Best-Product + Dự báo hết tồn kho & Đồng bộ KB (AI-07), Cảnh báo trễ hạn Task & Phân công đa tiêu chí (AI-08), Đọc PDF `PyPDF2` Văn bản đến + Tạo Task 1-click (AI-09), Vòng lặp tự học F9 + Thẻ Xác nhận Admin có chặn User thường + Bản tin Điều hành AI (AI-10..12).

---

## 8. Cấu trúc thư mục dự án

```text
HN-QTDN-KHMT-17-01-N8/
├── docs/
│   ├── HUONG_DAN_MARKETING_HUB.md   # ★ Tài liệu hướng dẫn toàn diện chức năng, luồng & vận hành Marketing Hub
│   ├── HUONG_DAN_HE_SINH_THAI_AI.md # ★ Tài liệu hướng dẫn chi tiết toàn bộ hệ sinh thái AI & Kiểm soát Bảo mật (DLP)
│   └── logo/                        # Logo trường & khoa
├── addons/
│   ├── unified_marketing_hub/       # ★ Phân hệ chính: FB Ads 3 tầng, Auto-Post, 6+2 kênh & Marketing Pro (4 OWL 3 apps, 17 tests)
│   ├── erp_dashboard/               # Trung Tâm Điều Hành ERP (OWL 3) & Calm Nordic Slate Theme
│   ├── customer_management/         # CRM, Đơn hàng, Kho, Hóa đơn, Churn AI & JWT REST API
│   ├── task_management/             # Quản lý Công việc Kanban, KPI & Escalation Cron
│   ├── nhan_su/                     # Quản lý Nhân sự (1.000 hồ sơ CCCD 12 số & dd/MM/yyyy)
│   ├── quan_ly_van_ban/             # Quản lý Văn bản đến / đi, Hợp đồng & QĐ chiến dịch
│   ├── ai_assistant/                # Trợ lý Chatbot AI (12 Tools, Entity Resolver), Chart.js, Excel & Vision OCR
│   ├── ai_governance/               # Kiểm soát Bảo mật AI (DLP, Domain Gate, Audit, Backup, Kill Switch)
│   ├── chatbot_support/             # Chatbot CSKH Zero-Trust RAG & AI Daily Summary
│   ├── auto_backup/                 # Sao lưu cơ sở dữ liệu tự động
│   └── muk_web_theme/               # Giao diện Odoo 20 Community & AppsBar
├── customer-management-web/         # Cổng Web Khách hàng B2B độc lập (5 trang + sw.js + py_proxy.py, :3000)
├── facebook-simulator-web/          # ★ Nền tảng Facebook Giả lập 2 chiều (fb_sim_server.py, :3002)
├── scripts/                         # Công cụ vận hành, seed nhân sự & sync_b2b_enterprise_data.py
├── odoo/                            # Lõi mã nguồn Odoo 20.0
├── odoo-bin.py                      # Điểm khởi chạy Odoo server
├── start.sh / stop.sh / status.sh / restart.sh
└── README.md
```

---

<div align="center">
    <sub>Thực hiện bởi <b>Nhóm 8 — Lớp KHMT 17-01</b> · Học phần <b>Hội nhập và Quản trị Phần mềm Doanh nghiệp</b><br/>Khoa Công nghệ Thông tin · Trường Đại học Đại Nam</sub>
</div>
