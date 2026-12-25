# Unified Marketing Hub (`unified_marketing_hub`)

> **Phân hệ chủ lực (Flagship Module) của hệ thống DaiNam Tech ERP — Odoo 20.0 Community & OWL 3.**  
> **Tài liệu hướng dẫn sử dụng chi tiết từ A đến Z:** xem tại [`../../docs/HUONG_DAN_MARKETING_HUB.md`](../../docs/HUONG_DAN_MARKETING_HUB.md).

---

## Tóm tắt tính năng chính

- **Động cơ 6+2 Kênh chịu lỗi:** Email SMTP STARTTLS (HTML Card thương hiệu), Telegram Bot API, Zalo ZNS OpenAPI v2, Web Push W3C VAPID (`sw.js`), In-App Inbox thời gian thực, Discord/Slack Webhook, SMS Brandname (`GSM-7/UCS-2`), Dynamic Marketing Card PNG `1200×630` & Social Omnichannel Inbox.
- **Kiến trúc vận hành Production-Grade:** Outbox `FOR UPDATE SKIP LOCKED` + Lease Lock + Staleness TTL, Token Bucket Rate Limiter, Circuit Breaker (`CLOSED`/`OPEN`/`HALF-OPEN`), Smart Channel Fallback (`Email → Telegram → In-App`), Waterfall Trace Logs (`ms`), Phòng gửi thử 6 kênh & Dead-Letter Queue (`mkt.dlq`) thử lại hàng loạt.
- **Bộ công cụ Marketing Pro cho đội B2B IT:**
  - **Pre-Flight Audit Drawer** (bắt biến `{{ }}` sai, link `href="#"`, Email > 102 KB, SMS UCS-2, ví cước, Circuit Breaker, trùng tệp ≥ 30% trong 48h, phân rã tệp gửi thật theo từng kênh).
  - **Kill Switch** (`Pause` đóng băng hàng đợi, `Cancel` thu hồi sạch tin chưa gửi & tạm dừng Automation con), hẹn giờ `start_date` tương lai và Cron tự khép chiến dịch quá `end_date`.
  - **Phân loại Quảng bá / Giao dịch**, **Weekly Fatigue Cap (4 tin/7 ngày)**, tôn trọng **5 nút bật/tắt kênh & Giờ yên lặng cá nhân** cài từ Web Portal `:3000`.
  - **Phân khúc No-Code**, **12 Preset B2B IT**, **Phân khúc loại trừ (`exclude_segment_ids`)**.
  - **Auto-UTM Link Rewriting**, **A/B Testing Holdout + Chốt bản thắng cuộc**, **Gửi bản xem thử `[BẢN XEM THỬ]` không làm bẩn KPI**.
  - **Thư viện 5 Kịch bản mẫu B2B IT**, **Nhân bản chiến dịch an toàn**, **Lịch Calendar Chiến dịch & Social**, **Tab Link UTM & Mã QR PNG sự kiện**, **Xuất báo cáo Excel `.xlsx` 3 Sheet** và **Banner đỏ cảnh báo Hard Bounce** trên Hồ sơ Khách hàng.
- **Tuân thủ Pháp lý Việt Nam:** Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 & NĐ 356/2025/NĐ-CP (`mkt.consent.log` bất biến, khử nhận dạng PII) + NĐ 91/2020/NĐ-CP (Quiet Hours `22:00–07:00` VN, Frequency Cap `3/24h`, DNC, chân trang hủy đăng ký 1 chạm).

---

## Chạy bộ kiểm thử tự động (13/13 PASS)

```bash
venv/bin/python odoo-bin.py -c odoo-wsl.conf -d erp_nhom8 \
  --test-tags unified_marketing_hub --stop-after-init
```
