# -*- coding: utf-8 -*-
"""Unified Link Tracker (UTM + Fallback chống 404) & Event Tracker (Bot Filter + State Priority)."""
import json
import secrets
from datetime import datetime
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl
from odoo import models, fields, api
from ..services.tracker import detect_suspected_bot


class MktLinkTracker(models.Model):
    _name = 'mkt.link.tracker'
    _description = 'Trình Rút Gọn & Theo Dõi Liên Kết UTM (Chống 404)'
    _order = 'id desc'

    name = fields.Char(string='Tên liên kết', required=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', required=True, ondelete='cascade', index=True)
    content_id = fields.Many2one('mkt.content', string='Nội dung nguồn', ondelete='set null')
    short_code = fields.Char(string='Mã rút gọn', required=True, copy=False, index=True, default=lambda self: secrets.token_urlsafe(6)[:8])
    target_url = fields.Char(string='URL đích gốc', required=True)
    fallback_url = fields.Char(string='URL Fallback khi hết hạn (Chống 404)')
    utm_source = fields.Char(string='UTM Source')
    utm_medium = fields.Char(string='UTM Medium')
    utm_campaign = fields.Char(string='UTM Campaign', compute='_compute_utm_campaign', store=True, readonly=False)

    short_url = fields.Char(string='Link rút gọn Tracking', compute='_compute_short_url')
    click_count = fields.Integer(string='Tổng lượt click (thật)', default=0)
    bot_click_count = fields.Integer(string='Lượt click Bot đã lọc bỏ', default=0)

    _short_code_unique = models.Constraint('UNIQUE(short_code)', 'Mã rút gọn Link Tracker phải là duy nhất!')

    @api.depends('campaign_id.utm_campaign')
    def _compute_utm_campaign(self):
        for rec in self:
            if not rec.utm_campaign and rec.campaign_id:
                rec.utm_campaign = rec.campaign_id.utm_campaign

    @api.depends('short_code')
    def _compute_short_url(self):
        base = self.env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
        for rec in self:
            rec.short_url = f'{base}/mkt/r/{rec.short_code}' if rec.short_code else ''

    def get_resolved_redirect_url(self, dispatch_token=''):
        """Trả về URL đích có gắn đầy đủ UTM; nếu chiến dịch đã kết thúc/hủy thì tự chuyển sang Fallback URL chống 404."""
        self.ensure_one()
        camp = self.campaign_id
        is_expired = camp and (
            camp.state in ('done', 'cancelled')
            or (camp.end_date and camp.end_date < fields.Datetime.now())
        )
        base_target = (
            (self.fallback_url or (camp.fallback_url if camp else '') or 'http://localhost:3000/products.html')
            if is_expired
            else (self.target_url or 'http://localhost:3000/products.html')
        )
        parsed = urlparse(base_target)
        q = dict(parse_qsl(parsed.query))
        q.setdefault('utm_source', self.utm_source or (camp.utm_source if camp else 'dainam_mkt_hub'))
        q.setdefault('utm_medium', self.utm_medium or (camp.utm_medium if camp else 'link'))
        q.setdefault('utm_campaign', self.utm_campaign or (camp.utm_campaign if camp else ''))
        if dispatch_token:
            q['mkt_tk'] = dispatch_token
        return urlunparse(parsed._replace(query=urlencode(q)))


class MktTrackingEvent(models.Model):
    _name = 'mkt.tracking.event'
    _description = 'Sự Kiện Tương Tác & Quy Kết Marketing (Có Bộ Lọc Bot)'
    _order = 'occurred_at desc, id desc'

    dispatch_id = fields.Many2one('mkt.dispatch.queue', string='Job phát hành', index=True, ondelete='set null')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', index=True, ondelete='set null')
    link_id = fields.Many2one('mkt.link.tracker', string='Link Tracking', ondelete='set null')
    card_instance_id = fields.Many2one('mkt.card.instance', string='Thẻ Marketing Card', ondelete='set null')
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', index=True, ondelete='set null')
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead', index=True, ondelete='set null')
    order_id = fields.Many2one('khach_hang.order', string='Đơn hàng quy kết', ondelete='set null')

    event_type = fields.Selection([
        ('sent', 'Đã gửi (Sent)'),
        ('delivered', 'Đã nhận (Delivered)'),
        ('open', 'Đã mở (Open)'),
        ('click', 'Đã click (Click)'),
        ('reply', 'Đã phản hồi (Reply)'),
        ('share', 'Chia sẻ Card (Share)'),
        ('bounce_soft', 'Soft Bounce'),
        ('bounce_hard', 'Hard Bounce'),
        ('opt_out', 'Hủy đăng ký (Opt-out)'),
        ('convert', 'Chuyển đổi Đơn hàng (Convert)'),
    ], string='Loại sự kiện', required=True, index=True)

    occurred_at = fields.Datetime(string='Thời điểm xảy ra', required=True, default=fields.Datetime.now, index=True)
    user_agent = fields.Char(string='User-Agent')
    ip_address = fields.Char(string='Địa chỉ IP')
    is_suspected_bot = fields.Boolean(string='Nghi ngờ Bot / Mail Scanner', default=False, index=True)
    bot_reason = fields.Char(string='Lý do lọc Bot')
    metadata_json = fields.Text(string='Dữ liệu bổ sung (JSON)')

    @api.model
    def record_interaction(
        self,
        event_type,
        dispatch=None,
        link=None,
        campaign=None,
        customer=None,
        lead=None,
        user_agent='',
        ip_address='',
        occurred_at=None,
        metadata=None,
    ):
        """
        Ghi nhận sự kiện tương tác có lọc Bot/Mail Scanner, áp dụng thứ tự ưu tiên trạng thái,
        cộng điểm Lead Score và đánh thức nhánh Automation (`opened` / `clicked` / `replied`).
        """
        now = occurred_at or datetime.utcnow()
        delivered_at = dispatch.delivered_at if dispatch else None
        is_bot, bot_reason = detect_suspected_bot(event_type, user_agent=user_agent, delivered_at=delivered_at, occurred_at=now)

        camp_rec = campaign or (dispatch.campaign_id if dispatch else (link.campaign_id if link else False))
        cust_rec = customer or (dispatch.customer_id if dispatch else False)
        lead_rec = lead or (dispatch.lead_id if dispatch else False)

        ev = self.sudo().create({
            'dispatch_id': dispatch.id if dispatch else False,
            'campaign_id': camp_rec.id if camp_rec else False,
            'link_id': link.id if link else False,
            'customer_id': cust_rec.id if cust_rec else False,
            'lead_id': lead_rec.id if lead_rec else False,
            'event_type': event_type,
            'occurred_at': now,
            'user_agent': (user_agent or '')[:250],
            'ip_address': (ip_address or '')[:64],
            'is_suspected_bot': is_bot,
            'bot_reason': bot_reason,
            'metadata_json': json.dumps(metadata or {}, ensure_ascii=False),
        })

        # Cập nhật đếm click trên Link Tracker (tách riêng click thật và bot click)
        if link and event_type == 'click':
            if is_bot:
                link.sudo().write({'bot_click_count': (link.bot_click_count or 0) + 1})
            else:
                link.sudo().write({'click_count': (link.click_count or 0) + 1})

        # Nếu là Bot -> TUYỆT ĐỐI không chuyển trạng thái dispatch & không kích hoạt Automation!
        if is_bot:
            return ev

        if dispatch:
            dispatch.sudo().apply_tracking_event_state(event_type, occurred_at=now, is_suspected_bot=False)

        # Cộng điểm Lead Score thực tế cho tương tác thật
        score_map = {'open': 5, 'click': 12, 'reply': 20, 'share': 15, 'convert': 50}
        delta = score_map.get(event_type, 0)
        if delta:
            if cust_rec:
                cust_rec.with_context(skip_mkt_automation=True).sudo().write({'lead_score': (cust_rec.lead_score or 0) + delta})
            elif lead_rec:
                new_score = (lead_rec.lead_score or 0) + delta
                vals = {'lead_score': new_score}
                if new_score >= 30:
                    vals['interest_level'] = 'high'
                lead_rec.with_context(skip_mkt_automation=True).sudo().write(vals)

        # Kích hoạt nhánh rẽ Automation tương ứng
        trigger_map = {'open': 'opened', 'click': 'clicked', 'reply': 'replied', 'convert': 'converted'}
        trig = trigger_map.get(event_type)
        if trig:
            parent_node_id = dispatch.trace_id.node_id.id if (dispatch and dispatch.trace_id) else False
            self.env['mkt.automation.flow'].sudo()._handle_behavior_event(
                trig,
                customer_id=cust_rec.id if cust_rec else False,
                lead_id=lead_rec.id if lead_rec else False,
                campaign_id=camp_rec.id if camp_rec else False,
                parent_node_id=parent_node_id,
            )

        return ev
