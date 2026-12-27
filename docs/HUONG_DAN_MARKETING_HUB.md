# Hướng Dẫn Toàn Diện Phân Hệ Unified Marketing Hub — DaiNam Tech ERP

> **Hệ thống:** DaiNam Tech ERP (`HN-QTDN-KHMT-17-01-N8`) · **Nền tảng:** Odoo 20.0 Community & OWL 3 · **Cổng Khách hàng B2B:** `http://localhost:3000` · **Facebook Giả lập:** `http://localhost:3002`  
> **Học phần:** Hội nhập và Quản trị Phần mềm Doanh nghiệp — Nhóm 8, Lớp KHMT 17-01, Trường Đại học Đại Nam.

Tài liệu này mô tả đầy đủ **kiến trúc kỹ thuật**, **ưu tiên số 1 Facebook Ads 3 Tầng & Auto-Post Engine**, **nền tảng Facebook Giả lập (`:3002`)**, **6+2 kênh chăm sóc chịu lỗi**, **luồng hoạt động khép kín**, **cơ chế xử lý ngoại lệ thực tế** và **hướng dẫn thao tác từng bước** trên phân hệ chủ lực **Marketing & Facebook Ads (`unified_marketing_hub`)**.

---

## Mục lục

1. [Tổng quan & Bản đồ 6+2 Kênh Phát hành](#1-tổng-quan--bản-đồ-62-kênh-phát-hành)
2. [Kiến trúc & Luồng hoạt động tổng thể (End-to-End)](#2-kiến-trúc--luồng-hoạt-động-tổng-thể-end-to-end)
3. [Bản đồ Menu & Phân quyền sử dụng (RBAC)](#3-bản-đồ-menu--phân-quyền-sử-dụng-rbac)
4. [Chi tiết toàn bộ Chức năng theo 6 Trụ cột](#4-chi-tiết-toàn-bộ-chức-năng-theo-6-trụ-cột)
   - [4.1. Trung tâm Điều hành Marketing (Command Center & ROI)](#41-trung-tâm-điều-hành-marketing-command-center--roi)
   - [4.2. Quản trị Chiến dịch, Bảng kiểm Pre-Flight & A/B Holdout](#42-quản-trị-chiến-dịch-bảng-kiểm-pre-flight--ab-holdout)
   - [4.3. Xưởng Nội dung 5 Tab (Email, SMS/ZNS, Thẻ VIP, Social Inbox, Link UTM & Mã QR)](#43-xưởng-nội-dung-5-tab-email-smszns-thẻ-vip-social-inbox-link-utm--mã-qr)
   - [4.4. Kịch bản Tự động Trực quan (Visual Workflow Builder)](#44-kịch-bản-tự-động-trực-quan-visual-workflow-builder)
   - [4.5. Phân khúc CDP No-Code, Loại trừ & Pháp lý Việt Nam](#45-phân-khúc-cdp-no-code-loại-trừ--pháp-lý-việt-nam)
   - [4.6. Động cơ Gửi tin Chịu lỗi (Outbox SKIP LOCKED, Circuit Breaker, Fallback & DLQ)](#46-động-cơ-gửi-tin-chịu-lỗi-outbox-skip-locked-circuit-breaker-fallback--dlq)
5. [Bảng tổng hợp Cơ chế Xử lý Ngoại lệ Thực tế (Marketing Pro Hardening)](#5-bảng-tổng-hợp-cơ-chế-xử-lý-ngoại-lệ-thực-tế-marketing-pro-hardening)
6. [Liên thông 2 chiều với toàn bộ 10 phân hệ ERP & Cổng Khách hàng](#6-liên-thông-2-chiều-với-toàn-bộ-10-phân-hệ-erp--cổng-khách-hàng)
7. [Hướng dẫn Thao tác từng bước (Playbook vận hành hằng ngày)](#7-hướng-dẫn-thao-tác-từng-bước-playbook-vận-hành-hằng-ngày)
8. [Cấu hình Kết nối Kênh thật an toàn qua `.mkt.env.local`](#8-cấu-hình-kết-nối-kênh-thật-an-toàn-qua-mktenvlocal)
9. [Hệ thống Cron tự động, API & Kiểm thử tự động (34/34 PASS — 17/17 Marketing Hub)](#9-hệ-thống-cron-tự-động-api--kiểm-thử-tự-động-3434-pass--1717-marketing-hub)
10. [Xử lý sự cố thường gặp (Troubleshooting)](#10-xử-lý-sự-cố-thường-gặp-troubleshooting)

---

## 0. Ưu tiên số 1: Facebook Ads 3 Tầng, Auto-Post Engine & Nền tảng Facebook Giả lập (`:3002`)

Từ phiên bản đồng bộ B2B mới nhất, phân hệ **Marketing & Facebook Ads** đặt **Facebook Ads & Auto-Post lên vị trí ưu tiên số 1** ngay trước 6 kênh nhắn tin truyền thống, mô phỏng trọn vẹn vòng đời quảng cáo thật của Meta Ads Manager:

```mermaid
flowchart LR
    ODOO["Odoo 20 (:8069)<br/>fb_ads_manager (4 Tab)<br/>Campaign → Ad Set → Post/Ads<br/>AI Chuỗi 3 bài · Auto-Boost"] -->|"Auto-Post / Boost"| FB["Facebook Giả lập (:3002)<br/>Fanpage DaiNam Tech<br/>Nhãn Được tài trợ · Ảnh 1200×630"]
    FB -->|"Like/Comment/Share<br/>& Lead Form"| SYNC["Webhook /mkt/fb_sim/interact<br/>+ Meta CAPI Lead<br/>+ CRM Lead + Inbox 2 chiều"]
    SYNC --> ODOO
    FB -->|"Click CTA kèm fbclid & UTM"| WEB["Web Portal B2B (:3000)<br/>6 nhóm · 15 giải pháp"]
    WEB -->|"Đặt đơn xác nhận"| ATTR["Quy kết đơn hàng / DT / ROAS<br/>về đúng Bài đăng & Ad Set<br/>+ Meta CAPI Purchase"]
    ATTR --> ODOO
```

| Tầng / Thành phần | Model Odoo / Cổng | Chức năng chính |
|---|---|---|
| **Tier 1 — Chiến dịch Ads** | `mkt.campaign` (`is_fb_ads=True`) | Mục tiêu chiến dịch (`fb_objective`), chiến lược giá thầu (`fb_bid_strategy`), ngân sách tổng & duyệt 2 lớp. |
| **Tier 2 — Nhóm QC (Ad Set)** | `mkt.fb.adset` | 10 trạng thái phân phối (`learning`, `active`, `ad_fatigue`, `paused`, `rejected_policy`...), targeting B2B, cộng dồn chi phí / hiển thị / CTR / Frequency / ROAS. |
| **Tier 3 — Bài đăng & Mẫu QC** | `mkt.social.publication` | Tiêu đề, caption, CTA (`get_quote`, `sign_up`, `learn_more`, `shop_now`, `send_message`), ảnh thẻ `1200×630`, hẹn giờ Cron, kiểm tra chính sách Meta (`_check_fb_ad_policy()`), `action_boost_post_to_ad()`, `action_ai_generate_post_series()`. |
| **Quy tắc Bảo vệ & Tăng trưởng** | `mkt.fb.automated.rule` + Cron 15 phút | 5 loại quy tắc tự động: `pause_high_cpa`, `alert_ad_fatigue`, `pause_low_ctr`, `auto_boost_organic`, `pause_out_of_stock`. |
| **Trình Quản lý OWL 3** | `fb_ads_manager` | 4 tab trực quan: (1) Quản lý 3 Tầng & Live Preview, (2) Tự động Đăng bài & Hẹn giờ, (3) Hộp thư Bình luận 2 chiều, (4) Quy tắc Bảo vệ & Giả lập Nhanh. |
| **Facebook Giả lập** | `facebook-simulator-web/` (`:3002`) | Giao diện Fanpage **DaiNam Tech** thực tế kèm **Bảng Giả lập Facebook Ads** (bơm hiển thị/click trừ ngân sách thật, giả lập hỏi mua B2B, mỏi QC `Freq > 4.2x`, CPA vượt trần, vi phạm chính sách Meta) & nhật ký Webhook/CAPI trực tiếp. |

---

## 1. Tổng quan & Bản đồ 6+2 Kênh Phát hành

**Unified Marketing Hub** hợp nhất toàn bộ hoạt động truyền thông, tự động hóa chăm sóc và đo lường doanh thu B2B IT trên **một nguồn dữ liệu duy nhất (Single Source of Truth)** gắn trực tiếp với CRM (`khach_hang.customer` và `khach_hang.potential_customer`).

Hệ thống triển khai kiến trúc **6 kênh chủ lực + 2 kênh mở rộng** kế thừa tinh hoa chịu lỗi từ mô hình Multi-Channel Notification CQRS:

| Nhóm | Kênh (`channel_type`) | Giao thức / Công nghệ | Mục đích sử dụng thực tế |
|---|---|---|---|
| **6 Kênh chính** | **Email SMTP** (`email`) | SMTP STARTTLS (Gmail / SMTP riêng) + mẫu thẻ HTML thương hiệu DaiNam Tech | Gửi thư mời sự kiện, bản tin ra mắt sản phẩm, đề xuất gia hạn, thư chăm sóc A/B |
| **6 Kênh chính** | **Telegram Bot** (`telegram`) | Telegram Bot API (`sendMessage` HTML + blockquote) | Nhắc lịch hội thảo, báo biến động đơn hàng, cảnh báo nhanh cho đối tác IT |
| **6 Kênh chính** | **Zalo ZNS** (`zalo_zns`) | Zalo Business OpenAPI v2 + kiểm định Template & Schema tham số | Tin chăm sóc khách hàng qua SĐT Việt Nam chuẩn E.164 (`+84...`) |
| **6 Kênh chính** | **Web Push** (`web_push`) | W3C Push API + VAPID (`pywebpush`) + Service Worker (`sw.js`) | Đẩy thông báo trực tiếp ra trình duyệt / OS của khách đã bật đăng ký trên Portal |
| **6 Kênh chính** | **In-App Inbox** (`in_app`) | Hộp thư thời gian thực (`mkt.inapp.notification`) + Odoo Bus + Cổng `:3000` | Thông báo xác nhận đơn hàng, ưu đãi cá nhân hóa hiển thị ngay trên chuông thông báo Portal |
| **6 Kênh chính** | **Discord / Slack Webhook** (`webhook`) | Discord Rich Embed / Slack Block Kit + bảo vệ SSRF `_NoRedirect` | Cảnh báo tức thời cho nhóm nội bộ / cộng đồng khách hàng kỹ thuật |
| **+2 Kênh mở rộng** | **SMS Brandname** (`sms`) | Gateway HTTP API + Bộ đếm phân đoạn `GSM-7 / UCS-2` | Tin nhắn thương hiệu khẩn cấp, OTP / nhắc lịch không phụ thuộc Internet |
| **+2 Kênh mở rộng** | **Dynamic Marketing Card & Social** (`card` / `facebook` / `linkedin`...) | Pillow PNG `1200×630` tiếng Việt + OpenGraph + Omnichannel Inbox | Thẻ mời VIP cá nhân hóa tên khách để chia sẻ Zalo/Facebook, quản lý bình luận & chuyển Lead |

---

## 2. Kiến trúc & Luồng hoạt động tổng thể (End-to-End)

```mermaid
flowchart TD
    A["1. Phân khúc CDP & Quyền riêng tư<br/>No-Code Filter · 12 Preset B2B · Loại trừ (Exclude)<br/>Chuẩn hóa Email/E.164 · Consent Luật 91/2025"] --> B["2. Tạo Chiến dịch & Nội dung<br/>5 Kịch bản mẫu B2B IT · Phân loại Quảng bá / Giao dịch<br/>Email A/B · SMS GSM-7 · Thẻ VIP · Link UTM & Mã QR"]
    B --> C["3. Kiểm tra Pre-Flight & Gửi bản xem thử<br/>Bắt biến sai {{ }} · Link rỗng · Overlap 48h<br/>Ngân sách · Tồn kho · Gửi thử [BẢN XEM THỬ]"]
    C -->|"Vượt ngân sách / Quá ngưỡng"| C2["Khóa Chờ duyệt 2 lớp<br/>Quản lý phê duyệt → Lưu QĐ vào Văn bản đi"]
    C -->|"Đạt chuẩn"| D["4. Phát hành Outbox & Workflow Automation<br/>Hẹn giờ start_date · A/B Holdout · Auto-UTM Link<br/>SKIP LOCKED · Token Bucket · Circuit Breaker · Fallback"]
    C2 --> D
    D --> E["5. Khách hàng Tương tác & Cổng Portal (:3000)<br/>Mở Email · Nhấn Link UTM (Lọc Bot <2s) · Quét Mã QR<br/>Chia sẻ Thẻ VIP · Nhận In-App / Web Push · Đặt Đơn hàng"]
    E --> F["6. Exit Criteria & Quy kết Doanh thu ROI<br/>Mua hàng / Opt-out / Khiếu nại → Tự dừng Automation<br/>Last-Touch / First-Touch / Linear → Xuất Excel 3 Sheet"]
```

### Luồng xử lý 1 bản ghi trong Outbox Dispatcher (`services/dispatcher.py`)

```mermaid
flowchart LR
    Q["Hàng đợi Outbox<br/>(queued, scheduled_at <= now)"] --> L["0. Khóa SKIP LOCKED<br/>Lease 5 phút"]
    L --> KS{"1. Kill Switch<br/>Chiến dịch cha?"}
    KS -->|"cancelled / done(promo)"| SKIP["skipped_compliance"]
    KS -->|"paused"| FREEZE["Đóng băng (+15 phút)"]
    KS -->|"running / transactional"| TTL{"2. Quá Staleness TTL<br/>(> 6 giờ)?"}
    TTL -->|"Có"| STALE["stale_pending_review<br/>(Chờ Admin duyệt)"]
    TTL -->|"Không"| QH{"3. Giờ yên lặng<br/>cá nhân / 22h–07h VN?"}
    QH -->|"Có (Quảng bá)"| DELAY["Tự dời sang sáng hôm sau"]
    QH -->|"Không"| COMP{"4. Exit Criteria &<br/>Pháp lý + 5 Kênh + Fatigue"}
    COMP -->|"Bị chặn"| SKIP
    COMP -->|"Hợp lệ"| RL{"5. Token Bucket &<br/>Circuit Breaker"}
    RL -->|"Vượt tốc độ (429)"| RETRY["Hoãn Backoff + Jitter"]
    RL -->|"Circuit OPEN"| FB{"6. Smart Fallback<br/>(Ưu tiên Cao / Có kênh dự phòng)?"}
    RL -->|"Circuit CLOSED"| SEND["7. Gọi Channel Adapter<br/>(SMTP / Telegram / ZNS / Push / In-App / Webhook)"]
    SEND -->|"Thành công"| OK["delivered / sent<br/>Ghi Trace Waterfall (ms)"]
    SEND -->|"Thất bại"| FB
    FB -->|"Dự phòng thành công"| FBOK["fallback_success"]
    FB -->|"Không / Lỗi"| RCNT{"Retry < 3?"}
    RCNT -->|"Có"| RETRY
    RCNT -->|"Hết lượt"| DLQ["Đẩy vào Dead-Letter Queue<br/>(mkt.dlq)"]
```

---

## 3. Bản đồ Menu & Phân quyền sử dụng (RBAC)

### 3.1. Nhóm quyền trong Marketing Hub (`security/mkt_security.xml`)

| Nhóm quyền | Phạm vi thao tác |
|---|---|
| **Nhân viên Marketing (`group_marketing_user`)** | Xem toàn bộ Dashboard/Báo cáo, tạo & sửa Chiến dịch, Phân khúc, Nội dung, Workflow nháp, Gửi bản xem thử, Tạo Link UTM & Mã QR, Xử lý Social Inbox, Thử lại tin lỗi DLQ, Chạy phòng gửi thử 6 kênh. |
| **Quản lý Marketing (`group_marketing_manager`) / Admin (`base.group_system`)** | Toàn quyền của Nhân viên Marketing **cộng thêm**: Phê duyệt ngân sách 2 lớp (`pending_approval → approved`), Phê duyệt nội dung AI (`draft → approved`), Kích hoạt/Tạm dừng kịch bản Automation, Khôi phục cầu dao Circuit Breaker, Khử nhận dạng dữ liệu cá nhân PII theo Luật 91/2025/QH15. |

### 3.2. Cây Menu trong giao diện Odoo 20 (`Marketing & Facebook Ads`)

| Menu cấp 1 | Menu con | Màn hình / Chức năng |
|---|---|---|
| **1. Tổng quan Điều hành** | — | Trung tâm Điều hành OWL 3 (ưu tiên nút **1. Facebook Ads & Auto-Post** + lối tắt **Facebook Giả lập :3002**), 6 KPI, Phễu 5 tầng, Sức khỏe 6+2 kênh, Pre-Flight, A/B, Waterfall, 5 Mẫu B2B IT, Xuất Excel. |
| **2. Facebook Ads & Auto-Post** *(Ưu tiên #1)* | **Trình Quản lý Ads & Auto-Post** | Màn hình OWL 3 4 tab (`fb_ads_manager`): Quản lý 3 tầng & Live Preview, Auto-Post & AI 3 bài, Hộp thư 2 chiều, Quy tắc & Simulator. |
| | **Chiến dịch Facebook Ads (Tier 1)** | Danh sách chiến dịch `mkt.campaign` có `is_fb_ads=True`. |
| | **Nhóm Quảng cáo — Ad Sets (Tier 2)** | Quản trị `mkt.fb.adset` (ngân sách, targeting, trạng thái, ROAS). |
| | **Bài đăng & Lịch Auto-Post (Tier 3)** | `mkt.social.publication` (List / Calendar / Form / Boost Ads). |
| | **Hộp thư Bình luận & Lead FB** | `mkt.social.interaction` đồng bộ 2 chiều với `:3002`. |
| | **Quy tắc Auto-Boost & Bảo vệ NS** | `mkt.fb.automated.rule` (5 loại quy tắc tự động). |
| | **Biểu đồ Chi phí & Hiệu suất Ads** | Graph/Pivot/List `mkt.ads.insight.daily`. |
| | **Tài khoản Meta / Fanpage · Audience · CAPI** | Cấu hình Meta Ad Account, tệp Audience băm SHA-256 & nhật ký Meta CAPI. |
| **3. Đa kênh Chăm sóc (6 Kênh)** | **Xưởng Nội dung 6 Kênh (Studio)** | Studio OWL 3 với **5 Tab**: Email, SMS/Zalo ZNS, Thẻ VIP 1200×630, Social, Link UTM & Mã QR. |
| | **Chiến dịch Đa kênh · Mẫu nội dung · Thẻ 1200×630** | Quản trị chiến dịch & nội dung 6+2 kênh. |
| | **Tài khoản 6 kênh · Tiến trình gửi · DLQ · In-App** | Giám sát Outbox `SKIP LOCKED`, Circuit Breaker, Fallback & Dead-Letter Queue. |
| **4. Kịch bản Tự động** | **Thiết kế luồng kéo-thả · Danh sách kịch bản** | Visual Workflow Builder (Flow Versioning, No-JSON Inspector, Dry-Run). |
| **5. Tệp Khách & Quyền riêng tư** | **Phân khúc khách hàng AI · Lịch sử đồng ý · Danh sách chặn** | `mkt.segment` (12 Preset B2B IT + No-Code + AI tiếng Việt), `mkt.consent.log`, `mkt.suppression`. |
| **6. Tối ưu AI & Traffic Web** | **Đề xuất tối ưu · Nhật ký học hỏi · Phễu Traffic Web (:3000) · Sự kiện Web · Nhật ký tương tác** | Closed-Loop Growth Optimizer & theo dõi toàn bộ hành trình khách từ Web `:3000`. |

---

## 4. Chi tiết toàn bộ Chức năng theo 6 Trụ cột

### 4.1. Trung tâm Điều hành Marketing (Command Center & ROI — Bố cục 3 Tab tinh gọn)
- **Header gọn (4 cụm điều khiển):** Chọn nhanh khoảng thời gian dạng segmented (`Tất cả`, `7N`, `30N`, `90N`), đổi mô hình quy kết (`Điểm chạm cuối`, `Điểm chạm đầu`, `Chia đều`), menu **`Công cụ & Kiểm thử ▾`** (gom gọn *AI Copilot Lập Chiến dịch*, *5 Mẫu B2B IT*, *Phòng Gửi thử 6 kênh*, *Facebook Ads Manager*, *Facebook Giả lập :3002*, *Xuất Excel 3 Sheet*, *Làm mới*) và 1 nút chính **`+ Tạo chiến dịch`**.
- **3 Tab góc nhìn & 4 Thẻ KPI 1 hàng ngang:** (1) *Tổng quan & Chiến dịch* (Phễu 5 tầng, Xếp hạng chiến dịch + Pre-Flight, So sánh A/B Holdout), (2) *Tối ưu AI & Phễu Web (:3000)* (Traffic 1st-Party, Meta Ads/CAPI, AI MOps, Đề xuất HITL, Learning Log), và (3) *Sức khỏe 6+2 Kênh, Pháp lý & Truy vết* (Cầu dao Circuit Breaker, Luật 91/2025 & NĐ 91/2020, Nhật ký Trace Waterfall).
- **6 Thẻ KPI điều hành:** Doanh thu quy kết & ROI %, Chiến dịch & Ngân sách, Tỷ lệ Mở / Click (đã lọc Bot), Thẻ chia sẻ động, Khách tiềm năng CRM, và **Tin lỗi DLQ** (có nút **Thử lại tất cả** ngay trên thẻ khi có tin lỗi).
- **Phễu Chuyển đổi 5 Tầng:** Tệp mục tiêu → Đã gửi nhận thành công → Tương tác thật → Khách tiềm năng CRM → Đơn hàng chuyển đổi.
- **Giám sát Sức khỏe 6+2 Kênh:** Hiển thị chế độ (`Kết nối thật` / `Thử nghiệm`), trạng thái Cầu dao (`Ổn định` / `Thăm dò` / `Ngắt mạch`), nút **Khôi phục** cầu dao cho Quản lý và thanh tỷ lệ tương tác từng kênh.
- **Thư viện 5 Kịch bản mẫu B2B IT (Nút `Mẫu B2B IT`):** Khởi tạo trong 1 chạm đầy đủ Chiến dịch + 3 nội dung (Email, Telegram, In-App) + Thẻ VIP + Công việc KPI cho 5 kịch bản phổ biến nhất của phòng IT:
  1. **Ra mắt sản phẩm / Phiên bản ERP mới** (`product_launch`)
  2. **Mời Hội thảo trực tuyến / Demo trực tiếp** (`webinar_event`)
  3. **Nhắc Gia hạn bản quyền & Bán chéo gói cao hơn** (`renewal_upsell` — phân loại Giao dịch)
  4. **Kéo lại Khách hàng Ngủ đông / Nguy cơ rời bỏ** (`winback_dormant`)
  5. **Nuôi dưỡng Lead nóng sau khi để lại liên hệ** (`lead_nurture`)
- **Xuất Báo cáo Excel Ban Giám Đốc (Nút `Xuất Excel`):** Tải trực tiếp file `dainam_marketing_report.xlsx` gồm **3 Sheet định dạng sẵn**:
  - `Tong_Quan_Chien_Dich`: Mã, Tên, Phân loại, Trạng thái, Phụ trách, Đối tượng, Đã gửi, Open %, Click %, Lead, Đơn hàng, Ngân sách, Chi phí, Doanh thu quy kết, ROI % + dòng Tổng cộng.
  - `Kenh_va_AB_Testing`: Hiệu quả 6+2 kênh + Bảng so sánh Biến thể A vs B và đề xuất bản thắng.
  - `Chi_Tiet_va_DLQ`: Nhật ký tối đa 500 bản ghi gửi gần nhất + danh sách tin lỗi DLQ.
  - *(Hỗ trợ thêm định dạng CSV UTF-8 BOM qua `?fmt=csv` hoặc lọc 1 chiến dịch qua `?campaign_id=<id>`.)*
- **Ngăn kéo Truy vết từng chặng (Trace Waterfall Drawer):** Bấm vào bất kỳ dòng nào ở bảng *Nhật ký Gửi tin Gần nhất* để xem biểu đồ thanh thời gian (ms) từng bước từ Tiếp nhận → Kiểm tra Pháp lý → Phát tán / Dự phòng → Hoàn tất, cùng Payload & Mã giao dịch cổng ngoài.
- **Phòng Gửi thử 6 Kênh & Kiểm tra Chịu lỗi (Nút `Gửi thử 6 kênh`):** Chọn khách hàng mẫu, tick song song tới 6 kênh, chọn kịch bản kiểm thử (*Gửi thực tế bình thường*, *Giả lập lỗi cổng → Chuyển dự phòng*, *Giả lập vượt tốc độ*, *Giả lập tin quá hạn TTL*) để kiểm chứng thực tế kiến trúc chịu lỗi ngay trên giao diện.

### 4.2. Quản trị Chiến dịch, Bảng kiểm Pre-Flight & A/B Holdout
- **Phân loại pháp lý chiến dịch (`campaign_category`):**
  - **Quảng cáo / Ưu đãi / Sự kiện (`promotional`):** Tuân thủ chặt Luật 91/2025 (Consent), NĐ 91/2020 (Quiet Hours + 3 tin/24h), Weekly Fatigue Cap (4 tin/7 ngày), Tùy chọn 5 kênh và Exit Criteria.
  - **Giao dịch / Gia hạn / Bảo trì (`transactional`):** Miễn trừ DNC, mỏi tin, tắt kênh quảng bá và giờ yên lặng để đảm bảo khách luôn nhận được thông báo bảo trì hệ thống / hóa đơn / gia hạn quan trọng (vẫn chặn `hard_bounce` và `anonymized`).
- **Bảng kiểm Pre-Flight (Nút `Pre-Flight` ở Command Center hoặc `Kiểm tra Pre-Flight` trên Form Chiến dịch):**
  - Chạy chẩn đoán tổng thể trước khi phát sóng: liệt kê **Lỗi chặn bắt buộc sửa** (màu đỏ: sản phẩm hết kho, thiếu phân khúc, nội dung AI chưa duyệt, biến `{{ ... }}` gõ sai tên, kênh đang ngắt mạch Circuit Breaker, số dư ví SMS/ZNS không đủ) và **Cảnh báo tối ưu** (màu vàng: link rỗng `href="#"`, Email > 102 KB, SMS UCS-2, vượt ngân sách, **trùng tệp ≥ 30% trong 48h**).
  - Hiển thị bảng phân rã khả năng tiếp cận thật trên từng kênh trước khi bấm gửi.
- **A/B Testing + Nhóm Holdout & Chốt bản thắng cuộc:**
  - Đặt `Tỷ lệ gửi thử A/B trước (%)` (ví dụ `20%` hoặc `30%`, mặc định `100%`) và tạo 2 mẫu nội dung Biến thể **A** & **B**.
  - Đợt 1 hệ thống chia ổn định (SHA-256) và chỉ gửi tới nhóm mẫu thử; giữ lại nhóm Holdout.
  - Khi có kết quả mở/click thật (đã lọc Bot), trên Command Center hoặc Form Chiến dịch bấm **Chốt Bản A / Chốt Bản B** → hệ thống tự động đẩy bản thắng cuộc tới toàn bộ nhóm Holdout còn lại.
- **Nhân bản chiến dịch an toàn (`Duplicate / Copy`):** Tự sinh Mã chiến dịch & `utm_campaign` mới, reset trạng thái về `Nháp`, reset doanh thu về `0` và sao chép các mẫu nội dung về `Nháp` để tái sử dụng nhanh mà không làm nhiễu số liệu chiến dịch cũ.
- **Chế độ xem Lịch (`Lịch Chiến dịch`):** Quan sát trực quan lịch chạy tất cả chiến dịch theo tháng/tuần để tránh dẫm chân lịch phát sóng giữa các đội.

### 4.3. Xưởng Nội dung 5 Tab (Studio OWL 3)
1. **Tab 1 — Email & Nội dung:**
   - Chọn/tạo mẫu Email, Telegram, In-App; chèn nhanh 4 biến cá nhân hóa an toàn (`{{ name | default:'Quý khách' }}`, `{{ campaign_name }}`, `{{ card_url }}`, `{{ unsubscribe_url }}`).
   - Xem trước Email trực tiếp trong khung **Sandbox `<iframe>`** chế độ Máy tính / Điện thoại; đo dung lượng HTML chống Gmail cắt thư (`> 102 KB`); cảnh báo biến gõ sai & link rỗng.
   - **Gửi bản xem thử (`Gửi thử cho tôi`):** Nhập Email hoặc Telegram Chat ID bất kỳ → gửi ngay bản gắn tiền tố `[BẢN XEM THỬ]` kèm dữ liệu mẫu (Nguyễn Minh Quang — DaiNam Tech) mà **không tạo bản ghi Outbox/Tracking**, không làm sai lệch KPI chiến dịch.
   - **AI Soạn nháp (DLP → Draft):** Nút gọi Trợ lý AI viết nháp có lớp DLP che dữ liệu nhạy cảm, luôn khóa ở `draft` chờ Quản lý bấm **Phê duyệt phát hành**.
2. **Tab 2 — Tin nhắn SMS / Zalo ZNS:**
   - Bộ đếm ký tự & phân đoạn thời gian thực (`GSM-7` 160 ký tự vs `Unicode UCS-2` 70 ký tự), tự tính tổng chi phí toàn tệp theo số người nhận.
   - Nút **Chuẩn hóa ký tự** tự dọn ngoặc cong Word (`“ ” ‘ ’ — …`) để tránh nhảy sang UCS-2 làm đội gấp đôi cước phí.
   - Xem trước khung tin nhắn điện thoại + nút **Gửi thử tin nhắn**.
3. **Tab 3 — Thẻ chia sẻ động (Dynamic Marketing Card 1200×630):**
   - Thiết kế thẻ mời sự kiện / ưu đãi VIP theo 4 chủ đề màu (`Calm Nordic Slate`, `Executive Navy`, `Emerald VIP Growth`, `Event Spotlight`).
   - Render ảnh PNG thực tế bằng Pillow + font tiếng Việt Noto Sans có tự động co cỡ chữ khi tên khách dài 40+ ký tự, thoát XSS/HTML và sinh trang chia sẻ công khai `/mkt/card/<slug>` chuẩn thẻ OpenGraph Facebook/Zalo.
4. **Tab 4 — Đăng bài Social & Hộp thư Tương tác:**
   - Quản lý lịch đăng bài riêng từng kênh (`mkt.social.publication` — chống Partial Failure, lỗi kênh nào Retry riêng kênh đó), kèm chế độ xem **Lịch đăng bài (Calendar View)**.
   - **Omnichannel Inbox:** Lọc *Tất cả / Chưa xử lý / Khiếu nại*, trả lời trực tiếp, 1 chạm **+ Tạo khách tiềm năng** (tự gắn UTM chiến dịch) hoặc **Chuyển CSKH** (tự tạo hội thoại `chatbot.conversation`).
5. **Tab 5 — Link UTM & Mã QR Sự kiện:**
   - Chọn Chiến dịch, nhập URL đích, chọn `UTM Source` (*Gian hàng/Standee*, *Slide Webinar*, *LinkedIn*, *Facebook*, *Zalo OA*, *Chữ ký Email Sales*) và `UTM Medium` (*qr*, *cpc*, *social*, *referral*, *email*).
   - Tự chuẩn hóa slug tiếng Việt không dấu (`Hội Thảo HN` → `hoi_thao_hn`), tạo link rút gọn `/mkt/r/<short_code>` chống 404 và sinh ảnh **Mã QR PNG sắc nét** có nút **Sao chép Link** và **Tải ảnh QR (PNG)** in lên Standee/Slide.

### 4.4. Kịch bản Tự động Trực quan (Visual Workflow Builder)
- **Kéo-thả Canvas trực quan + Zoom (60%–140%):** Thiết kế các nhánh tự động theo hành vi: *Khởi đầu*, *Khi mở Email*, *Khi nhấn liên kết*, *Không mở sau chờ*, *Khi phản hồi*, *Khi chia sẻ thẻ*, *Khi đã mua hàng*, *Sau thời gian chờ*.
- **12 Loại hành động:** Gửi Email, Gửi SMS/ZNS, Gửi Telegram, Thông báo In-App, Web Push, Gửi Thẻ VIP, Đăng bài Social, Cộng điểm CRM (`score_delta`), Tạo công việc KPI (`task_title`), Ghi lịch chăm sóc, Chuyển Lead thành Khách hàng, Gọi Webhook (có chặn SSRF).
- **Trình cấu hình không cần gõ JSON (No-JSON Inspector):** Nhập điểm cộng, tên công việc KPI, hạn chót, URL Webhook bằng các ô biểu mẫu thân thiện.
- **Flow Versioning (Quản lý phiên bản luồng):** Khi luồng đang chạy (`active`), cấu trúc đồ thị được **khóa cứng** để không làm gãy hành trình khách đang đi giữa chừng. Muốn sửa, bấm **+ Tạo Version mới** để chỉnh trên bản nháp rồi kích hoạt — phiên bản cũ tự chuyển `draining` hoàn tất nốt khách đang chạy.
- **Kiểm định đồ thị (`Dry-Run Simulator`):** Kiểm tra thực tế trước khi bật luồng (thiếu bước khởi đầu, chưa gắn mẫu nội dung, nội dung AI chưa duyệt, lỗi cấu hình, URL Webhook vi phạm SSRF).

### 4.5. Phân khúc CDP No-Code, Loại trừ & Pháp lý Việt Nam
- **12 Mẫu phân khúc nhanh B2B IT (`preset_rule`):**
  - Toàn bộ Khách hàng CRM / Toàn bộ Lead / Hợp nhất Khách hàng + Lead
  - Khách hàng nguy cơ rời bỏ cao/trung bình (`churn_high`)
  - Khách hàng VIP ≥ 1 đơn (`vip_customers`)
  - **Khách hàng có Hóa đơn chưa thanh toán / quá hạn** (`unpaid_invoice_customers`)
  - **Khách hàng ngủ đông > 60 ngày chưa có đơn mới** (`dormant_60d`)
  - **Khách hàng mua gói đơn lẻ — Cơ hội Upsell ERP** (`upsell_candidates`)
  - **Khách hàng đã kết nối Telegram Bot** (`telegram_connected`)
  - Lead tiềm năng mức quan tâm Cao (`hot_leads`)
  - **Lead nóng > 3 ngày chưa có chăm sóc mới** (`stale_hot_leads`)
- **Bộ lọc trực quan không cần viết code (No-Code):** Khi chọn `Tùy chỉnh` + tick **Dùng bộ lọc trực quan**, chuyên viên chỉ cần chọn các ô: *Mức rủi ro rời bỏ*, *Số đơn tối thiểu*, *Số ngày chưa mua*, *Điều kiện kênh liên hệ (Có Email / Có SĐT / Đã nối Telegram)*, *Điểm tương tác tối thiểu*, *Mức quan tâm Lead*, *Nguồn Lead*.
- **Phân khúc loại trừ (`exclude_segment_ids`):** Cho phép chọn nhiều phân khúc cần loại ra (ví dụ: loại khách vừa mua 7 ngày qua hoặc khách đang khiếu nại) ngay trên Chiến dịch.
- **Tuân thủ Pháp lý Việt Nam:**
  - **Luật 91/2025/QH15 & NĐ 356/2025:** Lưu nhật ký đồng ý bất biến `mkt.consent.log` (thời gian, IP, nguồn thu thập); nút **Xóa ẩn danh dữ liệu cá nhân** khử nhận dạng PII, thu hồi thẻ & dừng toàn bộ luồng.
  - **NĐ 91/2020/NĐ-CP:** Tự động gắn chân trang hủy đăng ký 1 chạm (`/mkt/preferences/<token>`), tôn trọng DNC, khung giờ `07:00–22:00` giờ VN và giới hạn tần suất `3 SMS / 3 Email` mỗi 24h.

### 4.6. Động cơ Gửi tin Chịu lỗi (Outbox SKIP LOCKED, Circuit Breaker, Fallback & DLQ)
- **Khử trùng tuyệt đối (`dedup_key` SHA-256 UNIQUE):** Một người nhận có 3 định dạng SĐT (`090...`, `+8490...`, `84 90...`) nằm ở nhiều bảng vẫn chỉ nhận đúng **1 tin duy nhất**.
- **Token Bucket Rate Limiter:** Giới hạn tốc độ gửi theo từng tài khoản kênh (`rate_limit_per_sec`) tránh bị nhà cung cấp khóa tài khoản vì gửi dồn cục.
- **Cầu dao tự ngắt (Circuit Breaker):** Nếu 1 kênh lỗi liên tiếp đạt `failure_threshold` → chuyển `OPEN` ngắt mạch trong thời gian hồi phục (`circuit_cooldown_sec`), sau đó tự thăm dò `HALF-OPEN` và tự đóng lại `CLOSED` khi cổng phục hồi.
- **Chuyển kênh dự phòng thông minh (Smart Fallback):** Với tin ưu tiên cao hoặc tài khoản có cấu hình `fallback_channel_id` (mặc định chuỗi `Email → Telegram → In-App`), khi kênh chính lỗi/ngắt mạch hệ thống lập tức gửi qua kênh dự phòng và ghi trạng thái `fallback_success`.
- **Xử lý tin lỗi hàng loạt (Bulk DLQ):** Sau 3 lần retry *exponential backoff + jitter* vẫn thất bại, bản ghi chuyển sang `mkt.dlq`. Sau khi IT khắc phục lỗi Gateway/Ví/Token, bấm **Thử lại tất cả** trên Command Center hoặc chọn nhiều dòng trong `Tin gửi lỗi cần xử lý` → **Thử lại tin đã chọn**.

---

## 5. Bảng tổng hợp Cơ chế Xử lý Ngoại lệ Thực tế (Marketing Pro Hardening)

| # | Ngoại lệ thực tế của đội Marketing | Giải pháp đã tích hợp trong hệ thống |
|---|---|---|
| 1 | Gửi nhầm chiến dịch / phát hiện sai giá giữa chừng | **Kill Switch**: bấm `Tạm dừng` đóng băng ngay hàng đợi; bấm `Hủy chiến dịch` thu hồi sạch tin chưa gửi & tạm dừng mọi Automation con. |
| 2 | Hẹn ngày ra mắt tuần sau nhưng bấm phát hành lại chạy ngay | `action_enqueue_broadcast` tôn trọng `start_date` tương lai; Cron 1 giờ/lần tự khép chiến dịch quá `end_date` để bật Fallback URL chống 404. |
| 3 | Gõ sai tên biến `{{ ten_kh }}` hoặc để sót link `href="#"` | **Pre-Flight Check** báo lỗi chặn với biến không tồn tại, cảnh báo link rỗng và Fallback biến NULL không bao giờ in chữ `None`. |
| 4 | Nhóm Sales & nhóm Event gửi đè lên cùng tệp khách gây spam | **Weekly Fatigue Cap** (tối đa 4 tin quảng bá/7 ngày toàn hệ thống) + **Cảnh báo Audience Overlap ≥ 30% trong 48h** trên Pre-Flight. |
| 5 | Tin bảo trì/hóa đơn bị chặn nhầm do khách tắt quảng cáo | Phân loại chiến dịch **Giao dịch (`transactional`)** miễn trừ DNC, mỏi tin, giờ yên lặng và nút tắt kênh quảng bá. |
| 6 | Khách đã tắt Telegram hoặc cài giờ yên lặng riêng trên Portal | Kiểm tra đồng bộ 5 nút tùy chọn kênh và khung giờ yên lặng cá nhân `HH:MM` ngay tại lúc xếp lịch & lúc gửi. |
| 7 | Gửi thử nội dung làm bẩn tỷ lệ Open/Click của chiến dịch | Nút **Gửi thử cho tôi** ở Studio gửi trực tiếp `[BẢN XEM THỬ]` qua adapter, **không** ghi vào Outbox/Tracking. |
| 8 | Link trong Email HTML không đo được click & thành 404 sau này | **Auto-UTM Link Rewriting** tự động bọc mọi `<a href="http...">` qua `/mkt/r/<code>?tk=...` (bỏ qua link Hủy đăng ký & pixel). |
| 9 | Đã gửi A/B nhưng không biết cách chốt bản thắng cho phần còn lại | Hỗ trợ **A/B Holdout (`ab_test_sample_pct < 100%`)** + thẻ so sánh A/B + nút 1 chạm **Chốt bản thắng cuộc** đẩy nốt tệp Holdout. |
| 10 | Khách đang bực tức bình luận tiêu cực nhưng vẫn nhận tin Upsell | Tự động nhận diện từ khóa tiêu cực tiếng Việt trên Social Inbox + đồng bộ cờ khiếu nại Chatbot CSKH & Feedback 1–2 sao để **dừng ngay Automation**. |
| 11 | Email/SĐT khách bị Hard Bounce nhưng Sales không biết | Banner cảnh báo đỏ **Hard Bounce** hiển thị ngay trên đầu Form Hồ sơ Khách hàng để Sales gọi cập nhật lại thông tin. |
| 12 | Mail Scanner doanh nghiệp (Mimecast/SafeLinks) quét link gây click ảo | **Bot Filter** lọc User-Agent scanner & tương tác `< 2 giây` sau khi nhận — tách riêng thống kê Bot và không kích hoạt sai Automation. |

---

## 6. Liên thông 2 chiều với toàn bộ 10 phân hệ ERP & Cổng Khách hàng

| Phân hệ / Kênh liên kết | Chiều dữ liệu & Cơ chế tự động |
|---|---|
| **Bán hàng & CRM (`customer_management`)** | Dùng chung `khach_hang.customer` & `potential_customer`; tương tác thật tự cộng `lead_score`; chuyển đổi `Lead → Customer` tự remap toàn bộ lịch sử Marketing; đơn hàng xác nhận tự kích hoạt **Exit Criteria** & ghi nhận doanh thu ROI; đơn hủy tự gỡ sự kiện `convert`; sản phẩm hết hàng (`stock = 0`) tự chặn phát hành chiến dịch; Churn Risk `high` tự enroll luồng Win-back. |
| **Cổng Web Khách hàng (`:3000`)** | Tự bắt tham số `utm_*` khi khách bấm link rút gọn/QR; form Liên hệ & Đặt hàng gắn UTM về ERP; trang `account.html` hiển thị **Hộp thư In-App thời gian thực**, bật **Web Push trình duyệt (`sw.js`)**, cấu hình **tắt/mở từng kênh (Email, SMS/ZNS, Telegram, Web Push, In-App)** và **giờ yên lặng cá nhân** đồng bộ tức thời sang Odoo. |
| **Quản lý Công việc (`task_management`)** | Nút **Tạo công việc KPI** trên Chiến dịch và hành động `create_task` trong Workflow tự động tạo Task gắn nhân sự triển khai và liên kết ngược `mkt_campaign_id`. |
| **Quản lý Văn bản (`quan_ly_van_ban`)** | Khi phê duyệt ngân sách 2 lớp hoặc kích hoạt chạy chiến dịch, tự động tạo Quyết định phê duyệt (`QĐ-MKT/*`) lưu vào `van_ban_di`. |
| **Quản lý Nhân sự (`nhan_su`)** | Gắn Phòng ban phụ trách (`don_vi_id`), Trưởng chiến dịch (`manager_id`), Người duyệt ngân sách (`approver_id`). |
| **Chatbot CSKH (`chatbot_support`)** | Đẩy tương tác Social sang `chatbot.conversation`; đánh giá 1–2 sao tự bật `has_open_complaint` chặn quảng cáo; AI Daily Summary tự chèn số liệu chiến dịch đang chạy, tin gửi hôm nay và DLQ. |
| **Trợ lý AI & Kiểm soát AI (`ai_assistant`, `ai_governance`)** | 3 công cụ AI chuyên biệt cho Marketing (ROI, Funnel, DLQ/Compliance) + chức năng AI Soạn nháp trong Studio chạy qua lớp bảo vệ DLP, Kill Switch và Audit Log. |
| **Tổng quan ERP (`erp_dashboard`)** | Hiển thị KPI Marketing Hub ROI & lối tắt vào Trung tâm Marketing ngay trên Executive Dashboard. |

---

## 7. Hướng dẫn Thao tác từng bước (Playbook vận hành hằng ngày)

### Kịch bản 1: Triển khai 1 chiến dịch B2B mới từ đầu trong 3 phút
1. Vào **Marketing Hub → Trung tâm Marketing**, bấm **Mẫu B2B IT** trên thanh tiêu đề.
2. Chọn 1 trong 5 kịch bản (ví dụ *Ra mắt sản phẩm / phiên bản ERP mới*) → bấm **Khởi tạo ngay**.
3. Trên Form chiến dịch vừa mở:
   - Kiểm tra **Phân loại chiến dịch** (`Quảng bá` hay `Giao dịch`), **Ngày bắt đầu / Ngày kết thúc**, **Ngân sách**.
   - Chọn **Phân khúc mục tiêu** và (nếu cần) **Phân khúc loại trừ** (ví dụ loại nhóm vừa mua hàng).
   - Nếu chạy A/B Testing Holdout: đặt `Tỷ lệ gửi thử A/B trước (%)` = `30` và tạo 2 mẫu Email Biến thể `A`, `B`.
4. Sang **Xưởng Nội dung & Hộp thư (Studio)** → chọn mẫu Email vừa tạo → chỉnh nội dung → nhập Email cá nhân vào thanh **Gửi bản xem thử** → bấm **Gửi thử cho tôi** để kiểm tra hiển thị thật.
5. Nếu dùng AI soạn nháp, Quản lý Marketing bấm **Phê duyệt phát hành**.
6. Quay lại **Trung tâm Marketing** (hoặc Form chiến dịch) → bấm **Pre-Flight** kiểm tra sạch lỗi chặn, xem số người nhận thật theo từng kênh và cảnh báo trùng tệp 48h.
7. Bấm **Kiểm tra & Chạy chiến dịch** (nếu vượt ngân sách, Quản lý vào bấm **Phê duyệt ngân sách**) → bấm **Gửi chiến dịch hàng loạt**.
8. Sau khi có tương tác, theo dõi tại **Trung tâm Marketing** → bấm **Chốt Bản A/B** (nếu dùng Holdout) và bấm **Xuất Excel** để gửi báo cáo 3 Sheet cho Ban Giám Đốc.

### Kịch bản 2: Tạo bộ Phân khúc No-Code không cần kỹ thuật
1. Vào **Marketing Hub → Khách hàng & Quyền riêng tư → Phân khúc khách hàng → Mới**.
2. Giữ `Mẫu phân khúc nhanh B2B IT` ở `Tùy chỉnh`, bật **Phân khúc động** và tick **Dùng bộ lọc trực quan (Không cần viết code)**.
3. Chọn các tiêu chí (ví dụ: *Điểm tương tác tối thiểu = 30*, *Điều kiện kênh = Đã kết nối Telegram*, *Số đơn tối thiểu = 1*).
4. Bấm **Xem trước tệp khách hàng** ở góc trên để xem ngay số lượng hồ sơ, Email, SĐT E.164 và Telegram hợp lệ.

### Kịch bản 3: Tạo Link UTM & in Mã QR cho Hội thảo / Standee
1. Vào **Marketing Hub → Xưởng Nội dung & Hộp thư → Tab 5: Link UTM & Mã QR Sự kiện**.
2. Chọn Chiến dịch quy kết doanh thu, nhập tên gợi nhớ (VD: *Standee Hội thảo Chuyển đổi số*), nhập URL đích (`http://localhost:3000/products.html`), chọn `UTM Source = Gian hàng / Standee sự kiện`, `UTM Medium = Mã QR (qr)`.
3. Bấm **Tạo Link UTM rút gọn & Sinh Mã QR PNG**.
4. Bấm **Tải ảnh QR (PNG)** để chèn vào Slide/Standee, hoặc **Sao chép Link** để gắn lên bài đăng Facebook/LinkedIn.

### Kịch bản 4: Xử lý khi kênh gặp sự cố / có tin lỗi DLQ
1. Tại **Trung tâm Marketing**, kiểm tra khối **Sức khỏe & Hiệu quả 6+2 Kênh**: nếu 1 kênh hiện nhãn đỏ `Ngắt mạch`, IT/Quản lý kiểm tra cấu hình tại **Vận hành & Kết nối → Tài khoản 6 kênh phát hành**, sau đó bấm **Khôi phục** cầu dao.
2. Tại thẻ KPI **Tin lỗi & Chống chịu**, bấm **Thử lại tất cả** (hoặc vào menu **Tin gửi lỗi cần xử lý**, tick chọn nhiều dòng → bấm **Thử lại tin đã chọn**) để đẩy toàn bộ tin quay lại hàng đợi phát hành ngay lập tức.

---

## 8. Cấu hình Kết nối Kênh thật an toàn qua `.mkt.env.local`

Để bảo mật tuyệt đối (không bao giờ đưa mật khẩu SMTP, Telegram Bot Token, Discord Webhook hay khóa VAPID lên Git), hệ thống hỗ trợ nạp cấu hình bí mật từ file cục bộ **`.mkt.env.local`** (đã được liệt kê trong `.gitignore`) hoặc nhập trực tiếp trên Form **Tài khoản 6 kênh phát hành** trong DB cục bộ.

### Tạo file `.mkt.env.local` tại thư mục gốc dự án (chỉ lưu trên máy chạy)

```dotenv
# SMTP Email (Gmail App Password hoặc SMTP doanh nghiệp)
MKT_EMAIL_SMTP_HOST=smtp.gmail.com
MKT_EMAIL_SMTP_PORT=587
MKT_EMAIL_SMTP_USER=your-sender@gmail.com
MKT_EMAIL_SMTP_PASSWORD=your-16-char-app-password

# Telegram Bot API (tạo qua @BotFather)
MKT_TELEGRAM_BOT_TOKEN=123456789:replace-with-your-bot-token
MKT_TELEGRAM_DEFAULT_CHAT_ID=5512345678

# Zalo ZNS OpenAPI v2 (Access Token OA)
MKT_ZALO_OA_TOKEN=replace-with-zalo-oa-token

# Discord hoặc Slack Webhook
MKT_DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/replace-id/replace-token

# Web Push W3C VAPID Keys (sinh bằng pywebpush / cryptography)
MKT_VAPID_SUBJECT=mailto:marketing@dainamtech.vn
MKT_VAPID_PUBLIC_KEY=replace-with-vapid-public-key
MKT_VAPID_PRIVATE_KEY=replace-with-vapid-private-key
```

> **Lưu ý bảo mật:** Tuyệt đối **không** bỏ `.mkt.env.local` khỏi `.gitignore` và không dán mật khẩu/token thật vào mã nguồn hoặc file `demo_data.xml`. Nếu chưa có thông tin kết nối thật, hệ thống hoạt động hoàn chỉnh ở chế độ **`Thử nghiệm (Sandbox)`** và kênh **In-App Inbox** luôn chạy thật 100% không cần khóa ngoài.

---

## 9. Hệ thống Cron tự động, API & Kiểm thử tự động (34/34 PASS — 17/17 Marketing Hub)

### 9.1. Tác vụ chạy ngầm (`data/cron_data.xml`)

| Cron Job | Chu kỳ | Nhiệm vụ |
|---|---|---|
| Outbox Dispatch Worker | 2 phút | Xử lý hàng đợi gửi tin `SKIP LOCKED`, Quiet Hours, Circuit Breaker, Fallback, DLQ |
| Workflow Automation Engine | 5 phút | Quét enroll hồ sơ mới, đánh thức nhánh `not_opened`/`timeout`, thực thi bước đến hạn |
| Tự động đăng bài Social | 5 phút | Đăng các bài `mkt.social.publication` ở trạng thái `scheduled` đã đến giờ |
| **Quy tắc Tự động Facebook Ads (`ir_cron_mkt_fb_automated_rules`)** | **15 phút** | Đánh giá `mkt.fb.automated.rule`: tự tắt CPA vượt trần, cảnh báo mỏi QC, Auto-Boost bài tương tác cao, tắt khi hết tồn kho |
| Đồng bộ doanh thu quy kết | 30 phút | Cập nhật trường lưu trữ doanh thu cho biểu đồ chiến dịch |
| Tự động khép chiến dịch hết hạn | 1 giờ | Chuyển chiến dịch quá `end_date` sang `done` để kích hoạt Fallback URL chống 404 |
| Kiểm tra sức khỏe kênh & ví | 6 giờ | Cảnh báo OAuth Token sắp hết hạn, số dư ví SMS/ZNS thấp, trạng thái Circuit Breaker |

### 9.2. Các Endpoint chính của Marketing Hub

- **Facebook Simulator & Ads Manager (`controllers/fb_sim_api.py`):**
  - `GET /mkt/fb_sim/feed`, `GET /mkt/fb_sim/card_image/<id>` — Feed Fanpage & ảnh thẻ `1200×630` động
  - `POST /mkt/fb_sim/interact`, `POST /mkt/fb_sim/simulate_traffic` — Webhook tương tác 2 chiều, Lead Form (`CAPI Lead`) & bảng giả lập sự cố QC
  - `POST /mkt_hub/fb_ads/{overview,create_post,post_action,adset_toggle,ai_generate_series,run_rules,reply_comment,simulate}` — API màn hình OWL 3 4 tab
- **Public Routes (`controllers/public_routes.py`):**
  - `GET /mkt/r/<short_code>` — Chuyển hướng Link Tracking UTM + Lọc Bot + Fallback chống 404
  - `GET /mkt/px/<token>.gif` — Tracking pixel 1×1 GIF ghi nhận mở Email
  - `GET /mkt/card/<slug>` & `/image.png` — Trang chia sẻ Thẻ VIP OpenGraph & ảnh PNG
  - `GET/POST /mkt/preferences/<token>` — Trung tâm Quyền riêng tư & Hủy đăng ký 1 chạm (có CSRF)
  - `POST /mkt/webhook/<provider>` — Nhận webhook sự kiện có xác thực HMAC-SHA256
- **Portal API (`controllers/studio_api.py` & `customer_management/controllers/auth.py`):**
  - `GET /mkt_hub/report/export?fmt=xlsx|csv` — Xuất báo cáo Excel 3 Sheet / CSV UTF-8 BOM
  - `POST /mkt_hub/campaign/{preflight,ab_stats,pick_winner,create_blueprint}` — API Marketing Pro
  - `POST /mkt_hub/studio/{send_test,create_utm_qr}` — Gửi bản xem thử & tạo Link UTM + QR PNG
  - `POST /mkt_hub/dlq/bulk_retry` — Thử lại hàng loạt tin lỗi DLQ
  - `GET/POST /api/auth/marketing-preferences`, `GET /api/auth/notifications`, `POST /api/auth/webpush/subscribe` — Đồng bộ 2 chiều với Cổng Khách hàng `:3000`

### 9.3. Chạy bộ kiểm thử tự động (34/34 PASS)

```bash
cd ~/hndn/HN-QTDN-KHMT-17-01-N8
venv/bin/python odoo-bin.py -c odoo-wsl.conf -d erp_nhom8 \
  --test-tags unified_marketing_hub,ai_assistant --stop-after-init
```

Bao gồm **17 bộ test chuyên sâu của `unified_marketing_hub`** (`test_01` → `test_17`: thêm `test_14` hồi quy audit, `test_15` Closed-Loop Traffic Optimizer & Meta Ads/CAPI, `test_16` AI Marketing Integration, **`test_17` Facebook Ads 3 tầng, Auto-Post, Guardrail Rules, Webhook Facebook Giả lập `:3002`, quy kết `fbclid` & đồng bộ B2B**) và **17 bộ test của `ai_assistant`** (`7` test truy xuất/disambiguation + `10` test Đợt 4 AI toàn hệ thống).

---

## 10. Xử lý sự cố thường gặp (Troubleshooting)

| Hiện tượng | Nguyên nhân phổ biến | Cách khắc phục nhanh |
|---|---|---|
| Bấm `Gửi chiến dịch hàng loạt` nhưng báo `0 tin gửi được` | Khách chưa có bằng chứng đồng ý (`Consent`), đã bật DNC, tắt kênh, bị nằm trong phân khúc loại trừ hoặc chạm ngưỡng mỏi tin (4 tin/7 ngày) | Bấm **Pre-Flight** trên chiến dịch để xem chính xác cột bị lọc; ghi nhận Consent trên hồ sơ khách hàng hoặc chuyển phân loại chiến dịch sang **Giao dịch** nếu là thông báo hệ thống/gia hạn. |
| Tin SMS/Telegram đã đẩy nhưng ở trạng thái `Đang chờ gửi` | Đang nằm trong khung giờ yên lặng (`22:00–07:00` VN hoặc giờ riêng của khách) hoặc chiến dịch đang hẹn `start_date` tương lai / đang `Tạm dừng` | Mở dòng trong **Tiến trình gửi tin** xem cột *Chi tiết lỗi / Lý do chặn* và cột *Lịch gửi*. |
| Email gửi thật báo lỗi `SMTP_ERR` | Chưa bật 2FA / chưa dùng Gmail App Password 16 ký tự trong `.mkt.env.local` | Tạo App Password mới trong Google Account, cập nhật `MKT_EMAIL_SMTP_PASSWORD` trong `.mkt.env.local`, khôi phục cầu dao kênh và bấm **Thử lại tất cả** ở DLQ. |
| Chiến dịch tự chuyển sang `Chờ duyệt ngân sách` | Chi phí ước tính > `budget` hoặc quy mô vượt ngưỡng an toàn (`audience_sanity_threshold`) | Đăng nhập tài khoản **Quản lý Marketing / Admin** → bấm **Phê duyệt ngân sách**. |
| Không bấm được **Lưu** hay **Thêm bước** trên Workflow Builder | Phiên bản đồ thị đang ở trạng thái `Đang chạy (active)` nên bị khóa cấu trúc để bảo vệ khách đang đi giữa chừng | Bấm **+ Tạo Version mới** trên thanh công cụ Workflow Builder để chỉnh sửa trên bản nháp rồi kích hoạt lại. |
