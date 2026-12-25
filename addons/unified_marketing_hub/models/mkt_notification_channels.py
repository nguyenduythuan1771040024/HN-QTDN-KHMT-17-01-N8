# -*- coding: utf-8 -*-
"""
Các mô hình kênh thời gian thực kế thừa kiến trúc NotificationService_CQRS:
- mkt.inapp.notification: Hộp thư thông báo In-App cho Cổng Web Khách hàng (:3000) & Odoo nội bộ.
- mkt.webpush.subscription: Lưu trữ đăng ký W3C Web Push (VAPID) của trình duyệt khách hàng.
"""
from odoo import models, fields, api


class MktInAppNotification(models.Model):
    _name = 'mkt.inapp.notification'
    _description = 'Hộp Thư Thông Báo In-App (Cổng Khách Hàng & ERP)'
    _order = 'create_date desc, id desc'

    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng nhận', index=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string='Nhân viên nội bộ nhận', index=True, ondelete='cascade')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch nguồn', ondelete='set null', index=True)
    dispatch_id = fields.Many2one('mkt.dispatch.queue', string='Bản ghi phát tán', ondelete='set null')

    event_code = fields.Selection([
        ('campaign', 'Ưu đãi & Chiến dịch'),
        ('order_update', 'Cập nhật Đơn hàng'),
        ('promo', 'Mã khuyến mãi / Thẻ VIP'),
        ('system', 'Thông báo hệ thống'),
    ], string='Phân loại', default='campaign', required=True, index=True)

    title = fields.Char(string='Tiêu đề thông báo', required=True)
    content = fields.Text(string='Nội dung chi tiết')
    cta_url = fields.Char(string='Liên kết hành động')

    is_read = fields.Boolean(string='Đã đọc', default=False, index=True)
    read_at = fields.Datetime(string='Thời điểm đọc')

    def action_mark_read(self):
        now = fields.Datetime.now()
        self.filtered(lambda r: not r.is_read).write({'is_read': True, 'read_at': now})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        # Đẩy thông báo thời gian thực vào Odoo bus.bus cho nhân viên nội bộ (nếu có user_id)
        if 'bus.bus' in self.env:
            Bus = self.env['bus.bus'].sudo()
            for rec in records:
                if rec.user_id and rec.user_id.partner_id:
                    try:
                        Bus._sendone(rec.user_id.partner_id, 'simple_notification', {
                            'title': rec.title,
                            'message': (rec.content or '')[:180],
                            'type': 'info',
                            'sticky': False,
                        })
                    except Exception:
                        pass
        return records


class MktWebPushSubscription(models.Model):
    _name = 'mkt.webpush.subscription'
    _description = 'Đăng Ký Thông Báo Trình Duyệt (W3C Web Push / VAPID)'
    _order = 'create_date desc, id desc'

    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', index=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string='Người dùng ERP', index=True, ondelete='cascade')
    endpoint = fields.Char(string='Push Endpoint URL', required=True, index=True)
    p256dh = fields.Char(string='P256DH Public Key', required=True)
    auth_key = fields.Char(string='Auth Secret Key', required=True)
    user_agent = fields.Char(string='Trình duyệt / Thiết bị')
    active = fields.Boolean(string='Đang hoạt động', default=True, index=True)
    last_used_at = fields.Datetime(string='Gửi gần nhất')

    _endpoint_unique = models.Constraint('UNIQUE(endpoint)', 'Push Endpoint này đã được đăng ký!')
