# Unified Marketing Hub (`unified_marketing_hub`)

> **Phân hệ chủ lực (Flagship Module) của hệ thống DaiNam Tech ERP — Odoo 20.0 Community & OWL 3.**  
> Hợp nhất trọn vẹn 5 trụ cột Marketing (**Email Marketing**, **SMS Brandname / Zalo ZNS**, **Dynamic Marketing Card**, **Social Marketing & Omnichannel Inbox**, **Visual Workflow Automation**) trong một kiến trúc thống nhất, tuân thủ pháp lý Việt Nam (**Luật 91/2025/QH15**, **NĐ 356/2025/NĐ-CP**, **NĐ 91/2020/NĐ-CP**) và liên thông dữ liệu 2 chiều với toàn bộ 10 phân hệ ERP còn lại cùng Cổng Web Khách hàng (`:3000`).

---

## 1. Quy trình Marketing khép kín (6 Giai đoạn)

1. **Giai đoạn 1 — Xây dựng CDP, Chuẩn hóa & Thu thập Consent (`mkt.segment`, `mkt.consent.log`, `mkt.suppression`):**
   - Hợp nhất đối tượng trực tiếp từ `khach_hang.customer` và `khach_hang.potential_customer` (Single Source of Truth — không nhân bản danh bạ rời).
   - Chuẩn hóa tự động SĐT về định dạng quốc tế **E.164** (`090...`, `8490...`, `+84 90...` → `+8490...`) và Email chữ thường sạch khoảng trắng ẩn.
   - Yêu cầu bằng chứng đồng ý rõ ràng (`action = granted`) theo **Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15** (im lặng không phải là đồng ý), tách riêng danh sách chặn (`mkt.suppression`) theo từng kênh và danh sách cấm quảng cáo tuyệt đối **DNC**.

2. **Giai đoạn 2 — Khởi tạo Chiến dịch & Thiết kế Nội dung đa kênh (`mkt.campaign`, `mkt.content`, `mkt.card.config`):**
   - Gắn bộ mã UTM chuẩn hóa (`utm_source`, `utm_medium`, `utm_campaign`), URL dự phòng khi hết hạn (`fallback_url` chống 404), sản phẩm quảng bá (`product_ids`), nhân sự phụ trách (`nhan_vien`) và ngân sách (`budget`).
   - Thiết kế nội dung trong **Studio 4-trong-1**:
     - **Email HTML:** hỗ trợ A/B Testing (Variant A/B), biến cá nhân hóa có fallback an toàn (`{{ name | default:"Anh/Chị" }}` không bao giờ ra `None`), cảnh báo dung lượng `> 102 KB` tránh Gmail Clipping.
     - **SMS / Zalo ZNS:** bộ phân tích thời gian thực phát hiện nhảy bảng mã `GSM-7 (160 ký tự)` ↔ `Unicode UCS-2 (70 ký tự)`, nút chuẩn hóa ký tự rác copy từ Word, kiểm tra trạng thái duyệt Template ZNS & số dư ví.
     - **Dynamic Marketing Card:** render ảnh PNG `1200×630` bằng Pillow + font Noto Sans tiếng Việt (auto-fit tên dài 40+ ký tự, thoát HTML/XSS, lọc emoji lỗi glyph, slug UUID+HMAC chống IDOR, URL OpenGraph có `?v=<ts>` chống cache mạng xã hội).
     - **Hỗ trợ AI có kiểm soát:** nút **✨ AI Soạn nội dung** chạy qua `ai.security.guard` (che PII qua DLP, kiểm tra Kill Switch/Quota) và **ép buộc lưu ở trạng thái `draft`** chờ con người duyệt (Human-in-the-loop).

3. **Giai đoạn 3 — Chốt chặn An toàn & Phê duyệt 2 lớp (Guardrail → QLVB):**
   - Kiểm tra tồn kho sản phẩm quảng bá (chặn nếu sản phẩm hết hàng `stock_quantity = 0`).
   - Kiểm tra **Audience Sanity Check & Budget Guardrail**: nếu chi phí ước tính vượt `budget` hoặc quy mô vượt ngưỡng an toàn → tự động khóa sang trạng thái **`pending_approval`** chờ Quản lý Marketing/Admin duyệt 2 lớp.
   - Khi phê duyệt/chạy chính thức → tự động sinh **Quyết định/Tờ trình (`van_ban_di`)** sang phân hệ Quản lý Văn bản và có thể bấm sinh bộ **Công việc triển khai (`task.management.task`)** sang Quản lý Công việc.

4. **Giai đoạn 4 — Phát hành Outbox & Điều phối Workflow Automation (`mkt.dispatch.queue`, `mkt.dlq`, `mkt.automation.flow`):**
   - **Gửi hàng loạt (Broadcast):** khử trùng tuyệt đối bằng khóa `SHA-256` (`dedup_key` UNIQUE) cho cặp `(chiến dịch/luồng, kênh, địa chỉ chuẩn hóa)`.
   - **Outbox Worker (`SELECT ... FOR UPDATE SKIP LOCKED`):** khóa bản ghi sang `dispatching` kèm `lease_until` trước khi gọi cổng gửi ngoài (chống gửi trùng khi worker crash/restart); áp dụng **Staleness TTL** (trễ hạn quá 6h chuyển `stale_pending_review`), **Quiet Hours** (`07:00–22:00 Asia/Ho_Chi_Minh`, ngoài giờ tự đẩy sang `07:00` sáng hôm sau), **Frequency Cap** (tối đa `3 SMS` và `3 Email` quảng cáo/24h theo NĐ 91/2020/NĐ-CP); retry theo *exponential backoff + jitter*, vượt ngưỡng đẩy sạch vào **Dead-Letter Queue (`mkt.dlq`)**.
   - **Visual Workflow Automation:** thực thi đồ thị rẽ nhánh theo hành vi (`begin`, `opened`, `clicked`, `not_opened`, `replied`, `shared_card`, `timeout`), khóa cấu trúc bằng **Flow Versioning (`mkt.flow.version`)**, đảm bảo **Idempotency** cứng `UNIQUE(participant_id, node_id)` và chống vòng lặp vô hạn (`skip_mkt_automation`, `max_entry_per_record`, `reentry_cooldown_hours`).

5. **Giai đoạn 5 — Thu nhận Tương tác, Lọc Bot & Chuyển đổi CRM (`mkt.link.tracker`, `mkt.tracking.event`, `mkt.social.interaction`):**
   - **Bot / Mail Scanner Filter:** tách riêng lượt mở/click từ bộ lọc bảo mật (Mimecast, Barracuda, Proofpoint, SafeLinks, click `< 2 giây` sau khi nhận) — gắn cờ `is_suspected_bot=True` và **không kích hoạt sai nhánh Automation**.
   - **State Priority Hierarchy:** trạng thái chỉ tiến một chiều (`sent < delivered < opened < clicked < replied < bounced_soft < bounced_hard < opt_out`) — webhook đến muộn không bao giờ ghi đè ngược.
   - **Omnichannel Inbox:** bình luận/tin nhắn từ Social (chống Retry Storm bằng `external_event_id` UNIQUE & xác thực HMAC) cho phép 1-click **Chuyển thành Lead CRM** hoặc **Đẩy sang Chatbot CSKH**.
   - Khi chuyển đổi `Lead → Khách hàng` (`action_convert_to_customer()`), hệ thống tự động **remap toàn bộ lịch sử** (`participant`, `card_instance`, `consent_log`, `dispatch`, `tracking_event`) sang hồ sơ khách hàng mới.

6. **Giai đoạn 6 — Dừng khẩn cấp (Exit Criteria) & Quy kết Doanh thu ROI:**
   - **Exit Criteria thời gian thực:** ngay khi khách **xác nhận đơn hàng** (`exited_goal`), **rút lại đồng ý / Opt-out** (`exited_opt_out`), hoặc **phát sinh khiếu nại mở ở Chatbot CSKH / phản hồi tiêu cực chưa trả lời** (`exited_complaint`) → lập tức hủy toàn bộ bước nhắc mua đang chờ.
   - **Attribution không đếm trùng:** tổng hợp doanh thu đơn hàng đã xác nhận/hoàn thành theo mô hình **`Last-Touch`** (mặc định), **`First-Touch`** hoặc **`Linear`** (chia đều điểm chạm), đồng bộ thời gian thực lên **Command Center**, **Tổng quan ERP**, **AI Daily Summary** và **3 AI Assistant Tools**.

---

## 2. Đặc tả cấu trúc kỹ thuật

| Thư mục / Tệp | Chức năng chính |
|---|---|
| `services/normalizer.py` | Chuẩn hóa Email, SĐT E.164, `dedup_key` SHA-256, bộ đếm `GSM-7 / UCS-2` & chuẩn hóa ký tự Word. |
| `services/content_validator.py` | Render biến có fallback an toàn (không in `None`), escape XSS, kiểm tra HTML `>102KB`, validate Zalo ZNS, Social pre-flight, chặn SSRF. |
| `services/card_renderer.py` | Render PNG `1200×630` tiếng Việt bằng Pillow + Noto Sans, auto-fit, 4 theme, tạo `share_slug` UUID+HMAC. |
| `services/compliance_guard.py` | Kiểm soát Luật 91/2025/QH15 & NĐ 91/2020/NĐ-CP (Quiet Hours VN, Frequency Cap `3/24h`, Consent, DNC, chân trang từ chối). |
| `services/dispatcher.py` | Outbox worker `FOR UPDATE SKIP LOCKED`, Channel Adapters (`sandbox` + `production`), Staleness TTL, backoff + DLQ. |
| `services/tracker.py` | Bộ lọc Bot `< 2s`/UA, bảng ưu tiên trạng thái, công cụ tính Attribution (`last_touch` / `first_touch` / `linear`). |
| `models/mkt_*.py` | 15 model dữ liệu lõi chuẩn hóa đầy đủ constraints Odoo 20 (`models.Constraint`). |
| `models/erp_integrations.py` | Kế thừa `_inherit` nối 2 chiều với `khach_hang.*`, `task.management.task`, `van_ban_di`, `chatbot.*`. |
| `controllers/public_routes.py` | Các route công khai `/mkt/r/*`, `/mkt/px/*`, `/mkt/card/*`, `/mkt/preferences/*`, `/mkt/webhook/*`. |
| `controllers/studio_api.py` | JSON-RPC API cho 3 ứng dụng OWL 3 (`Command Center`, `Workflow Builder`, `Studio & Inbox`). |
| `static/src/` | 3 giao diện tương tác OWL 3 + stylesheet `marketing_hub.scss` chuẩn Calm Nordic Slate. |
| `hooks.py` & `data/demo_data.xml` | Khởi tạo sẵn 4 chiến dịch, 5 phân khúc, 5 kênh, 2 bộ thẻ render thật, 2 luồng Automation, Social Inbox & đơn hàng quy kết. |
| `tests/test_marketing_hub.py` | 7 bộ kiểm thử tự động bao gồm đầy đủ 6 Negative Test Case bắt buộc. |

---

## 3. Hướng dẫn thao tác nhanh từng khu vực Menu

| Nhóm Menu trong **Marketing Hub** | Chức năng & Thao tác chính |
|---|---|
| **Command Center & ROI** | Xem 6 thẻ KPI, phễu 5 tầng, so sánh 5 kênh, đổi mô hình Attribution, bấm vào các ô Giám sát Pháp lý/DLQ để nhảy thẳng tới danh sách xử lý. |
| **Chiến dịch & Nội dung → Chiến dịch hợp nhất** | Tạo/quản lý chiến dịch Kanban/List/Form; bấm **Kiểm tra Guardrail & Chạy**, **Phê duyệt Ngân sách (2 lớp)**, **Đẩy vào Outbox**, **Sinh công việc KPI**. |
| **Chiến dịch & Nội dung → Studio** | 4 tab chuyên sâu: Email + AI Draft, SMS GSM-7/UCS-2 Calculator, Dynamic Marketing Card Live Preview PNG, Social Publisher & Omnichannel Inbox. |
| **Automation & Social → Visual Workflow Builder** | Chọn Flow/Version, kéo-thả vị trí Node trên canvas, bấm **+ Tạo Version mới** để chỉnh sửa đồ thị, bấm **▶ Dry-Run Simulator**, **🚀 Kích hoạt Luồng**. |
| **CDP & Pháp lý VN** | Quản lý Phân khúc động/tĩnh (`mkt.segment`), tra cứu Bằng chứng Consent (`mkt.consent.log`), quản lý Danh sách chặn Opt-out/DNC/Hard Bounce (`mkt.suppression`). |
| **Vận hành & Kỹ thuật** | Giám sát Hàng đợi Outbox (bấm **Chạy Outbox Worker ngay** hoặc duyệt job trễ TTL), xử lý **Dead-Letter Queue (DLQ)** (Retry/Hủy), xem Nhật ký Lọc Bot, kiểm tra sức khỏe OAuth Token & số dư ví SMS/ZNS. |

---

## 4. Chạy kiểm thử riêng phân hệ Marketing Hub

```bash
venv/bin/python odoo-bin.py -c odoo-wsl.conf -d erp_nhom8 \
  --test-tags unified_marketing_hub --stop-after-init
```
