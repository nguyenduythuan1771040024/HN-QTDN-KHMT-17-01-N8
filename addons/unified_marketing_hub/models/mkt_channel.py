# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import models, fields, api


class MktChannelAccount(models.Model):
    _name = 'mkt.channel.account'
    _description = 'Tài Khoản Kênh Phát Hành Marketing'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'channel_type, name'

    name = fields.Char(string='Tên tài khoản kênh', required=True, tracking=True)
    code = fields.Char(string='Mã kênh', required=True, index=True)
    channel_type = fields.Selection([
        ('email', 'Email (SMTP / SES / SendGrid)'),
        ('sms', 'SMS Brandname (eSMS / Twilio)'),
        ('zalo_zns', 'Zalo ZNS / OTT'),
        ('facebook', 'Facebook Page'),
        ('instagram', 'Instagram Business'),
        ('linkedin', 'LinkedIn Organization'),
        ('youtube', 'YouTube Channel'),
        ('zalo_oa', 'Zalo Official Account'),
        ('web_push', 'Web Push Notification'),
    ], string='Loại kênh', required=True, tracking=True)

    mode = fields.Selection([
        ('sandbox', 'Sandbox (Mô phỏng chạy thật tại local)'),
        ('production', 'Production (Kết nối cổng thật)'),
    ], string='Chế độ vận hành', default='sandbox', required=True, tracking=True)

    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, required=True)
    don_vi_id = fields.Many2one('don_vi', string='Phòng ban sở hữu')
    owner_id = fields.Many2one('nhan_vien', string='Nhân sự phụ trách kênh')

    sender_identity = fields.Char(string='Định danh người gửi (Email / Brandname / Page ID)', tracking=True)
    api_endpoint = fields.Char(string='API Endpoint (Production)')
    api_key = fields.Char(string='API Key / Access Token', groups='base.group_system')
    webhook_secret = fields.Char(string='Webhook HMAC Secret', groups='base.group_system')

    # Email deliverability
    spf_dkim_verified = fields.Boolean(string='Đã xác thực SPF / DKIM / DMARC', default=True)

    # SMS / ZNS wallet & pricing
    wallet_balance = fields.Float(string='Số dư ví (VNĐ)', default=5_000_000.0, tracking=True)
    unit_cost = fields.Float(string='Đơn giá / segment hoặc tin (VNĐ)', default=550.0)

    # Social OAuth token lifecycle
    token_expires_at = fields.Datetime(string='Hạn OAuth Token')
    health_status = fields.Selection([
        ('ok', 'Hoạt động ổn định'),
        ('expiring_soon', 'Sắp hết hạn Token (<7 ngày)'),
        ('expired', 'Token đã hết hạn'),
        ('low_balance', 'Số dư ví thấp'),
        ('error', 'Lỗi kết nối'),
    ], string='Trạng thái sức khỏe', compute='_compute_health_status', store=True)
    last_health_check = fields.Datetime(string='Kiểm tra gần nhất', readonly=True)
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        'UNIQUE(code, company_id)',
        'Mã tài khoản kênh phải là duy nhất trong cùng công ty!',
    )

    @api.depends('channel_type', 'token_expires_at', 'wallet_balance', 'unit_cost', 'spf_dkim_verified', 'mode')
    def _compute_health_status(self):
        now = fields.Datetime.now()
        warn_cutoff = now + timedelta(days=7)
        for rec in self:
            if rec.channel_type in ('facebook', 'instagram', 'linkedin', 'youtube', 'zalo_oa') and rec.token_expires_at:
                if rec.token_expires_at <= now:
                    rec.health_status = 'expired'
                    continue
                if rec.token_expires_at <= warn_cutoff:
                    rec.health_status = 'expiring_soon'
                    continue
            if rec.channel_type in ('sms', 'zalo_zns') and rec.wallet_balance < max(rec.unit_cost * 20, 50_000):
                rec.health_status = 'low_balance'
                continue
            if rec.channel_type == 'email' and rec.mode == 'production' and not rec.spf_dkim_verified:
                rec.health_status = 'error'
                continue
            rec.health_status = 'ok'

    def action_run_health_check(self):
        now = fields.Datetime.now()
        self._compute_health_status()
        self.write({'last_health_check': now})
        return True

    @api.model
    def _cron_check_channel_health(self):
        accounts = self.search([('active', '=', True)])
        accounts.action_run_health_check()
        for acc in accounts.filtered(lambda a: a.health_status in ('expiring_soon', 'expired', 'low_balance')):
            acc.message_post(
                body=f'⚠️ Cảnh báo sức khỏe kênh <b>{acc.name}</b>: trạng thái <b>{acc.health_status}</b>. '
                     f'Vui lòng gia hạn OAuth Token hoặc nạp thêm ví trước khi chạy chiến dịch.'
            )
