# -*- coding: utf-8 -*-
"""Tài khoản kênh phát hành đa kênh (6+2 kênh theo kiến trúc NotificationService_CQRS + Circuit Breaker & Rate Limit)."""
import os
from datetime import datetime, timedelta
from markupsafe import Markup
from odoo import models, fields, api


def _load_local_env_secrets():
    """Đọc tệp bí mật cục bộ `.mkt.env.local` (đã nằm trong .gitignore — không bao giờ commit lên Git)."""
    env_map = {}
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
    env_path = os.path.join(root, '.mkt.env.local')
    if not os.path.isfile(env_path):
        return env_map
    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith('#') or '=' not in s:
                    continue
                k, v = s.split('=', 1)
                env_map[k.strip()] = v.strip()
    except Exception:
        pass
    return env_map


class MktChannelAccount(models.Model):
    _name = 'mkt.channel.account'
    _description = 'Tài Khoản Kênh Phát Hành Marketing & Thông Báo'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'channel_type, name'

    name = fields.Char(string='Tên tài khoản kênh', required=True, tracking=True)
    code = fields.Char(string='Mã kênh', required=True, index=True)
    channel_type = fields.Selection([
        ('email', 'Email (SMTP / STARTTLS)'),
        ('telegram', 'Telegram Bot API'),
        ('zalo_zns', 'Zalo ZNS (OpenAPI v2)'),
        ('web_push', 'Thông báo trình duyệt (Web Push VAPID)'),
        ('in_app', 'Thông báo trong ứng dụng (In-App Inbox)'),
        ('webhook', 'Discord / Slack Webhook'),
        ('sms', 'SMS Brandname'),
        ('facebook', 'Facebook Page'),
        ('instagram', 'Instagram Business'),
        ('linkedin', 'LinkedIn Organization'),
        ('youtube', 'YouTube Channel'),
        ('zalo_oa', 'Zalo Official Account'),
    ], string='Loại kênh', required=True, tracking=True)

    mode = fields.Selection([
        ('sandbox', 'Chế độ thử nghiệm (Sandbox)'),
        ('production', 'Kết nối thật (Production)'),
    ], string='Chế độ vận hành', default='sandbox', required=True, tracking=True)

    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, required=True)
    don_vi_id = fields.Many2one('don_vi', string='Phòng ban sở hữu')
    owner_id = fields.Many2one('nhan_vien', string='Nhân sự phụ trách kênh')

    sender_identity = fields.Char(string='Định danh người gửi (Email / Brandname / Bot)', tracking=True)
    api_endpoint = fields.Char(string='Endpoint / Webhook URL')
    api_key = fields.Char(
        string='API Key / Bot Token / Access Token',
        groups='unified_marketing_hub.group_marketing_manager,base.group_system',
    )
    webhook_secret = fields.Char(
        string='Khóa ký Webhook (HMAC-SHA256)',
        groups='unified_marketing_hub.group_marketing_manager,base.group_system',
    )

    # SMTP trực tiếp (Google SMTP / Custom STARTTLS)
    smtp_host = fields.Char(string='Máy chủ SMTP (VD: smtp.gmail.com)')
    smtp_port = fields.Integer(string='Cổng SMTP', default=587)
    smtp_username = fields.Char(string='Tài khoản gửi SMTP')
    smtp_password = fields.Char(
        string='Mật khẩu ứng dụng SMTP',
        groups='unified_marketing_hub.group_marketing_manager,base.group_system',
    )

    # Telegram & Web Push VAPID
    default_chat_id = fields.Char(string='Telegram Chat ID mặc định (Kiểm thử / Nội bộ)')
    vapid_subject = fields.Char(string='VAPID Subject (mailto:...)', default='mailto:marketing@dainamtech.vn')
    vapid_public_key = fields.Char(string='VAPID Public Key (Web Push)')
    vapid_private_key = fields.Char(
        string='VAPID Private Key (Web Push)',
        groups='unified_marketing_hub.group_marketing_manager,base.group_system',
    )

    # Chống chịu lỗi doanh nghiệp (Kế thừa NotificationService_CQRS)
    rate_limit_per_sec = fields.Float(string='Giới hạn tốc độ (tin / giây)', default=20.0)
    fallback_channel_id = fields.Many2one(
        'mkt.channel.account',
        string='Kênh dự phòng khi lỗi (Smart Fallback)',
        help='Khi kênh này gặp lỗi hoặc đang ngắt mạch Circuit Breaker, tin ưu tiên cao sẽ tự chuyển qua kênh dự phòng.',
    )
    circuit_state = fields.Selection([
        ('closed', 'Ổn định (CLOSED)'),
        ('open', 'Đang ngắt mạch (OPEN)'),
        ('half_open', 'Đang thăm dò (HALF-OPEN)'),
    ], string='Trạng thái cầu dao (Circuit Breaker)', default='closed', readonly=True)
    consecutive_failures = fields.Integer(string='Số lỗi liên tiếp', default=0, readonly=True)
    failure_threshold = fields.Integer(string='Ngưỡng ngắt mạch (số lần lỗi)', default=3)
    circuit_cooldown_sec = fields.Integer(string='Thời gian ngắt mạch (giây)', default=60)
    circuit_opened_until = fields.Datetime(string='Hồi phục mạch sau', readonly=True)

    # Email deliverability
    spf_dkim_verified = fields.Boolean(string='Đã xác thực SPF / DKIM / DMARC', default=True)

    # SMS / ZNS wallet & pricing
    wallet_balance = fields.Float(string='Số dư ví (VNĐ)', default=5_000_000.0, tracking=True)
    unit_cost = fields.Float(string='Đơn giá / tin (VNĐ)', default=550.0)

    # Social OAuth token lifecycle
    token_expires_at = fields.Datetime(string='Hạn OAuth Token')
    health_status = fields.Selection([
        ('ok', 'Hoạt động ổn định'),
        ('expiring_soon', 'Sắp hết hạn Token (<7 ngày)'),
        ('expired', 'Token đã hết hạn'),
        ('low_balance', 'Số dư ví thấp'),
        ('circuit_open', 'Cầu dao đang ngắt mạch'),
        ('error', 'Lỗi cấu hình / kết nối'),
    ], string='Trạng thái sức khỏe', compute='_compute_health_status', store=True)
    last_health_check = fields.Datetime(string='Kiểm tra gần nhất', readonly=True)
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        'UNIQUE(code, company_id)',
        'Mã tài khoản kênh phải là duy nhất trong cùng công ty!',
    )

    def get_effective_secret(self, field_name):
        """Đọc cấu hình bí mật từ bản ghi DB; nếu trống thì đọc dự phòng từ `.mkt.env.local` (gitignored)."""
        self.ensure_one()
        val = (getattr(self.sudo(), field_name, '') or '').strip()
        if val:
            return val
        env_map = _load_local_env_secrets()
        key_lookup = {
            ('email', 'smtp_password'): 'MKT_EMAIL_SMTP_PASSWORD',
            ('telegram', 'api_key'): 'MKT_TELEGRAM_BOT_TOKEN',
            ('webhook', 'api_endpoint'): 'MKT_DISCORD_WEBHOOK_URL',
            ('web_push', 'vapid_public_key'): 'MKT_VAPID_PUBLIC_KEY',
            ('web_push', 'vapid_private_key'): 'MKT_VAPID_PRIVATE_KEY',
            ('zalo_zns', 'api_key'): 'MKT_ZALO_OA_TOKEN',
        }
        env_key = key_lookup.get((self.channel_type, field_name))
        if env_key:
            return (os.environ.get(env_key) or env_map.get(env_key) or '').strip()
        return ''

    def check_circuit_breaker(self, now_utc=None):
        """Trả True nếu cho phép gửi (CLOSED hoặc chuyển sang HALF-OPEN để thăm dò), False nếu đang OPEN."""
        self.ensure_one()
        now = now_utc or datetime.utcnow()
        if self.circuit_state == 'open':
            if self.circuit_opened_until and now < self.circuit_opened_until:
                return False
            self.sudo().write({'circuit_state': 'half_open'})
        return True

    def record_circuit_success(self):
        for rec in self.sudo():
            if rec.circuit_state != 'closed' or rec.consecutive_failures:
                rec.write({
                    'circuit_state': 'closed',
                    'consecutive_failures': 0,
                    'circuit_opened_until': False,
                })

    def record_circuit_failure(self, now_utc=None):
        now = now_utc or datetime.utcnow()
        for rec in self.sudo():
            fails = (rec.consecutive_failures or 0) + 1
            thresh = max(int(rec.failure_threshold or 3), 1)
            if fails >= thresh:
                cooldown = max(int(rec.circuit_cooldown_sec or 60), 10)
                rec.write({
                    'consecutive_failures': fails,
                    'circuit_state': 'open',
                    'circuit_opened_until': now + timedelta(seconds=cooldown),
                })
            else:
                rec.write({'consecutive_failures': fails})

    def action_reset_circuit_breaker(self):
        self.record_circuit_success()
        return True

    @api.depends('channel_type', 'token_expires_at', 'wallet_balance', 'unit_cost', 'spf_dkim_verified', 'mode', 'circuit_state')
    def _compute_health_status(self):
        now = fields.Datetime.now()
        warn_cutoff = now + timedelta(days=7)
        for rec in self:
            if rec.circuit_state == 'open':
                rec.health_status = 'circuit_open'
                continue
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
        for acc in accounts.filtered(lambda a: a.health_status in ('expiring_soon', 'expired', 'low_balance', 'circuit_open')):
            acc.message_post(
                body=Markup(
                    'Cảnh báo sức khỏe kênh <b>%s</b>: trạng thái <b>%s</b>. '
                    'Vui lòng kiểm tra kết nối, gia hạn OAuth Token hoặc nạp thêm ví trước khi chạy chiến dịch.'
                ) % (acc.name, acc.health_status)
            )
