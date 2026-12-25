# -*- coding: utf-8 -*-
"""Dynamic, No-Code Visual & Static Segmentation Engine với chuẩn hóa E.164/Email và 11 Preset B2B IT."""
import ast
from datetime import datetime, timedelta
from odoo import models, fields, api
from odoo.exceptions import ValidationError
from ..services.ai_marketing import parse_vietnamese_to_segment_filters
from ..services.normalizer import normalize_email, normalize_phone_e164


class MktSegment(models.Model):
    _name = 'mkt.segment'
    _description = 'Phân Khúc Khách Hàng (No-Code / Dynamic / Static CDP)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Tên phân khúc', required=True, tracking=True)
    code = fields.Char(string='Mã phân khúc', index=True)
    description = fields.Text(string='Mô tả tiêu chí')
    nl_query = fields.Char(
        string='Mô tả tệp khách bằng Tiếng Việt (AI)',
        help='VD: "Khách hàng nguy cơ rời bỏ cao có từ 2 đơn hàng và đã kết nối Telegram" hoặc "Lead nóng quan tâm cao có điểm từ 30".',
    )
    nl_parse_note = fields.Char(string='Kết quả phân tích bộ lọc AI', readonly=True)

    target_model = fields.Selection([
        ('khach_hang.customer', 'Khách Hàng Chính Thức (CRM)'),
        ('khach_hang.potential_customer', 'Khách Hàng Tiềm Năng (Lead)'),
        ('both', 'Hợp nhất Khách hàng & Lead (Đa nguồn)'),
    ], string='Nguồn dữ liệu đích', required=True, default='khach_hang.customer', tracking=True)

    is_dynamic = fields.Boolean(string='Phân khúc động (Tự cập nhật theo bộ lọc)', default=True)
    use_visual_filters = fields.Boolean(
        string='Dùng bộ lọc trực quan (Không cần viết code)',
        default=False,
        help='Bật để lọc khách hàng bằng các ô chọn đơn giản thay vì cú pháp Odoo Domain.',
    )
    domain_filter = fields.Text(
        string='Bộ lọc nâng cao (Odoo Domain)',
        default='[]',
        help="VD: [('churn_risk_label', '=', 'high')] hoặc [('interest_level', '=', 'high')]",
    )
    preset_rule = fields.Selection([
        ('custom', 'Tùy chỉnh (Bộ lọc trực quan / Domain / Tĩnh)'),
        ('all_customers', 'Toàn bộ Khách hàng CRM'),
        ('churn_high', 'Khách hàng nguy cơ rời bỏ cao/trung bình (Win-back)'),
        ('vip_customers', 'Khách hàng VIP (≥ 1 đơn hàng)'),
        ('unpaid_invoice_customers', 'Khách hàng có Hóa đơn chưa thanh toán / quá hạn'),
        ('dormant_60d', 'Khách hàng ngủ đông (> 60 ngày chưa có đơn mới)'),
        ('upsell_candidates', 'Khách hàng mua gói đơn lẻ (Cơ hội Upsell ERP)'),
        ('telegram_connected', 'Khách hàng đã kết nối Telegram Bot'),
        ('hot_leads', 'Lead tiềm năng mức quan tâm Cao'),
        ('stale_hot_leads', 'Lead nóng > 3 ngày chưa có chăm sóc mới'),
        ('all_leads', 'Toàn bộ Khách hàng tiềm năng (Lead)'),
        ('all_unified', 'Toàn bộ Khách hàng + Lead hợp nhất'),
    ], string='Mẫu phân khúc nhanh B2B IT', default='custom')

    # Bộ lọc trực quan No-Code (dành cho Chuyên viên Marketing)
    filter_churn_risk = fields.Selection([
        ('any', 'Tất cả mức rủi ro'),
        ('high', 'Nguy cơ rời bỏ Cao'),
        ('medium', 'Nguy cơ rời bỏ Trung bình'),
        ('low', 'Ổn định (Thấp)'),
    ], string='Mức rủi ro rời bỏ', default='any')
    filter_min_orders = fields.Integer(string='Số đơn hàng tối thiểu (>=)', default=0)
    filter_min_lead_score = fields.Integer(string='Điểm tương tác tối thiểu (>=)', default=0)
    filter_dormant_days = fields.Integer(string='Chưa mua hàng tối thiểu (số ngày)', default=0)
    filter_lead_interest = fields.Selection([
        ('any', 'Tất cả mức quan tâm'),
        ('high', 'Quan tâm Cao'),
        ('medium', 'Quan tâm Trung bình'),
        ('low', 'Quan tâm Thấp'),
    ], string='Mức quan tâm Lead', default='any')
    filter_lead_source = fields.Selection([
        ('any', 'Tất cả nguồn Lead'),
        ('advertising', 'Quảng cáo / Marketing'),
        ('referral', 'Giới thiệu'),
        ('self_search', 'Tự tìm kiếm'),
    ], string='Nguồn Lead', default='any')
    filter_require_channel = fields.Selection([
        ('any', 'Không giới hạn kênh'),
        ('email', 'Bắt buộc có Email hợp lệ'),
        ('phone', 'Bắt buộc có SĐT hợp lệ'),
        ('telegram', 'Bắt buộc có Telegram Chat ID'),
    ], string='Điều kiện kênh liên hệ', default='any')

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

    @api.constrains('domain_filter', 'is_dynamic', 'use_visual_filters')
    def _check_domain_filter(self):
        for rec in self:
            if rec.is_dynamic and not rec.use_visual_filters and rec.domain_filter:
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

    def _filter_visual(self):
        """Chạy bộ lọc trực quan No-Code cho Khách hàng và/hoặc Lead mà không cần viết Python Domain."""
        self.ensure_one()
        Customer = self.env['khach_hang.customer'].sudo()
        Lead = self.env['khach_hang.potential_customer'].sudo()
        Order = self.env['khach_hang.order'].sudo()
        customers = Customer.browse()
        leads = Lead.browse()

        if self.target_model in ('khach_hang.customer', 'both'):
            c_dom = []
            if self.filter_churn_risk and self.filter_churn_risk != 'any':
                c_dom.append(('churn_risk_label', '=', self.filter_churn_risk))
            if self.filter_min_orders and self.filter_min_orders > 0:
                c_dom.append(('order_count', '>=', self.filter_min_orders))
            if self.filter_min_lead_score and self.filter_min_lead_score > 0:
                c_dom.append(('lead_score', '>=', self.filter_min_lead_score))
            if self.filter_require_channel == 'telegram':
                c_dom.append(('telegram_chat_id', '!=', False))
            customers = Customer.search(c_dom)
            if self.filter_dormant_days and self.filter_dormant_days > 0:
                cutoff = datetime.utcnow() - timedelta(days=int(self.filter_dormant_days))
                active_cust_ids = set(Order.search([
                    ('state', '!=', 'cancel'),
                    ('date_order', '>=', cutoff),
                ]).mapped('customer_id').ids)
                customers = customers.filtered(lambda c: c.id not in active_cust_ids)

        if self.target_model in ('khach_hang.potential_customer', 'both'):
            l_dom = []
            if self.filter_lead_interest and self.filter_lead_interest != 'any':
                l_dom.append(('interest_level', '=', self.filter_lead_interest))
            if self.filter_lead_source and self.filter_lead_source != 'any':
                l_dom.append(('source', '=', self.filter_lead_source))
            if self.filter_min_lead_score and self.filter_min_lead_score > 0:
                l_dom.append(('lead_score', '>=', self.filter_min_lead_score))
            leads = Lead.search(l_dom)

        return customers, leads

    def get_matched_records(self):
        """Trả về danh sách ứng viên thống nhất từ 1 hoặc cả 2 model CRM."""
        self.ensure_one()
        Customer = self.env['khach_hang.customer'].sudo()
        Lead = self.env['khach_hang.potential_customer'].sudo()
        Order = self.env['khach_hang.order'].sudo()
        Invoice = self.env['khach_hang.invoice'].sudo()

        customers = Customer.browse()
        leads = Lead.browse()

        if self.preset_rule == 'all_customers':
            customers = Customer.search([])
        elif self.preset_rule == 'churn_high':
            customers = Customer.search([('churn_risk_label', 'in', ('high', 'medium'))])
        elif self.preset_rule == 'vip_customers':
            customers = Customer.search([('order_count', '>=', 1)])
        elif self.preset_rule == 'unpaid_invoice_customers':
            unpaid_cids = Invoice.search([('state', 'in', ('unpaid', 'overdue'))]).mapped('customer_id').ids
            customers = Customer.browse(list(set(unpaid_cids)))
        elif self.preset_rule == 'dormant_60d':
            cutoff = datetime.utcnow() - timedelta(days=60)
            active_cids = set(Order.search([('state', '!=', 'cancel'), ('date_order', '>=', cutoff)]).mapped('customer_id').ids)
            customers = Customer.search([]).filtered(lambda c: c.id not in active_cids)
        elif self.preset_rule == 'upsell_candidates':
            customers = Customer.search([('order_count', '=', 1)])
        elif self.preset_rule == 'telegram_connected':
            customers = Customer.search([('telegram_chat_id', '!=', False), ('mkt_enable_telegram', '=', True)])
        elif self.preset_rule == 'hot_leads':
            leads = Lead.search([('interest_level', '=', 'high')])
        elif self.preset_rule == 'stale_hot_leads':
            cutoff_3d = datetime.utcnow() - timedelta(days=3)
            leads = Lead.search([('interest_level', '=', 'high'), ('write_date', '<=', cutoff_3d)])
        elif self.preset_rule == 'all_leads':
            leads = Lead.search([])
        elif self.preset_rule == 'all_unified':
            customers = Customer.search([])
            leads = Lead.search([])
        else:
            if self.use_visual_filters:
                customers, leads = self._filter_visual()
            elif self.is_dynamic:
                dom = self._parse_domain()
                if self.target_model == 'khach_hang.customer':
                    try:
                        customers = Customer.search(dom)
                    except Exception as e:
                        raise ValidationError(f'Bộ lọc Domain của phân khúc "{self.name}" không hợp lệ cho Khách hàng: {e}')
                elif self.target_model == 'khach_hang.potential_customer':
                    try:
                        leads = Lead.search(dom)
                    except Exception as e:
                        raise ValidationError(f'Bộ lọc Domain của phân khúc "{self.name}" không hợp lệ cho Lead: {e}')
                else:
                    if not dom:
                        customers = Customer.search([])
                        leads = Lead.search([])
                    else:
                        matched_any = False
                        try:
                            customers = Customer.search(dom)
                            matched_any = True
                        except Exception:
                            customers = Customer.browse()
                        try:
                            leads = Lead.search(dom)
                            matched_any = True
                        except Exception:
                            leads = Lead.browse()
                        if not matched_any:
                            raise ValidationError(f'Bộ lọc Domain của phân khúc "{self.name}" không khớp trường nào của Khách hàng hay Lead.')
            else:
                if self.target_model in ('khach_hang.customer', 'both'):
                    customers = self.static_customer_ids
                if self.target_model in ('khach_hang.potential_customer', 'both'):
                    leads = self.static_lead_ids

        items = []
        req_ch = self.filter_require_channel if (self.preset_rule == 'custom' and self.use_visual_filters) else 'any'
        for c in customers:
            em = normalize_email(c.email)
            ph = normalize_phone_e164(c.phone)
            tg = (getattr(c, 'telegram_chat_id', '') or '').strip()
            if req_ch == 'email' and not em:
                continue
            if req_ch == 'phone' and not ph:
                continue
            if req_ch == 'telegram' and not tg:
                continue
            items.append({
                'model': 'khach_hang.customer',
                'record': c,
                'customer_id': c.id,
                'lead_id': False,
                'name': c.name or '',
                'email': em,
                'phone': ph,
                'telegram_chat_id': tg,
            })
        for l in leads:
            contact = (l.contact_info or '').strip()
            email_val = normalize_email(l.email_normalized or (contact if '@' in contact else ''))
            phone_val = normalize_phone_e164(l.phone_e164 or (contact if contact and '@' not in contact else ''))
            if req_ch == 'email' and not email_val:
                continue
            if req_ch == 'phone' and not phone_val:
                continue
            if req_ch == 'telegram':
                continue
            items.append({
                'model': 'khach_hang.potential_customer',
                'record': l,
                'customer_id': False,
                'lead_id': l.id,
                'name': l.name or '',
                'email': email_val,
                'phone': phone_val,
                'telegram_chat_id': '',
            })
        return items

    @api.depends(
        'target_model', 'is_dynamic', 'use_visual_filters', 'domain_filter', 'preset_rule',
        'static_customer_ids', 'static_lead_ids', 'filter_churn_risk', 'filter_min_orders',
        'filter_min_lead_score', 'filter_dormant_days', 'filter_lead_interest',
        'filter_lead_source', 'filter_require_channel',
    )
    def _compute_member_stats(self):
        for rec in self:
            try:
                items = rec.get_matched_records()
            except Exception:
                items = []
            rec.member_count = len(items)
            rec.valid_email_count = len({i['email'] for i in items if i['email']})
            rec.valid_phone_count = len({i['phone'] for i in items if i['phone']})

    def action_ai_parse_nl_segment(self):
        """AI-04: Chuyển câu mô tả Tiếng Việt thành Bộ lọc No-Code an toàn (Whitelist, không eval)."""
        self.ensure_one()
        if not (self.nl_query or '').strip():
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Thiếu mô tả tiếng Việt',
                    'message': 'Hãy nhập mô tả tệp khách hàng (VD: "Khách rời bỏ cao có từ 1 đơn và đã nối Telegram").',
                    'type': 'warning',
                    'sticky': False,
                },
            }
        parsed = parse_vietnamese_to_segment_filters(self.env, self.nl_query)
        vals = dict(parsed['vals'])
        vals['nl_parse_note'] = parsed['summary']
        self.write(vals)
        items = self.get_matched_records()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'AI đã tạo Bộ lọc No-Code thành công',
                'message': f'{parsed["summary"]} → Khớp {len(items)} hồ sơ.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_preview_audience(self):
        self.ensure_one()
        items = self.get_matched_records()
        emails = len({i['email'] for i in items if i['email']})
        phones = len({i['phone'] for i in items if i['phone']})
        tgs = len({i['telegram_chat_id'] for i in items if i.get('telegram_chat_id')})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': f'Phân khúc: {self.name}',
                'message': f'Khớp {len(items)} hồ sơ | {emails} Email | {phones} SĐT E.164 | {tgs} Telegram hợp lệ.',
                'type': 'info',
                'sticky': False,
            },
        }
