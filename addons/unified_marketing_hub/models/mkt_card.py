# -*- coding: utf-8 -*-
"""Dynamic Marketing Card (Pillow Vietnamese renderer + OpenGraph cache busting + UUID/HMAC slug)."""
import time
from odoo import models, fields, api
from ..services.card_renderer import generate_signed_slug, render_marketing_card_b64


class MktCardConfig(models.Model):
    _name = 'mkt.card.config'
    _description = 'Cấu Hình Thẻ Marketing Động (Dynamic Card & OpenGraph)'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(string='Tên mẫu thẻ', required=True, tracking=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', required=True, ondelete='cascade')
    content_id = fields.Many2one('mkt.content', string='Nội dung gắn kết', ondelete='set null')

    layout_theme = fields.Selection([
        ('nordic_slate', 'Calm Nordic Slate (Mặc định ERP)'),
        ('executive_navy', 'Executive Navy (Trang trọng B2B)'),
        ('emerald_vip', 'Emerald Growth (Ưu đãi VIP)'),
        ('event_spotlight', 'Event Spotlight (Sự kiện / Hội thảo)'),
    ], string='Chủ đề giao diện thẻ', default='nordic_slate', required=True, tracking=True)

    badge_text = fields.Char(string='Nhãn Badge trên cùng', default='DAINAM TECH ERP • THẺ MỜI ĐẶC QUYỀN')
    header_template = fields.Char(string='Tiêu đề chính thẻ', required=True, default='Chuyển đổi số doanh nghiệp toàn diện 2026')
    subheader_template = fields.Char(
        string='Mô tả phụ',
        default='Trải nghiệm trọn bộ 11 phân hệ ERP tích hợp Trợ lý AI bảo mật & Marketing hợp nhất.',
    )
    cta_label = fields.Char(string='Nút kêu gọi hành động (CTA)', default='Nhận ưu đãi ngay')
    target_url = fields.Char(string='URL trang đích khi bấm thẻ', default='http://localhost:3000/products.html')
    post_suggestion = fields.Text(
        string='Gợi ý nội dung chia sẻ lên mạng xã hội',
        default='Mình vừa nhận được thẻ mời trải nghiệm DaiNam Tech ERP 2026! Mọi người cùng khám phá giải pháp quản trị doanh nghiệp chuẩn Việt Nam nhé #DaiNamERP',
    )
    field_mappings_json = fields.Text(string='Ánh xạ trường động (JSON)', default='{"recipient_name": "name"}')
    version_ts = fields.Integer(string='Phiên bản ảnh OpenGraph (?v=)', default=lambda self: int(time.time()))

    preview_image = fields.Binary(string='Ảnh xem trước (PNG 1200×630)', compute='_compute_preview_image')
    instance_ids = fields.One2many('mkt.card.instance', 'card_config_id', string='Thẻ đã cấp phát')
    instance_count = fields.Integer(string='Số thẻ đã phát', compute='_compute_stats')
    total_shares = fields.Integer(string='Tổng lượt chia sẻ', compute='_compute_stats')
    total_clicks = fields.Integer(string='Tổng lượt click ngược', compute='_compute_stats')

    def write(self, vals):
        visual_keys = {'layout_theme', 'badge_text', 'header_template', 'subheader_template', 'cta_label'}
        if visual_keys.intersection(vals.keys()):
            vals['version_ts'] = int(time.time())
        res = super().write(vals)
        if visual_keys.intersection(vals.keys()):
            # Render lại ảnh PNG và cập nhật version OpenGraph (?v=<ts>) để Facebook/Zalo tải ảnh mới
            for rec in self:
                if rec.instance_ids:
                    rec.instance_ids.action_rerender()
                    rec.instance_ids.write({'og_version': rec.version_ts})
        return res

    @api.depends('layout_theme', 'badge_text', 'header_template', 'subheader_template', 'cta_label', 'campaign_id.code')
    def _compute_preview_image(self):
        for rec in self:
            rec.preview_image = render_marketing_card_b64(
                header=rec.header_template or rec.name,
                recipient_name='Nguyễn Minh Quang — Công ty Khởi nghiệp Việt',
                subheader=rec.subheader_template or '',
                badge_text=rec.badge_text or 'DAINAM TECH ERP',
                cta_label=rec.cta_label or 'Khám phá ngay',
                campaign_code=rec.campaign_id.code if rec.campaign_id else 'MKT',
                theme_key=rec.layout_theme or 'nordic_slate',
            )

    @api.depends('instance_ids.share_count', 'instance_ids.click_count')
    def _compute_stats(self):
        for rec in self:
            rec.instance_count = len(rec.instance_ids)
            rec.total_shares = sum(rec.instance_ids.mapped('share_count'))
            rec.total_clicks = sum(rec.instance_ids.mapped('click_count'))

    def action_prerender_for_campaign(self):
        """Pre-render thẻ Marketing theo batch cho toàn bộ phân khúc mục tiêu (không render đồng bộ lúc khách truy cập)."""
        CardInst = self.env['mkt.card.instance'].sudo()
        created = 0
        for rec in self:
            audience = rec.campaign_id._collect_deduped_audience()
            for person in audience:
                inst = CardInst.get_or_create_for_recipient(
                    rec,
                    customer_id=person['customer_id'],
                    lead_id=person['lead_id'],
                    recipient_name=person['name'],
                    force_rerender=True,
                )
                if inst:
                    created += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Pre-render Marketing Card hoàn tất',
                'message': f'Đã chuẩn bị sẵn {created} thẻ cá nhân hóa (1200×630 PNG, slug UUID chống IDOR).',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }


class MktCardInstance(models.Model):
    _name = 'mkt.card.instance'
    _description = 'Thẻ Marketing Cá Nhân Hóa Theo Người Nhận'
    _order = 'id desc'

    card_config_id = fields.Many2one('mkt.card.config', string='Mẫu thẻ', required=True, ondelete='cascade', index=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', related='card_config_id.campaign_id', store=True, index=True)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', index=True, ondelete='set null')
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Khách hàng tiềm năng', index=True, ondelete='set null')
    recipient_name = fields.Char(string='Tên hiển thị trên thẻ', required=True)

    share_slug = fields.Char(string='Share Slug (UUID + HMAC)', required=True, copy=False, index=True)
    share_url = fields.Char(string='URL chia sẻ công khai', compute='_compute_urls')
    og_image_url = fields.Char(string='URL ảnh OpenGraph', compute='_compute_urls')
    og_version = fields.Integer(string='OpenGraph Cache Version', default=lambda self: int(time.time()))

    rendered_image = fields.Binary(string='Ảnh thẻ đã render (PNG)', attachment=True)
    rendered_at = fields.Datetime(string='Thời điểm render')
    share_count = fields.Integer(string='Lượt chia sẻ (Share)', default=0)
    click_count = fields.Integer(string='Lượt bấm CTA (Click)', default=0)

    _slug_unique = models.Constraint('UNIQUE(share_slug)', 'Share Slug của Marketing Card phải là duy nhất!')

    @api.depends('share_slug', 'og_version')
    def _compute_urls(self):
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
        for rec in self:
            if rec.share_slug:
                rec.share_url = f'{base_url}/mkt/card/{rec.share_slug}'
                rec.og_image_url = f'{base_url}/mkt/card/{rec.share_slug}/image.png?v={rec.og_version or 1}'
            else:
                rec.share_url = ''
                rec.og_image_url = ''

    def action_rerender(self):
        """Render lại ảnh PNG tiếng Việt an toàn bằng Pillow (auto-fit + escape XSS)."""
        now = fields.Datetime.now()
        for rec in self:
            cfg = rec.card_config_id
            png_b64 = render_marketing_card_b64(
                header=cfg.header_template or cfg.name,
                recipient_name=rec.recipient_name or 'Quý khách hàng',
                subheader=cfg.subheader_template or '',
                badge_text=cfg.badge_text or 'DAINAM TECH ERP',
                cta_label=cfg.cta_label or 'Khám phá ngay',
                campaign_code=cfg.campaign_id.code if cfg.campaign_id else 'MKT',
                theme_key=cfg.layout_theme or 'nordic_slate',
            )
            rec.write({
                'rendered_image': png_b64,
                'rendered_at': now,
                'og_version': int(time.time()),
            })
        return True

    @api.model
    def get_or_create_for_recipient(self, card_config, customer_id=False, lead_id=False, recipient_name='', force_rerender=False):
        domain = [('card_config_id', '=', card_config.id)]
        if customer_id:
            domain.append(('customer_id', '=', customer_id))
        elif lead_id:
            domain.append(('lead_id', '=', lead_id))
        else:
            domain.append(('recipient_name', '=', recipient_name or 'Quý khách'))

        existing = self.search(domain, limit=1)
        if existing:
            if force_rerender or not existing.rendered_image:
                existing.action_rerender()
            return existing

        secret = self.env['ir.config_parameter'].sudo().get_str('database.secret', 'dainam_mkt_secret')
        slug = generate_signed_slug(secret)
        inst = self.create({
            'card_config_id': card_config.id,
            'customer_id': customer_id or False,
            'lead_id': lead_id or False,
            'recipient_name': recipient_name or 'Quý khách hàng',
            'share_slug': slug,
            'og_version': card_config.version_ts or int(time.time()),
        })
        inst.action_rerender()
        return inst

    def record_share(self):
        """Ghi nhận lượt chia sẻ thẻ, cộng Lead Score và kích hoạt nhánh Automation `shared_card`."""
        now = fields.Datetime.now()
        Event = self.env['mkt.tracking.event'].sudo()
        for rec in self:
            rec.sudo().write({'share_count': (rec.share_count or 0) + 1})
            Event.create({
                'campaign_id': rec.campaign_id.id if rec.campaign_id else False,
                'customer_id': rec.customer_id.id if rec.customer_id else False,
                'lead_id': rec.lead_id.id if rec.lead_id else False,
                'card_instance_id': rec.id,
                'event_type': 'share',
                'occurred_at': now,
            })
            if rec.customer_id:
                rec.customer_id.sudo().write({'lead_score': (rec.customer_id.lead_score or 0) + 15})
                self.env['khach_hang.care_activity'].sudo().create({
                    'customer_id': rec.customer_id.id,
                    'care_date': fields.Date.context_today(rec),
                    'contact_method': 'email',
                    'notes': f'[Marketing Card] Khách hàng vừa chia sẻ thẻ "{rec.card_config_id.name}" (+15 Lead Score).',
                })
            elif rec.lead_id:
                rec.lead_id.sudo().write({
                    'lead_score': (rec.lead_id.lead_score or 0) + 15,
                    'interest_level': 'high',
                })
            # Đánh thức các nhánh Automation đang chờ trigger `shared_card`
            self.env['mkt.automation.flow'].sudo()._handle_behavior_event(
                'shared_card', customer_id=rec.customer_id.id if rec.customer_id else False,
                lead_id=rec.lead_id.id if rec.lead_id else False,
                campaign_id=rec.campaign_id.id if rec.campaign_id else False,
            )
