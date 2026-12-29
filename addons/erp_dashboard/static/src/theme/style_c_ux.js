/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * DaiNam Tech ERP — Style C Global UX Enhancement Engine (Odoo 20)
 * Zero external dependencies. Works across ALL Odoo modules automatically:
 *   1. 3-Second Hover Explainer Tooltip ("Di chuột 3s giải thích nghĩa")
 *      with live progress charge bar + Shift-hover instant mode + `?` Dictionary
 *   2. Cmd+K / Ctrl+K Global Command Palette (quick jump across 3 ERP bands + glossary)
 *   3. Slide-Over Quick-Help & UX Preferences Drawer (bottom-left pill)
 *   4. Animated Count-Up KPI numbers (tabular-nums)
 *   5. One-click Copy-to-Clipboard on mono codes/IDs + Toast feedback stack
 *   6. Global ESC closer for ALL slide-over drawers (.mkt-drawer-backdrop, etc.)
 */

const PREF_KEY = "dn_style_c_ux_prefs_v2";
const RECENT_KEY = "dn_style_c_recent_v1";
const HOVER_GRACE_MS = 250;
const HOVER_TOTAL_MS = 3000;
const HOVER_WARM_WINDOW_MS = 1800;
const HOVER_WARM_DELAY_MS = 260;
let lastTipClosedAt = 0;

const GLOSSARY = [
    {
        keys: ["blended mer", "mer"],
        term: "Blended MER",
        cat: "Marketing & Ads",
        desc: "Marketing Efficiency Ratio — Tổng doanh thu thực ERP chia cho tổng chi phí quảng cáo tất cả các kênh.",
        formula: "Tổng Doanh thu ERP / Tổng Chi phí Ads đa kênh",
        action: "Mức lành mạnh B2B SaaS thường ≥ 4.0x. Dưới 2.5x nên rà soát lại kênh lỗ.",
    },
    {
        keys: ["roas"],
        term: "ROAS",
        cat: "Marketing & Ads",
        desc: "Tỷ suất hoàn vốn trên chi phí quảng cáo (Return on Ad Spend), đo hiệu quả doanh thu trực tiếp của riêng kênh Ads.",
        formula: "Doanh thu quy kết từ Ads / Chi phí Ads",
        action: "Đối chiếu cùng Blended MER để tránh ảo tưởng attribution từ nền tảng.",
    },
    {
        keys: ["roi"],
        term: "ROI",
        cat: "Marketing & Ads",
        desc: "Tỷ suất lợi nhuận ròng của chiến dịch so với toàn bộ ngân sách đầu tư.",
        formula: "(Doanh thu − Ngân sách) / Ngân sách × 100%",
        action: "Chiến dịch có ROI âm sau Learning Phase cần tạm dừng hoặc đổi creative.",
    },
    {
        keys: ["emq"],
        term: "EMQ (Event Match Quality)",
        cat: "Marketing & Ads",
        desc: "Điểm chất lượng khớp sự kiện của Meta Conversions API (thang 0–10) dựa trên Email/SĐT băm SHA-256, fbc, fbp.",
        formula: "Ngưỡng đạt chuẩn tối ưu: ≥ 8.0 / 10",
        action: "Bổ sung thu thập SĐT/Email & fbclid ở landing page để tăng EMQ.",
    },
    {
        keys: ["capi"],
        term: "Meta CAPI (Conversions API)",
        cat: "Marketing & Ads",
        desc: "Kết nối server-to-server giữa Odoo ERP và Meta Ads giúp ghi nhận đơn hàng chính xác hơn Pixel trình duyệt.",
        formula: "Khử trùng lặp 2 chiều bằng event_id duy nhất",
        action: "Kiểm tra cảnh báo retry nếu tỷ lệ bắn CAPI Purchase giảm.",
    },
    {
        keys: ["fbclid", "fbc", "fbp"],
        term: "fbclid / fbc / fbp",
        cat: "Marketing & Ads",
        desc: "Định danh nhấp chuột & trình duyệt 1st-party từ Meta Ads giúp nối khách ẩn danh với đơn hàng thật trên ERP.",
        formula: "Lưu ẩn danh trên cookie & backfill khi tạo Lead/Đơn",
        action: "Bấm vào mã để sao chép khi kiểm tra log đối soát quảng cáo.",
    },
    {
        keys: ["utm"],
        term: "UTM Parameters",
        cat: "Marketing & Ads",
        desc: "Bộ tham số chuẩn gắn vào link (utm_source, utm_medium, utm_campaign) để đo nguồn khách chính xác.",
        formula: "Ví dụ: ?utm_source=meta&utm_campaign=b2b_q4",
        action: "Không tự sửa tay mã UTM của chiến dịch AI đã phát hành.",
    },
    {
        keys: ["learning phase"],
        term: "Learning Phase Guard",
        cat: "Marketing & Ads",
        desc: "Cơ chế bảo vệ giai đoạn máy học của quảng cáo: chặn Optimizer đề xuất chỉnh ngân sách quá sớm khi chưa đủ dữ liệu.",
        formula: "Tối thiểu đủ ngày chạy & lượng chuyển đổi chuẩn",
        action: "Tránh chỉnh ngân sách quá ±15% mỗi lần để không reset máy học.",
    },
    {
        keys: ["holdout"],
        term: "Holdout Group (Nhóm giữ lại)",
        cat: "Marketing & Ads",
        desc: "Phần tệp khách hàng chưa gửi ngay trong A/B Testing để chờ gửi biến thể chiến thắng có ý nghĩa thống kê.",
        formula: "Holdout = 100% − % Mẫu thử A/B",
        action: "Dùng kiểm định Z-Test ≥ 95% trước khi chốt bản thắng.",
    },
    {
        keys: ["z-test", "z test"],
        term: "Z-Test (Độ tin cậy A/B)",
        cat: "Marketing & Ads",
        desc: "Phép kiểm định thống kê xác định biến thể A hay B thắng thật sự hay chỉ do ngẫu nhiên.",
        formula: "Ngưỡng tin cậy khuyến nghị: ≥ 90% – 95%",
        action: "Chưa đủ mẫu nên chờ thêm trước khi phát tán cho nhóm Holdout.",
    },
    {
        keys: ["ctr"],
        term: "CTR (Tỷ lệ nhấp)",
        cat: "Marketing & Ads",
        desc: "Tỷ lệ người dùng nhấn vào quảng cáo/liên kết trên tổng số lượt hiển thị.",
        formula: "Clicks / Impressions × 100%",
        action: "CTR thấp thường do tiêu đề, hình ảnh hoặc nhắm tệp chưa khớp.",
    },
    {
        keys: ["aov"],
        term: "AOV (Giá trị đơn TB)",
        cat: "CRM & Doanh thu",
        desc: "Average Order Value — Doanh thu trung bình thu được trên mỗi đơn hàng xác nhận.",
        formula: "Tổng Doanh thu / Số đơn hàng",
        action: "Tăng AOV bằng gói combo năm hoặc upsell module.",
    },
    {
        keys: ["last-touch", "điểm chạm cuối"],
        term: "Last-Touch Attribution",
        cat: "CRM & Doanh thu",
        desc: "Mô hình quy kết 100% doanh thu cho kênh marketing cuối cùng khách tương tác trước khi chốt đơn.",
        formula: "Ưu tiên đo kênh chốt đơn trực tiếp",
        action: "So sánh thêm với First-Touch & Linear để đánh giá công bằng kênh tạo nhận thức.",
    },
    {
        keys: ["first-touch", "điểm chạm đầu"],
        term: "First-Touch Attribution",
        cat: "CRM & Doanh thu",
        desc: "Mô hình quy kết 100% doanh thu cho kênh đầu tiên mang khách hàng biết đến doanh nghiệp.",
        formula: "Ưu tiên đo kênh mở phễu (Ads, SEO, Event)",
        action: "Phù hợp khi cần tối ưu ngân sách thu hút Lead mới.",
    },
    {
        keys: ["linear", "chia đều"],
        term: "Linear Attribution",
        cat: "CRM & Doanh thu",
        desc: "Chia đều giá trị doanh thu cho tất cả các điểm chạm hợp lệ trong hành trình mua hàng.",
        formula: "Doanh thu / Tổng số điểm chạm",
        action: "Cho góc nhìn cân bằng nhất giữa kênh mở phễu & kênh nuôi dưỡng.",
    },
    {
        keys: ["công nợ", "thu hồi công nợ"],
        term: "Công nợ & Thu hồi",
        cat: "CRM & Doanh thu",
        desc: "Theo dõi số tiền đã thanh toán so với tổng giá trị hóa đơn chưa thu của khách hàng.",
        formula: "Tỷ lệ thu hồi = Đã thu / (Đã thu + Chờ thu) × 100%",
        action: "Nhắc lịch thu hồi trước hạn 3 ngày qua Email/ZNS giao dịch.",
    },
    {
        keys: ["rời bỏ", "churn"],
        term: "Nguy cơ rời bỏ (Churn Risk)",
        cat: "CRM & Doanh thu",
        desc: "Cảnh báo khách hàng giảm tương tác, phát sinh khiếu nại hoặc quá chu kỳ mua lại.",
        formula: "Tổng hợp từ RFM, điểm CSKH & lịch sử gia hạn",
        action: "Ưu tiên chăm sóc 1-1 và tạm dừng gửi tin quảng cáo dồn dập.",
    },
    {
        keys: ["pre-flight"],
        term: "Kiểm tra Pre-Flight",
        cat: "Marketing & Ads",
        desc: "Bộ kiểm tra an toàn trước khi phát sóng chiến dịch: tệp nhận thật, biến mẫu, DNC, trùng lịch 48h, chi phí dự kiến.",
        formula: "Gửi thật = Khớp tệp − DNC − Tắt kênh − Thiếu ĐY − Mỏi tin",
        action: "Bắt buộc xử lý hết lỗi chặn màu đỏ trước khi bấm chạy.",
    },
    {
        keys: ["dlq", "tin lỗi"],
        term: "DLQ (Dead Letter Queue)",
        cat: "AI & Vận hành",
        desc: "Hàng đợi cách ly các tin nhắn gửi thất bại sau nhiều lần retry để tránh làm kẹt hệ thống chính.",
        formula: "Kiểm tra nguyên nhân qua Trace Waterfall trước khi Retry",
        action: "Bấm 'Thử lại' sau khi cổng SMTP/Webhook/ZNS đã khôi phục.",
    },
    {
        keys: ["skip locked", "outbox"],
        term: "Outbox SKIP LOCKED",
        cat: "AI & Vận hành",
        desc: "Mẫu thiết kế hàng đợi PostgreSQL an toàn cho đa worker: mỗi job chỉ được 1 tiến trình xử lý, không gửi trùng.",
        formula: "SELECT ... FOR UPDATE SKIP LOCKED + UNIQUE idempotency_key",
        action: "Bảo đảm Zero Duplicate ngay cả khi nhiều cron chạy song song.",
    },
    {
        keys: ["cầu dao", "circuit breaker"],
        term: "Cầu dao tự ngắt (Circuit Breaker)",
        cat: "AI & Vận hành",
        desc: "Cơ chế tự ngắt tạm thời khi 1 kênh (SMTP/Webhook) lỗi liên tiếp, đồng thời chuyển sang kênh dự phòng (Telegram).",
        formula: "CLOSED (Bình thường) → OPEN (Ngắt) → HALF-OPEN (Thử lại)",
        action: "Chỉ Quản lý mới nên bấm Khôi phục khi cổng ngoài đã ổn định.",
    },
    {
        keys: ["dự phòng", "fallback"],
        term: "Chuyển kênh dự phòng (Fallback)",
        cat: "AI & Vận hành",
        desc: "Tự động điều hướng tin ưu tiên cao sang kênh dự phòng (vd. Telegram) khi kênh chính timeout hoặc bị ngắt cầu dao.",
        formula: "Áp dụng tự động cho tin giao dịch & ưu tiên cao",
        action: "Mở Trace Waterfall để xem thời điểm kích hoạt fallback.",
    },
    {
        keys: ["luật 91/2025", "luật 91"],
        term: "Luật 91/2025/QH15",
        cat: "Pháp lý & Bảo mật",
        desc: "Quy định bảo vệ dữ liệu cá nhân tại Việt Nam: kiểm soát thu thập, đồng ý nhận tin (Consent), băm SHA-256 và quyền rút lại.",
        formula: "Bắt buộc lưu log đồng ý & chặn khi khách hủy đăng ký",
        action: "Không xuất dữ liệu CCCD/SĐT thô ra bên ngoài hệ thống.",
    },
    {
        keys: ["nghị định 91", "nđ 91"],
        term: "Nghị định 91/2020/NĐ-CP",
        cat: "Pháp lý & Bảo mật",
        desc: "Quy định chống tin nhắn rác, thư điện tử rác: tuân thủ khung giờ gửi, gắn nhãn quảng cáo và danh sách DNC.",
        formula: "Tự chặn danh sách không quảng cáo (DNC) & opt-out",
        action: "Phân tách rõ chiến dịch Quảng bá và thông báo Giao dịch.",
    },
    {
        keys: ["dnc", "từ chối", "opt-out"],
        term: "DNC / Suppression (Từ chối)",
        cat: "Pháp lý & Bảo mật",
        desc: "Danh sách khách hàng từ chối nhận tin quảng cáo hoặc bị khóa liên hệ. Tự đồng bộ gỡ hash SHA-256 khỏi Meta Audience.",
        formula: "Ưu tiên chặn cao nhất (State Priority)",
        action: "Tuyệt đối không gửi lại quảng cáo cho khách trong DNC.",
    },
    {
        keys: ["emergency exit", "tự dừng"],
        term: "Emergency Exit",
        cat: "Pháp lý & Bảo mật",
        desc: "Cơ chế thoát luồng khẩn cấp: ngay khi khách khiếu nại, đánh giá tiêu cực hoặc rút đồng ý, toàn bộ automation quảng bá lập tức dừng.",
        formula: "Kích hoạt tự động từ Chatbot/CSKH/DNC",
        action: "Chuyển nhân viên xử lý xong và chỉ mở lại khi có xác nhận.",
    },
    {
        keys: ["kill switch"],
        term: "Bảo vệ Kill Switch",
        cat: "Pháp lý & Bảo mật",
        desc: "Công tắc an toàn cho phép Quản trị viên ngắt tức thì toàn bộ quyền ghi dữ liệu & thực thi tự động của AI.",
        formula: "Trạng thái 'SẴN SÀNG' = AI hoạt động trong vùng an toàn",
        action: "Chỉ kích hoạt Ngắt khẩn cấp AI khi phát hiện bất thường.",
    },
    {
        keys: ["dlp"],
        term: "DLP (Chống thất thoát dữ liệu)",
        cat: "Pháp lý & Bảo mật",
        desc: "Lớp lọc tự động che giấu thông tin nhạy cảm (CCCD, SĐT, Email, Token) trước khi gửi truy vấn ra mô hình ngôn ngữ.",
        formula: "Chặn regex PII + Prompt Injection theo thời gian thực",
        action: "Xem nhật ký các ca bị chặn trong AI Governance → Audit Log.",
    },
    {
        keys: ["prompt injection"],
        term: "Prompt Injection",
        cat: "Pháp lý & Bảo mật",
        desc: "Kiểu tấn công chèn chỉ thị độc hại vào câu hỏi/dữ liệu đầu vào để ép AI bỏ qua quy tắc bảo mật hoặc rò rỉ dữ liệu.",
        formula: "DLP tự chặn & ghi dấu vết 100% trong Audit Log",
        action: "Kiểm tra người gửi/tài liệu nguồn nếu phát sinh cảnh báo.",
    },
    {
        keys: ["bản sao lưu", "snapshot", "audit.backup"],
        term: "Snapshot & Rollback (ai.audit.backup)",
        cat: "Pháp lý & Bảo mật",
        desc: "Hệ thống tự chụp bản gốc trước khi AI thực hiện thao tác thay đổi dữ liệu/ngân sách, cho phép khôi phục 1 chạm.",
        formula: "Tự lưu JSON trạng thái trước ghi",
        action: "Dùng quyền Admin để khôi phục nếu AI áp dụng sai đề xuất.",
    },
    {
        keys: ["human-in-the-loop", "chờ duyệt"],
        term: "Human-in-the-Loop (HITL)",
        cat: "AI & Vận hành",
        desc: "Nguyên tắc AI chỉ đề xuất và lập nháp (Draft); con người bắt buộc duyệt trước khi tiêu ngân sách hoặc phát sóng thật.",
        formula: "AI Đề xuất → Quản lý Duyệt → Hệ thống Thực thi",
        action: "Kiểm tra 'Kỳ vọng' và 'Lý do' trước khi nhấn Duyệt & Áp dụng.",
    },
    {
        keys: ["cache", "token"],
        term: "Token & AI Cache",
        cat: "AI & Vận hành",
        desc: "Token là đơn vị chi phí khi gọi LLM. Cache lưu tạm câu hỏi lặp lại giúp trả lời tức thì và tiết kiệm ngân sách AI.",
        formula: "Hạn mức theo tháng quản trị tại AI Governance",
        action: "Theo dõi % hạn mức để tránh gián đoạn tác vụ tự động cuối tháng.",
    },
    {
        keys: ["click ảo", "bot filter"],
        term: "Lọc click ảo (Bot Filter)",
        cat: "Marketing & Ads",
        desc: "Loại bỏ lượt nhấp/mở tự động từ trình quét email bảo mật và crawler để số liệu Mở/Click phản ánh đúng khách thật.",
        formula: "Phân tích User-Agent & tốc độ tương tác bất thường",
        action: "Số liệu trong A/B Z-Test luôn sử dụng dữ liệu đã lọc bot.",
    },
    {
        keys: ["tồn kho", "low stock"],
        term: "Cảnh báo Tồn kho thấp",
        cat: "CRM & Doanh thu",
        desc: "Phát hiện sản phẩm có số lượng dưới ngưỡng an toàn — đồng thời nhắc AI Marketing không chạy quảng cáo cho mã hết hàng.",
        formula: "Tồn hiện tại < Ngưỡng tồn tối thiểu",
        action: "Nhập thêm hàng hoặc chuyển ngân sách sang mã đang sẵn kho.",
    },
    {
        keys: ["truy vết", "trace waterfall"],
        term: "Trace Waterfall",
        cat: "AI & Vận hành",
        desc: "Biểu đồ thanh ngang hiển thị chi tiết từng chặng và độ trễ (ms) từ lúc xếp hàng Outbox đến khi gửi/fallback xong.",
        formula: "Tổng độ trễ = Σ độ trễ từng chặng xử lý",
        action: "Bấm vào dòng bất kỳ trong Nhật ký gửi tin để mở ngăn trượt.",
    },
    {
        keys: ["văn bản đi", "văn bản đến", "qlvb"],
        term: "Quản lý Văn bản (QLVB)",
        cat: "AI & Vận hành",
        desc: "Phân hệ lưu trữ công văn đến/đi chính thức. Đề xuất tăng ngân sách hoặc chiến dịch lớn từ Marketing sẽ tự tạo hồ sơ lưu vết.",
        formula: "Liên thông 2 chiều với Marketing Hub & AI Governance",
        action: "Kiểm tra quyền ký duyệt trước khi phát hành phụ lục ngân sách.",
    },
    {
        keys: ["kpi", "quá hạn"],
        term: "Công việc & KPI",
        cat: "AI & Vận hành",
        desc: "Tự động sinh đầu việc triển khai khi đơn hàng xác nhận hoặc chiến dịch Marketing khởi chạy, giúp bám sát tiến độ và hạn chót.",
        formula: "Hoàn thành % = Đã xong / Tổng đầu việc × 100%",
        action: "Chuyển nhanh sang Kanban để kéo thả trạng thái công việc.",
    },
    {
        keys: ["ocr", "cccd"],
        term: "Vision OCR & CCCD",
        cat: "AI & Vận hành",
        desc: "Nhận diện tự động thông tin từ ảnh giấy tờ (CCCD 12 số, họ tên, địa chỉ) giúp giảm nhập liệu thủ công trong Nhân sự & CRM.",
        formula: "Có bước xác nhận của nhân viên & che PII theo DLP",
        action: "Kiểm tra lại trường độ tin cậy thấp trước khi lưu vào hồ sơ.",
    },
    {
        keys: ["giờ vàng", "sto"],
        term: "Giờ vàng gửi tin (STO)",
        cat: "Marketing & Ads",
        desc: "Send-Time Optimization — Khung giờ mà tệp khách hàng của bạn có tỷ lệ mở và chuyển đổi cao nhất theo lịch sử.",
        formula: "Học liên tục từ Learning Log sau mỗi chiến dịch",
        action: "Áp dụng khung giờ gợi ý khi lập lịch phát sóng tiếp theo.",
    },
];

const QUICK_ROUTES = [
    { label: "Command Center & ROI", sub: "Luồng 1 • Marketing Hub Flagship", band: "Marketing", url: "/odoo/action-unified_marketing_hub.command_center", tag: "unified_marketing_hub.command_center" },
    { label: "Kịch bản Tự động (Workflow Builder)", sub: "Luồng 1 • Canvas kéo thả node", band: "Marketing", tag: "unified_marketing_hub.workflow_builder" },
    { label: "Xưởng Nội dung & Hộp thư Omnichannel", sub: "Luồng 1 • Email/ZNS/Card/Inbox", band: "Marketing", tag: "unified_marketing_hub.studio" },
    { label: "Bảng Điều hành Tổng thể ERP", sub: "Luồng 2 • Executive Bento Dashboard", band: "ERP Core", tag: "erp_dashboard.executive" },
    { label: "Khách hàng CRM", sub: "Luồng 2 • Hồ sơ 360 & RFM", band: "CRM", model: "khach_hang.customer" },
    { label: "Khách hàng Tiềm năng", sub: "Luồng 2 • Leads từ Marketing & Web", band: "CRM", model: "khach_hang.potential_customer" },
    { label: "Đơn hàng & Quy kết Doanh thu", sub: "Luồng 2 • Attribution & CAPI", band: "CRM", model: "khach_hang.order" },
    { label: "Hóa đơn & Công nợ", sub: "Luồng 2 • Theo dõi thanh toán", band: "CRM", model: "khach_hang.invoice" },
    { label: "Công việc & KPI (Kanban)", sub: "Luồng 3 • Tự sinh từ Đơn & Chiến dịch", band: "Vận hành", model: "task.management.task", views: [[false, "kanban"], [false, "list"], [false, "form"]] },
    { label: "Nhân sự & Hồ sơ", sub: "Luồng 3 • Quản lý 1.000+ nhân viên", band: "Vận hành", model: "nhan_vien" },
    { label: "Văn bản đi (QLVB)", sub: "Luồng 3 • Lưu vết phê duyệt ngân sách", band: "Vận hành", model: "van_ban_di" },
    { label: "Văn bản đến (QLVB)", sub: "Luồng 3 • Công văn & xử lý", band: "Vận hành", model: "van_ban_den" },
    { label: "Trợ lý AI & Vision OCR", sub: "Luồng 3 • Chat ERP & Quét CCCD", band: "AI", tag: "ai_assistant.chatbot_page" },
    { label: "Nhật ký Kiểm soát AI & DLP", sub: "Luồng 3 • ai.audit.log & Bảo mật", band: "AI", model: "ai.audit.log" },
    { label: "Hàng đợi Lỗi DLQ", sub: "Luồng 1 • Truy vết & Retry", band: "Marketing", model: "mkt.dlq" },
    { label: "Chiến dịch Marketing", sub: "Luồng 1 • Kanban, Lịch & Ngân sách", band: "Marketing", model: "mkt.campaign", views: [[false, "kanban"], [false, "list"], [false, "calendar"], [false, "form"]] },
];

function loadPrefs() {
    try {
        const raw = localStorage.getItem(PREF_KEY);
        const base = { hover3s: false, countUp: true, copyToast: true, horizontalNav: true, darkMode: false };
        const loaded = raw ? { ...base, ...JSON.parse(raw) } : base;
        loaded.hero3d = typeof window.dnGetHero3D === "function" ? window.dnGetHero3D() : true;
        return loaded;
    } catch { /* ignore */ }
    return { hover3s: false, countUp: true, copyToast: true, horizontalNav: true, darkMode: false, hero3d: true };
}

function applyThemeMode() {
    document.body.classList.toggle("dn-dark-mode", !!prefs.darkMode);
    const tb = document.getElementById("dn-nav-theme-btn");
    if (tb) {
        tb.setAttribute("aria-pressed", String(!!prefs.darkMode));
        tb.setAttribute("title", prefs.darkMode ? "Chuyển sang giao diện Sáng" : "Chuyển sang Royal Dark Mode");
        tb.innerHTML = prefs.darkMode
            ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>`
            : `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>`;
    }
}

function applyNavMode() {
    const wc = document.querySelector(".o_web_client");
    if (!wc) return;
    wc.classList.toggle("dn-sidebar-vertical", !prefs.horizontalNav);
}

function pushRecentRoute(route) {
    try {
        const raw = localStorage.getItem(RECENT_KEY);
        const list = raw ? JSON.parse(raw) : [];
        const next = [route.label, ...list.filter((x) => x !== route.label)].slice(0, 4);
        localStorage.setItem(RECENT_KEY, JSON.stringify(next));
    } catch { /* ignore */ }
}

function getRecentLabels() {
    try {
        const raw = localStorage.getItem(RECENT_KEY);
        return raw ? JSON.parse(raw) : [];
    } catch { return []; }
}

function injectNavbarControls(actionService) {
    // 1. Add sleek "Tìm nhanh ⌘K" + Help `?` to top navbar right side (removed duplicate Marketing AI button)
    const systray = document.querySelector(".o_main_navbar .o_menu_systray");
    if (systray && !document.getElementById("dn-nav-cmd-btn")) {
        const themeBtn = document.createElement("button");
        themeBtn.id = "dn-nav-theme-btn";
        themeBtn.type = "button";
        themeBtn.className = "dn-nav-theme-btn";
        themeBtn.setAttribute("aria-label", "Chuyển giao diện Sáng hoặc Royal Dark");
        themeBtn.addEventListener("click", () => {
            prefs.darkMode = !prefs.darkMode;
            savePrefs(prefs);
            applyThemeMode();
            showStyleCToast(prefs.darkMode ? "Đã bật Royal Dark Mode." : "Đã bật Fintech Sáng.");
        });
        systray.prepend(themeBtn);
        applyThemeMode();

        const helpBtn = document.createElement("button");
        helpBtn.id = "dn-nav-help-btn";
        helpBtn.type = "button";
        helpBtn.className = "dn-nav-help-btn";
        helpBtn.setAttribute("aria-label", "Mở từ điển giải thích 3s và cài đặt 3D");
        helpBtn.setAttribute("title", "Trợ giúp 3s • Bật/Tắt 3D • Thanh ngang/dọc");
        helpBtn.textContent = "?";
        helpBtn.addEventListener("click", () => openDictionaryDrawer());
        systray.prepend(helpBtn);

        const btn = document.createElement("button");
        btn.id = "dn-nav-cmd-btn";
        btn.type = "button";
        btn.className = "dn-nav-cmd-btn";
        btn.setAttribute("aria-label", "Mở tìm nhanh Command Palette");
        btn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg><span>Tìm nhanh</span><kbd>⌘K</kbd>`;
        btn.addEventListener("click", () => openCommandPalette(actionService));
        systray.prepend(btn);
    }
    // 2. Add compact horizontal/vertical layout toggle button inside appsbar
    const bar = document.querySelector(".mk_apps_sidebar_panel .mk_apps_sidebar");
    if (bar && !document.getElementById("dn-nav-toggle-btn")) {
        const tbtn = document.createElement("button");
        tbtn.id = "dn-nav-toggle-btn";
        tbtn.type = "button";
        tbtn.className = "dn-nav-toggle-btn";
        tbtn.setAttribute("aria-label", "Chuyển đổi thanh menu ngang và dọc");
        tbtn.textContent = prefs.horizontalNav ? "⋮ Cột dọc" : "⋯ Thanh ngang";
        tbtn.addEventListener("click", () => toggleNavModeWithUndo(tbtn));
        bar.appendChild(tbtn);
    }
}

function toggleNavModeWithUndo(tbtn) {
    const prev = prefs.horizontalNav;
    prefs.horizontalNav = !prev;
    savePrefs(prefs);
    applyNavMode();
    if (tbtn) tbtn.textContent = prefs.horizontalNav ? "⋮ Cột dọc" : "⋯ Thanh ngang";
    showStyleCToast(
        prefs.horizontalNav ? "Đã chuyển sang Thanh menu ngang." : "Đã chuyển về Cột menu dọc.",
        {
            actionLabel: "Hoàn tác",
            onAction: () => {
                prefs.horizontalNav = prev;
                savePrefs(prefs);
                applyNavMode();
                if (tbtn) tbtn.textContent = prefs.horizontalNav ? "⋮ Cột dọc" : "⋯ Thanh ngang";
            },
        }
    );
}

function savePrefs(p) {
    try { localStorage.setItem(PREF_KEY, JSON.stringify(p)); } catch { /* ignore */ }
}

const prefs = loadPrefs();
let toastStackEl = null;
let chargeEl = null;
let tipEl = null;
let graceTimer = null;
let revealTimer = null;
let activeHoverTarget = null;
let cmdEl = null;
let dictEl = null;
let activeDictFilter = "Tất cả";

function getToastStack() {
    if (!toastStackEl || !toastStackEl.isConnected) {
        toastStackEl = document.createElement("div");
        toastStackEl.className = "dn-toast-stack";
        toastStackEl.setAttribute("role", "status");
        toastStackEl.setAttribute("aria-live", "polite");
        document.body.appendChild(toastStackEl);
    }
    return toastStackEl;
}

export function showStyleCToast(msg, opts = {}) {
    const stack = getToastStack();
    const el = document.createElement("div");
    el.className = "dn-toast";
    const span = document.createElement("span");
    span.textContent = msg;
    el.appendChild(span);
    if (opts.actionLabel && typeof opts.onAction === "function") {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "dn-toast-btn";
        btn.textContent = opts.actionLabel;
        btn.addEventListener("click", () => {
            opts.onAction();
            el.remove();
        });
        el.appendChild(btn);
    }
    stack.appendChild(el);
    const ms = opts.durationMs || (opts.actionLabel ? 5500 : 2800);
    setTimeout(() => {
        if (!el.isConnected) return;
        el.style.opacity = "0";
        el.style.transform = "translateY(6px)";
        el.style.transition = "all 0.2s ease";
        setTimeout(() => el.remove(), 220);
    }, ms);
}

function clearHoverTimers() {
    clearTimeout(graceTimer);
    clearTimeout(revealTimer);
    graceTimer = null;
    revealTimer = null;
    if (chargeEl) { chargeEl.remove(); chargeEl = null; }
}

function closeTooltip() {
    clearHoverTimers();
    if (tipEl) {
        tipEl.remove();
        tipEl = null;
        lastTipClosedAt = Date.now();
    }
    activeHoverTarget = null;
}

function clampPos(x, y, w, h) {
    const pad = 12;
    let left = x + 14;
    let top = y + 18;
    if (left + w > window.innerWidth - pad) left = Math.max(pad, window.innerWidth - w - pad);
    if (top + h > window.innerHeight - pad) top = Math.max(pad, y - h - 14);
    return { left, top };
}

function findGlossaryEntry(el) {
    if (!el || el.closest(".dn-hover-tip, .dn-cmd-modal, .dn-slide-drawer")) return null;
    // 1. Explicit data-dn-tip attribute on element or closest ancestor
    const explicit = el.closest("[data-dn-tip]");
    if (explicit) {
        return {
            term: explicit.getAttribute("data-dn-tip-title") || (explicit.textContent || "").trim().slice(0, 48) || "Giải thích nhanh",
            cat: explicit.getAttribute("data-dn-tip-cat") || "Hướng dẫn ERP",
            desc: explicit.getAttribute("data-dn-tip"),
            formula: explicit.getAttribute("data-dn-tip-formula") || "",
            action: explicit.getAttribute("data-dn-tip-action") || "",
        };
    }
    // 2. Match semantic ERP terms inside labels, headers, badges, KPI cards, buttons, table headers
    const candidate = el.closest(
        ".mkt-kpi-card, .erp-kpi-card, .mkt-guard-box, .dn-summary-kpi, .mkt-badge, .erp-chip, .erp-pill, " +
        "th, label, .o_form_label, .mkt-card-title, .erp-card-title, .mkt-kpi-label, .erp-kpi-label, " +
        ".o_horizontal_separator, .mkt-nav-pill, .erp-dock-item, .o_stat_text, button, .badge"
    );
    if (!candidate) return null;
    // Avoid grabbing giant containers
    const txt = (candidate.innerText || candidate.textContent || "").trim();
    if (!txt || txt.length > 140) return null;
    const low = txt.toLowerCase();
    for (const entry of GLOSSARY) {
        for (const k of entry.keys) {
            if (low.includes(k)) return entry;
        }
    }
    // 3. Fallback: existing title / aria-label if informative
    const tAttr = (candidate.getAttribute("title") || "").trim();
    if (tAttr && tAttr.length > 8 && tAttr.length < 240) {
        return {
            term: txt.slice(0, 48) || "Ghi chú",
            cat: "Thông tin nhanh",
            desc: tAttr,
            formula: "",
            action: "Rê chuột ra ngoài hoặc nhấn Esc để đóng.",
        };
    }
    return null;
}

function renderTooltipCard(entry, x, y) {
    if (chargeEl) { chargeEl.remove(); chargeEl = null; }
    if (tipEl) tipEl.remove();
    tipEl = document.createElement("div");
    tipEl.className = "dn-hover-tip";
    tipEl.setAttribute("role", "tooltip");
    tipEl.setAttribute("data-cat", entry.cat || "Hướng dẫn ERP");

    const esc = (s) => String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    tipEl.innerHTML = `
        <div class="dn-tip-head">
            <div>
                <span class="dn-tip-cat">${esc(entry.cat)}</span>
                <div class="dn-tip-title">${esc(entry.term)}</div>
            </div>
            <button type="button" class="dn-tip-close" aria-label="Đóng giải thích">×</button>
        </div>
        <div class="dn-tip-desc">${esc(entry.desc)}</div>
        ${entry.formula ? `<div class="dn-tip-box"><strong>Công thức / Quy chuẩn:</strong> ${esc(entry.formula)}</div>` : ""}
        ${entry.action ? `<div class="dn-tip-box"><strong>Gợi ý xử lý:</strong> ${esc(entry.action)}</div>` : ""}
        <div class="dn-tip-foot">
            <span>Di chuột 3s • Mẹo: giữ Shift để xem ngay</span>
            <button type="button" data-open-dict style="border:none;background:none;color:#1d4ed8;font-weight:700;cursor:pointer;padding:0;font-size:11px;">Từ điển →</button>
        </div>
    `;
    document.body.appendChild(tipEl);
    const rect = tipEl.getBoundingClientRect();
    const pos = clampPos(x, y, rect.width || 320, rect.height || 180);
    tipEl.style.left = `${pos.left}px`;
    tipEl.style.top = `${pos.top}px`;

    tipEl.querySelector(".dn-tip-close")?.addEventListener("click", closeTooltip);
    tipEl.querySelector("[data-open-dict]")?.addEventListener("click", () => {
        closeTooltip();
        openDictionaryDrawer();
    });
}

function showChargeBar(entry, x, y) {
    if (chargeEl) chargeEl.remove();
    chargeEl = document.createElement("div");
    chargeEl.className = "dn-hover-charge";
    chargeEl.textContent = `Giữ chuột 3s để giải thích: ${entry.term}`;
    const track = document.createElement("div");
    track.className = "dn-charge-track";
    const fill = document.createElement("div");
    fill.className = "dn-charge-fill";
    track.appendChild(fill);
    chargeEl.appendChild(track);
    document.body.appendChild(chargeEl);
    const rect = chargeEl.getBoundingClientRect();
    const pos = clampPos(x, y, rect.width || 220, rect.height || 36);
    chargeEl.style.left = `${pos.left}px`;
    chargeEl.style.top = `${pos.top}px`;
}

function onPointerOver(ev) {
    if (ev.target && ev.target.closest?.(".dn-hover-tip")) return;
    const entry = findGlossaryEntry(ev.target);
    if (!entry) return;
    const trigger = ev.target;
    const { clientX, clientY } = ev;

    // Instant reveal if user holds Shift (works even when auto hover3s is OFF)
    if (ev.shiftKey) {
        if (activeHoverTarget === trigger && tipEl) return;
        closeTooltip();
        activeHoverTarget = trigger;
        renderTooltipCard(entry, clientX, clientY);
        return;
    }

    if (!prefs.hover3s) return;
    if (activeHoverTarget === trigger) return;
    closeTooltip();
    activeHoverTarget = trigger;

    // Smart Warm-Tooltip Chaining (Linear/OpenDesigner UX):
    // First tooltip charges full 3.0s; once warmed, adjacent terms reveal in 260ms!
    if (Date.now() - lastTipClosedAt < HOVER_WARM_WINDOW_MS) {
        revealTimer = setTimeout(() => {
            renderTooltipCard(entry, clientX, clientY);
        }, HOVER_WARM_DELAY_MS);
        return;
    }

    graceTimer = setTimeout(() => {
        showChargeBar(entry, clientX, clientY);
        revealTimer = setTimeout(() => {
            renderTooltipCard(entry, clientX, clientY);
        }, HOVER_TOTAL_MS - HOVER_GRACE_MS);
    }, HOVER_GRACE_MS);
}

function onPointerOut(ev) {
    if (!activeHoverTarget) return;
    const related = ev.relatedTarget;
    if (related && (related.closest?.(".dn-hover-tip") || activeHoverTarget.contains(related))) return;
    // Allow brief leave if tooltip itself is already open and user moves cursor toward it
    if (tipEl) return;
    clearHoverTimers();
    activeHoverTarget = null;
}

function navigateToRoute(route, actionService) {
    if (cmdEl) { cmdEl.remove(); cmdEl = null; }
    if (dictEl) { dictEl.remove(); dictEl = null; }
    pushRecentRoute(route);
    if (actionService) {
        if (route.tag) {
            actionService.doAction({ type: "ir.actions.client", tag: route.tag, name: route.label });
            showStyleCToast(`Đang mở: ${route.label}`);
            return;
        }
        if (route.model) {
            actionService.doAction({
                type: "ir.actions.act_window",
                name: route.label,
                res_model: route.model,
                views: route.views || [[false, "list"], [false, "form"]],
                target: "current",
            });
            showStyleCToast(`Đang mở: ${route.label}`);
            return;
        }
    }
    if (route.url) {
        window.location.href = route.url;
    } else {
        showStyleCToast("Hãy nhấn lại sau khi Odoo tải xong menu.");
    }
}

function openCommandPalette(actionService) {
    if (cmdEl) { cmdEl.remove(); cmdEl = null; return; }
    closeTooltip();
    cmdEl = document.createElement("div");
    cmdEl.className = "dn-cmd-backdrop";
    cmdEl.setAttribute("role", "dialog");
    cmdEl.setAttribute("aria-modal", "true");
    cmdEl.setAttribute("aria-label", "Tìm nhanh và lệnh điều hướng ERP");

    cmdEl.innerHTML = `
        <div class="dn-cmd-modal">
            <div class="dn-cmd-head">
                <span class="dn-cmd-glyph">⌘</span>
                <input type="text" placeholder="Tìm nhanh phân hệ ERP, Marketing, CRM, AI hoặc thuật ngữ (VD: ROAS, DLQ, Luật 91)..." aria-label="Ô tìm nhanh Command Palette"/>
                <button type="button" data-cmd-close class="dn-cmd-esc-btn">Esc</button>
            </div>
            <div class="dn-cmd-body"></div>
        </div>
    `;
    document.body.appendChild(cmdEl);

    const input = cmdEl.querySelector("input");
    const body = cmdEl.querySelector(".dn-cmd-body");

    const esc = (s) => String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

    function render(q) {
        const low = (q || "").trim().toLowerCase();
        const recentNames = getRecentLabels();
        const orderedRoutes = [...QUICK_ROUTES].sort((a, b) => {
            const ai = recentNames.indexOf(a.label);
            const bi = recentNames.indexOf(b.label);
            if (ai === -1 && bi === -1) return 0;
            if (ai === -1) return 1;
            if (bi === -1) return -1;
            return ai - bi;
        });
        const rMatches = orderedRoutes.filter((r) => !low || `${r.label} ${r.sub} ${r.band}`.toLowerCase().includes(low)).slice(0, 8);
        const gMatches = GLOSSARY.filter((g) => !low || `${g.term} ${g.cat} ${g.desc} ${g.keys.join(" ")}`.toLowerCase().includes(low)).slice(0, low ? 8 : 5);
        const actions = [
            { id: "toggle_nav", label: prefs.horizontalNav ? "Chuyển sang Cột menu dọc" : "Chuyển sang Thanh menu ngang", sub: "Lệnh nhanh • Bố cục Style C", badge: "Layout" },
            { id: "open_dict", label: "Mở Từ điển chỉ số & Cài đặt 3s", sub: "Lệnh nhanh • Xem toàn bộ 39+ thuật ngữ", badge: "Trợ giúp" },
        ].filter((a) => !low || `${a.label} ${a.sub}`.toLowerCase().includes(low));

        let html = "";
        if (rMatches.length) {
            html += `<div class="dn-cmd-group">${recentNames.length && !low ? "Gần đây &amp; " : ""}Chuyển nhanh phân hệ (↑↓ Enter)</div>`;
            html += rMatches.map((r, i) => `
                <button type="button" class="dn-cmd-item${i === 0 ? " active" : ""}" data-route-idx="${i}">
                    <div>
                        <div style="font-weight:700;">${esc(r.label)}</div>
                        <div class="dn-cmd-item-sub">${esc(r.sub)}</div>
                    </div>
                    <span class="dn-cmd-badge">${esc(recentNames.includes(r.label) && !low ? "Gần đây" : r.band)}</span>
                </button>
            `).join("");
        }
        if (actions.length) {
            html += `<div class="dn-cmd-group">Lệnh nhanh giao diện</div>`;
            html += actions.map((a) => `
                <button type="button" class="dn-cmd-item" data-act-id="${a.id}">
                    <div>
                        <div style="font-weight:700;">${esc(a.label)}</div>
                        <div class="dn-cmd-item-sub">${esc(a.sub)}</div>
                    </div>
                    <span class="dn-cmd-badge">${esc(a.badge)}</span>
                </button>
            `).join("");
        }
        if (gMatches.length) {
            html += `<div class="dn-cmd-group">Giải thích chỉ số &amp; thuật ngữ</div>`;
            html += gMatches.map((g, i) => `
                <button type="button" class="dn-cmd-item" data-gloss-idx="${i}">
                    <div>
                        <div style="font-weight:700;">${esc(g.term)}</div>
                        <div class="dn-cmd-item-sub">${esc(g.desc.slice(0, 92))}${g.desc.length > 92 ? "…" : ""}</div>
                    </div>
                    <span class="dn-cmd-badge">${esc(g.cat)}</span>
                </button>
            `).join("");
        }
        if (!html) {
            html = `<div style="text-align:center;padding:28px;color:#64748b;font-size:13px;">Không tìm thấy kết quả phù hợp cho "${esc(q)}".</div>`;
        }
        body.innerHTML = html;

        body.querySelectorAll("[data-route-idx]").forEach((btn) => {
            btn.addEventListener("click", () => navigateToRoute(rMatches[Number(btn.dataset.routeIdx)], actionService));
        });
        body.querySelectorAll("[data-act-id]").forEach((btn) => {
            btn.addEventListener("click", () => {
                if (cmdEl) { cmdEl.remove(); cmdEl = null; }
                if (btn.dataset.actId === "toggle_nav") {
                    toggleNavModeWithUndo(document.getElementById("dn-nav-toggle-btn"));
                } else {
                    openDictionaryDrawer();
                }
            });
        });
        body.querySelectorAll("[data-gloss-idx]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const entry = gMatches[Number(btn.dataset.glossIdx)];
                if (cmdEl) { cmdEl.remove(); cmdEl = null; }
                openDictionaryDrawer(entry.term);
            });
        });
    }

    render("");
    input.focus();
    input.addEventListener("input", () => render(input.value));
    input.addEventListener("keydown", (e) => {
        const items = [...body.querySelectorAll(".dn-cmd-item")];
        if (!items.length) return;
        const curIdx = items.findIndex((el) => el.classList.contains("active"));
        if (e.key === "ArrowDown") {
            e.preventDefault();
            const next = (curIdx + 1) % items.length;
            items.forEach((el, idx) => el.classList.toggle("active", idx === next));
            items[next].scrollIntoView({ block: "nearest" });
        } else if (e.key === "ArrowUp") {
            e.preventDefault();
            const next = (curIdx - 1 + items.length) % items.length;
            items.forEach((el, idx) => el.classList.toggle("active", idx === next));
            items[next].scrollIntoView({ block: "nearest" });
        } else if (e.key === "Enter" && curIdx >= 0) {
            e.preventDefault();
            items[curIdx].click();
        }
    });
    cmdEl.querySelector("[data-cmd-close]")?.addEventListener("click", () => { cmdEl?.remove(); cmdEl = null; });
    cmdEl.addEventListener("click", (e) => { if (e.target === cmdEl) { cmdEl.remove(); cmdEl = null; } });
}

function openDictionaryDrawer(highlightTerm = "") {
    if (dictEl) { dictEl.remove(); dictEl = null; }
    closeTooltip();
    dictEl = document.createElement("div");
    dictEl.className = "dn-slide-backdrop";
    dictEl.setAttribute("role", "dialog");
    dictEl.setAttribute("aria-modal", "true");
    dictEl.setAttribute("aria-label", "Từ điển chỉ số & Cài đặt trải nghiệm Style C");

    const cats = ["Tất cả", "Marketing & Ads", "CRM & Doanh thu", "Pháp lý & Bảo mật", "AI & Vận hành"];
    const esc = (s) => String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

    dictEl.innerHTML = `
        <div class="dn-slide-drawer">
            <div class="dn-slide-head">
                <div>
                    <h3>Trợ giúp ERP &amp; Hiệu ứng Style C</h3>
                    <p>Di chuột 3 giây vào mọi chỉ số, nhãn hoặc nút để xem giải thích nghĩa tức thì.</p>
                </div>
                <button type="button" data-dict-close style="width:34px;height:34px;border-radius:8px;border:1px solid rgba(255,255,255,.25);background:rgba(255,255,255,.12);color:#fff;font-size:18px;cursor:pointer;" aria-label="Đóng ngăn trợ giúp">×</button>
            </div>
            <div class="dn-slide-body">
                <div class="dn-theme-cards" role="group" aria-label="Chọn giao diện Sáng hoặc Royal Dark">
                    <button type="button" class="dn-theme-card is-light ${!prefs.darkMode ? "is-selected" : ""}" data-set-theme="light">
                        <div class="dn-tc-preview"><span class="dn-tc-bar"></span><span class="dn-tc-kpis"><i></i><i></i><i></i></span><span class="dn-tc-rows"></span></div>
                        <div class="dn-tc-label"><strong>Fintech Sáng</strong><span class="dn-tc-check">✓</span></div>
                    </button>
                    <button type="button" class="dn-theme-card is-dark ${prefs.darkMode ? "is-selected" : ""}" data-set-theme="dark">
                        <div class="dn-tc-preview"><span class="dn-tc-bar"></span><span class="dn-tc-kpis"><i></i><i></i><i></i></span><span class="dn-tc-rows"></span></div>
                        <div class="dn-tc-label"><strong>Royal Dark</strong><span class="dn-tc-check">✓</span></div>
                    </button>
                </div>
                <div class="dn-pref-row">
                    <div>
                        <div class="dn-pref-title">Hiệu ứng nền 3D (Three.js)</div>
                        <div class="dn-pref-sub">Sóng &amp; mạng 6 kênh (tự dừng khi ẩn tab)</div>
                    </div>
                    <button type="button" class="dn-switch" role="switch" data-pref="hero3d" aria-checked="${prefs.hero3d}" aria-label="Bật tắt hiệu ứng nền 3D Three.js"><span></span></button>
                </div>
                <div class="dn-pref-row">
                    <div>
                        <div class="dn-pref-title">Menu dạng thanh ngang (thu gọn cột dọc)</div>
                        <div class="dn-pref-sub">Giải phóng +220px chiều ngang như bản thiết kế Style C</div>
                    </div>
                    <button type="button" class="dn-switch" role="switch" data-pref="horizontalNav" aria-checked="${prefs.horizontalNav}" aria-label="Bật tắt thanh menu ngang"><span></span></button>
                </div>
                <div class="dn-pref-row">
                    <div>
                        <div class="dn-pref-title">Giải thích khi di chuột 3 giây</div>
                        <div class="dn-pref-sub">Hiện thanh tiến trình (giữ Shift xem ngay)</div>
                    </div>
                    <button type="button" class="dn-switch" role="switch" data-pref="hover3s" aria-checked="${prefs.hover3s}" aria-label="Bật tắt giải thích di chuột 3 giây"><span></span></button>
                </div>
                <div class="dn-pref-row">
                    <div>
                        <div class="dn-pref-title">Hiệu ứng đếm số KPI</div>
                        <div class="dn-pref-sub">Đếm mượt số liệu tài chính khi mở Dashboard</div>
                    </div>
                    <button type="button" class="dn-switch" role="switch" data-pref="countUp" aria-checked="${prefs.countUp}" aria-label="Bật tắt hiệu ứng đếm số"><span></span></button>
                </div>
                <div class="dn-pref-row">
                    <div>
                        <div class="dn-pref-title">Click mã ID để sao chép nhanh</div>
                        <div class="dn-pref-sub">Áp dụng cho mã UTM, fbclid, font-mono</div>
                    </div>
                    <button type="button" class="dn-switch" role="switch" data-pref="copyToast" aria-checked="${prefs.copyToast}" aria-label="Bật tắt sao chép nhanh"><span></span></button>
                </div>

                <input type="text" data-dict-search class="dn-dict-search-input" value="${esc(highlightTerm)}" placeholder="Tìm thuật ngữ ERP (VD: ROAS, EMQ, DLQ, Luật 91...)"/>
                <div class="dn-dict-cats" data-dict-cats>
                    ${cats.map((c) => `<button type="button" data-cat="${esc(c)}" class="dn-dict-cat-btn${c === activeDictFilter ? " is-active" : ""}">${esc(c)}</button>`).join("")}
                </div>
                <div data-dict-list class="dn-dict-list"></div>
            </div>
        </div>
    `;
    document.body.appendChild(dictEl);

    const listEl = dictEl.querySelector("[data-dict-list]");
    const searchEl = dictEl.querySelector("[data-dict-search]");

    function renderDict() {
        const low = (searchEl.value || "").trim().toLowerCase();
        const items = GLOSSARY.filter((g) => {
            const catOk = activeDictFilter === "Tất cả" || g.cat === activeDictFilter;
            const qOk = !low || `${g.term} ${g.desc} ${g.formula} ${g.keys.join(" ")}`.toLowerCase().includes(low);
            return catOk && qOk;
        });
        listEl.innerHTML = items.length
            ? items.map((g) => `
                <div class="dn-dict-card">
                    <div class="dn-dict-card-head">
                        <strong class="dn-dict-term">${esc(g.term)}</strong>
                        <span class="dn-dict-cat-pill">${esc(g.cat)}</span>
                    </div>
                    <div class="dn-dict-desc">${esc(g.desc)}</div>
                    ${g.formula ? `<div class="dn-dict-formula"><strong>Quy chuẩn:</strong>&nbsp;${esc(g.formula)}</div>` : ""}
                    ${g.action ? `<div class="dn-dict-action"><strong>Gợi ý:</strong>&nbsp;${esc(g.action)}</div>` : ""}
                </div>
            `).join("")
            : `<div class="dn-dict-empty">Không tìm thấy thuật ngữ phù hợp.</div>`;
    }

    renderDict();
    searchEl.addEventListener("input", renderDict);
    dictEl.querySelectorAll("[data-cat]").forEach((b) => {
        b.addEventListener("click", () => {
            activeDictFilter = b.dataset.cat;
            dictEl.querySelectorAll("[data-cat]").forEach((x) => {
                x.classList.toggle("is-active", x.dataset.cat === activeDictFilter);
            });
            renderDict();
        });
    });
    dictEl.querySelectorAll("[data-set-theme]").forEach((btn) => {
        btn.addEventListener("click", () => {
            prefs.darkMode = btn.dataset.setTheme === "dark";
            savePrefs(prefs);
            applyThemeMode();
            dictEl.querySelectorAll("[data-set-theme]").forEach((x) => {
                x.classList.toggle("is-selected", x.dataset.setTheme === (prefs.darkMode ? "dark" : "light"));
            });
            showStyleCToast(prefs.darkMode ? "Đã chuyển sang Royal Dark Mode." : "Đã chuyển sang Fintech Sáng.");
        });
    });
    dictEl.querySelectorAll("[data-pref]").forEach((sw) => {
        sw.addEventListener("click", () => {
            const key = sw.dataset.pref;
            prefs[key] = !prefs[key];
            sw.setAttribute("aria-checked", String(prefs[key]));
            savePrefs(prefs);
            if (key === "hero3d" && typeof window.dnSetHero3D === "function") {
                window.dnSetHero3D(prefs[key]);
            }
            if (key === "horizontalNav") {
                applyNavMode();
                const tbtn = document.getElementById("dn-nav-toggle-btn");
                if (tbtn) tbtn.textContent = prefs.horizontalNav ? "⋮ Cột dọc" : "⋯ Thanh ngang";
            }
            showStyleCToast(prefs[key] ? "Đã bật tính năng UX." : "Đã tắt tính năng UX.");
        });
    });
    dictEl.querySelector("[data-dict-close]")?.addEventListener("click", () => { dictEl?.remove(); dictEl = null; });
    dictEl.addEventListener("click", (e) => { if (e.target === dictEl) { dictEl.remove(); dictEl = null; } });
}

function animateKpiCountUp(root = document) {
    if (!prefs.countUp) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const nodes = root.querySelectorAll(".mkt-kpi-val, .erp-kpi-value, .dn-summary-kpi-val");
    nodes.forEach((el) => {
        if (el.dataset.dnAnimated === "1") return;
        // Only animate simple leaf numbers without destroying nested spans
        if (el.children.length > 0) { el.dataset.dnAnimated = "1"; return; }
        const raw = (el.textContent || "").trim();
        const m = raw.match(/^([^\d\-]*)([\d.,]+)(.*)$/);
        if (!m) { el.dataset.dnAnimated = "1"; return; }
        const numStr = m[2].replace(/\./g, "").replace(",", ".");
        const target = parseFloat(numStr);
        if (!Number.isFinite(target) || target === 0 || target > 1e12) { el.dataset.dnAnimated = "1"; return; }
        const hasDecimal = /[.,]\d{1,2}$/.test(m[2]) && !/\.\d{3}$/.test(m[2]);
        el.dataset.dnAnimated = "1";
        const start = performance.now();
        const dur = 520;
        const prefix = m[1];
        const suffix = m[3];
        function step(now) {
            const p = Math.min(1, (now - start) / dur);
            const eased = 1 - Math.pow(1 - p, 3);
            const cur = target * eased;
            if (p < 1) {
                el.textContent = prefix + (hasDecimal ? cur.toFixed(1) : Math.round(cur).toLocaleString("vi-VN")) + suffix;
                requestAnimationFrame(step);
            } else {
                el.textContent = raw;
            }
        }
        requestAnimationFrame(step);
    });
}

const VIEW_TYPE_LABELS = {
    list: "Danh sách",
    kanban: "Kanban",
    graph: "Biểu đồ",
    pivot: "Bảng chéo",
    calendar: "Lịch biểu",
    form: "Hồ sơ chi tiết",
};

const VIEW_SUBTITLES = [
    ["tiềm năng", "Quản lý phễu khách hàng B2B, chấm điểm cơ hội và chuyển đổi thành khách hàng chính thức."],
    ["khách hàng", "Hồ sơ doanh nghiệp đồng bộ 2 chiều với Cổng Khách hàng (:3000) và lịch sử chăm sóc."],
    ["chăm sóc", "Theo dõi lịch gọi điện, tư vấn giải pháp và phản hồi sau bán hàng."],
    ["danh mục", "Cấu trúc nhóm giải pháp phần mềm B2B hiển thị trực tiếp trên Website và CRM."],
    ["sản phẩm", "Quản lý danh mục giải pháp phần mềm, giá niêm yết, tồn kho bản quyền và ngưỡng cảnh báo."],
    ["đơn hàng", "Tổng hợp đơn đặt hàng từ Website & nội bộ, liên kết hóa đơn và tạo công việc tự động."],
    ["hóa đơn", "Theo dõi công nợ, trạng thái thanh toán và tỷ lệ thu hồi doanh thu thực."],
    ["phản hồi", "Đánh giá chất lượng dịch vụ từ khách hàng phục vụ cải tiến sản phẩm."],
    ["công việc", "Điều phối tiến độ thực hiện, phân công phụ trách và giám sát hạn chót SLA."],
    ["báo cáo", "Tổng hợp hiệu suất công việc, tỷ lệ đúng hạn và khối lượng xử lý theo nhân sự."],
    ["nhân viên", "Hồ sơ nhân sự chuẩn hóa định danh, tài khoản hệ thống và thông tin công tác."],
    ["đơn vị", "Sơ đồ cơ cấu phòng ban, khối chuyên môn và trung tâm vận hành."],
    ["chức vụ", "Danh mục vị trí công việc và vai trò tổ chức trong doanh nghiệp."],
    ["chứng chỉ", "Theo dõi bằng cấp, chứng chỉ chuyên môn và thời hạn hiệu lực của nhân sự."],
    ["lịch sử", "Nhật ký điều chuyển, bổ nhiệm và quá trình công tác theo phòng ban."],
    ["văn bản đến", "Quản lý tiếp nhận, phân loại, bút phê xử lý và luồng theo dõi công văn đến."],
    ["văn bản đi", "Quản lý soạn thảo, phê duyệt, cấp số và phát hành văn bản nội bộ / quyết định."],
    ["loại văn bản", "Danh mục phân loại thể thức công văn, tờ trình, hợp đồng và quyết định."],
    ["hội thoại", "Lịch sử tư vấn tự động trên Chatbot Website & đánh giá độ hữu ích của câu trả lời."],
    ["tri thức", "Kho kiến thức nền (Knowledge Base) cung cấp ngữ cảnh chuẩn xác cho Chatbot CSKH."],
    ["tóm tắt ai", "Báo cáo tổng hợp tình hình kinh doanh & câu hỏi khách hàng sinh tự động mỗi ngày."],
    ["cấu hình", "Thiết lập lời chào, ngưỡng chuyển tiếp và tham số vận hành của phân hệ."],
    ["kiểm toán", "Nhật ký truy vấn Trợ lý AI, token tiêu thụ, trạng thái cache và chặn DLP."],
    ["sao lưu", "Quản lý bản snapshot an toàn trước khi AI chỉnh sửa và khôi phục nhanh 1 chạm."],
    ["bảo mật", "Chính sách Kill Switch, giới hạn quota, chống Prompt Injection và bảo vệ dữ liệu."],
    ["chiến dịch", "Điều phối ngân sách, kênh phát hành và hiệu quả chuyển đổi đa kênh thời gian thực."],
    ["hàng đợi", "Theo dõi tiến độ gửi thông điệp đa kênh, thử lại thông minh và trạng thái chuyển phát."],
    ["lỗi", "Danh sách thông điệp lỗi (DLQ) cần kiểm tra nguyên nhân và phát lại an toàn."],
    ["đồng ý", "Nhật ký bằng chứng Opt-in / Opt-out đa kênh tuân thủ Luật 91/2025/QH15."],
    ["liên kết", "Hệ thống link rút gọn gắn UTM, mã QR và thống kê lượt nhấp theo chiến dịch."],
    ["quy tắc", "Quy tắc bảo vệ ngân sách tự động cho quảng cáo Facebook & cảnh báo bất thường."],
    ["bài đăng", "Lịch phát hành và trạng thái phân phối bài viết trên Fanpage giả lập (:3002)."],
    ["bình luận", "Hộp thư tương tác bình luận & tin nhắn đa kênh đồng bộ về trung tâm chăm sóc."],
    ["mẫu", "Kho mẫu nội dung Email, SMS, Zalo ZNS, Telegram và Thẻ ưu đãi động."],
    ["kịch bản", "Chuỗi tự động hóa hành trình khách hàng theo sự kiện & điều kiện phân nhánh."],
];

function detectViewType(vc) {
    if (vc.classList.contains("o_form_view")) return "form";
    if (vc.classList.contains("o_kanban_view")) return "kanban";
    if (vc.classList.contains("o_graph_view")) return "graph";
    if (vc.classList.contains("o_pivot_view")) return "pivot";
    if (vc.classList.contains("o_calendar_view")) return "calendar";
    if (vc.classList.contains("o_list_view")) return "list";
    return "list";
}

function getViewSubtitle(appName, viewTitle, viewType) {
    if (viewType === "form") {
        return `Chi tiết hồ sơ thuộc phân hệ ${appName || "DaiNam Tech ERP"} — chỉnh sửa trực tiếp và đồng bộ tức thời.`;
    }
    const hay = `${viewTitle} ${appName}`.toLowerCase();
    for (const [k, txt] of VIEW_SUBTITLES) {
        if (hay.includes(k)) return txt;
    }
    return `Giao diện ${VIEW_TYPE_LABELS[viewType] || "dữ liệu"} đồng bộ chuẩn Royal Fintech thuộc phân hệ ${appName || "DaiNam Tech ERP"}.`;
}

function escHtml(s) {
    return String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function syncStandardViewHero() {
    const am = document.querySelector(".o_action_manager");
    if (!am) return;
    const vc = am.querySelector(":scope > .o_view_controller");
    if (!vc) return;
    if (vc.closest(".modal, .o_dialog")) return;
    if (vc.querySelector(".erp-hero, .mkt-hero, .o_ai_chatbot_page")) return;
    const contentEl = vc.querySelector(":scope > .o_content");
    if (!contentEl) return;

    const viewType = detectViewType(vc);
    const appName = (document.querySelector(".o_main_navbar .o_menu_brand")?.textContent || "DaiNam Tech ERP").trim();
    const crumbs = [...vc.querySelectorAll(".o_control_panel .o_breadcrumb .breadcrumb-item, .o_control_panel .o_breadcrumb .active")];
    let viewTitle = "";
    if (crumbs.length) {
        viewTitle = (crumbs[crumbs.length - 1].textContent || "").trim();
    }
    if (!viewTitle) {
        viewTitle = (vc.querySelector(".o_control_panel .o_last_breadcrumb_item")?.textContent || appName).trim();
    }
    viewTitle = viewTitle.replace(/\s+/g, " ").slice(0, 72) || appName;

    // Switch buttons (list/kanban/graph/pivot/calendar)
    const switchBtns = [...vc.querySelectorAll(".o_control_panel .o_cp_switch_buttons .o_switch_view")];
    const switchModes = switchBtns.map((btn, idx) => {
        let mode = "list";
        for (const m of ["list", "kanban", "graph", "pivot", "calendar"]) {
            if (btn.classList.contains(`o_${m}`)) { mode = m; break; }
        }
        return {
            idx,
            mode,
            label: VIEW_TYPE_LABELS[mode] || mode,
            active: btn.classList.contains("active"),
        };
    });
    const switchSig = switchModes.map((m) => `${m.mode}:${m.active ? 1 : 0}`).join(",");

    let heroEl = vc.querySelector(":scope > .dn-std-hero");

    if (viewType === "form") {
        const activeStage = (vc.querySelector(".o_statusbar_status .o_arrow_button_current")?.textContent || "").trim();
        const sig = `form|${appName}|${viewTitle}|${activeStage}`;
        if (heroEl && heroEl.dataset.dnSig === sig) return;
        if (!heroEl) {
            heroEl = document.createElement("section");
            heroEl.className = "dn-std-hero is-form";
            vc.insertBefore(heroEl, contentEl);
        } else {
            heroEl.className = "dn-std-hero is-form";
        }
        heroEl.dataset.dnSig = sig;
        heroEl.innerHTML = `
            <div class="dn-std-hero-top">
                <div class="dn-std-hero-copy">
                    <span class="dn-std-app-pill">${escHtml(appName)}</span>
                    <h2 class="dn-std-title">${escHtml(viewTitle)}</h2>
                    <p class="dn-std-sub">${escHtml(getViewSubtitle(appName, viewTitle, "form"))}</p>
                </div>
                ${activeStage ? `<div class="dn-std-stage-badge"><span class="dn-std-stage-dot"></span><span>${escHtml(activeStage)}</span></div>` : ""}
            </div>
        `;
        return;
    }

    // Compute live summary metrics strictly from rendered DOM (no extra RPCs)
    const pagerVal = (vc.querySelector(".o_control_panel .o_pager_value")?.textContent || "").trim();
    const pagerLimit = (vc.querySelector(".o_control_panel .o_pager_limit")?.textContent || "").trim();
    const rowCount = vc.querySelectorAll(".o_list_table tbody > tr.o_data_row").length;
    const kanbanCount = vc.querySelectorAll(".o_kanban_record:not(.o_kanban_ghost)").length;
    const totalNum = pagerLimit || String(viewType === "kanban" ? kanbanCount : rowCount);
    const totalSub = pagerVal ? `Đang xem ${pagerVal}` : (totalNum === "0" ? "Chưa có bản ghi" : `Hiển thị ${totalNum} mục`);

    const okCount = contentEl.querySelectorAll(".badge.text-bg-success, .badge.text-bg-primary").length;
    const groupCount = contentEl.querySelectorAll(".o_kanban_group, tr.o_group_header").length;
    const kpi2Label = okCount > 0 ? "Đạt chuẩn / Hoạt động" : (groupCount > 0 ? "Nhóm phân loại" : "Trạng thái dữ liệu");
    const kpi2Val = okCount > 0 ? String(okCount) : (groupCount > 0 ? String(groupCount) : (totalNum === "0" ? "Trống" : "Đồng bộ"));
    const kpi2Sub = okCount > 0 ? "Bản ghi tích cực trên trang" : (groupCount > 0 ? "Cột / nhóm đang hiển thị" : "Sẵn sàng tra cứu & lọc");

    // Detect tfoot aggregate total matching Odoo 20 ListRenderer structure (colspan-aware offset + inner [data-tooltip])
    let sumLabel = "";
    let sumVal = "";
    const tfootCells = [...contentEl.querySelectorAll(".o_list_table tfoot tr td")];
    const theadCells = [...contentEl.querySelectorAll(".o_list_table thead tr th")];
    let colOffset = 0;
    for (let i = 0; i < tfootCells.length; i++) {
        const td = tfootCells[i];
        const span = Math.max(1, parseInt(td.getAttribute("colspan") || "1", 10) || 1);
        const isGroupAdd = !!td.querySelector(".o_list_group_add, .o_list_group_input");
        const txt = isGroupAdd ? "" : (td.textContent || "").trim();
        if (txt && /\d/.test(txt) && txt !== "0" && txt !== "0,00" && txt !== "0.00") {
            sumVal = txt;
            const spanTip = (td.querySelector("[data-tooltip]")?.getAttribute("data-tooltip") || td.getAttribute("data-tooltip") || td.getAttribute("title") || "").trim();
            if (spanTip && spanTip.length < 48 && !/^(sum|tổng)$/i.test(spanTip)) {
                sumLabel = /^tổng/i.test(spanTip) ? spanTip : `Tổng ${spanTip}`;
            } else {
                let thOffset = 0;
                let thTxt = "";
                for (let j = 0; j < theadCells.length; j++) {
                    const th = theadCells[j];
                    const thSpan = Math.max(1, parseInt(th.getAttribute("colspan") || "1", 10) || 1);
                    if (thOffset === colOffset) {
                        thTxt = (th.textContent || "").replace(/\s+/g, " ").trim();
                        break;
                    }
                    thOffset += thSpan;
                }
                sumLabel = thTxt && thTxt.length < 40 ? `Tổng ${thTxt}` : "Tổng hợp giá trị";
            }
            break;
        }
        colOffset += span;
    }
    const warnCount = contentEl.querySelectorAll(".badge.text-bg-warning, .badge.text-bg-danger, .badge.text-bg-info").length;
    const kpi3Label = sumVal ? sumLabel : "Cần theo dõi / Khác";
    const kpi3Val = sumVal || String(warnCount);
    const kpi3Sub = sumVal ? "Tính tự động theo bộ lọc" : (warnCount > 0 ? "Nhãn lưu ý, cảnh báo hoặc mới" : "Không có cảnh báo nổi bật");

    const facetCount = vc.querySelectorAll(".o_control_panel .o_searchview_facet").length;
    const kpi4Val = VIEW_TYPE_LABELS[viewType] || "Danh sách";
    const kpi4Sub = facetCount > 0 ? `${facetCount} bộ lọc đang áp dụng` : "Hiển thị toàn bộ dữ liệu";

    const nextSig = [appName, viewTitle, viewType, totalNum, totalSub, kpi2Label, kpi2Val, kpi3Label, kpi3Val, facetCount, switchSig].join("|");
    if (heroEl && heroEl.dataset.dnSig === nextSig) return;

    if (!heroEl) {
        heroEl = document.createElement("section");
        heroEl.className = "dn-std-hero";
        vc.insertBefore(heroEl, contentEl);
    } else {
        heroEl.className = "dn-std-hero";
    }
    heroEl.dataset.dnSig = nextSig;

    const switchHtml = switchModes.length >= 2
        ? `<div class="dn-std-switch dn-seg-tabs" role="tablist" aria-label="Chuyển chế độ xem">
                ${switchModes.map((m) => `<button type="button" role="tab" aria-selected="${m.active}" class="${m.active ? "active" : ""}" data-dn-switch-idx="${m.idx}">${escHtml(m.label)}</button>`).join("")}
           </div>`
        : "";

    heroEl.innerHTML = `
        <div class="dn-std-hero-top">
            <div class="dn-std-hero-copy">
                <span class="dn-std-app-pill">${escHtml(appName)}</span>
                <h2 class="dn-std-title">${escHtml(viewTitle)}</h2>
                <p class="dn-std-sub">${escHtml(getViewSubtitle(appName, viewTitle, viewType))}</p>
            </div>
            ${switchHtml}
        </div>
        <div class="dn-std-kpi-grid">
            <div class="dn-std-kpi-card is-cobalt">
                <span class="dn-std-kpi-lbl">Quy mô dữ liệu</span>
                <strong class="dn-std-kpi-val">${escHtml(totalNum)}</strong>
                <span class="dn-std-kpi-sub">${escHtml(totalSub)}</span>
            </div>
            <div class="dn-std-kpi-card is-emerald">
                <span class="dn-std-kpi-lbl">${escHtml(kpi2Label)}</span>
                <strong class="dn-std-kpi-val">${escHtml(kpi2Val)}</strong>
                <span class="dn-std-kpi-sub">${escHtml(kpi2Sub)}</span>
            </div>
            <div class="dn-std-kpi-card ${sumVal ? "is-teal" : "is-amber"}">
                <span class="dn-std-kpi-lbl">${escHtml(kpi3Label)}</span>
                <strong class="dn-std-kpi-val">${escHtml(kpi3Val)}</strong>
                <span class="dn-std-kpi-sub">${escHtml(kpi3Sub)}</span>
            </div>
            <div class="dn-std-kpi-card is-plum">
                <span class="dn-std-kpi-lbl">Chế độ xem</span>
                <strong class="dn-std-kpi-val">${escHtml(kpi4Val)}</strong>
                <span class="dn-std-kpi-sub">${escHtml(kpi4Sub)}</span>
            </div>
        </div>
    `;

    heroEl.querySelectorAll("[data-dn-switch-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const idx = Number(btn.dataset.dnSwitchIdx);
            const liveBtns = vc.querySelectorAll(".o_control_panel .o_cp_switch_buttons .o_switch_view");
            if (liveBtns[idx]) liveBtns[idx].click();
        });
    });
}

function mountGlobalUxPill(actionService) {
    // Expose helpers for OWL components (UI trigger now lives cleanly in top navbar `?`)
    window.dnStyleCUx = {
        openCommandPalette: () => openCommandPalette(actionService),
        openDictionary: (term) => openDictionaryDrawer(term),
        toast: showStyleCToast,
    };
}

let bootStarted = false;
function initGlobalStyleCUx(actionService = null) {
    if (bootStarted) {
        if (actionService && window.dnStyleCUx) {
            window.dnStyleCUx.openCommandPalette = () => openCommandPalette(actionService);
        }
        return;
    }
    bootStarted = true;

    const start = () => {
        applyThemeMode();
        applyNavMode();
        mountGlobalUxPill(actionService);
        injectNavbarControls(actionService);
        animateKpiCountUp(document);

        // Pointer Spotlight Tracking (CollectUI UI Interaction, disabled under reduced-motion)
        const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (!reducedMotion) {
            document.addEventListener("pointermove", (ev) => {
                const card = ev.target?.closest?.(".mkt-kpi-card, .erp-kpi-card, .cui-nested-card, .dn-summary-kpi");
                if (!card) return;
                const r = card.getBoundingClientRect();
                card.style.setProperty("--mx", `${Math.round(ev.clientX - r.left)}px`);
                card.style.setProperty("--my", `${Math.round(ev.clientY - r.top)}px`);
            }, { passive: true });
        }

        // Scroll Progress Hairline Bar (Stripe / Linear style)
        if (!document.getElementById("dn-scroll-progress")) {
            const bar = document.createElement("div");
            bar.id = "dn-scroll-progress";
            bar.className = "dn-scroll-progress";
            document.body.appendChild(bar);
            document.addEventListener("scroll", (ev) => {
                const t = ev.target;
                if (t && t.scrollHeight > t.clientHeight + 40 && (t === document || t.matches?.(".mkt-shell, .erp-dash-shell, .o_content"))) {
                    const max = t.scrollHeight - t.clientHeight;
                    const p = Math.min(1, Math.max(0, (t.scrollTop || 0) / Math.max(1, max)));
                    bar.style.transform = `scaleX(${p.toFixed(3)})`;
                }
            }, true);
        }

        document.addEventListener("pointerover", onPointerOver, true);
        document.addEventListener("pointerout", onPointerOut, true);
        document.addEventListener("scroll", () => { if (chargeEl) clearHoverTimers(); }, true);

        // Close tooltip on clicking outside
        document.addEventListener("click", (ev) => {
            if (tipEl && !tipEl.contains(ev.target)) {
                closeTooltip();
            }
            if (!prefs.copyToast) return;
            const mono = ev.target.closest?.("code, .dn-copyable");
            if (mono && !ev.target.closest("a, button, input, textarea, select")) {
                const text = (mono.textContent || "").trim();
                if (text && text.length <= 80 && navigator.clipboard?.writeText) {
                    navigator.clipboard.writeText(text).then(() => showStyleCToast(`Đã sao chép: ${text}`)).catch(() => {});
                }
            }
        });

        // Keyboard shortcuts: Cmd+K / Ctrl+K (capture phase so Odoo native palette doesn't stack underneath) & ESC
        document.addEventListener("keydown", (ev) => {
            if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") {
                ev.preventDefault();
                ev.stopPropagation();
                ev.stopImmediatePropagation();
                openCommandPalette(actionService);
                return;
            }
            if (ev.key === "Escape") {
                if (tipEl) { ev.stopPropagation(); closeTooltip(); return; }
                if (cmdEl) { ev.stopPropagation(); cmdEl.remove(); cmdEl = null; return; }
                if (dictEl) { ev.stopPropagation(); dictEl.remove(); dictEl = null; return; }
                // Also gracefully close any open Marketing Hub Slide-Over Drawer
                const mktClose = document.querySelector(".mkt-drawer-backdrop .mkt-drawer-header button");
                if (mktClose) { ev.stopPropagation(); mktClose.click(); }
            }
        }, true);

        // Observe dynamically rendered OWL dashboards for KPI count-up, navbar controls & sliding segmented tabs
        const syncSegmentedTabs = () => {
            document.querySelectorAll(".dn-seg-tabs").forEach((bar) => {
                let thumb = bar.querySelector(".dn-seg-thumb");
                const active = bar.querySelector(".active, .is-active");
                if (!active) {
                    if (thumb) thumb.style.opacity = "0";
                    return;
                }
                if (!thumb) {
                    thumb = document.createElement("span");
                    thumb.className = "dn-seg-thumb";
                    bar.prepend(thumb);
                }
                const w = active.offsetWidth;
                const x = active.offsetLeft;
                if (w > 0) {
                    thumb.style.opacity = "1";
                    thumb.style.width = `${w}px`;
                    thumb.style.transform = `translateX(${x}px)`;
                }
            });
        };

        let rafQueued = false;
        const obs = new MutationObserver(() => {
            if (rafQueued) return;
            rafQueued = true;
            requestAnimationFrame(() => {
                rafQueued = false;
                applyNavMode();
                injectNavbarControls(actionService);
                syncStandardViewHero();
                animateKpiCountUp(document);
                syncSegmentedTabs();
            });
        });
        obs.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
        window.addEventListener("resize", () => requestAnimationFrame(syncSegmentedTabs));
        requestAnimationFrame(() => {
            syncStandardViewHero();
            syncSegmentedTabs();
        });
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start, { once: true });
    } else {
        start();
    }
}

// Register as an Odoo 20 backend service so we receive live `env.services.action`

const styleCUxService = {
    dependencies: ["action"],
    start(_env, { action }) {
        initGlobalStyleCUx(action);
        return {
            openCommandPalette: () => openCommandPalette(action),
            openDictionary: (term) => openDictionaryDrawer(term),
            toast: showStyleCToast,
        };
    },
};

registry.category("services").add("dn_style_c_ux", styleCUxService);
