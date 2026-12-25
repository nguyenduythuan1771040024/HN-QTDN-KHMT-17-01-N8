# -*- coding: utf-8 -*-
"""Tuân thủ Luật Bảo vệ dữ liệu cá nhân (91/2025/QH15 & NĐ 356/2025) và NĐ 91/2020/NĐ-CP."""
from odoo import models, fields, api
from odoo.exceptions import AccessError
from ..services.normalizer import normalize_address


class MktConsentLog(models.Model):
    _name = 'mkt.consent.log'
    _description = 'Nhật Ký Bằng Chứng Đồng Ý Dữ Liệu Cá Nhân (Luật 91/2025)'
    _order = 'consent_at desc, id desc'

    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', index=True, ondelete='set null')
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Khách hàng tiềm năng', index=True, ondelete='set null')
    raw_address = fields.Char(string='Địa chỉ gốc (Email / SĐT)')
    normalized_address = fields.Char(string='Địa chỉ chuẩn hóa', required=True, index=True)
    channel_type = fields.Selection([
        ('all', 'Tất cả các kênh'),
        ('email', 'Email Marketing'),
        ('sms', 'SMS Marketing'),
        ('zalo_zns', 'Zalo ZNS / OTT'),
        ('telegram', 'Telegram Bot'),
        ('web_push', 'Web Push Trình duyệt'),
        ('in_app', 'Thông báo In-App'),
        ('webhook', 'Discord / Slack Webhook'),
        ('social', 'Mạng xã hội'),
    ], string='Phạm vi kênh', required=True, default='email', index=True)

    action = fields.Selection([
        ('granted', 'Đã đồng ý (Opt-in rõ ràng)'),
        ('withdrawn', 'Rút lại đồng ý (Opt-out)'),
        ('anonymized', 'Đã khử nhận dạng PII'),
    ], string='Hành động', required=True, default='granted', index=True)

    consent_at = fields.Datetime(string='Thời điểm ghi nhận', required=True, default=fields.Datetime.now, index=True)
    consent_source = fields.Selection([
        ('web_register', 'Đăng ký tài khoản Web Portal'),
        ('web_contact', 'Form liên hệ Web Portal'),
        ('account_portal', 'Trang Quyền riêng tư Web Portal'),
        ('unsubscribe_link', 'Liên kết Hủy đăng ký trong Email/SMS'),
        ('erp_staff', 'Nhân viên ERP nhập có xác nhận văn bản'),
        ('contract', 'Hợp đồng dịch vụ / Đơn hàng'),
        ('api', 'API / Webhook bên thứ ba'),
    ], string='Nguồn thu thập bằng chứng', required=True, default='web_register')

    ip_address = fields.Char(string='Địa chỉ IP / Thiết bị')
    evidence_note = fields.Text(string='Chi tiết bằng chứng đồng ý')
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            ch = vals.get('channel_type', 'email')
            raw = vals.get('raw_address') or vals.get('normalized_address') or ''
            if not vals.get('normalized_address') and raw:
                if ch == 'all':
                    vals['normalized_address'] = normalize_address('email' if '@' in raw else 'sms', raw) or raw.strip().lower()
                else:
                    vals['normalized_address'] = normalize_address(ch, raw) or raw.strip().lower()
            elif vals.get('normalized_address'):
                addr = vals['normalized_address']
                if ch in ('email', 'sms', 'zalo_zns'):
                    vals['normalized_address'] = normalize_address(ch, addr) or addr.strip().lower()
        records = super().create(vals_list)
        Suppression = self.env['mkt.suppression'].sudo()
        for rec in records:
            if rec.action == 'withdrawn':
                Suppression.register_suppression(
                    rec.normalized_address,
                    rec.channel_type,
                    reason='opt_out',
                    note=rec.evidence_note or f'Khách rút lại đồng ý qua {rec.consent_source}',
                    customer_id=rec.customer_id.id if rec.customer_id else False,
                    lead_id=rec.lead_id.id if rec.lead_id else False,
                )
                # Dừng khẩn cấp các luồng Automation đang chạy cho địa chỉ này
                self.env['mkt.participant'].sudo()._exit_participants_for_opt_out(
                    rec.customer_id, rec.lead_id, rec.normalized_address, rec.channel_type
                )
            elif rec.action == 'granted':
                # Gỡ suppression opt_out cho đúng kênh hoặc 'all' (KHÔNG tự gỡ hard_bounce hoặc DNC)
                old_sups = Suppression.search([
                    ('normalized_address', '=', rec.normalized_address),
                    ('channel_type', 'in', (rec.channel_type, 'all')),
                    ('reason', '=', 'opt_out'),
                    ('is_dnc', '=', False),
                    ('active', '=', True),
                ])
                if old_sups:
                    old_sups.write({'active': False})
        return records

    def write(self, vals):
        if not self.env.context.get('allow_consent_remap') and not self.env.su:
            raise AccessError('Nhật ký bằng chứng đồng ý (Luật 91/2025/QH15) là bất biến, không được phép sửa!')
        return super().write(vals)

    def unlink(self):
        if not self.env.su:
            raise AccessError('Nhật ký bằng chứng đồng ý (Luật 91/2025/QH15) không được phép xóa!')
        return super().unlink()


class MktSuppression(models.Model):
    _name = 'mkt.suppression'
    _description = 'Danh Sách Chặn / Opt-out / DNC Theo Kênh'
    _order = 'create_date desc, id desc'

    normalized_address = fields.Char(string='Địa chỉ chuẩn hóa (Email / E.164)', required=True, index=True)
    channel_type = fields.Selection([
        ('all', 'Toàn bộ kênh'),
        ('email', 'Email'),
        ('sms', 'SMS'),
        ('zalo_zns', 'Zalo ZNS'),
        ('telegram', 'Telegram'),
        ('web_push', 'Web Push'),
        ('in_app', 'In-App'),
        ('webhook', 'Webhook'),
        ('social', 'Social'),
    ], string='Kênh bị chặn', required=True, default='email', index=True)

    reason = fields.Selection([
        ('opt_out', 'Khách hủy đăng ký (Opt-out)'),
        ('dnc', 'Danh sách Không quảng cáo (DNC)'),
        ('hard_bounce', 'Hard Bounce (Địa chỉ không tồn tại)'),
        ('soft_bounce_threshold', 'Soft Bounce vượt ngưỡng 5 lần'),
        ('complaint', 'Báo cáo Spam / Khiếu nại'),
        ('anonymized', 'Khách yêu cầu xóa dữ liệu cá nhân'),
    ], string='Lý do chặn', required=True, default='opt_out')

    is_dnc = fields.Boolean(string='Thuộc danh sách DNC (Cấm quảng cáo tuyệt đối)', default=False, index=True)
    soft_bounce_count = fields.Integer(string='Số lần Soft Bounce', default=0)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', ondelete='set null')
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead', ondelete='set null')
    note = fields.Text(string='Ghi chú')
    active = fields.Boolean(string='Đang hiệu lực', default=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            ch = vals.get('channel_type', 'email')
            addr = vals.get('normalized_address') or ''
            if ch in ('email', 'sms', 'zalo_zns'):
                vals['normalized_address'] = normalize_address(ch, addr) or addr.strip().lower()
            else:
                vals['normalized_address'] = normalize_address('email' if '@' in addr else 'sms', addr) or addr.strip().lower()
            if vals.get('reason') == 'dnc':
                vals['is_dnc'] = True
        return super().create(vals_list)

    @api.model
    def register_suppression(self, normalized_address, channel_type, reason='opt_out', note='', customer_id=False, lead_id=False, is_dnc=False):
        if not normalized_address:
            return self.browse()
        if channel_type in ('email', 'sms', 'zalo_zns'):
            norm = normalize_address(channel_type, normalized_address) or normalized_address.strip().lower()
        else:
            norm = normalize_address('email' if '@' in normalized_address else 'sms', normalized_address) or normalized_address.strip().lower()
        existing = self.with_context(active_test=False).search([
            ('normalized_address', '=', norm),
            ('channel_type', '=', channel_type),
        ], limit=1)
        vals = {
            'reason': reason,
            'is_dnc': is_dnc or reason == 'dnc',
            'active': True,
            'note': note or (existing.note if existing else ''),
        }
        if customer_id:
            vals['customer_id'] = customer_id
        if lead_id:
            vals['lead_id'] = lead_id
        if existing:
            existing.write(vals)
            return existing
        vals.update({'normalized_address': norm, 'channel_type': channel_type})
        return self.create(vals)

    @api.model
    def record_soft_bounce(self, normalized_address, channel_type, threshold=5, note=''):
        """Chỉ đưa vào danh sách chặn khi Soft Bounce liên tiếp đạt ngưỡng (>=5), không chặn nhầm khách thật."""
        norm = normalize_address(channel_type, normalized_address) or normalized_address
        rec = self.with_context(active_test=False).search([
            ('normalized_address', '=', norm),
            ('channel_type', '=', channel_type),
        ], limit=1)
        if not rec:
            rec = self.create({
                'normalized_address': norm,
                'channel_type': channel_type,
                'reason': 'soft_bounce_threshold',
                'soft_bounce_count': 1,
                'active': False,  # Chưa đạt ngưỡng -> chưa chặn
                'note': note,
            })
        else:
            new_cnt = (rec.soft_bounce_count or 0) + 1
            rec.write({
                'soft_bounce_count': new_cnt,
                'active': True if new_cnt >= threshold else rec.active,
                'note': note or rec.note,
            })
        return rec
