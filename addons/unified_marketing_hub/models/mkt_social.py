# -*- coding: utf-8 -*-
"""Social Marketing (Per-channel status chống Partial Failure) & Omnichannel Inbox (CRM + Chatbot CSKH + Brand Guard)."""
import uuid
from odoo import models, fields, api
from odoo.exceptions import UserError
from ..services.content_validator import preflight_social_post
from ..services.ai_marketing import classify_social_interaction

NEGATIVE_VN_KEYWORDS = (
    'lỗi', 'chậm', 'tệ', 'lừa đảo', 'hoàn tiền', 'hủy hợp đồng',
    'không hỗ trợ', 'bực mình', 'thất vọng', 'khiếu nại', 'treo',
    'hỏng', 'báo công an', 'kém', 'quá tệ', 'bực bội', 'mất dữ liệu',
)


class MktSocialPublication(models.Model):
    _name = 'mkt.social.publication'
    _description = 'Lịch Phát Hành Social & Quảng cáo Facebook (Tier 3 — Ad / Post)'
    _inherit = ['mail.thread']
    _order = 'scheduled_at desc, id desc'

    name = fields.Char(string='Tiêu đề bài đăng', compute='_compute_name', store=True)
    content_id = fields.Many2one('mkt.content', string='Mẫu nội dung Social', required=True, ondelete='cascade')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', related='content_id.campaign_id', store=True, index=True)
    channel_account_id = fields.Many2one(
        'mkt.channel.account',
        string='Tài khoản Mạng xã hội',
        required=True,
        domain=[('channel_type', 'in', ('facebook', 'instagram', 'linkedin', 'youtube', 'zalo_oa', 'web_push'))],
    )
    channel_type = fields.Selection(related='channel_account_id.channel_type', store=True, string='Nền tảng')

    # Tier 3 Facebook Ads & Auto-Post Extensions
    adset_id = fields.Many2one('mkt.fb.adset', string='Nhóm Quảng cáo (Ad Set)', ondelete='set null', index=True)
    product_id = fields.Many2one('khach_hang.product', string='Giải pháp B2B quảng bá', ondelete='set null')
    card_config_id = fields.Many2one('mkt.card.config', string='Thẻ động 1200×630 đính kèm', ondelete='set null')
    is_sponsored = fields.Boolean(string='Chạy Quảng cáo (Được tài trợ)', default=False, index=True, tracking=True)
    ad_delivery_state = fields.Selection([
        ('organic', 'Bài tự nhiên (Organic)'),
        ('draft', 'Nháp'),
        ('in_review', 'Đang xét duyệt'),
        ('learning', 'Đang máy học (Learning)'),
        ('active', 'Đang phân phối'),
        ('ad_fatigue', 'Mỏi quảng cáo (Frequency cao)'),
        ('learning_limited', 'Hạn chế máy học'),
        ('rejected_policy', 'Từ chối vi phạm chính sách'),
        ('budget_exhausted', 'Đã cạn ngân sách'),
        ('paused', 'Tạm dừng'),
        ('completed', 'Hoàn tất'),
    ], string='Trạng thái phân phối Ads', default='organic', tracking=True, index=True)
    headline = fields.Char(string='Tiêu đề nổi bật (Headline)')
    post_body = fields.Text(string='Nội dung bài đăng Facebook')
    cta_type = fields.Selection([
        ('get_quote', 'Nhận báo giá'),
        ('sign_up', 'Đăng ký ngay'),
        ('learn_more', 'Tìm hiểu thêm'),
        ('send_message', 'Gửi tin nhắn'),
        ('shop_now', 'Mua ngay'),
    ], string='Nút hành động (CTA)', default='get_quote')
    target_url = fields.Char(string='URL Trang đích (:3000)', default='http://localhost:3000/products.html')
    image_url = fields.Char(string='URL Ảnh / Banner 1200×630')
    enable_lead_form = fields.Boolean(string='Bật Form Thu Lead trên Facebook', default=True)
    auto_boost_enabled = fields.Boolean(string='Tự động Boost khi tương tác cao', default=False)
    auto_boost_threshold = fields.Integer(string='Ngưỡng điểm tương tác Auto-Boost', default=15)
    policy_reject_reason = fields.Text(string='Lý do từ chối / Cảnh báo')
    ai_fix_suggestion = fields.Text(string='Gợi ý khắc phục (AI)')
    sim_synced_at = fields.Datetime(string='Đồng bộ Facebook gần nhất', readonly=True)

    state = fields.Selection([
        ('draft', 'Nháp'),
        ('scheduled', 'Đã lên lịch'),
        ('published', 'Đã đăng thành công'),
        ('failed', 'Lỗi đăng bài (Cần Retry riêng kênh này)'),
        ('deleted_externally', 'Đã bị xóa trên nền tảng gốc (404)'),
    ], string='Trạng thái riêng kênh', default='draft', tracking=True)

    scheduled_at = fields.Datetime(string='Lịch đăng bài', default=fields.Datetime.now)
    published_at = fields.Datetime(string='Thời điểm đăng thực tế', readonly=True)
    external_post_id = fields.Char(string='ID bài đăng trên nền tảng', readonly=True, index=True)
    preflight_warnings = fields.Text(string='Kết quả Pre-flight Media/Text', readonly=True)
    error_message = fields.Text(string='Chi tiết lỗi phát hành', readonly=True)

    # Full Social & Paid Ads Analytics
    ad_spend = fields.Float(string='Chi phí Ads đã tiêu (VNĐ)', default=0.0)
    impressions = fields.Integer(string='Hiển thị (Impressions)', default=0)
    reach = fields.Integer(string='Tiếp cận (Reach)', default=0)
    frequency = fields.Float(string='Tần suất lặp (Freq)', compute='_compute_fb_ad_ratios', store=True)
    cpm = fields.Float(string='CPM (VNĐ)', compute='_compute_fb_ad_ratios', store=True)
    all_clicks = fields.Integer(string='Tổng Click', default=0)
    clicks_count = fields.Integer(string='Link Clicks (UTM)', default=0)
    ctr = fields.Float(string='CTR (%)', compute='_compute_fb_ad_ratios', store=True)
    cpc = fields.Float(string='CPC (VNĐ)', compute='_compute_fb_ad_ratios', store=True)

    likes = fields.Integer(string='Cảm xúc (Tổng)', default=0)
    love_count = fields.Integer(string='Yêu thích', default=0)
    care_count = fields.Integer(string='Quan tâm', default=0)
    comments_count = fields.Integer(string='Bình luận', default=0)
    shares_count = fields.Integer(string='Chia sẻ', default=0)

    leads_count = fields.Integer(string='Lead Form / Inbox', default=0)
    cpl = fields.Float(string='CPL (VNĐ/Lead)', compute='_compute_fb_ad_ratios', store=True)
    landing_page_views = fields.Integer(string='Lượt xem trang đích', default=0)
    orders_count = fields.Integer(string='Đơn hàng quy kết', default=0)
    cpa = fields.Float(string='CPA (VNĐ/Đơn)', compute='_compute_fb_ad_ratios', store=True)
    attributed_revenue = fields.Float(string='Doanh thu quy kết (VNĐ)', default=0.0)
    roas = fields.Float(string='ROAS (x)', compute='_compute_fb_ad_ratios', store=True)

    interaction_ids = fields.One2many('mkt.social.interaction', 'publication_id', string='Tương tác / Bình luận')

    @api.depends('ad_spend', 'impressions', 'reach', 'clicks_count', 'leads_count', 'orders_count', 'attributed_revenue')
    def _compute_fb_ad_ratios(self):
        for rec in self:
            rec.frequency = round(rec.impressions / rec.reach, 2) if rec.reach > 0 else 0.0
            rec.cpm = round((rec.ad_spend / rec.impressions) * 1000.0, 0) if rec.impressions > 0 else 0.0
            rec.ctr = round((rec.clicks_count / rec.impressions) * 100.0, 2) if rec.impressions > 0 else 0.0
            rec.cpc = round(rec.ad_spend / rec.clicks_count, 0) if rec.clicks_count > 0 else 0.0
            rec.cpl = round(rec.ad_spend / rec.leads_count, 0) if rec.leads_count > 0 else 0.0
            rec.cpa = round(rec.ad_spend / rec.orders_count, 0) if rec.orders_count > 0 else 0.0
            rec.roas = round(rec.attributed_revenue / rec.ad_spend, 2) if rec.ad_spend > 0 else 0.0

    @api.depends('content_id.name', 'channel_account_id.name', 'headline')
    def _compute_name(self):
        for rec in self:
            title = rec.headline or rec.content_id.name or "Social Post"
            rec.name = f'{title} → {rec.channel_account_id.name or ""}'

    def _get_effective_body(self):
        self.ensure_one()
        return (self.post_body or self.content_id.body_text or '').strip()

    def _check_fb_ad_policy(self, body_text):
        """Kiểm định chính sách quảng cáo Facebook B2B cơ bản (chống từ ngữ cam kết 100%, kiếm tiền siêu tốc...)."""
        low = (body_text or '').lower()
        banned_phrases = (
            'cam kết 100%', 'lợi nhuận chắc chắn', 'giàu nhanh', 'kiếm tiền dễ dàng',
            'miễn phí hoàn toàn không điều kiện', 'click ngay nhận tiền', 'đa cấp',
        )
        hits = [p for p in banned_phrases if p in low]
        if hits:
            return False, (
                f'Chứa cụm từ dễ vi phạm Chính sách Quảng cáo Meta: {", ".join(hits)}.'
            ), 'Đổi cách diễn đạt sang lợi ích đo lường được (VD: "Hỗ trợ tối ưu tới 30% thời gian vận hành", "Đăng ký dùng thử 14 ngày").'
        return True, '', ''

    def action_boost_post_to_ad(self, daily_budget=1_500_000.0):
        """1-click nâng bài đăng tự nhiên Fanpage thành Quảng cáo (Sponsored Ad) trong Nhóm QC Ad Set."""
        AdSet = self.env['mkt.fb.adset'].sudo()
        for rec in self:
            adset = rec.adset_id
            if not adset:
                ad_acc = self.env['mkt.meta.ad.account'].sudo().search([('active', '=', True)], limit=1)
                adset = AdSet.create({
                    'name': f'[Auto-Boost] {(rec.headline or rec.content_id.name or "FB Ad")[:48]}',
                    'code': f'BOOST-{rec.id}',
                    'campaign_id': rec.campaign_id.id,
                    'ad_account_id': ad_acc.id if ad_acc else False,
                    'product_id': rec.product_id.id if rec.product_id else False,
                    'daily_budget': float(daily_budget or 1_500_000.0),
                    'lifetime_budget': float(daily_budget or 1_500_000.0) * 7.0,
                    'state': 'active',
                })
            rec.write({
                'is_sponsored': True,
                'adset_id': adset.id,
                'ad_delivery_state': 'active' if rec.state == 'published' else 'in_review',
                'sim_synced_at': fields.Datetime.now(),
            })
            if rec.campaign_id and not rec.campaign_id.is_fb_ads:
                rec.campaign_id.sudo().write({'is_fb_ads': True})
        return True

    def action_ai_generate_post_series(self, product_id=False, campaign_id=False, channel_account_id=False, count=3):
        """AI soạn chuỗi 3 bài đăng Facebook tự động từ giải pháp B2B còn hàng (khóa draft chờ duyệt)."""
        guard = self.env['ai.security.guard']
        guard.check_kill_switch_and_rate_limit()
        Prod = self.env['khach_hang.product'].sudo()
        prod = Prod.browse(int(product_id)).exists() if product_id else Prod.search([('stock_quantity', '>', 0)], limit=1)
        if not prod:
            prod = Prod.search([], limit=1)
        camp = self.env['mkt.campaign'].sudo().browse(int(campaign_id)).exists() if campaign_id else self.env['mkt.campaign'].sudo().search([('state', 'in', ('running', 'draft', 'approved'))], limit=1)
        ch_fb = self.env['mkt.channel.account'].sudo().browse(int(channel_account_id)).exists() if channel_account_id else self.env['mkt.channel.account'].sudo().search([('channel_type', '=', 'facebook'), ('active', '=', True)], limit=1)
        if not camp or not ch_fb or not prod:
            raise UserError('Cần có Chiến dịch, Tài khoản Facebook và Giải pháp còn hàng để AI soạn chuỗi bài.')

        from datetime import timedelta
        now = fields.Datetime.now()
        templates = [
            (
                f'Bài 1 — Nỗi đau vận hành: {prod.name}',
                f'Doanh nghiệp vẫn tổng hợp số liệu rời rạc trên Excel, khó kiểm soát công nợ và chậm báo cáo CEO?\n\n'
                f'{prod.name} (từ {prod.price:,.0f} đ) hợp nhất toàn bộ quy trình thời gian thực:\n'
                f'✓ Tự động đồng bộ CRM, bán hàng, tồn kho & chăm sóc 6 kênh\n'
                f'✓ Giảm tới 40% thời gian nhập liệu thủ công mỗi tuần\n'
                f'✓ Báo cáo trực quan ngay trên một màn hình lãnh đạo\n\n'
                f'Nhấn "Nhận báo giá" để nhận lộ trình triển khai mẫu ngay hôm nay.\n'
                f'#DaiNamTech #ERP20 #QuanTriDoanhNghiep',
                f'Chuẩn hóa vận hành với {prod.name}',
                'get_quote',
                1,
            ),
            (
                f'Bài 2 — Case Study ROI: {prod.name}',
                f'Tối ưu 35–40% chi phí vận hành mà vẫn bảo mật tuyệt đối dữ liệu khách hàng?\n\n'
                f'Những kết quả thực tế khi triển khai {prod.name} trên DaiNam Tech ERP 20:\n'
                f'✓ Tăng 3.2x hiệu quả chuyển đổi nhờ tự động hóa đa kênh\n'
                f'✓ Kiểm soát bảo mật DLP tuân thủ Luật 91/2025/QH15\n'
                f'✓ Hỗ trợ kỹ thuật 1-1 xuyên suốt quá trình vận hành\n\n'
                f'Nhấn "Tìm hiểu thêm" để xem bảng tính ROI & tính năng chi tiết.\n'
                f'#DaiNamTech #CaseStudyB2B #ChuyenDoiSo',
                f'Xem bảng giá & ROI {prod.name}',
                'learn_more',
                2,
            ),
            (
                f'Bài 3 — Mời Demo 1-1: {prod.name}',
                f'Muốn kiểm chứng trực tiếp trước khi đầu tư? Đội ngũ kỹ sư DaiNam Tech mở lịch Demo 1-1 riêng cho doanh nghiệp của bạn:\n\n'
                f'✓ Trải nghiệm thực tế {prod.name} theo đúng quy trình nội bộ\n'
                f'✓ Tư vấn phương án tích hợp dữ liệu & lộ trình hoàn vốn\n'
                f'✓ Tặng bộ Checklist đánh giá mức độ chuyển đổi số B2B\n\n'
                f'Bình luận "DEMO" hoặc nhấn "Đăng ký" để giữ lịch tuần này.\n'
                f'#DemoERP #DaiNamTech #B2BSolutions',
                f'Đặt lịch Demo 1-1 {prod.name}',
                'sign_up',
                3,
            ),
        ]
        created = self.env['mkt.social.publication']
        for idx, (hl, body, sub_hl, cta, day_off) in enumerate(templates[:max(1, min(3, int(count or 3)))]):
            ct = self.env['mkt.content'].sudo().create({
                'name': f'[AI FB] {hl}'[:120],
                'campaign_id': camp.id,
                'channel_type': 'social',
                'channel_account_id': ch_fb.id,
                'subject': hl[:120],
                'body_text': body,
                'ai_generated': True,
                'state': 'draft',
            })
            pub = self.env['mkt.social.publication'].sudo().create({
                'content_id': ct.id,
                'channel_account_id': ch_fb.id,
                'product_id': prod.id,
                'headline': sub_hl,
                'post_body': body,
                'cta_type': cta,
                'target_url': f'http://localhost:3000/products.html?utm_source=facebook&utm_medium=paid_social&utm_campaign={camp.utm_campaign or "fb_auto"}',
                'scheduled_at': now + timedelta(days=day_off),
                'state': 'draft',
                'is_sponsored': False,
                'ad_delivery_state': 'draft',
                'auto_boost_enabled': True,
            })
            created |= pub
        guard.log_event(
            'create', model_name='mkt.social.publication', record_ids=created.ids,
            summary=f'[AI FB Auto-Post] Soạn chuỗi {len(created)} bài đăng Facebook nháp cho "{prod.name}".', status='ok',
        )
        return created

    def action_publish_single_channel(self):
        """Đăng bài độc lập cho từng kênh (nếu kênh khác lỗi sẽ không đăng trùng kênh đã thành công)."""
        now = fields.Datetime.now()
        for rec in self:
            if rec.state == 'published':
                continue
            if rec.content_id.ai_generated and rec.content_id.state != 'approved':
                raise UserError('Nội dung Social do AI tạo chưa được duyệt (Human-in-the-loop)!')

            # Kiểm tra OAuth Token health
            if rec.channel_account_id.health_status == 'expired':
                rec.write({
                    'state': 'failed',
                    'error_message': f'OAuth Token của {rec.channel_account_id.name} đã hết hạn. Vui lòng kết nối lại và bấm Retry.',
                })
                continue

            # Pre-flight check riêng theo đặc thù từng nền tảng (Facebook / Instagram / LinkedIn...)
            body_txt = rec._get_effective_body()
            pf = preflight_social_post(
                rec.channel_type,
                body_txt,
                media_count=rec.content_id.media_count,
                media_size_mb=rec.content_id.media_size_mb,
            )
            if not pf['ok']:
                rec.write({
                    'state': 'failed',
                    'preflight_warnings': '\n'.join(pf['errors'] + pf['warnings']),
                    'error_message': 'Thất bại Pre-flight check: ' + '; '.join(pf['errors']),
                })
                continue

            # Kiểm tra Chính sách Quảng cáo Meta nếu là bài chạy Ads
            policy_ok, policy_reason, policy_fix = (True, '', '')
            if rec.is_sponsored and rec.channel_type == 'facebook':
                policy_ok, policy_reason, policy_fix = rec._check_fb_ad_policy(body_txt)

            # Giả lập lỗi 404 xóa ngoài nếu test yêu cầu
            if self.env.context.get('mkt_simulate_404'):
                rec.write({
                    'state': 'deleted_externally',
                    'error_message': 'HTTP 404: Bài viết đã bị xóa tay trên nền tảng gốc — dừng polling metrics.',
                })
                continue

            ext_id = f'POST-{(rec.channel_type or "SOC").upper()}-{uuid.uuid4().hex[:10]}'
            write_vals = {
                'state': 'published',
                'published_at': now,
                'external_post_id': ext_id,
                'preflight_warnings': '\n'.join(pf['warnings']) if pf['warnings'] else 'Pre-flight OK',
                'error_message': False,
                'reach': rec.reach or 320,
                'impressions': rec.impressions or 420,
                'sim_synced_at': now,
            }
            if rec.is_sponsored:
                if not policy_ok:
                    write_vals.update({
                        'ad_delivery_state': 'rejected_policy',
                        'policy_reject_reason': policy_reason,
                        'ai_fix_suggestion': policy_fix,
                    })
                else:
                    write_vals.update({
                        'ad_delivery_state': 'active',
                        'policy_reject_reason': False,
                        'ai_fix_suggestion': False,
                    })
            else:
                write_vals['ad_delivery_state'] = 'organic'
            rec.write(write_vals)
        return True

    def action_retry_failed(self):
        failed = self.filtered(lambda p: p.state == 'failed')
        return failed.action_publish_single_channel()

    @api.model
    def _cron_publish_scheduled_posts(self):
        """Tự động đăng các bài Social đã đến lịch phát hành."""
        now = fields.Datetime.now()
        due = self.sudo().search([('state', '=', 'scheduled'), ('scheduled_at', '<=', now)], limit=50)
        if due:
            due.action_publish_single_channel()
        return len(due)


class MktSocialInteraction(models.Model):
    _name = 'mkt.social.interaction'
    _description = 'Omnichannel Inbox (Bình luận / Tin nhắn Social & Push)'
    _inherit = ['mail.thread']
    _order = 'received_at desc, id desc'

    publication_id = fields.Many2one('mkt.social.publication', string='Bài đăng nguồn', ondelete='set null')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', related='publication_id.campaign_id', store=True, index=True)
    channel_account_id = fields.Many2one('mkt.channel.account', string='Kênh tiếp nhận', required=True)
    external_event_id = fields.Char(string='External Event ID (Chống trùng Webhook)', required=True, index=True)

    interaction_type = fields.Selection([
        ('comment', 'Bình luận bài đăng'),
        ('message', 'Tin nhắn Inbox Fanpage/OA'),
        ('mention', 'Nhắc tên thương hiệu'),
        ('push_reply', 'Phản hồi Web Push'),
    ], string='Loại tương tác', default='comment', required=True)

    author_name = fields.Char(string='Tên người tương tác', required=True)
    author_handle = fields.Char(string='Tài khoản / SĐT / Email')
    content = fields.Text(string='Nội dung bình luận / tin nhắn', required=True)
    reply_text = fields.Text(string='Nội dung phản hồi')
    received_at = fields.Datetime(string='Thời điểm nhận', default=fields.Datetime.now)

    sentiment = fields.Selection([
        ('positive', 'Tích cực'),
        ('neutral', 'Trung lập'),
        ('negative', 'Tiêu cực / Khiếu nại'),
    ], string='Cảm xúc', default='neutral')
    ai_intent = fields.Selection([
        ('purchase_intent', 'Hỏi mua / Báo giá'),
        ('complaint', 'Khiếu nại / Phản ánh lỗi'),
        ('support', 'Hỏi kỹ thuật / Hỗ trợ'),
        ('praise', 'Khen ngợi / Hài lòng'),
        ('spam', 'Tin rác / Spam'),
    ], string='Ý định khách hàng (AI)', default='support')
    ai_suggested_reply = fields.Text(string='Gợi ý câu trả lời (AI)')

    state = fields.Selection([
        ('new', 'Mới tiếp nhận'),
        ('replied', 'Đã phản hồi'),
        ('converted_lead', 'Đã chuyển Lead CRM'),
        ('pushed_chatbot', 'Đã chuyển Chatbot CSKH'),
        ('ignored', 'Bỏ qua / Spam'),
    ], string='Trạng thái xử lý', default='new', tracking=True)

    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead CRM đã tạo', readonly=True)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng liên kết')
    conversation_id = fields.Many2one('chatbot.conversation', string='Phiên Chatbot CSKH', readonly=True)

    _ext_event_unique = models.Constraint(
        'UNIQUE(external_event_id)',
        'Sự kiện tương tác Social này đã được tiếp nhận (chống trùng lặp Webhook Retry Storm)!',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('content'):
                cls = classify_social_interaction(self.env, vals.get('content'), author_name=vals.get('author_name', ''))
                if not vals.get('ai_intent'):
                    vals['ai_intent'] = cls['intent']
                if not vals.get('ai_suggested_reply') and cls['suggested_reply']:
                    vals['ai_suggested_reply'] = cls['suggested_reply']
                if vals.get('sentiment', 'neutral') == 'neutral':
                    if cls['sentiment'] == 'negative':
                        vals['sentiment'] = 'negative'
                    else:
                        low = (vals['content'] or '').lower()
                        if any(kw in low for kw in NEGATIVE_VN_KEYWORDS):
                            vals['sentiment'] = 'negative'
                        elif cls['sentiment'] == 'positive':
                            vals['sentiment'] = 'positive'
        records = super().create(vals_list)
        if not self.env.context.get('install_mode'):
            Participant = self.env['mkt.participant'].sudo()
            for rec in records:
                if rec.sentiment == 'negative' and rec.customer_id:
                    parts = Participant.search([
                        ('customer_id', '=', rec.customer_id.id),
                        ('state', '=', 'running'),
                        ('flow_id.exit_on_complaint', '=', True),
                    ])
                    for p in parts:
                        p._force_exit('exited_complaint', f'Phát hiện tương tác tiêu cực trên Social (#{rec.id}).')
        return records

    def action_convert_to_crm_lead(self):
        """1-click chuyển bình luận/inbox Social thành Khách hàng tiềm năng (CRM) gắn chuẩn UTM chiến dịch."""
        Lead = self.env['khach_hang.potential_customer'].sudo()
        last_lead = Lead.browse()
        for rec in self:
            if rec.lead_id:
                last_lead = rec.lead_id
                continue
            lead_vals = {
                'name': rec.author_name,
                'product_type': 'software',
                'contact_info': rec.author_handle or '',
                'source': 'advertising',
                'interest_level': 'high' if rec.sentiment == 'positive' else 'medium',
                'notes': f'[Omnichannel Social - {rec.channel_account_id.name}] {rec.content}',
                'mkt_campaign_id': rec.campaign_id.id if rec.campaign_id else False,
                'utm_source': rec.channel_account_id.channel_type or 'social',
                'utm_medium': 'social_inbox',
                'utm_campaign': rec.campaign_id.utm_campaign if rec.campaign_id else '',
                'lead_score': 30,
            }
            lead = Lead.create(lead_vals)
            rec.write({'lead_id': lead.id, 'state': 'converted_lead'})
            last_lead = lead
        if len(self) == 1 and last_lead:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Khách Hàng Tiềm Năng',
                'res_model': 'khach_hang.potential_customer',
                'view_mode': 'form',
                'res_id': last_lead.id,
            }
        return True

    def action_push_to_chatbot_support(self):
        """1-click đẩy tương tác/khiếu nại sang phân hệ Chatbot CSKH (`chatbot.conversation`)."""
        Conv = self.env['chatbot.conversation'].sudo()
        Msg = self.env['chatbot.message'].sudo()
        for rec in self:
            if rec.conversation_id:
                continue
            conv = Conv.create({
                'partner_id': rec.customer_id.id if rec.customer_id else False,
                'session_id': f'SOC-{rec.id}-{uuid.uuid4().hex[:8]}',
                'state': 'active',
                'has_open_complaint': rec.sentiment == 'negative',
            })
            Msg.create({
                'conversation_id': conv.id,
                'message_type': 'user',
                'content': f'[{rec.channel_account_id.name} - {rec.author_name}]: {rec.content}',
            })
            rec.write({'conversation_id': conv.id, 'state': 'pushed_chatbot'})
        return True

    def action_mark_replied(self):
        self.write({'state': 'replied'})
