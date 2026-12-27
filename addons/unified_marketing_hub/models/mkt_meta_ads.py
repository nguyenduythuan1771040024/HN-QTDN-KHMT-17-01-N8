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
