# -*- coding: utf-8 -*-
"""
2-Way Odoo <-> Meta / Facebook Ads Models:
- mkt.meta.ad.account: cấu hình tài khoản quảng cáo, Pixel ID, token/secret (Sandbox / Production).
- mkt.meta.audience.sync: lịch sử đồng bộ Custom / Exclusion / Lookalike Seed Audience (SHA-256 + lọc Consent/DNC).
- mkt.meta.capi.log: nhật ký bắn Conversions API (Lead / QualifiedLead / Purchase) kèm event_id chống trùng & EMQ score (0 PII thô).
- mkt.ads.insight.daily: chi phí thật từ Meta Insights API (spend, impressions, clicks, CPM, CPC, CTR).
"""
import logging
from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class MktMetaAdAccount(models.Model):
    _name = 'mkt.meta.ad.account'
    _description = 'Tài khoản Quảng cáo Meta / Facebook Ads'
    _order = 'id desc'

    name = fields.Char(string='Tên tài khoản', required=True)
    ad_account_id = fields.Char(string='Ad Account ID (VD: act_123456)', required=True)
    pixel_id = fields.Char(string='Meta Pixel / Dataset ID')
    page_id = fields.Char(string='Facebook Page ID')
    access_token = fields.Char(
        string='System User Access Token',
        groups='unified_marketing_hub.group_marketing_manager',
    )
    app_secret = fields.Char(
        string='App Secret / Webhook Verify Token',
        groups='unified_marketing_hub.group_marketing_manager',
    )
    mode = fields.Selection([
        ('sandbox', 'Sandbox (Mô phỏng nội bộ)'),
        ('production', 'Production (Meta Graph API thật)'),
    ], string='Chế độ hoạt động', default='sandbox', required=True)
    capi_qualified_only = fields.Boolean(
        string='Chỉ bắn QualifiedLead / Purchase (lọc Lead rác)',
        default=False,
    )
    last_sync_at = fields.Datetime(string='Đồng bộ gần nhất', readonly=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    _ad_account_company_unique = models.Constraint(
        'UNIQUE(ad_account_id, company_id)',
        'Ad Account ID phải duy nhất trong cùng công ty!',
    )

    def _require_manager(self):
        from odoo.exceptions import AccessError
        if not (self.env.user.has_group('base.group_system') or self.env.user.has_group('unified_marketing_hub.group_marketing_manager')):
            raise AccessError('Chỉ Quản lý Marketing mới được phép đồng bộ tài khoản Meta Ads và xuất tệp Audience.')

    def action_sync_insights_now(self):
        self._require_manager()
        from ..services.meta_ads_connector import pull_meta_insights
        for acc in self:
            pull_meta_insights(self.env, acc, days=7)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đồng bộ Meta Insights',
                'message': 'Đã cập nhật chi phí & lượt hiển thị 7 ngày gần nhất và đồng bộ media_spend chiến dịch.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_sync_audiences_now(self):
        self._require_manager()
        from ..services.meta_ads_connector import sync_segment_to_meta_audience
        synced = 0
        for acc in self:
            Seg = self.env['mkt.segment'].sudo()
            comp_dom = ['|', ('company_id', '=', False), ('company_id', '=', acc.company_id.id)]
            # P2-4 FIX: ưu tiên 3 phân khúc [Auto] trước khi bổ sung các phân khúc khác
            auto_segs = Seg.search(comp_dom + [('name', '=like', '[Auto]%')])
            other_segs = Seg.search(comp_dom + [('id', 'not in', auto_segs.ids)], limit=5)
            for seg in (auto_segs | other_segs):
                aud_type = 'exclusion' if 'Loại trừ' in (seg.name or '') else ('lookalike_seed' if 'VIP' in (seg.name or '') else 'custom')
                sync_segment_to_meta_audience(self.env, acc, seg, audience_type=aud_type)
                synced += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đồng bộ Audience',
                'message': f'Đã đồng bộ {synced} phân khúc (SHA-256 + lọc Consent/DNC) sang Meta Ads.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }


class MktMetaAudienceSync(models.Model):
    _name = 'mkt.meta.audience.sync'
    _description = 'Lịch sử Đồng bộ Audience lên Meta Ads'
    _order = 'synced_at desc, id desc'

    ad_account_id = fields.Many2one('mkt.meta.ad.account', string='Tài khoản Meta', ondelete='cascade', required=True, index=True)
    segment_id = fields.Many2one('mkt.segment', string='Phân khúc nguồn (CDP)', ondelete='set null', index=True)
    audience_type = fields.Selection([
        ('custom', 'Custom Audience (Đủ Consent)'),
        ('exclusion', 'Exclusion Audience (Loại trừ chống cháy tiền)'),
        ('lookalike_seed', 'Lookalike Seed (Tệp VIP mẫu)'),
    ], string='Loại Audience', default='custom', required=True)
    external_audience_id = fields.Char(string='Meta Audience ID')
    total_candidates = fields.Integer(string='Tổng ứng viên', default=0)
    consented_hashed_count = fields.Integer(string='Số bản ghi hợp lệ (SHA-256)', default=0)
    excluded_dnc_count = fields.Integer(string='Đã loại do thiếu Consent / DNC', default=0)
    synced_at = fields.Datetime(string='Thời điểm đồng bộ', default=fields.Datetime.now, required=True)
    state = fields.Selection([
        ('synced', 'Đã đồng bộ (Production)'),
        ('sandbox_ok', 'Thành công (Sandbox)'),
        ('failed', 'Thất bại'),
    ], string='Trạng thái', default='sandbox_ok', index=True)
    detail_note = fields.Char(string='Ghi chú')
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)


class MktMetaCapiLog(models.Model):
    _name = 'mkt.meta.capi.log'
    _description = 'Nhật ký Conversions API (Meta CAPI — 0 PII thô)'
    _order = 'occurred_at desc, id desc'

    ad_account_id = fields.Many2one('mkt.meta.ad.account', string='Tài khoản Meta', ondelete='set null', index=True)
    event_name = fields.Selection([
        ('Lead', 'Lead'),
        ('QualifiedLead', 'QualifiedLead'),
        ('Purchase', 'Purchase'),
    ], string='Tên sự kiện CAPI', required=True, index=True)
    event_id = fields.Char(string='Event ID (Dedup Pixel/CAPI)', required=True, index=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', ondelete='set null', index=True)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', ondelete='set null')
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead', ondelete='set null')
    order_id = fields.Many2one('khach_hang.order', string='Đơn hàng', ondelete='set null')
    value = fields.Float(string='Giá trị chuyển đổi (VNĐ)', default=0.0)
    currency = fields.Char(string='Tiền tệ', default='VND')
    emq_score = fields.Float(string='Điểm khớp EMQ (/10)', default=0.0)
    payload_redacted_json = fields.Text(string='Payload đã băm SHA-256 (0 PII thô)')
    state = fields.Selection([
        ('sent', 'Đã gửi (Production)'),
        ('sandbox_ok', 'Mô phỏng OK (Sandbox)'),
        ('failed', 'Thất bại'),
    ], string='Trạng thái', default='sandbox_ok', index=True)
    response_detail = fields.Char(string='Phản hồi')
    occurred_at = fields.Datetime(string='Thời điểm xảy ra', default=fields.Datetime.now, required=True, index=True)
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    _event_id_unique = models.Constraint(
        'UNIQUE(event_id)',
        'event_id của CAPI phải là duy nhất để chống đếm trùng với Meta Pixel!',
    )


class MktAdsInsightDaily(models.Model):
    _name = 'mkt.ads.insight.daily'
    _description = 'Số liệu Chi phí & Hiệu suất Meta Ads theo ngày'
    _order = 'date desc, spend desc'

    date = fields.Date(string='Ngày', required=True, index=True)
    ad_account_id = fields.Many2one('mkt.meta.ad.account', string='Tài khoản Meta', ondelete='cascade', required=True, index=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch ERP', ondelete='cascade', required=True, index=True)
    external_campaign_id = fields.Char(string='Meta Campaign ID')
    spend = fields.Float(string='Chi phí thật (VNĐ)', default=0.0)
    impressions = fields.Integer(string='Hiển thị', default=0)
    clicks = fields.Integer(string='Lượt click', default=0)
    leads_reported = fields.Integer(string='Lead Meta báo', default=0)
    cpm = fields.Float(string='CPM (VNĐ)', compute='_compute_rates', store=True)
    cpc = fields.Float(string='CPC (VNĐ)', compute='_compute_rates', store=True)
    ctr = fields.Float(string='CTR (%)', compute='_compute_rates', store=True)
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    _daily_unique = models.Constraint(
        'UNIQUE(date, ad_account_id, campaign_id)',
        'Mỗi chiến dịch chỉ có 1 dòng insight cho mỗi ngày trên 1 tài khoản quảng cáo!',
    )

    @api.depends('spend', 'impressions', 'clicks')
    def _compute_rates(self):
        for rec in self:
            rec.cpm = round((rec.spend / rec.impressions) * 1000.0, 2) if rec.impressions > 0 else 0.0
            rec.cpc = round(rec.spend / rec.clicks, 2) if rec.clicks > 0 else 0.0
            rec.ctr = round((rec.clicks / rec.impressions) * 100.0, 2) if rec.impressions > 0 else 0.0

    @api.model
    def _cron_sync_meta_ads(self):
        from ..services.meta_ads_connector import pull_meta_insights, sync_segment_to_meta_audience
        accs = self.env['mkt.meta.ad.account'].sudo().search([('active', '=', True)])
        total = 0
        for acc in accs:
            total += pull_meta_insights(self.env, acc, days=7)
            seg_ex = self.env['mkt.segment'].sudo().search([
                ('name', '=', '[Auto] Loại trừ Đã mua / CX âm / DNC'),
                '|', ('company_id', '=', False), ('company_id', '=', acc.company_id.id),
            ], limit=1)
            if seg_ex:
                sync_segment_to_meta_audience(self.env, acc, seg_ex, audience_type='exclusion')
        _logger.info('[MKT Meta Ads Cron] Pulled %s daily insight rows.', total)
        return total


FB_DELIVERY_STATES = [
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
]


class MktFbAdSet(models.Model):
    _name = 'mkt.fb.adset'
    _description = 'Nhóm Quảng cáo Facebook Ads (Tầng 2 — Ad Set)'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(string='Tên Nhóm Quảng cáo (Ad Set)', required=True, tracking=True)
    code = fields.Char(string='Mã Ad Set', copy=False, default=lambda self: f'ADSET-{fields.Date.context_today(self).strftime("%y%m")}-01')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch (Tier 1)', required=True, ondelete='cascade', index=True)
    ad_account_id = fields.Many2one('mkt.meta.ad.account', string='Tài khoản Meta Ads', ondelete='set null')
    product_id = fields.Many2one('khach_hang.product', string='Giải pháp B2B quảng bá', ondelete='set null')
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    # Ngân sách & Giá thầu
    daily_budget = fields.Float(string='Ngân sách ngày (VNĐ)', default=1_500_000.0)
    lifetime_budget = fields.Float(string='Ngân sách trọn đời (VNĐ)', default=15_000_000.0)
    bid_cap_amount = fields.Float(string='Giá thầu CPC/CPA trần (VNĐ)', default=12_000.0)
    max_cpa_threshold = fields.Float(string='Ngưỡng tự tắt CPA/CPL (VNĐ)', default=1_500_000.0)
    start_date = fields.Datetime(string='Ngày bắt đầu', default=fields.Datetime.now)
    end_date = fields.Datetime(string='Ngày kết thúc')

    # Targeting B2B
    target_locations = fields.Char(string='Khu vực địa lý', default='Hà Nội, TP. Hồ Chí Minh, Đà Nẵng')
    target_age_range = fields.Char(string='Độ tuổi mục tiêu', default='25-55')
    target_job_titles = fields.Char(string='Chức danh B2B', default='CEO, CTO, Giám đốc CNTT, Trưởng phòng Kinh doanh, Kế toán trưởng')
    custom_audience_segment_id = fields.Many2one('mkt.segment', string='Tệp Custom / Lookalike (SHA-256)')
    exclusion_segment_id = fields.Many2one('mkt.segment', string='Tệp Loại trừ (Chống cháy tiền)')
    placements = fields.Selection([
        ('feed_all', 'Tất cả Vị trí (Feed + Messenger + Reels)'),
        ('feed_only', 'Chỉ Facebook News Feed'),
        ('feed_messenger', 'Facebook Feed & Messenger'),
        ('omnichannel_reels', 'Facebook Reels & Video ngắn'),
    ], string='Vị trí hiển thị', default='feed_all')

    state = fields.Selection(FB_DELIVERY_STATES, string='Trạng thái phân phối', default='active', tracking=True, index=True)
    policy_reject_reason = fields.Text(string='Lý do vi phạm chính sách')
    ai_fix_suggestion = fields.Text(string='Gợi ý sửa bài (AI)')

    publication_ids = fields.One2many('mkt.social.publication', 'adset_id', string='Bài đăng / Mẫu QC (Tier 3)')
    ad_count = fields.Integer(string='Số mẫu QC', compute='_compute_adset_metrics', store=True)

    # Rolled-up Metrics
    spend = fields.Float(string='Đã chi (VNĐ)', compute='_compute_adset_metrics', store=True)
    budget_utilization_pct = fields.Float(string='% Tiêu ngân sách', compute='_compute_adset_metrics', store=True)
    impressions = fields.Integer(string='Hiển thị (Impressions)', compute='_compute_adset_metrics', store=True)
    reach = fields.Integer(string='Tiếp cận (Reach)', compute='_compute_adset_metrics', store=True)
    frequency = fields.Float(string='Tần suất lặp (Freq)', compute='_compute_adset_metrics', store=True)
    cpm = fields.Float(string='CPM (VNĐ)', compute='_compute_adset_metrics', store=True)
    all_clicks = fields.Integer(string='Tổng Click', compute='_compute_adset_metrics', store=True)
    link_clicks = fields.Integer(string='Link Clicks', compute='_compute_adset_metrics', store=True)
    ctr = fields.Float(string='CTR (%)', compute='_compute_adset_metrics', store=True)
    cpc = fields.Float(string='CPC (VNĐ)', compute='_compute_adset_metrics', store=True)
    reactions_count = fields.Integer(string='Cảm xúc', compute='_compute_adset_metrics', store=True)
    comments_count = fields.Integer(string='Bình luận', compute='_compute_adset_metrics', store=True)
    shares_count = fields.Integer(string='Chia sẻ', compute='_compute_adset_metrics', store=True)
    leads_count = fields.Integer(string='Lead FB', compute='_compute_adset_metrics', store=True)
    cpl = fields.Float(string='CPL (VNĐ/Lead)', compute='_compute_adset_metrics', store=True)
    orders_count = fields.Integer(string='Đơn hàng chốt', compute='_compute_adset_metrics', store=True)
    cpa = fields.Float(string='CPA (VNĐ/Đơn)', compute='_compute_adset_metrics', store=True)
    attributed_revenue = fields.Float(string='Doanh thu quy kết (VNĐ)', compute='_compute_adset_metrics', store=True)
    roas = fields.Float(string='ROAS (x)', compute='_compute_adset_metrics', store=True)

    @api.depends(
        'lifetime_budget', 'daily_budget',
        'publication_ids.ad_spend', 'publication_ids.impressions', 'publication_ids.reach',
        'publication_ids.all_clicks', 'publication_ids.clicks_count',
        'publication_ids.likes', 'publication_ids.comments_count', 'publication_ids.shares_count',
        'publication_ids.leads_count', 'publication_ids.orders_count', 'publication_ids.attributed_revenue',
    )
    def _compute_adset_metrics(self):
        for rec in self:
            pubs = rec.publication_ids
            rec.ad_count = len(pubs)
            sp = sum(pubs.mapped('ad_spend'))
            imps = sum(pubs.mapped('impressions'))
            rch = sum(pubs.mapped('reach'))
            ac = sum(pubs.mapped('all_clicks'))
            lc = sum(pubs.mapped('clicks_count'))
            react = sum(pubs.mapped('likes'))
            cmts = sum(pubs.mapped('comments_count'))
            shrs = sum(pubs.mapped('shares_count'))
            lds = sum(pubs.mapped('leads_count'))
            ords = sum(pubs.mapped('orders_count'))
            rev = sum(pubs.mapped('attributed_revenue'))

            budget_ref = rec.lifetime_budget if rec.lifetime_budget > 0 else (rec.daily_budget * 7.0)
            rec.spend = round(sp, 0)
            rec.budget_utilization_pct = round(min(100.0, (sp / budget_ref) * 100.0), 1) if budget_ref > 0 else 0.0
            rec.impressions = imps
            rec.reach = rch
            rec.frequency = round(imps / rch, 2) if rch > 0 else 0.0
            rec.cpm = round((sp / imps) * 1000.0, 0) if imps > 0 else 0.0
            rec.all_clicks = ac
            rec.link_clicks = lc
            rec.ctr = round((lc / imps) * 100.0, 2) if imps > 0 else 0.0
            rec.cpc = round(sp / lc, 0) if lc > 0 else 0.0
            rec.reactions_count = react
            rec.comments_count = cmts
            rec.shares_count = shrs
            rec.leads_count = lds
            rec.cpl = round(sp / lds, 0) if lds > 0 else 0.0
            rec.orders_count = ords
            rec.cpa = round(sp / ords, 0) if ords > 0 else 0.0
            rec.attributed_revenue = round(rev, 0)
            rec.roas = round(rev / sp, 2) if sp > 0 else 0.0

    def action_activate_adset(self):
        self.write({'state': 'active', 'policy_reject_reason': False})
        for rec in self:
            rec.publication_ids.filtered(lambda p: p.is_sponsored and p.state == 'published').write({'ad_delivery_state': 'active'})
        return True

    def action_pause_adset(self):
        self.write({'state': 'paused'})
        for rec in self:
            rec.publication_ids.filtered(lambda p: p.is_sponsored).write({'ad_delivery_state': 'paused'})
        return True


class MktFbAutomatedRule(models.Model):
    _name = 'mkt.fb.automated.rule'
    _description = 'Quy tắc Tự động Facebook Ads (Auto-Boost & Bảo vệ Ngân sách)'
    _order = 'id asc'

    name = fields.Char(string='Tên quy tắc tự động', required=True)
    active = fields.Boolean(string='Đang bật', default=True)
    rule_type = fields.Selection([
        ('pause_high_cpa', 'Tạm dừng Ads khi CPA/CPL vượt trần'),
        ('alert_ad_fatigue', 'Cảnh báo / Tạm dừng khi Mỏi QC (Frequency cao)'),
        ('pause_low_ctr', 'Tạm dừng Ads khi CTR quá thấp'),
        ('auto_boost_organic', 'Auto-Boost bài tự nhiên tương tác tốt thành Ads'),
        ('pause_out_of_stock', 'Tạm dừng Ads ngay khi Giải pháp hết tồn kho (= 0)'),
    ], string='Loại quy tắc', required=True, default='pause_high_cpa')
    min_spend = fields.Float(string='Chi tiêu tối thiểu để kích hoạt (VNĐ)', default=1_000_000.0)
    threshold_value = fields.Float(string='Ngưỡng kích hoạt', default=1_500_000.0,
                                   help='VD: CPA trần (VNĐ), Frequency (3.5), CTR (0.6%), Điểm tương tác Auto-Boost (15)')
    action_mode = fields.Selection([
        ('pause', 'Tự động Tạm dừng / Flag ngay'),
        ('boost', 'Tự động Boost thành Quảng cáo'),
        ('alert_only', 'Chỉ gắn cảnh báo & Ghi nhật ký'),
    ], string='Hành động thực thi', default='pause')
    auto_boost_daily_budget = fields.Float(string='Ngân sách ngày khi Auto-Boost (VNĐ)', default=1_200_000.0)
    last_triggered_at = fields.Datetime(string='Kích hoạt gần nhất', readonly=True)
    trigger_count = fields.Integer(string='Số lần đã kích hoạt', default=0, readonly=True)
    execution_log = fields.Text(string='Nhật ký thực thi gần nhất', readonly=True)
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    @api.model
    def evaluate_all_rules(self, target_pub=None):
        """Chạy toàn bộ quy tắc tự động bảo vệ ngân sách & Auto-Boost trên bài đăng / nhóm QC Facebook."""
        rules = self.sudo().search([('active', '=', True)])
        if not rules:
            return {'triggered': 0, 'logs': []}

        Pub = self.env['mkt.social.publication'].sudo()
        pub_dom = [('channel_type', '=', 'facebook'), ('state', '=', 'published')]
        if target_pub:
            pub_dom.append(('id', '=', target_pub.id))
        pubs = Pub.search(pub_dom)
        now = fields.Datetime.now()
        total_triggered = 0
        all_logs = []

        for rule in rules:
            fired = []
            for pub in pubs:
                if rule.rule_type == 'pause_out_of_stock':
                    if pub.is_sponsored and pub.ad_delivery_state in ('active', 'learning', 'ad_fatigue'):
                        prod = pub.product_id or (pub.adset_id.product_id if pub.adset_id else False)
                        if prod and prod.stock_quantity <= 0:
                            pub.write({
                                'ad_delivery_state': 'paused',
                                'policy_reject_reason': f'[Rule] Tự động tạm dừng do giải pháp "{prod.name}" đã hết tồn kho (= 0).',
                            })
                            if pub.adset_id and pub.adset_id.state in ('active', 'learning', 'ad_fatigue'):
                                pub.adset_id.write({'state': 'paused'})
                            fired.append(f'Đã dừng bài #{pub.id} ({prod.name} hết kho)')

                elif rule.rule_type == 'alert_ad_fatigue':
                    if pub.is_sponsored and pub.ad_delivery_state in ('active', 'learning'):
                        if pub.reach >= 100 and pub.frequency >= (rule.threshold_value or 3.5):
                            pub.write({
                                'ad_delivery_state': 'ad_fatigue',
                                'ai_fix_suggestion': 'Tệp đối tượng đang lặp quảng cáo quá nhiều lần. Đề xuất: làm mới ảnh/thẻ 1200×630 hoặc mở rộng đối tượng Lookalike.',
                            })
                            if pub.adset_id and pub.adset_id.state in ('active', 'learning'):
                                pub.adset_id.write({'state': 'ad_fatigue'})
                            fired.append(f'Cảnh báo Ad Fatigue bài #{pub.id} (Freq={pub.frequency:.2f})')

                elif rule.rule_type == 'pause_high_cpa':
                    if pub.is_sponsored and pub.ad_delivery_state in ('active', 'learning', 'ad_fatigue'):
                        cap = rule.threshold_value or (pub.adset_id.max_cpa_threshold if pub.adset_id else 1_500_000.0)
                        if pub.ad_spend >= rule.min_spend:
                            conv_cnt = pub.leads_count + pub.orders_count
                            eff_cpa = pub.cpa if pub.orders_count > 0 else (pub.cpl if pub.leads_count > 0 else pub.ad_spend)
                            if (conv_cnt == 0 and pub.ad_spend >= cap) or (conv_cnt > 0 and eff_cpa > cap):
                                if rule.action_mode == 'pause':
                                    pub.write({
                                        'ad_delivery_state': 'paused',
                                        'policy_reject_reason': f'[Rule Bảo vệ Ngân sách] Tự dừng vì CPA/CPL ({eff_cpa:,.0f} ₫) vượt trần ({cap:,.0f} ₫).',
                                    })
                                    if pub.adset_id and pub.adset_id.state in ('active', 'learning', 'ad_fatigue'):
                                        pub.adset_id.write({'state': 'paused'})
                                fired.append(f'Dừng bài #{pub.id} (Spend={pub.ad_spend:,.0f}₫, CPA/CPL={eff_cpa:,.0f}₫ > {cap:,.0f}₫)')

                elif rule.rule_type == 'pause_low_ctr':
                    if pub.is_sponsored and pub.ad_delivery_state in ('active', 'learning'):
                        if pub.impressions >= 2000 and pub.ctr < (rule.threshold_value or 0.6):
                            if rule.action_mode == 'pause':
                                pub.write({
                                    'ad_delivery_state': 'paused',
                                    'policy_reject_reason': f'[Rule CTR thấp] Tự dừng vì CTR ({pub.ctr:.2f}%) < ngưỡng ({rule.threshold_value:.2f}%).',
                                })
                                if pub.adset_id:
                                    pub.adset_id.write({'state': 'paused'})
                            fired.append(f'Dừng bài #{pub.id} do CTR thấp ({pub.ctr:.2f}%)')

                elif rule.rule_type == 'auto_boost_organic':
                    if (not pub.is_sponsored) and pub.auto_boost_enabled:
                        eng_score = (pub.likes or 0) + (pub.comments_count or 0) * 2 + (pub.shares_count or 0) * 3
                        thresh = rule.threshold_value or pub.auto_boost_threshold or 15
                        if eng_score >= thresh:
                            pub.action_boost_post_to_ad(daily_budget=rule.auto_boost_daily_budget or 1_200_000.0)
                            fired.append(f'Auto-Boost bài #{pub.id} (điểm tương tác {eng_score} >= {int(thresh)})')

            if fired:
                total_triggered += len(fired)
                summary = ' | '.join(fired)
                all_logs.extend(fired)
                rule.write({
                    'last_triggered_at': now,
                    'trigger_count': (rule.trigger_count or 0) + len(fired),
                    'execution_log': summary[:1000],
                })
        return {'triggered': total_triggered, 'logs': all_logs}

    @api.model
    def _cron_evaluate_fb_rules(self):
        return self.evaluate_all_rules()
