# -*- coding: utf-8 -*-
"""Chiến dịch Marketing hợp nhất: UTM, Budget Guardrail, Duyệt 2 lớp, QLVB tự động, Attribution ROI."""
import hashlib
import secrets
from datetime import datetime, timedelta
from markupsafe import Markup
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
from ..services.compliance_guard import adjust_for_quiet_hours, check_recipient_compliance
from ..services.content_validator import (
    find_broken_links_in_html,
    find_invalid_template_vars,
    render_safe_template,
    rewrite_html_links_for_tracking,
    validate_zns_template,
)
from ..services.normalizer import build_dedup_key
from ..services.tracker import compute_attributed_revenues


B2B_CAMPAIGN_BLUEPRINTS = {
    'product_launch': {
        'title': 'Ra mắt Phiên bản DaiNam Tech ERP 2026',
        'utm': 'launch_erp_2026',
        'category': 'promotional',
        'budget': 15_000_000.0,
        'desc': 'Giới thiệu tính năng mới, đồng bộ đa phân hệ CRM – Kho – KPI – Marketing và ưu đãi triển khai sớm 15%.',
        'email_subject': 'DaiNam ERP 20: Hợp nhất 11 phân hệ & ưu đãi 15% cho {{ name | default:"Quý Doanh nghiệp" }}',
        'email_html': (
            '<p style="margin:0 0 12px;">Kính gửi <strong>{{ name | default:"Quý Đối tác" }}</strong>,</p>'
            '<p style="margin:0 0 16px;color:#334155;">DaiNam Tech chính thức ra mắt <strong>DaiNam Tech ERP 20</strong> — nền tảng hợp nhất CRM, Bán hàng, Kho vận, Nhân sự &amp; Marketing 6 kênh trên một màn hình.</p>'
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border-collapse:separate;border-spacing:8px 0;"><tr>'
            '<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#1e40af;">-15%</div><div style="font-size:11px;color:#475569;">Ưu đãi triển khai sớm</div></td>'
            '<td width="33%" style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#0f766e;">11</div><div style="font-size:11px;color:#475569;">Phân hệ hợp nhất</div></td>'
            '<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#0f172a;">91/2025</div><div style="font-size:11px;color:#475569;">Bảo mật DLP</div></td>'
            '</tr></table>'
            '<div style="text-align:center;margin:18px 0 14px;"><a href="http://localhost:3000/products.html" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);background-color:#1e40af;color:#ffffff;padding:12px 26px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13.5px;">Xem bảng giá &amp; lộ trình triển khai &rarr;</a></div>'
            '<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{ unsubscribe_url }}" style="color:#475569;text-decoration:underline;">hủy đăng ký nhận tin</a> bất kỳ lúc nào.</p>'
        ),
        'tg_text': 'DaiNam Tech vừa ra mắt ERP 20 cho {{ name | default:"Quý Đối tác" }}.\n✓ Hợp nhất 11 phân hệ & Marketing 6 kênh\n✓ Ưu đãi triển khai sớm 15% trong tháng này\n✓ Demo 1-1 miễn phí cùng kỹ sư CNTT',
        'card_header': 'Ra mắt DaiNam Tech ERP 20',
        'card_cta': 'Đăng ký Demo 1-1',
    },
    'webinar_event': {
        'title': 'Hội thảo Trực tuyến: Tự động hóa Quản trị & Chuyển đổi số B2B',
        'utm': 'webinar_b2b_2026',
        'category': 'promotional',
        'budget': 12_000_000.0,
        'desc': 'Mời Ban Giám Đốc & Trưởng phòng IT tham dự Webinar Demo thực chiến quy trình khép kín từ Marketing đến Đơn hàng.',
        'email_subject': 'Thư mời VIP: Hội thảo Chuyển đổi số B2B cùng {{ name | default:"Quý Đối tác" }}',
        'email_html': (
            '<p style="margin:0 0 12px;">Kính mời <strong>{{ name | default:"Quý Đối tác" }}</strong>,</p>'
            '<p style="margin:0 0 16px;color:#334155;">Tham dự phiên Demo trực tuyến thực chiến cùng Kiến trúc sư giải pháp DaiNam Tech — từ Marketing 6 kênh đến Đơn hàng &amp; Báo cáo CEO.</p>'
            '<p style="margin:0 0 6px;color:#1e293b;">&#10003;&nbsp; <strong>Thực chiến 100%:</strong> Xem trực tiếp luồng Lead &rarr; CRM &rarr; Hóa đơn.</p>'
            '<p style="margin:0 0 6px;color:#1e293b;">&#10003;&nbsp; <strong>Bảo mật AI DLP:</strong> Ứng dụng AI không lộ dữ liệu theo Luật 91/2025.</p>'
            '<p style="margin:0 0 20px;color:#1e293b;">&#10003;&nbsp; <strong>Quà tặng tham dự:</strong> Bộ Checklist đánh giá chuyển đổi số B2B.</p>'
            '<div style="text-align:center;margin:18px 0 14px;"><a href="http://localhost:3000/contact.html" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);background-color:#1e40af;color:#ffffff;padding:12px 26px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13.5px;">Xác nhận giữ chỗ miễn phí &rarr;</a></div>'
            '<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{ unsubscribe_url }}" style="color:#475569;text-decoration:underline;">hủy đăng ký nhận tin</a> bất kỳ lúc nào.</p>'
        ),
        'tg_text': 'Thư mời VIP gửi {{ name | default:"Quý Đối tác" }}: Hội thảo Demo DaiNam ERP 20.\n✓ Luồng thực chiến Marketing → CRM → Đơn hàng\n✓ Tặng Checklist Chuyển đổi số B2B\n✓ Giới hạn 50 doanh nghiệp đăng ký sớm',
        'card_header': 'Thư Mời Hội Thảo VIP 2026',
        'card_cta': 'Giữ chỗ ngay',
    },
    'renewal_upsell': {
        'title': 'Nhắc gia hạn Bảo trì & Ưu đãi Nâng cấp Trọn bộ ERP',
        'utm': 'renewal_upsell_2026',
        'category': 'transactional',
        'budget': 5_000_000.0,
        'desc': 'Thông báo lịch gia hạn dịch vụ bảo trì kỹ thuật và gợi ý nâng cấp lên gói tích hợp đa phân hệ cho khách hiện hữu.',
        'email_subject': 'Thông báo bảo trì & Ưu đãi nâng cấp dành cho {{ name | default:"Quý khách" }}',
        'email_html': (
            '<p style="margin:0 0 12px;">Kính gửi <strong>{{ name | default:"Quý khách" }}</strong>,</p>'
            '<p style="margin:0 0 16px;color:#334155;">Hệ thống của Quý doanh nghiệp sắp bước vào kỳ gia hạn bảo trì kỹ thuật định kỳ. DaiNam Tech dành riêng ưu đãi nâng cấp phân hệ <strong>KPI &amp; Marketing Hub 6 kênh</strong>.</p>'
            '<div style="background:#f0fdfa;border-left:4px solid #0f766e;border-radius:8px;padding:12px 16px;margin:0 0 20px;font-size:13.5px;color:#0f172a;">'
            '<strong>Quyền lợi gia hạn sớm:</strong> Giảm 20% phí nâng cấp phân hệ &amp; ưu tiên SLA hỗ trợ kỹ thuật 24/7.'
            '</div>'
            '<div style="text-align:center;margin:18px 0 14px;"><a href="http://localhost:3000/account.html" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#0f766e 0%,#1e40af 100%);background-color:#0f766e;color:#ffffff;padding:12px 26px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13.5px;">Kiểm tra hợp đồng &amp; gia hạn &rarr;</a></div>'
            '<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{ unsubscribe_url }}" style="color:#475569;text-decoration:underline;">tùy chỉnh thông báo</a> trong trang tài khoản.</p>'
        ),
        'tg_text': 'Thông báo gia hạn bảo trì cho {{ name | default:"Quý khách" }}.\n✓ Giảm 20% khi nâng cấp Marketing Hub & KPI\n✓ Hỗ trợ kỹ thuật ưu tiên SLA 24/7',
        'card_header': 'Đặc quyền Nâng cấp Thân thiết',
        'card_cta': 'Xem gói nâng cấp',
    },
    'winback_dormant': {
        'title': 'Chăm sóc lại Khách hàng Lâu chưa Tương tác (Win-back)',
        'utm': 'winback_dormant_2026',
        'category': 'promotional',
        'budget': 8_000_000.0,
        'desc': 'Kết nối lại các doanh nghiệp > 60 ngày chưa phát sinh đơn mới bằng gói kiểm tra hiệu năng hệ thống miễn phí.',
        'email_subject': 'Quà tặng Kiểm tra Sức khỏe Hệ thống miễn phí gửi {{ name | default:"Quý Đối tác" }}',
        'email_html': (
            '<p style="margin:0 0 12px;">Kính gửi <strong>{{ name | default:"Quý Đối tác" }}</strong>,</p>'
            '<p style="margin:0 0 16px;color:#334155;">Đã hơn 60 ngày kể từ lần đồng hành gần nhất. Đội ngũ kỹ sư DaiNam Tech trân trọng gửi tặng gói <strong>rà soát hiệu năng &amp; tư vấn tối ưu quy trình</strong> hoàn toàn miễn phí.</p>'
            '<p style="margin:0 0 6px;color:#1e293b;">&#10003;&nbsp; Đánh giá tốc độ xử lý &amp; an toàn dữ liệu theo Luật 91/2025.</p>'
            '<p style="margin:0 0 20px;color:#1e293b;">&#10003;&nbsp; Đề xuất lộ trình tự động hóa cắt giảm 30–40% thao tác lặp.</p>'
            '<div style="text-align:center;margin:18px 0 14px;"><a href="http://localhost:3000/contact.html" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);background-color:#1e40af;color:#ffffff;padding:12px 26px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13.5px;">Đặt lịch chuyên gia miễn phí &rarr;</a></div>'
            '<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{ unsubscribe_url }}" style="color:#475569;text-decoration:underline;">hủy đăng ký nhận tin</a> bất kỳ lúc nào.</p>'
        ),
        'tg_text': 'DaiNam Tech gửi tặng {{ name | default:"Quý Đối tác" }} gói rà soát hiệu năng hệ thống miễn phí:\n✓ Kiểm tra an toàn dữ liệu DLP\n✓ Tư vấn cắt giảm 30–40% thao tác thủ công',
        'card_header': 'Quà Tặng Tri Ân Doanh Nghiệp',
        'card_cta': 'Nhận tư vấn miễn phí',
    },
    'lead_nurture': {
        'title': 'Nuôi dưỡng Khách hàng Tiềm năng Mới từ Website & Social',
        'utm': 'lead_nurture_2026',
        'category': 'promotional',
        'budget': 6_000_000.0,
        'desc': 'Chuỗi nội dung giáo dục khách hàng tiềm năng mới: Case Study triển khai ERP + Bảng so sánh chi phí + Lịch Demo.',
        'email_subject': 'Hồ sơ năng lực & Case Study ERP thực tế gửi {{ name | default:"Quý Đối tác" }}',
        'email_html': (
            '<p style="margin:0 0 12px;">Chào <strong>{{ name | default:"Quý Đối tác" }}</strong>,</p>'
            '<p style="margin:0 0 16px;color:#334155;">Cảm ơn Quý khách đã quan tâm tới giải pháp phần mềm doanh nghiệp DaiNam Tech. Chúng tôi gửi kèm danh mục giải pháp và báo giá tham khảo mới nhất:</p>'
            '<p style="margin:0 0 6px;color:#1e293b;">&#10003;&nbsp; <strong>So sánh minh bạch:</strong> Chi phí &amp; thời gian hoàn vốn từng phân hệ.</p>'
            '<p style="margin:0 0 20px;color:#1e293b;">&#10003;&nbsp; <strong>Case Study B2B:</strong> Doanh nghiệp tăng 3.2x ROAS sau 30 ngày.</p>'
            '<div style="text-align:center;margin:18px 0 14px;"><a href="http://localhost:3000/products.html" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);background-color:#1e40af;color:#ffffff;padding:12px 26px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13.5px;">Khám phá danh mục giải pháp &rarr;</a></div>'
            '<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{ unsubscribe_url }}" style="color:#475569;text-decoration:underline;">hủy đăng ký nhận tin</a> bất kỳ lúc nào.</p>'
        ),
        'tg_text': 'Cảm ơn {{ name | default:"Quý Đối tác" }} đã kết nối với DaiNam Tech!\n✓ Danh mục giải pháp & báo giá tham khảo\n✓ Case Study thực tế tăng 3.2x ROAS',
        'card_header': 'Hồ Sơ Năng Lực DaiNam ERP',
        'card_cta': 'Khám phá giải pháp',
    },
}


class MktCampaign(models.Model):
    _name = 'mkt.campaign'
    _description = 'Chiến Dịch Marketing Hợp Nhất'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Tên chiến dịch', required=True, tracking=True)
    code = fields.Char(
        string='Mã chiến dịch',
        required=True,
        copy=False,
        index=True,
        default=lambda self: f'MKT-{fields.Date.context_today(self).strftime("%y%m%d")}-{secrets.token_hex(2).upper()}',
    )
    description = fields.Text(string='Mục tiêu & Ghi chú chiến dịch')

    # UTM chuẩn hóa
    utm_campaign = fields.Char(
        string='UTM Campaign',
        required=True,
        index=True,
        default=lambda self: f'utm_{fields.Date.context_today(self).strftime("%y%m%d")}_{secrets.token_hex(3)}',
    )
    utm_source = fields.Char(string='UTM Source mặc định', default='dainam_mkt_hub')
    utm_medium = fields.Char(string='UTM Medium mặc định', default='omnichannel')
    fallback_url = fields.Char(
        string='URL Fallback khi hết hạn (Chống 404)',
        default='http://localhost:3000/products.html',
        help='Khi chiến dịch kết thúc/hết hạn, link tracking cũ sẽ tự chuyển hướng về URL này để không bao giờ gặp lỗi 404.',
    )

    state = fields.Selection([
        ('draft', 'Bản nháp'),
        ('pending_approval', 'Chờ duyệt Ngân sách'),
        ('approved', 'Đã duyệt'),
        ('running', 'Đang chạy'),
        ('paused', 'Tạm dừng'),
        ('done', 'Hoàn thành'),
        ('cancelled', 'Đã hủy'),
    ], string='Trạng thái', default='draft', tracking=True, group_expand='_expand_states')

    start_date = fields.Datetime(string='Ngày bắt đầu', default=fields.Datetime.now, tracking=True)
    end_date = fields.Datetime(string='Ngày kết thúc', tracking=True)

    # Phân tách quyền & Liên kết Nhân sự / Văn bản / Sản phẩm
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, required=True)
    don_vi_id = fields.Many2one('don_vi', string='Phòng ban phụ trách (QLNS)', tracking=True)
    manager_id = fields.Many2one('nhan_vien', string='Trưởng chiến dịch (QLNS)', tracking=True)
    approver_id = fields.Many2one('nhan_vien', string='Người phê duyệt ngân sách', tracking=True)
    van_ban_di_id = fields.Many2one('van_ban_di', string='Tờ trình / Quyết định (QLVB)', readonly=True)
    product_ids = fields.Many2many('khach_hang.product', 'mkt_campaign_product_rel', 'campaign_id', 'product_id', string='Sản phẩm quảng bá')
    has_out_of_stock_product = fields.Boolean(string='Có sản phẩm hết hàng', compute='_compute_stock_guard')

    # Phân loại pháp lý & Đối tượng (Bao gồm / Loại trừ)
    campaign_category = fields.Selection([
        ('promotional', 'Quảng cáo / Ưu đãi / Sự kiện (Tuân thủ NĐ 91 & Fatigue Cap)'),
        ('transactional', 'Giao dịch / Gia hạn / Bảo trì (Miễn trừ DNC & Mỏi tin)'),
    ], string='Phân loại chiến dịch', default='promotional', required=True, tracking=True)
    segment_ids = fields.Many2many('mkt.segment', 'mkt_campaign_segment_rel', 'campaign_id', 'segment_id', string='Phân khúc mục tiêu (Bao gồm)')
    exclude_segment_ids = fields.Many2many(
        'mkt.segment', 'mkt_campaign_exclude_segment_rel', 'campaign_id', 'segment_id',
        string='Phân khúc loại trừ (Trừ ra)',
        help='Tất cả khách hàng / Lead nằm trong phân khúc này sẽ bị loại khỏi chiến dịch (VD: vừa mua tuần trước, đang khiếu nại).',
    )
    require_consent = fields.Boolean(
        string='Bắt buộc có Consent hợp lệ (Luật 91/2025)',
        default=True,
        help='Tắt chỉ khi gửi thông báo giao dịch/bảo trì không mang tính quảng cáo.',
    )
    audience_sanity_threshold = fields.Integer(
        string='Ngưỡng cảnh báo quy mô người nhận',
        default=5000,
        help='Nếu tổng người nhận vượt ngưỡng này hoặc chi phí dự kiến vượt ngân sách, hệ thống tự động khóa chờ duyệt 2 lớp.',
    )

    # A/B Testing Holdout & Chọn bản thắng cuộc
    ab_test_sample_pct = fields.Integer(
        string='Tỷ lệ gửi thử A/B trước (%)',
        default=100,
        help='100% = gửi toàn bộ tệp chia A/B ngay. Đặt 20% nếu muốn test thử 20% trước, sau đó bấm Chọn bản thắng cuộc để gửi 80% còn lại.',
    )
    ab_winner_variant = fields.Selection([
        ('none', 'Chưa chốt bản thắng'),
        ('A', 'Biến thể A thắng'),
        ('B', 'Biến thể B thắng'),
    ], string='Biến thể A/B thắng cuộc', default='none', tracking=True)

    # Ngân sách & Attribution
    budget = fields.Float(string='Ngân sách phê duyệt (VNĐ)', default=10_000_000.0, tracking=True)
    target_roas = fields.Float(string='ROAS mục tiêu (x)', default=3.0, tracking=True)
    min_learning_days = fields.Integer(
        string='Số ngày Learning Phase tối thiểu',
        default=3,
        help='Optimizer sẽ không đề xuất thay đổi ngân sách khi chiến dịch chưa chạy đủ số ngày này để tránh reset máy học Ads.',
    )
    ai_generated = fields.Boolean(string='Khởi tạo bởi AI Copilot', default=False, readonly=True)
    ai_brief_summary = fields.Text(string='Tóm tắt đề xuất AI & Lý do phân bổ', readonly=True)
    is_fb_ads = fields.Boolean(string='Chiến dịch Facebook Ads chủ lực', default=False, index=True)
    fb_objective = fields.Selection([
        ('lead_generation', 'Thu thập Khách tiềm năng (Lead Ads)'),
        ('conversions', 'Chuyển đổi Đơn hàng Website'),
        ('traffic', 'Kéo truy cập Website (:3000)'),
        ('engagement', 'Tương tác Bài viết Fanpage'),
        ('messages', 'Tin nhắn Tư vấn B2B'),
    ], string='Mục tiêu Facebook Ads', default='lead_generation')
    fb_bid_strategy = fields.Selection([
        ('lowest_cost', 'Chi phí thấp nhất (Tự động)'),
        ('cost_cap', 'Giới hạn CPA/CPL trần'),
        ('roas_goal', 'Mục tiêu ROAS tối thiểu'),
    ], string='Chiến lược giá thầu', default='lowest_cost')
    fb_adset_ids = fields.One2many('mkt.fb.adset', 'campaign_id', string='Nhóm Quảng cáo Facebook (Ad Sets)')
    media_spend = fields.Float(string='Chi phí truyền thông / Ads / Sự kiện (VNĐ)', default=0.0, tracking=True)
    estimated_cost = fields.Float(string='Chi phí ước tính tối đa (VNĐ)', compute='_compute_budget_and_audience', store=True)
    actual_cost = fields.Float(string='Chi phí thực tế đã chi (VNĐ)', compute='_compute_kpis')
    budget_exceeded = fields.Boolean(string='Vượt ngân sách', compute='_compute_budget_and_audience', store=True)
    attribution_model = fields.Selection([
        ('last_touch', 'Last-Touch (Chạm cuối — Khuyên dùng)'),
        ('first_touch', 'First-Touch (Chạm đầu)'),
        ('linear', 'Linear (Chia đều các điểm chạm)'),
    ], string='Mô hình quy kết doanh thu', default='last_touch', required=True)

    # Quan hệ con
    content_ids = fields.One2many('mkt.content', 'campaign_id', string='Nội dung đa kênh')
    flow_ids = fields.One2many('mkt.automation.flow', 'campaign_id', string='Luồng Automation')
    link_ids = fields.One2many('mkt.link.tracker', 'campaign_id', string='Link Tracking UTM')
    dispatch_ids = fields.One2many('mkt.dispatch.queue', 'campaign_id', string='Hàng đợi phát hành')
    task_ids = fields.One2many('task.management.task', 'mkt_campaign_id', string='Công việc triển khai (KPI)')

    # KPI tổng hợp
    audience_count = fields.Integer(string='Đối tượng mục tiêu (đã khử trùng)', compute='_compute_budget_and_audience', store=True)
    sent_count = fields.Integer(string='Đã gửi', compute='_compute_kpis')
    delivered_count = fields.Integer(string='Đã nhận', compute='_compute_kpis')
    open_count = fields.Integer(string='Đã mở (thật)', compute='_compute_kpis')
    click_count = fields.Integer(string='Đã click (thật)', compute='_compute_kpis')
    share_count = fields.Integer(string='Lượt share Card', compute='_compute_kpis')
    lead_count = fields.Integer(string='Lead sinh ra', compute='_compute_kpis')
    order_count = fields.Float(string='Đơn hàng quy kết', compute='_compute_kpis')
    attributed_revenue = fields.Float(string='Doanh thu quy kết (VNĐ)', compute='_compute_kpis')
    attributed_revenue_stored = fields.Float(string='Doanh thu quy kết (Lưu trữ Biểu đồ)', default=0.0)
    open_rate = fields.Float(string='Tỷ lệ mở (%)', compute='_compute_kpis')
    click_rate = fields.Float(string='CTR (%)', compute='_compute_kpis')
    roi_pct = fields.Float(string='ROI (%)', compute='_compute_kpis')
    dlq_open_count = fields.Integer(string='Job lỗi DLQ', compute='_compute_kpis')
    task_count = fields.Integer(string='Số công việc', compute='_compute_kpis')

    _code_unique = models.Constraint('UNIQUE(code)', 'Mã chiến dịch Marketing phải là duy nhất!')

    def _expand_states(self, states, domain):
        return ['draft', 'pending_approval', 'approved', 'running', 'paused', 'done']

    @api.constrains('start_date', 'end_date', 'budget', 'target_roas', 'min_learning_days')
    def _check_dates_and_budget(self):
        for rec in self:
            if rec.start_date and rec.end_date and rec.end_date < rec.start_date:
                raise ValidationError('Ngày kết thúc chiến dịch không thể trước ngày bắt đầu!')
            if rec.budget < 0:
                raise ValidationError('Ngân sách chiến dịch không thể âm!')
            if (rec.target_roas or 0.0) < 0:
                raise ValidationError('ROAS mục tiêu không thể âm!')
            if (rec.min_learning_days or 0) < 0:
                raise ValidationError('Số ngày Learning Phase tối thiểu không thể âm!')

    @api.depends('product_ids.stock_quantity')
    def _compute_stock_guard(self):
        for rec in self:
            rec.has_out_of_stock_product = any((p.stock_quantity or 0) <= 0 for p in rec.product_ids)

    def _collect_excluded_identities(self):
        """Thu thập tập ID / Email / SĐT / Telegram Chat ID thuộc các phân khúc loại trừ."""
        self.ensure_one()
        excl_cust_ids, excl_lead_ids, excl_addrs = set(), set(), set()
        for seg in self.exclude_segment_ids:
            try:
                items = seg.get_matched_records()
            except Exception:
                items = []
            for it in items:
                if it.get('customer_id'):
                    excl_cust_ids.add(it['customer_id'])
                if it.get('lead_id'):
                    excl_lead_ids.add(it['lead_id'])
                for field_k in ('email', 'phone', 'telegram_chat_id'):
                    v = (it.get(field_k) or '').strip().lower()
                    if v:
                        excl_addrs.add(v)
        return excl_cust_ids, excl_lead_ids, excl_addrs

    def _collect_deduped_audience(self, channel_type=None):
        """Gộp toàn bộ phân khúc mục tiêu, trừ sạch Phân khúc loại trừ và khử trùng theo (channel_type, normalized_address)."""
        self.ensure_one()
        excl_cust_ids, excl_lead_ids, excl_addrs = self._collect_excluded_identities()
        seen = {}
        for seg in self.segment_ids:
            for item in seg.get_matched_records():
                if item.get('customer_id') and item['customer_id'] in excl_cust_ids:
                    continue
                if item.get('lead_id') and item['lead_id'] in excl_lead_ids:
                    continue
                if channel_type == 'email':
                    addr = item['email']
                elif channel_type in ('sms', 'zalo_zns'):
                    addr = item['phone']
                elif channel_type == 'telegram':
                    addr = item.get('telegram_chat_id') or ''
                elif channel_type in ('in_app', 'web_push'):
                    if not item.get('customer_id'):
                        continue
                    addr = f'{channel_type}:cust_{item["customer_id"]}'
                elif channel_type == 'webhook':
                    addr = 'webhook:broadcast'
                else:
                    addr = item['email'] or item['phone']
                if not addr:
                    continue
                if addr.strip().lower() in excl_addrs:
                    continue
                if (item.get('email') and item['email'].lower() in excl_addrs) or (item.get('phone') and item['phone'].lower() in excl_addrs):
                    continue
                key = (channel_type or 'any', addr)
                if key not in seen:
                    seen[key] = {**item, 'address': addr}
        return list(seen.values())

    @api.depends(
        'segment_ids', 'segment_ids.domain_filter', 'segment_ids.preset_rule',
        'segment_ids.static_customer_ids', 'segment_ids.static_lead_ids',
        'exclude_segment_ids', 'exclude_segment_ids.preset_rule',
        'content_ids.sms_estimated_unit_cost', 'content_ids.channel_type',
        'content_ids.state', 'content_ids.channel_account_id.unit_cost', 'budget',
    )
    def _compute_budget_and_audience(self):
        for rec in self:
            all_unique = rec._collect_deduped_audience()
            rec.audience_count = len(all_unique)
            est = 0.0
            for content in rec.content_ids.filtered(lambda c: c.state != 'archived'):
                if content.channel_type in ('sms', 'zalo_zns'):
                    phones = rec._collect_deduped_audience(content.channel_type)
                    unit = content.sms_estimated_unit_cost or (content.channel_account_id.unit_cost if content.channel_account_id else 550.0)
                    est += len(phones) * unit
                elif content.channel_type == 'email':
                    emails = rec._collect_deduped_audience('email')
                    unit = content.channel_account_id.unit_cost if content.channel_account_id else 15.0
                    est += len(emails) * unit
            rec.estimated_cost = round(est, 2)
            rec.budget_exceeded = bool(rec.budget > 0 and rec.estimated_cost > rec.budget)

    def _compute_kpis(self):
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        Event = self.env['mkt.tracking.event'].sudo()
        CardInst = self.env['mkt.card.instance'].sudo()
        Lead = self.env['khach_hang.potential_customer'].sudo()
        Dlq = self.env['mkt.dlq'].sudo()
        Task = self.env['task.management.task'].sudo()

        # Tính Attribution 1 lần theo từng mô hình dùng bởi các record hiện tại
        rev_cache = {}
        for rec in self:
            model_key = rec.attribution_model or 'last_touch'
            if model_key not in rev_cache:
                rev_cache[model_key] = compute_attributed_revenues(self.env, attribution_model=model_key)

            dispatches = Dispatch.search([('campaign_id', '=', rec.id)])
            sent_states = ('sent', 'delivered', 'fallback_success', 'opened', 'clicked', 'replied')
            sent_d = dispatches.filtered(lambda d: d.state in sent_states)
            deliv_d = dispatches.filtered(lambda d: d.state in ('delivered', 'fallback_success', 'opened', 'clicked', 'replied'))

            rec.sent_count = len(sent_d)
            rec.delivered_count = len(deliv_d)
            rec.actual_cost = (rec.media_spend or 0.0) + sum(dispatches.mapped('actual_cost'))

            # Tính Unique Open & Unique Click theo dispatch_id để tỷ lệ không bao giờ vượt 100%
            open_evs = Event.search([
                ('campaign_id', '=', rec.id),
                ('event_type', '=', 'open'),
                ('is_suspected_bot', '=', False),
            ])
            click_evs = Event.search([
                ('campaign_id', '=', rec.id),
                ('event_type', '=', 'click'),
                ('is_suspected_bot', '=', False),
            ])
            uniq_open_dispatches = {ev.dispatch_id.id for ev in open_evs if ev.dispatch_id}
            anon_opens = len([ev for ev in open_evs if not ev.dispatch_id])
            uniq_click_dispatches = {ev.dispatch_id.id for ev in click_evs if ev.dispatch_id}
            anon_clicks = len([ev for ev in click_evs if not ev.dispatch_id])
            rec.open_count = len(uniq_open_dispatches) + anon_opens
            rec.click_count = len(uniq_click_dispatches) + anon_clicks
            rec.share_count = sum(CardInst.search([('campaign_id', '=', rec.id)]).mapped('share_count'))
            rec.lead_count = Lead.search_count([('mkt_campaign_id', '=', rec.id)])

            attr = rev_cache[model_key].get(rec.id, {'revenue': 0.0, 'order_count': 0.0})
            rec.attributed_revenue = attr['revenue']
            rec.order_count = round(attr['order_count'], 2)

            denom = max(rec.delivered_count, rec.sent_count, 1)
            rec.open_rate = min(100.0, round((rec.open_count / denom) * 100.0, 1)) if rec.sent_count else 0.0
            rec.click_rate = min(100.0, round((rec.click_count / denom) * 100.0, 1)) if rec.sent_count else 0.0
            cost_base = rec.actual_cost if rec.actual_cost > 0 else rec.estimated_cost
            rec.roi_pct = round(((rec.attributed_revenue - cost_base) / cost_base) * 100.0, 1) if cost_base > 0 else 0.0
            rec.dlq_open_count = Dlq.search_count([('campaign_id', '=', rec.id), ('state', '=', 'open')])
            rec.task_count = Task.search_count([('mkt_campaign_id', '=', rec.id)])

    @api.model
    def sync_stored_attributed_revenues(self):
        """Đồng bộ doanh thu quy kết vào cột lưu trữ (phục vụ Biểu đồ Graph View & Báo cáo SQL)."""
        camps = self.sudo().search([])
        if not camps:
            return
        rev_map = compute_attributed_revenues(self.env, attribution_model='last_touch')
        for c in camps:
            val = float(rev_map.get(c.id, {}).get('revenue', 0.0))
            if abs((c.attributed_revenue_stored or 0.0) - val) > 0.01:
                c.write({'attributed_revenue_stored': val})

    def _create_approval_van_ban_di(self):
        """Tự động sinh văn bản tờ trình / quyết định triển khai chiến dịch sang QLVB (van_ban_di)."""
        if 'van_ban_di' not in self.env:
            return
        VBD = self.env['van_ban_di'].sudo()
        for rec in self:
            if rec.van_ban_di_id:
                continue
            vals = {
                'so_van_ban_di': f'MKT-{rec.id}',
                'so_hieu_van_ban': f'QĐ-MKT/{rec.code}',
                'ten_van_ban': f'Quyết định phê duyệt chiến dịch Marketing: {rec.name}',
                'noi_nhan': rec.don_vi_id.ten_don_vi if rec.don_vi_id else 'Ban Giám Đốc & Phòng Marketing',
                'ngay_ban_hanh': fields.Date.context_today(rec),
                'nguoi_xu_ly_id': rec.manager_id.id if rec.manager_id else False,
                'trich_yeu': (
                    f'Phê duyệt triển khai chiến dịch {rec.code} ({rec.name}). '
                    f'Ngân sách: {rec.budget:,.0f} VNĐ | Chi phí ước tính: {rec.estimated_cost:,.0f} VNĐ | '
                    f'UTM: {rec.utm_campaign}.'
                ),
                'trang_thai': 'da_duyet',
                'mkt_campaign_id': rec.id,
            }
            loai = self.env['loai_van_ban'].sudo().search([], limit=1)
            if loai:
                vals['loai_van_ban_id'] = loai.id
            doc = VBD.create(vals)
            rec.van_ban_di_id = doc.id

    def action_submit_or_launch(self):
        """
        Kiểm tra Audience Sanity Check & Budget Guardrail trước khi chạy:
        - Nếu chi phí ước tính > ngân sách HOẶC quy mô vượt ngưỡng sanity -> khóa về `pending_approval`.
        - Nếu có nội dung AI chưa được duyệt (draft) -> chặn nhắc Human-in-the-loop.
        - Nếu sản phẩm quảng bá hết tồn kho -> cảnh báo chặn.
        """
        for rec in self:
            if rec.has_out_of_stock_product:
                raise UserError(
                    'Cảnh báo tồn kho: Chiến dịch đang gắn sản phẩm đã hết hàng (tồn kho = 0). '
                    'Vui lòng bổ sung tồn kho hoặc gỡ sản phẩm trước khi phát hành!'
                )
            unapproved_ai = rec.content_ids.filtered(lambda c: c.ai_generated and c.state != 'approved')
            if unapproved_ai:
                raise UserError(
                    f'Kiểm soát AI (Human-in-the-loop): Có {len(unapproved_ai)} nội dung do AI tạo '
                    f'vẫn ở trạng thái nháp/chờ duyệt. Vui lòng kiểm tra và bấm "Duyệt nội dung" trước khi chạy!'
                )
            if (rec.budget > 0 and rec.estimated_cost > rec.budget) or (rec.audience_count > rec.audience_sanity_threshold):
                rec.write({'state': 'pending_approval'})
                rec.message_post(
                    body=Markup(
                        '<b>Kiểm soát ngân sách kích hoạt:</b> Chi phí ước tính (%s ₫) '
                        'vượt ngân sách (%s ₫) hoặc vượt ngưỡng %s người nhận. '
                        'Đã chuyển sang trạng thái <b>Chờ duyệt 2 lớp</b>.'
                    ) % (f'{rec.estimated_cost:,.0f}', f'{rec.budget:,.0f}', f'{rec.audience_sanity_threshold:,}')
                )
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Kích hoạt chốt chặn ngân sách',
                        'message': 'Chi phí ước tính vượt ngân sách hoặc quy mô đối tượng quá lớn — đã chuyển sang Chờ duyệt 2 lớp.',
                        'type': 'warning',
                        'sticky': False,
                        'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
                    },
                }
            rec._create_approval_van_ban_di()
            rec.write({'state': 'running'})
            rec.message_post(body=Markup('Chiến dịch đã vượt qua kiểm soát ngân sách và chuyển sang trạng thái <b>Đang chạy</b>.'))
        return True

    def action_approve_budget(self):
        """Phê duyệt 2 lớp cho chiến dịch vượt ngân sách & tự động sinh văn bản đi QLVB."""
        if not self.env.user.has_group('unified_marketing_hub.group_marketing_manager') and not self.env.user.has_group('base.group_system'):
            raise UserError('Chỉ Quản lý Marketing hoặc Quản trị viên mới có quyền phê duyệt chiến dịch vượt ngân sách!')
        for rec in self:
            rec._create_approval_van_ban_di()
            rec.write({'state': 'approved'})
            rec.message_post(body=Markup('<b>%s</b> đã phê duyệt ngân sách chiến dịch và lưu quyết định sang Quản lý Văn bản.') % self.env.user.name)
        return True

    def action_start_running(self):
        for rec in self:
            if rec.state == 'pending_approval':
                raise UserError('Chiến dịch đang bị khóa chờ duyệt ngân sách. Cần phê duyệt trước khi chạy!')
            if rec.has_out_of_stock_product:
                raise UserError('Chiến dịch đang gắn sản phẩm đã hết hàng (tồn kho = 0). Vui lòng kiểm tra kho trước khi chạy!')
            unapproved_ai = rec.content_ids.filtered(lambda c: c.ai_generated and c.state != 'approved')
            if unapproved_ai:
                raise UserError('Có nội dung do AI tạo chưa được kiểm duyệt. Vui lòng duyệt trước khi chạy!')
            rec._create_approval_van_ban_di()
            rec.write({'state': 'running'})
        return True

    def action_pause(self):
        self.write({'state': 'paused'})
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        for rec in self:
            queued_cnt = Dispatch.search_count([('campaign_id', '=', rec.id), ('state', '=', 'queued')])
            if queued_cnt:
                rec.message_post(
                    body=Markup('Chiến dịch đã <b>Tạm dừng</b> — tự động đóng băng <b>%s</b> tin đang chờ trong hàng đợi.') % queued_cnt
                )
        return True

    def action_done(self):
        self.write({'state': 'done', 'end_date': fields.Datetime.now()})
        return True

    def action_cancel(self):
        """Kill Switch khẩn cấp: hủy chiến dịch + dừng sạch mọi tin chưa gửi & tạm dừng luồng Automation con."""
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        for rec in self:
            pending = Dispatch.search([
                ('campaign_id', '=', rec.id),
                ('state', 'in', ('queued', 'stale_pending_review')),
            ])
            if pending:
                pending.write({
                    'state': 'skipped_compliance',
                    'lease_until': False,
                    'last_error': f'Kill Switch: Chiến dịch {rec.code} đã bị hủy khẩn cấp bởi {self.env.user.name}.',
                })
            running_flows = rec.flow_ids.filtered(lambda f: f.state == 'running')
            if running_flows:
                running_flows.action_pause_flow()
            rec.write({'state': 'cancelled'})
            rec.message_post(
                body=Markup(
                    '<b>Dừng khẩn cấp (Kill Switch):</b> Đã hủy chiến dịch, thu hồi <b>%s</b> tin chưa gửi và tạm dừng <b>%s</b> kịch bản tự động.'
                ) % (len(pending), len(running_flows))
            )
        return True

    @api.model
    def _cron_auto_complete_expired_campaigns(self):
        """Tự động khép các chiến dịch đã quá end_date để kích hoạt Fallback URL chống 404."""
        now = fields.Datetime.now()
        expired = self.sudo().search([
            ('state', '=', 'running'),
            ('end_date', '!=', False),
            ('end_date', '<', now),
        ])
        if expired:
            expired.write({'state': 'done'})
            for rec in expired:
                rec.message_post(body=Markup('Chiến dịch đã tự động chuyển sang <b>Hoàn thành</b> do đến thời điểm kết thúc (Fallback URL đã kích hoạt).'))
        return len(expired)

    def copy(self, default=None):
        """Nhân bản chiến dịch an toàn: tự sinh Mã & UTM mới, sao chép mẫu nội dung về bản nháp để không đụng doanh thu cũ."""
        self.ensure_one()
        default = dict(default or {})
        suffix = secrets.token_hex(2).upper()
        default.setdefault('name', f'{self.name} (Bản sao)')
        default.setdefault('code', f'MKT-{fields.Date.context_today(self).strftime("%y%m%d")}-{suffix}')
        default.setdefault('utm_campaign', f'{self.utm_campaign}_{suffix.lower()}')
        default.setdefault('state', 'draft')
        default.setdefault('ab_winner_variant', 'none')
        default.setdefault('van_ban_di_id', False)
        default.setdefault('attributed_revenue_stored', 0.0)
        new_camp = super().copy(default)
        for ct in self.content_ids.filtered(lambda c: c.state != 'archived'):
            ct.copy({
                'campaign_id': new_camp.id,
                'state': 'draft',
                'ai_generated': False,
            })
        return new_camp

    @api.model
    def create_from_blueprint(self, blueprint_key, manager_id=False):
        """Khởi tạo nhanh 1 chiến dịch B2B IT hoàn chỉnh (Chiến dịch + 3 nội dung mẫu + Thẻ VIP + Công việc KPI)."""
        bp = B2B_CAMPAIGN_BLUEPRINTS.get(blueprint_key)
        if not bp:
            raise UserError(f'Không tìm thấy mẫu kịch bản "{blueprint_key}".')
        suffix = secrets.token_hex(2).upper()
        Ch = self.env['mkt.channel.account'].sudo()
        ch_email = Ch.search([('channel_type', '=', 'email'), ('active', '=', True)], limit=1)
        ch_tg = Ch.search([('channel_type', '=', 'telegram'), ('active', '=', True)], limit=1)
        ch_inapp = Ch.search([('channel_type', '=', 'in_app'), ('active', '=', True)], limit=1)
        Seg = self.env['mkt.segment'].sudo()
        default_seg = Seg.search([], limit=1)

        camp = self.create({
            'name': bp['title'],
            'code': f'MKT-{fields.Date.context_today(self).strftime("%y%m%d")}-{suffix}',
            'utm_campaign': f'{bp["utm"]}_{suffix.lower()}',
            'campaign_category': bp['category'],
            'require_consent': bp['category'] == 'promotional',
            'budget': bp['budget'],
            'description': bp['desc'],
            'manager_id': manager_id or False,
            'segment_ids': [(6, 0, default_seg.ids)] if default_seg else [],
            'state': 'draft',
        })
        Content = self.env['mkt.content'].sudo()
        Content.create({
            'name': f'Email — {bp["title"]}',
            'campaign_id': camp.id,
            'channel_type': 'email',
            'channel_account_id': ch_email.id if ch_email else False,
            'subject': bp['email_subject'],
            'body_html': bp['email_html'],
            'state': 'draft',
        })
        Content.create({
            'name': f'Telegram — {bp["title"]}',
            'campaign_id': camp.id,
            'channel_type': 'telegram',
            'channel_account_id': ch_tg.id if ch_tg else False,
            'subject': bp['title'],
            'body_text': bp['tg_text'],
            'state': 'draft',
        })
        Content.create({
            'name': f'In-App Portal — {bp["title"]}',
            'campaign_id': camp.id,
            'channel_type': 'in_app',
            'channel_account_id': ch_inapp.id if ch_inapp else False,
            'subject': bp['title'],
            'body_text': bp['desc'],
            'state': 'draft',
        })
        self.env['mkt.card.config'].sudo().create({
            'name': f'Thẻ VIP — {camp.code}',
            'campaign_id': camp.id,
            'layout_theme': 'nordic_slate',
            'header_template': bp['card_header'],
            'subheader_template': bp['desc'][:140],
            'cta_label': bp['card_cta'],
        })
        camp.action_generate_campaign_tasks()
        return camp

    @api.model
    def create_from_ai_brief(
        self,
        brief_text,
        goal='lead_gen',
        budget=10_000_000.0,
        target_roas=3.0,
        product_ids=None,
        channels=None,
        manager_id=False,
    ):
        """Khởi tạo chiến dịch nháp hoàn chỉnh từ mô tả ngắn bằng AI Copilot (tuân thủ ai_governance)."""
        from odoo.exceptions import AccessError
        user = self.env.user
        if not (
            user.has_group('base.group_system')
            or user.has_group('unified_marketing_hub.group_marketing_manager')
            or user.has_group('unified_marketing_hub.group_marketing_user')
        ):
            raise AccessError('Bạn không có quyền tạo chiến dịch Marketing bằng AI Copilot.')
        from ..services.ai_marketing import generate_campaign_plan_from_brief
        return generate_campaign_plan_from_brief(
            self.env,
            brief_text=brief_text,
            goal=goal,
            budget=budget,
            target_roas=target_roas,
            product_ids=product_ids,
            channels=channels,
            manager_id=manager_id,
        )

    def get_ab_performance(self):
        """So sánh hiệu quả Biến thể A vs Biến thể B theo số liệu gửi thật (đã lọc Bot)."""
        self.ensure_one()
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        sent_states = ('sent', 'delivered', 'fallback_success', 'opened', 'clicked', 'replied')
        out = {}
        for var in ('A', 'B'):
            jobs = Dispatch.search([('campaign_id', '=', self.id), ('ab_variant', '=', var)])
            sent_j = jobs.filtered(lambda j: j.state in sent_states)
            opened_j = jobs.filtered(lambda j: j.state in ('opened', 'clicked', 'replied'))
            clicked_j = jobs.filtered(lambda j: j.state in ('clicked', 'replied'))
            denom = max(len(sent_j), 1)
            out[var] = {
                'total': len(jobs),
                'sent': len(sent_j),
                'opened': len(opened_j),
                'clicked': len(clicked_j),
                'open_rate': round((len(opened_j) / denom) * 100.0, 1) if sent_j else 0.0,
                'click_rate': round((len(clicked_j) / denom) * 100.0, 1) if sent_j else 0.0,
            }
        recommended = 'none'
        if out['A']['sent'] > 0 or out['B']['sent'] > 0:
            if (out['A']['click_rate'], out['A']['open_rate']) >= (out['B']['click_rate'], out['B']['open_rate']):
                recommended = 'A'
            else:
                recommended = 'B'
        return {
            'A': out['A'],
            'B': out['B'],
            'recommended_winner': recommended,
            'selected_winner': self.ab_winner_variant or 'none',
            'test_sample_pct': self.ab_test_sample_pct or 100,
        }

    def action_pick_ab_winner(self, winner_variant=None):
        """Chọn biến thể A/B thắng cuộc và tự động đẩy phần tệp Holdout còn lại bằng biến thể thắng."""
        self.ensure_one()
        perf = self.get_ab_performance()
        chosen = winner_variant if winner_variant in ('A', 'B') else perf['recommended_winner']
        if chosen not in ('A', 'B'):
            raise UserError('Chưa đủ dữ liệu A/B để xác định biến thể thắng cuộc.')
        self.write({'ab_winner_variant': chosen})
        created = self.action_enqueue_broadcast(ab_winner_override=chosen)
        self.message_post(
            body=Markup('<b>Chốt A/B Testing:</b> Chọn <b>Biến thể %s</b> thắng cuộc và đẩy thêm <b>%s</b> tin cho tệp Holdout còn lại.') % (chosen, len(created))
        )
        return created

    def action_pick_ab_winner_ui(self):
        created = self.action_pick_ab_winner()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': f'Đã chốt Biến thể {self.ab_winner_variant} thắng cuộc',
                'message': f'Đã đẩy {len(created)} tin cho nhóm khách hàng Holdout còn lại.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def get_preflight_report(self):
        """
        Bảng kiểm Pre-Flight toàn diện trước khi phát sóng (dành cho Chuyên viên Marketing IT):
        - Phân rã tệp khách hàng thật: Tổng khớp -> Loại trừ -> DNC/Opt-out -> Tắt kênh -> Thiếu Consent -> Mỏi tin -> Gửi được thật.
        - Kiểm tra chất lượng nội dung: biến {{ }} gõ sai, link rỗng, Email > 102KB, SMS UCS-2, nội dung AI chưa duyệt.
        - Kiểm tra vận hành: tồn kho, số dư ví SMS/ZNS, kênh ngắt mạch Circuit Breaker, trùng tệp > 30% trong 48h.
        """
        self.ensure_one()
        blockers = []
        warnings = []
        Customer = self.env['khach_hang.customer'].sudo()

        if self.has_out_of_stock_product:
            blockers.append('Có sản phẩm quảng bá đã hết hàng trong kho (SL = 0).')
        if not self.segment_ids:
            blockers.append('Chưa chọn phân khúc khách hàng mục tiêu nào.')

        unapproved_ai = self.content_ids.filtered(lambda c: c.ai_generated and c.state != 'approved')
        if unapproved_ai:
            blockers.append(f'Có {len(unapproved_ai)} nội dung AI chưa được con người kiểm duyệt.')

        supported_ch = ('email', 'sms', 'zalo_zns', 'telegram', 'web_push', 'in_app', 'webhook')
        active_contents = self.content_ids.filtered(lambda c: c.channel_type in supported_ch and c.state != 'archived')
        if not active_contents:
            blockers.append('Chưa có mẫu nội dung nào sẵn sàng phát hành trong chiến dịch.')

        # Kiểm tra biến sai, link rỗng, kênh lỗi & ví
        wallet_needed = {}
        seen_non_ab_ch = {}
        for ct in active_contents:
            if ct.ab_variant == 'none':
                seen_non_ab_ch[ct.channel_type] = seen_non_ab_ch.get(ct.channel_type, 0) + 1
            raw_text = (ct.subject or '') + '\n' + (ct.body_html if ct.channel_type == 'email' else (ct.body_text or ''))
            bad_vars = find_invalid_template_vars(raw_text)
            if bad_vars:
                blockers.append(f'Mẫu "{ct.name}" chứa biến cá nhân hóa không tồn tại: {", ".join("{{ " + v + " }}" for v in bad_vars)}.')
            if ct.channel_type == 'email':
                for lnk_err in find_broken_links_in_html(ct.body_html):
                    warnings.append(f'Mẫu "{ct.name}": {lnk_err}')
                if ct.email_clipping_risk:
                    warnings.append(f'Mẫu "{ct.name}" nặng {ct.html_size_kb} KB (>102 KB — Gmail có thể cắt mất nút Hủy đăng ký).')
            if ct.channel_type in ('sms', 'zalo_zns') and ct.sms_encoding == 'UCS-2':
                warnings.append(f'Mẫu "{ct.name}" dùng mã Unicode UCS-2 ({ct.sms_segment_count} tin/khách — chi phí cao gấp ~2.2 lần).')
            if ct.channel_account_id and ct.channel_account_id.circuit_state == 'open':
                blockers.append(f'Tài khoản kênh "{ct.channel_account_id.name}" đang ngắt mạch Circuit Breaker (OPEN).')
            if ct.channel_account_id and ct.channel_type in ('sms', 'zalo_zns'):
                wallet_needed[ct.channel_account_id] = wallet_needed.get(ct.channel_account_id, 0.0) + (ct.sms_estimated_unit_cost or 550.0)

        for ch_k, cnt in seen_non_ab_ch.items():
            if cnt > 1:
                warnings.append(f'Kênh {ch_k.upper()} có {cnt} mẫu không gắn A/B — hệ thống chỉ dùng mẫu đầu tiên.')

        # Phân rã đối tượng theo từng kênh
        raw_total = sum(len(s.get_matched_records()) for s in self.segment_ids)
        excl_cust_ids, excl_lead_ids, excl_addrs = self._collect_excluded_identities()
        excluded_count = len(excl_cust_ids) + len(excl_lead_ids)

        channel_breakdown = []
        total_reachable = 0
        total_real_cost = 0.0
        primary_emails_phones = set()
        now = datetime.utcnow()

        for ch_type in dict.fromkeys(active_contents.mapped('channel_type')):
            aud = self._collect_deduped_audience(ch_type)
            ch_content = active_contents.filtered(lambda c: c.channel_type == ch_type)[:1]
            unit_cost = (
                ch_content.sms_estimated_unit_cost if ch_type in ('sms', 'zalo_zns')
                else (ch_content.channel_account_id.unit_cost if ch_content.channel_account_id else (15.0 if ch_type == 'email' else 0.0))
            )
            stats = {'channel': ch_type, 'deduped': len(aud), 'reachable': 0, 'suppressed': 0, 'channel_disabled': 0, 'no_consent': 0, 'fatigue': 0, 'cost': 0.0}
            for person in aud:
                primary_emails_phones.add(person['address'])
                cust_rec = Customer.browse(person['customer_id']) if person.get('customer_id') else None
                ok, reason_code, _ = check_recipient_compliance(
                    self.env, person['address'], ch_type,
                    require_consent=self.require_consent,
                    now_utc=now,
                    customer=cust_rec,
                    campaign_category=self.campaign_category or 'promotional',
                    check_fatigue=True,
                )
                if ok:
                    stats['reachable'] += 1
                    stats['cost'] += unit_cost
                elif reason_code == 'suppressed':
                    stats['suppressed'] += 1
                elif reason_code == 'channel_disabled':
                    stats['channel_disabled'] += 1
                elif reason_code == 'no_consent':
                    stats['no_consent'] += 1
                else:
                    stats['fatigue'] += 1
            stats['cost'] = round(stats['cost'], 0)
            total_reachable += stats['reachable']
            total_real_cost += stats['cost']
            channel_breakdown.append(stats)

            if ch_content.channel_account_id and ch_type in ('sms', 'zalo_zns'):
                if ch_content.channel_account_id.wallet_balance < stats['cost']:
                    blockers.append(
                        f'Số dư ví {ch_content.channel_account_id.name} ({ch_content.channel_account_id.wallet_balance:,.0f} ₫) '
                        f'không đủ cho chi phí thực kiến ({stats["cost"]:,.0f} ₫).'
                    )

        if self.budget > 0 and total_real_cost > self.budget:
            warnings.append(f'Chi phí dự kiến ({total_real_cost:,.0f} ₫) vượt ngân sách ({self.budget:,.0f} ₫) — sẽ cần phê duyệt 2 lớp.')

        # Cảnh báo trùng tệp (Audience Overlap > 30% trong 48h với chiến dịch quảng cáo khác)
        overlap_pct = 0.0
        if self.campaign_category == 'promotional' and primary_emails_phones:
            cutoff_48h = now - timedelta(hours=48)
            other_jobs = self.env['mkt.dispatch.queue'].sudo().search([
                ('campaign_id', '!=', self.id),
                ('campaign_id.campaign_category', '=', 'promotional'),
                ('normalized_address', 'in', list(primary_emails_phones)),
                ('create_date', '>=', cutoff_48h),
            ])
            overlapped = len({j.normalized_address for j in other_jobs})
            overlap_pct = round((overlapped / max(len(primary_emails_phones), 1)) * 100.0, 1)
            if overlap_pct >= 30.0:
                warnings.append(
                    f'Cảnh báo trùng lịch: {overlap_pct}% khách trong tệp ({overlapped}/{len(primary_emails_phones)}) '
                    f'vừa nhận chiến dịch quảng cáo khác trong 48 giờ qua.'
                )

        if total_reachable == 0 and not blockers:
            warnings.append('Không có khách hàng nào đủ điều kiện nhận tin thực tế (do thiếu Consent, bị loại trừ hoặc vượt ngưỡng mỏi tin).')

        return {
            'ok': len(blockers) == 0,
            'campaign_id': self.id,
            'campaign_name': self.name,
            'category': self.campaign_category,
            'raw_total': raw_total,
            'excluded_count': excluded_count,
            'total_reachable': total_reachable,
            'total_real_cost': round(total_real_cost, 0),
            'overlap_pct': overlap_pct,
            'blockers': blockers,
            'warnings': warnings,
            'channels': channel_breakdown,
        }

    def action_run_preflight_ui(self):
        self.ensure_one()
        rep = self.get_preflight_report()
        if rep['blockers']:
            msg = f'PHÁT HIỆN {len(rep["blockers"])} LỖI CHẶN: ' + ' | '.join(rep['blockers'][:2])
            ntype = 'danger'
        elif rep['warnings']:
            msg = f'Dự kiến gửi thật {rep["total_reachable"]} tin ({rep["total_real_cost"]:,.0f} ₫). Lưu ý: ' + ' | '.join(rep['warnings'][:2])
            ntype = 'warning'
        else:
            msg = f'Đạt chuẩn Pre-Flight! Sẵn sàng gửi thật {rep["total_reachable"]} tin (Chi phí thực: {rep["total_real_cost"]:,.0f} ₫).'
            ntype = 'success'
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': 'Kết quả Kiểm tra Pre-Flight', 'message': msg, 'type': ntype, 'sticky': False},
        }

    def action_enqueue_broadcast(self, scheduled_dt=None, ab_winner_override=None):
        """
        Đẩy toàn bộ nội dung đa kênh vào Outbox:
        - Hỗ trợ lịch phát sóng tương lai (`start_date`), Phân khúc loại trừ, Phân loại Promotional/Transactional.
        - Hỗ trợ A/B Testing + Holdout (`ab_test_sample_pct` < 100%) và Chọn bản thắng cuộc (`ab_winner_override`).
        - Khử trùng liên nguồn, tự động bọc Auto-UTM Link Rewriting & kiểm tra 5 kênh/Giờ yên lặng cá nhân/Weekly Fatigue Cap.
        """
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        CardInst = self.env['mkt.card.instance'].sudo()
        Customer = self.env['khach_hang.customer'].sudo()
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
        portal_url = self.env['ir.config_parameter'].sudo().get_str('mkt.web_portal_url', 'http://localhost:3000').rstrip('/')
        created = Dispatch.browse()
        now_dt = fields.Datetime.now()
        supported_ch = ('email', 'sms', 'zalo_zns', 'telegram', 'web_push', 'in_app', 'webhook')

        for rec in self:
            if rec.state == 'pending_approval':
                raise UserError('Chiến dịch đang ở trạng thái Chờ duyệt Ngân sách — không thể đưa vào hàng đợi gửi!')
            if rec.state in ('paused', 'done', 'cancelled'):
                raise UserError(f'Chiến dịch đang ở trạng thái "{rec.state}" — hãy kích hoạt lại trước khi gửi hàng loạt!')
            if rec.has_out_of_stock_product:
                raise UserError('Chiến dịch đang gắn sản phẩm đã hết hàng — không thể đẩy tin quảng bá!')
            if rec.state == 'draft' and rec.budget > 0 and rec.estimated_cost > rec.budget:
                rec.write({'state': 'pending_approval'})
                raise UserError('Chi phí ước tính vượt ngân sách phê duyệt — chiến dịch đã tự động khóa sang Chờ duyệt 2 lớp!')

            # Tôn trọng lịch phát sóng tương lai (`start_date`) nếu người dùng đặt lịch trước
            base_sched = scheduled_dt or (rec.start_date if (rec.start_date and rec.start_date > now_dt) else now_dt)
            camp_cat = rec.campaign_category or 'promotional'

            contents = rec.content_ids.filtered(lambda c: c.channel_type in supported_ch and c.state in ('approved', 'review', 'draft'))
            for ct in contents:
                if ct.ai_generated and ct.state != 'approved':
                    raise UserError(f'Nội dung AI "{ct.name}" chưa được con người duyệt — không thể đưa vào hàng đợi!')
                if ct.channel_type == 'zalo_zns':
                    zns_errs = validate_zns_template(ct.zns_template_id, ct.zns_template_approved, ct.zns_param_schema_json)
                    if zns_errs:
                        raise UserError(f'Mẫu Zalo ZNS "{ct.name}" chưa đạt điều kiện duyệt:\n' + '\n'.join(zns_errs))

            by_channel = {}
            for ct in contents:
                by_channel.setdefault(ct.channel_type, []).append(ct)

            card_cfg = self.env['mkt.card.config'].sudo().search([('campaign_id', '=', rec.id)], limit=1)
            sample_pct = max(1, min(100, int(rec.ab_test_sample_pct or 100)))
            winner_var = ab_winner_override or (rec.ab_winner_variant if rec.ab_winner_variant in ('A', 'B') else None)

            for ch_type, ch_contents in by_channel.items():
                variant_a = next((c for c in ch_contents if c.ab_variant == 'A'), None)
                variant_b = next((c for c in ch_contents if c.ab_variant == 'B'), None)
                use_ab = bool(variant_a and variant_b)
                split_a = max(1, min(99, int(variant_a.ab_split_pct or 50))) if use_ab else 100

                audience = rec._collect_deduped_audience(ch_type)

                for person in audience:
                    norm_addr = person['address']
                    dedup_key = build_dedup_key(f'camp:{rec.id}:ch:{ch_type}', ch_type, norm_addr)
                    if Dispatch.search([('dedup_key', '=', dedup_key)], limit=1):
                        continue

                    # A/B Testing & Holdout phân tách ổn định bằng SHA-256
                    if use_ab:
                        digest_int = int(hashlib.sha256(f'{rec.id}:{norm_addr}'.encode('utf-8')).hexdigest()[:8], 16)
                        holdout_bucket = digest_int % 100
                        if winner_var in ('A', 'B'):
                            content = variant_a if winner_var == 'A' else variant_b
                        else:
                            if sample_pct < 100 and holdout_bucket >= sample_pct:
                                continue  # Giữ lại trong Holdout chờ Marketer bấm Chọn bản thắng cuộc!
                            ab_bucket = (digest_int // 100) % 100
                            content = variant_a if ab_bucket < split_a else variant_b
                    else:
                        content = ch_contents[0]

                    cust_rec = Customer.browse(person['customer_id']) if person.get('customer_id') else None
                    sched_utc = base_sched
                    if camp_cat == 'promotional' and ch_type in ('sms', 'zalo_zns', 'telegram', 'web_push'):
                        q_start = (getattr(cust_rec, 'mkt_quiet_hours_start', '') or '22:00') if cust_rec else '22:00'
                        q_end = (getattr(cust_rec, 'mkt_quiet_hours_end', '') or '07:00') if cust_rec else '07:00'
                        sched_utc, _ = adjust_for_quiet_hours(base_sched, start_hhmm=q_start, end_hhmm=q_end)

                    access_tok = Dispatch._make_access_token(dedup_key)
                    unsub_abs = f'{base_url}/mkt/preferences/{access_tok}'

                    card_url = ''
                    if card_cfg:
                        inst = CardInst.get_or_create_for_recipient(
                            card_cfg,
                            customer_id=person['customer_id'],
                            lead_id=person['lead_id'],
                            recipient_name=person['name'],
                        )
                        card_url = f'{base_url}/mkt/card/{inst.share_slug}'

                    ctx_vars = {
                        'name': person['name'],
                        'first_name': (person['name'].split()[-1] if person['name'] else ''),
                        'customer_name': person['name'],
                        'campaign_name': rec.name,
                        'utm_campaign': rec.utm_campaign,
                        'card_url': card_url or rec.fallback_url or f'{portal_url}/products.html',
                        'unsubscribe_url': unsub_abs,
                    }
                    is_html = ch_type == 'email'
                    rendered_subject = render_safe_template(content.subject or rec.name, ctx_vars, is_html=False)
                    raw_body = content.body_html if is_html else content.body_text
                    rendered_body = render_safe_template(raw_body or '', ctx_vars, is_html=is_html)
                    if is_html and rendered_body:
                        rendered_body = rewrite_html_links_for_tracking(self.env, rec, rendered_body, access_token=access_tok)

                    unit_cost = (
                        content.sms_estimated_unit_cost
                        if ch_type in ('sms', 'zalo_zns')
                        else (content.channel_account_id.unit_cost if content.channel_account_id else (15.0 if ch_type == 'email' else 0.0))
                    )

                    allowed, comp_code, comp_detail = check_recipient_compliance(
                        self.env, norm_addr, ch_type,
                        require_consent=rec.require_consent,
                        customer=cust_rec,
                        campaign_category=camp_cat,
                        check_fatigue=True,
                    )
                    init_state = 'queued' if allowed else 'skipped_compliance'

                    job = Dispatch.create({
                        'campaign_id': rec.id,
                        'content_id': content.id,
                        'channel_account_id': content.channel_account_id.id if content.channel_account_id else False,
                        'channel_type': ch_type,
                        'ab_variant': content.ab_variant if use_ab else 'none',
                        'customer_id': person['customer_id'],
                        'lead_id': person['lead_id'],
                        'recipient_name': person['name'] or 'Anh/Chị',
                        'normalized_address': norm_addr,
                        'dedup_key': dedup_key,
                        'access_token': access_tok,
                        'rendered_subject': rendered_subject,
                        'rendered_body': rendered_body,
                        'unsubscribe_url': unsub_abs,
                        'scheduled_at': sched_utc,
                        'estimated_cost': unit_cost if allowed else 0.0,
                        'state': init_state,
                        'last_error': '' if allowed else f'[{comp_code}] {comp_detail}',
                    })
                    created |= job

        return created

    def action_enqueue_broadcast_ui(self):
        """Wrapper an toàn JSON-RPC cho nút trên Form chiến dịch."""
        created = self.action_enqueue_broadcast()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã đẩy vào Hàng đợi Outbox',
                'message': f'Đã tạo {len(created)} job mới (đã khử trùng đa nguồn & kiểm tra pháp lý VN).',
                'type': 'success' if created else 'info',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_generate_campaign_tasks(self):
        """Liên kết Task Management: tự sinh bộ công việc triển khai chiến dịch và phân bổ cho nhân sự."""
        Task = self.env['task.management.task']
        today = fields.Date.context_today(self)
        created_cnt = 0
        templates = [
            ('Thiết kế nội dung Email / SMS / Marketing Card', '2', 2),
            ('Kiểm tra phân khúc khách hàng & Bằng chứng Consent (Luật 91/2025)', '2', 3),
            ('Theo dõi Omnichannel Inbox & Đánh giá ROI phễu chuyển đổi', '1', 7),
        ]
        for rec in self:
            for title, prio, offset in templates:
                full_name = f'[{rec.code}] {title}'
                if Task.search([('mkt_campaign_id', '=', rec.id), ('name', '=', full_name)], limit=1):
                    continue
                Task.create({
                    'name': full_name,
                    'description': f'<p>Công việc triển khai chiến dịch Marketing <b>{rec.name}</b> (UTM: {rec.utm_campaign}).</p>',
                    'mkt_campaign_id': rec.id,
                    'nhan_vien_id': rec.manager_id.id if rec.manager_id else False,
                    'start_date': today,
                    'deadline': fields.Date.add(today, days=offset),
                    'priority': prio,
                    'state': 'todo',
                })
                created_cnt += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã sinh công việc triển khai',
                'message': f'Đã tạo {created_cnt} công việc mới liên kết sang Quản lý Công việc (KPI).',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_open_tasks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Công việc — {self.name}',
            'res_model': 'task.management.task',
            'view_mode': 'kanban,list,form',
            'domain': [('mkt_campaign_id', '=', self.id)],
            'context': {'default_mkt_campaign_id': self.id},
        }

    def action_open_dispatches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Hàng đợi phát hành — {self.name}',
            'res_model': 'mkt.dispatch.queue',
            'view_mode': 'list,form',
            'domain': [('campaign_id', '=', self.id)],
        }

    def action_open_dlq(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Dead-Letter Queue — {self.name}',
            'res_model': 'mkt.dlq',
            'view_mode': 'list,form',
            'domain': [('campaign_id', '=', self.id)],
        }
