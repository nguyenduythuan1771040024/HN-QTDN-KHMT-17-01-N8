# -*- coding: utf-8 -*-
"""Dynamic & Static Segmentation Engine với chuẩn hóa E.164/Email và khử trùng đa nguồn."""
import ast
from odoo import models, fields, api
from odoo.exceptions import ValidationError
from ..services.normalizer import normalize_email, normalize_phone_e164


class MktSegment(models.Model):
    _name = 'mkt.segment'
    _description = 'Phân Khúc Khách Hàng (Dynamic / Static CDP)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Tên phân khúc', required=True, tracking=True)
    code = fields.Char(string='Mã phân khúc', index=True)
    description = fields.Text(string='Mô tả tiêu chí')

    target_model = fields.Selection([
        ('khach_hang.customer', 'Khách Hàng Chính Thức (CRM)'),
        ('khach_hang.potential_customer', 'Khách Hàng Tiềm Năng (Lead)'),
        ('both', 'Hợp nhất Khách hàng & Lead (Đa nguồn)'),
    ], string='Nguồn dữ liệu đích', required=True, default='khach_hang.customer', tracking=True)

    is_dynamic = fields.Boolean(string='Phân khúc động (Tự cập nhật theo bộ lọc)', default=True)
    domain_filter = fields.Text(
        string='Bộ lọc động (Odoo Domain)',
        default='[]',
        help="VD: [('churn_risk_label', '=', 'high')] hoặc [('interest_level', '=', 'high')]",
    )
    preset_rule = fields.Selection([
        ('custom', 'Tùy chỉnh theo Domain / Danh sách tĩnh'),
        ('all_customers', 'Toàn bộ Khách hàng CRM'),
        ('churn_high', 'Khách hàng có nguy cơ rời bỏ cao/trung bình (Churn Win-back)'),
        ('vip_customers', 'Khách hàng VIP (≥ 1 đơn hàng)'),
        ('hot_leads', 'Lead tiềm năng mức quan tâm Cao'),
        ('all_leads', 'Toàn bộ Khách hàng tiềm năng (Lead)'),
        ('all_unified', 'Toàn bộ Khách hàng + Lead hợp nhất'),
    ], string='Mẫu phân khúc nhanh', default='custom')

    static_customer_ids = fields.Many2many(
        'khach_hang.customer', 'mkt_segment_customer_rel', 'segment_id', 'customer_id',
        string='Khách hàng chọn tĩnh',
    )
    static_lead_ids = fields.Many2many(
        'khach_hang.potential_customer', 'mkt_segment_lead_rel', 'segment_id', 'lead_id',
        string='Lead chọn tĩnh',
    )

    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, required=True)
    don_vi_id = fields.Many2one('don_vi', string='Phòng ban sở hữu')

    member_count = fields.Integer(string='Tổng bản ghi khớp', compute='_compute_member_stats')
    valid_email_count = fields.Integer(string='Email hợp lệ (đã khử trùng)', compute='_compute_member_stats')
    valid_phone_count = fields.Integer(string='SĐT E.164 hợp lệ (đã khử trùng)', compute='_compute_member_stats')
    active = fields.Boolean(default=True)

    @api.constrains('domain_filter')
    def _check_domain_filter(self):
        for rec in self:
            if rec.is_dynamic and rec.domain_filter:
                try:
                    parsed = ast.literal_eval(rec.domain_filter.strip())
                    if not isinstance(parsed, list):
                        raise ValidationError('Bộ lọc Domain phải là một danh sách Python hợp lệ, ví dụ: [].')
                except ValidationError:
                    raise
                except Exception as e:
                    raise ValidationError(f'Cú pháp Domain Filter không hợp lệ: {e}')

    def _parse_domain(self):
        self.ensure_one()
        if not self.domain_filter:
            return []
        try:
            parsed = ast.literal_eval(self.domain_filter.strip())
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []

    def get_matched_records(self):
        """
        Trả về danh sách ứng viên thống nhất từ 1 hoặc cả 2 model CRM.
        Mỗi phần tử là dict: {
            'model': 'khach_hang.customer' | 'khach_hang.potential_customer',
            'record': recordset(1),
            'customer_id': int|False,
            'lead_id': int|False,
            'name': str,
            'email': normalized_email,
            'phone': normalized_e164,
        }
        """
        self.ensure_one()
        Customer = self.env['khach_hang.customer'].sudo()
        Lead = self.env['khach_hang.potential_customer'].sudo()

        customers = Customer.browse()
        leads = Lead.browse()

        if self.preset_rule == 'all_customers':
            customers = Customer.search([])
        elif self.preset_rule == 'churn_high':
            customers = Customer.search([('churn_risk_label', 'in', ('high', 'medium'))])
        elif self.preset_rule == 'vip_customers':
            customers = Customer.search([('order_count', '>=', 1)])
        elif self.preset_rule == 'hot_leads':
            leads = Lead.search([('interest_level', '=', 'high')])
        elif self.preset_rule == 'all_leads':
            leads = Lead.search([])
        elif self.preset_rule == 'all_unified':
            customers = Customer.search([])
            leads = Lead.search([])
        else:
            if self.is_dynamic:
                dom = self._parse_domain()
                if self.target_model in ('khach_hang.customer', 'both'):
                    try:
                        customers = Customer.search(dom if self.target_model == 'khach_hang.customer' else [])
                    except Exception:
                        customers = Customer.search([])
                if self.target_model in ('khach_hang.potential_customer', 'both'):
                    try:
                        leads = Lead.search(dom if self.target_model == 'khach_hang.potential_customer' else [])
                    except Exception:
                        leads = Lead.search([])
            else:
                if self.target_model in ('khach_hang.customer', 'both'):
                    customers = self.static_customer_ids
                if self.target_model in ('khach_hang.potential_customer', 'both'):
                    leads = self.static_lead_ids

        items = []
        for c in customers:
            items.append({
                'model': 'khach_hang.customer',
                'record': c,
                'customer_id': c.id,
                'lead_id': False,
                'name': c.name or '',
                'email': normalize_email(c.email),
                'phone': normalize_phone_e164(c.phone),
            })
        for l in leads:
            contact = (l.contact_info or '').strip()
            email_val = normalize_email(l.email_normalized or (contact if '@' in contact else ''))
            phone_val = normalize_phone_e164(l.phone_e164 or (contact if contact and '@' not in contact else ''))
            items.append({
                'model': 'khach_hang.potential_customer',
                'record': l,
                'customer_id': False,
                'lead_id': l.id,
                'name': l.name or '',
                'email': email_val,
                'phone': phone_val,
            })
        return items

    @api.depends('target_model', 'is_dynamic', 'domain_filter', 'preset_rule', 'static_customer_ids', 'static_lead_ids')
    def _compute_member_stats(self):
        for rec in self:
            try:
                items = rec.get_matched_records()
            except Exception:
                items = []
            rec.member_count = len(items)
            rec.valid_email_count = len({i['email'] for i in items if i['email']})
            rec.valid_phone_count = len({i['phone'] for i in items if i['phone']})

    def action_preview_audience(self):
        self.ensure_one()
        items = self.get_matched_records()
        emails = len({i['email'] for i in items if i['email']})
        phones = len({i['phone'] for i in items if i['phone']})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': f'Phân khúc: {self.name}',
                'message': f'Khớp {len(items)} hồ sơ | {emails} Email hợp lệ (đã khử trùng) | {phones} SĐT E.164 hợp lệ.',
                'type': 'info',
                'sticky': False,
            },
        }
