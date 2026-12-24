# -*- coding: utf-8 -*-
"""
Lớp liên thông 2 chiều giữa Unified Marketing Hub với TOÀN BỘ phân hệ ERP hiện hữu:
- customer_management: khach_hang.customer, khach_hang.potential_customer, khach_hang.order, khach_hang.invoice, khach_hang.feedback
- task_management: task.management.task
- quan_ly_van_ban: van_ban_di
- chatbot_support: chatbot.conversation, chatbot.ai.summary
"""
import logging
from odoo import models, fields, api
from ..services.normalizer import normalize_email, normalize_phone_e164

_logger = logging.getLogger(__name__)


class CustomerMarketingBridge(models.Model):
    _inherit = 'khach_hang.customer'

    email_normalized = fields.Char(string='Email chuẩn hóa', compute='_compute_normalized_contacts', store=True, index=True)
    phone_e164 = fields.Char(string='SĐT chuẩn E.164', compute='_compute_normalized_contacts', store=True, index=True)
    lead_score = fields.Integer(string='Điểm tương tác Marketing (Lead Score)', default=0)

    mkt_campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch Marketing nguồn', ondelete='set null')
    utm_source = fields.Char(string='UTM Source')
    utm_medium = fields.Char(string='UTM Medium')
    utm_campaign = fields.Char(string='UTM Campaign')

    mkt_dnc = fields.Boolean(string='Thuộc danh sách DNC (Không quảng cáo)', default=False)
    mkt_opt_out_email = fields.Boolean(string='Hủy nhận Email Marketing', compute='_compute_marketing_prefs')
    mkt_opt_out_sms = fields.Boolean(string='Hủy nhận SMS/ZNS Marketing', compute='_compute_marketing_prefs')
    mkt_has_email_consent = fields.Boolean(string='Có Consent Email (Luật 91/2025)', compute='_compute_marketing_prefs')
    mkt_has_sms_consent = fields.Boolean(string='Có Consent SMS/ZNS (Luật 91/2025)', compute='_compute_marketing_prefs')

    mkt_dispatch_ids = fields.One2many('mkt.dispatch.queue', 'customer_id', string='Lịch sử nhận tin Marketing')
    mkt_consent_ids = fields.One2many('mkt.consent.log', 'customer_id', string='Bằng chứng đồng ý (Consent Log)')
    mkt_card_ids = fields.One2many('mkt.card.instance', 'customer_id', string='Thẻ Marketing Card đã nhận')

    @api.depends('email', 'phone')
    def _compute_normalized_contacts(self):
        for rec in self:
            rec.email_normalized = normalize_email(rec.email)
            rec.phone_e164 = normalize_phone_e164(rec.phone)

    def _compute_marketing_prefs(self):
        Sup = self.env['mkt.suppression'].sudo()
        Consent = self.env['mkt.consent.log'].sudo()
        for rec in self:
            em = rec.email_normalized
            ph = rec.phone_e164
            rec.mkt_opt_out_email = bool(em and Sup.search_count([
                ('normalized_address', '=', em), ('active', '=', True),
                '|', ('is_dnc', '=', True), ('channel_type', 'in', ('email', 'all')),
            ]))
            rec.mkt_opt_out_sms = bool(ph and Sup.search_count([
                ('normalized_address', '=', ph), ('active', '=', True),
                '|', ('is_dnc', '=', True), ('channel_type', 'in', ('sms', 'zalo_zns', 'all')),
            ]))
            em_last = Consent.search([
                ('normalized_address', '=', em), ('channel_type', 'in', ('email', 'all')),
            ], order='consent_at desc, id desc', limit=1) if em else False
            ph_last = Consent.search([
                ('normalized_address', '=', ph), ('channel_type', 'in', ('sms', 'zalo_zns', 'all')),
            ], order='consent_at desc, id desc', limit=1) if ph else False
            rec.mkt_has_email_consent = bool(em_last and em_last.action == 'granted' and not rec.mkt_opt_out_email)
            rec.mkt_has_sms_consent = bool(ph_last and ph_last.action == 'granted' and not rec.mkt_opt_out_sms)

    def write(self, vals):
        res = super().write(vals)
        if vals.get('mkt_dnc'):
            Sup = self.env['mkt.suppression'].sudo()
            for rec in self:
                for addr in (rec.email_normalized, rec.phone_e164):
                    if addr:
                        Sup.register_suppression(addr, 'all', reason='dnc', is_dnc=True, customer_id=rec.id)
        # Khi Churn Risk đạt mức High -> tự động kích hoạt các luồng Automation Win-back khớp điều kiện
        if vals.get('churn_risk_label') == 'high' and not self.env.context.get('skip_mkt_automation'):
            flows = self.env['mkt.automation.flow'].sudo().search([
                ('state', '=', 'running'),
                ('target_model', '=', 'khach_hang.customer'),
            ])
            for rec in self:
                for flow in flows:
                    flow.enroll_record(rec)
        return res

    def action_grant_marketing_consent(self):
        """Ghi nhận bằng chứng đồng ý nhận tin (Luật 91/2025/QH15) do nhân viên xác nhận."""
        Consent = self.env['mkt.consent.log'].sudo()
        for rec in self:
            if rec.email_normalized:
                Consent.create({
                    'customer_id': rec.id,
                    'raw_address': rec.email,
                    'normalized_address': rec.email_normalized,
                    'channel_type': 'email',
                    'action': 'granted',
                    'consent_source': 'erp_staff',
                    'evidence_note': f'Nhân viên {self.env.user.name} xác nhận khách đồng ý nhận Email.',
                })
            if rec.phone_e164:
                Consent.create({
                    'customer_id': rec.id,
                    'raw_address': rec.phone,
                    'normalized_address': rec.phone_e164,
                    'channel_type': 'sms',
                    'action': 'granted',
                    'consent_source': 'erp_staff',
                    'evidence_note': f'Nhân viên {self.env.user.name} xác nhận khách đồng ý nhận SMS/ZNS.',
                })
        return True

    def action_anonymize_personal_data(self):
        """Quyền yêu cầu xóa / khử nhận dạng dữ liệu cá nhân theo Luật 91/2025/QH15 & NĐ 356/2025."""
        Consent = self.env['mkt.consent.log'].sudo()
        Sup = self.env['mkt.suppression'].sudo()
        for rec in self:
            old_addrs = [a for a in (rec.email_normalized, rec.phone_e164) if a]
            for addr in old_addrs:
                Sup.register_suppression(addr, 'all', reason='anonymized', is_dnc=True, customer_id=rec.id)
                Consent.create({
                    'customer_id': rec.id,
                    'raw_address': '***',
                    'normalized_address': addr,
                    'channel_type': 'all',
                    'action': 'anonymized',
                    'consent_source': 'erp_staff',
                    'evidence_note': f'Khử nhận dạng PII theo yêu cầu khách hàng bởi {self.env.user.name}.',
                })
            # Dừng mọi luồng Automation đang chạy
            self.env['mkt.participant'].sudo()._exit_participants_for_opt_out(rec, False, '', 'all')
            rec.with_context(skip_mkt_automation=True).write({
                'name': f'Khách hàng đã ẩn danh #{rec.id}',
                'email': False,
                'phone': False,
                'address': '[Đã khử nhận dạng theo Luật 91/2025/QH15]',
                'mkt_dnc': True,
            })
        return True


class PotentialCustomerMarketingBridge(models.Model):
    _inherit = 'khach_hang.potential_customer'

    email_normalized = fields.Char(string='Email chuẩn hóa', compute='_compute_normalized_lead_contacts', store=True, index=True)
    phone_e164 = fields.Char(string='SĐT chuẩn E.164', compute='_compute_normalized_lead_contacts', store=True, index=True)
    lead_score = fields.Integer(string='Lead Score (Marketing)', default=10)

    mkt_campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch Marketing nguồn', ondelete='set null', index=True)
    utm_source = fields.Char(string='UTM Source')
    utm_medium = fields.Char(string='UTM Medium')
    utm_campaign = fields.Char(string='UTM Campaign')
    converted_customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng đã chuyển đổi', readonly=True)

    @api.depends('contact_info')
    def _compute_normalized_lead_contacts(self):
        for rec in self:
            raw = (rec.contact_info or '').strip()
            rec.email_normalized = normalize_email(raw) if '@' in raw else ''
            rec.phone_e164 = normalize_phone_e164(raw) if (raw and '@' not in raw) else ''

    @api.model_create_multi
    def create(self, vals_list):
        # Tự động ánh xạ utm_campaign -> mkt_campaign_id nếu chưa gắn sẵn
        Campaign = self.env['mkt.campaign'].sudo()
        for vals in vals_list:
            if not vals.get('mkt_campaign_id') and vals.get('utm_campaign'):
                camp = Campaign.search([('utm_campaign', '=', vals['utm_campaign'])], limit=1)
                if camp:
                    vals['mkt_campaign_id'] = camp.id
        leads = super().create(vals_list)
        # Tự động kích hoạt luồng Automation chào mừng Lead mới (trừ install_mode hoặc skip_mkt_automation)
        if not self.env.context.get('install_mode') and not self.env.context.get('skip_mkt_automation'):
            flows = self.env['mkt.automation.flow'].sudo().search([
                ('state', '=', 'running'),
                ('target_model', '=', 'khach_hang.potential_customer'),
            ])
            for lead in leads:
                for flow in flows:
                    flow.enroll_record(lead)
        return leads

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get('install_mode') and not self.env.context.get('skip_mkt_automation'):
            if 'interest_level' in vals or 'lead_score' in vals or 'source' in vals:
                flows = self.env['mkt.automation.flow'].sudo().search([
                    ('state', '=', 'running'),
                    ('target_model', '=', 'khach_hang.potential_customer'),
                ])
                for lead in self:
                    for flow in flows:
                        flow.enroll_record(lead)
        return res

    def action_convert_to_customer(self):
        """
        Mở rộng chuyển đổi Lead -> Customer:
        1. Mang theo toàn bộ thông tin UTM, mkt_campaign_id và lead_score sang Customer mới.
        2. Remap toàn bộ mkt.participant, mkt.card.instance, mkt.consent.log, mkt.dispatch.queue, mkt.tracking.event
           từ Lead sang Customer để không bao giờ gãy luồng Automation giữa chừng!
        """
        action = super().action_convert_to_customer()
        if not action or not isinstance(action, dict) or not action.get('res_id'):
            return action
        customer = self.env['khach_hang.customer'].sudo().browse(action['res_id'])
        if not customer.exists():
            return action

        lead = self[-1]
        customer.with_context(skip_mkt_automation=True).write({
            'mkt_campaign_id': lead.mkt_campaign_id.id if lead.mkt_campaign_id else False,
            'utm_source': lead.utm_source or '',
            'utm_medium': lead.utm_medium or '',
            'utm_campaign': lead.utm_campaign or '',
            'lead_score': max(customer.lead_score or 0, lead.lead_score or 0),
        })
        lead.with_context(skip_mkt_automation=True).sudo().write({'converted_customer_id': customer.id})

        # Remap toàn bộ thực thể Marketing từ Lead sang Customer
        for model_name in ('mkt.participant', 'mkt.card.instance', 'mkt.consent.log', 'mkt.dispatch.queue', 'mkt.tracking.event'):
            recs = self.env[model_name].sudo().search([('lead_id', '=', lead.id)])
            if recs:
                recs.write({'customer_id': customer.id})

        return action


class OrderMarketingBridge(models.Model):
    _inherit = 'khach_hang.order'

    mkt_campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch Marketing quy kết', ondelete='set null', index=True)
    utm_source = fields.Char(string='UTM Source')
    utm_medium = fields.Char(string='UTM Medium')
    utm_campaign = fields.Char(string='UTM Campaign')

    @api.model_create_multi
    def create(self, vals_list):
        Campaign = self.env['mkt.campaign'].sudo()
        Customer = self.env['khach_hang.customer'].sudo()
        for vals in vals_list:
            if not vals.get('mkt_campaign_id') and vals.get('utm_campaign'):
                camp = Campaign.search([('utm_campaign', '=', vals['utm_campaign'])], limit=1)
                if camp:
                    vals['mkt_campaign_id'] = camp.id
            if not vals.get('mkt_campaign_id') and vals.get('customer_id'):
                cust = Customer.browse(vals['customer_id'])
                if cust.exists() and cust.mkt_campaign_id:
                    vals['mkt_campaign_id'] = cust.mkt_campaign_id.id
                    vals.setdefault('utm_campaign', cust.utm_campaign or cust.mkt_campaign_id.utm_campaign)
        return super().create(vals_list)

    def action_confirm(self):
        res = super().action_confirm()
        if not self.env.context.get('install_mode'):
            Event = self.env['mkt.tracking.event'].sudo()
            Participant = self.env['mkt.participant'].sudo()
            for order in self:
                if order.state != 'confirmed':
                    continue
                # 1. Kích hoạt Exit Criteria (Goal Met): dừng ngay các Automation giục mua hàng!
                Participant._exit_participants_for_goal_order(order.customer_id, order.name)
                # 2. Ghi nhận sự kiện chuyển đổi `convert` gắn đơn hàng
                camp = order.mkt_campaign_id or (order.customer_id.mkt_campaign_id if order.customer_id else False)
                if camp or order.customer_id:
                    Event.create({
                        'campaign_id': camp.id if camp else False,
                        'customer_id': order.customer_id.id if order.customer_id else False,
                        'order_id': order.id,
                        'event_type': 'convert',
                        'occurred_at': fields.Datetime.now(),
                    })
        return res


class FeedbackMarketingBridge(models.Model):
    _inherit = 'khach_hang.feedback'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self._pause_automation_on_negative_feedback(records)
        return records

    def write(self, vals):
        res = super().write(vals)
        if vals.get('sentiment') == 'negative':
            self._pause_automation_on_negative_feedback(self)
        return res

    def _pause_automation_on_negative_feedback(self, records):
        if self.env.context.get('install_mode'):
            return
        Participant = self.env['mkt.participant'].sudo()
        for fb in records:
            if fb.sentiment == 'negative' and not fb.answer and fb.customer_id:
                parts = Participant.search([
                    ('customer_id', '=', fb.customer_id.id),
                    ('state', '=', 'running'),
                    ('flow_id.exit_on_complaint', '=', True),
                ])
                for p in parts:
                    p._force_exit('exited_complaint', f'Khách gửi phản hồi tiêu cực chưa xử lý (#{fb.id}).')


class TaskMarketingBridge(models.Model):
    _inherit = 'task.management.task'

    mkt_campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch Marketing', ondelete='set null', index=True)
    mkt_node_id = fields.Many2one('mkt.workflow.node', string='Bước Automation nguồn', ondelete='set null')


class VanBanDiMarketingBridge(models.Model):
    _inherit = 'van_ban_di'

    mkt_campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch Marketing liên kết', ondelete='set null')


class ChatbotConversationMarketingBridge(models.Model):
    _inherit = 'chatbot.conversation'

    has_open_complaint = fields.Boolean(
        string='Đang có khiếu nại mở (Tạm dừng Marketing)',
        default=False,
        help='Khi bật, Automation & Dispatch Queue tự động tạm dừng gửi tin quảng cáo/upsell cho khách này.',
    )

    def write(self, vals):
        # Tự động bật cờ khiếu nại nếu khách đánh giá 1-2 sao
        if vals.get('rating') in ('1', '2') and 'has_open_complaint' not in vals:
            vals['has_open_complaint'] = True
        res = super().write(vals)
        if vals.get('has_open_complaint') and not self.env.context.get('install_mode'):
            Participant = self.env['mkt.participant'].sudo()
            for conv in self:
                if conv.partner_id and conv.state == 'active':
                    parts = Participant.search([
                        ('customer_id', '=', conv.partner_id.id),
                        ('state', '=', 'running'),
                        ('flow_id.exit_on_complaint', '=', True),
                    ])
                    for p in parts:
                        p._force_exit('exited_complaint', f'Khách đang có khiếu nại mở bên Chatbot CSKH ({conv.name}).')
        return res


class ChatbotAiSummaryMarketingBridge(models.Model):
    _inherit = 'chatbot.ai.summary'

    mkt_active_campaigns = fields.Integer(string='Chiến dịch MKT đang chạy')
    mkt_dispatches_today = fields.Integer(string='Tin Marketing gửi hôm nay')
    mkt_dlq_open = fields.Integer(string='Job MKT lỗi (DLQ)')

    @api.model
    def _cron_generate_daily_summary(self):
        res = super()._cron_generate_daily_summary()
        latest = self.search([], order='id desc', limit=1)
        if latest:
            active_c = self.env['mkt.campaign'].sudo().search_count([('state', '=', 'running')])
            today_str = str(fields.Date.context_today(self))
            disp_today = self.env['mkt.dispatch.queue'].sudo().search_count([
                ('sent_at', '>=', today_str),
                ('state', 'in', ('sent', 'delivered', 'opened', 'clicked', 'replied')),
            ])
            dlq_open = self.env['mkt.dlq'].sudo().search_count([('state', '=', 'open')])
            extra_line = (
                f'\n• Marketing Hub: {active_c} chiến dịch đang chạy | '
                f'{disp_today} tin gửi hôm nay | {dlq_open} job DLQ cần xử lý'
            )
            latest.sudo().write({
                'mkt_active_campaigns': active_c,
                'mkt_dispatches_today': disp_today,
                'mkt_dlq_open': dlq_open,
                'summary_text': (latest.summary_text or '') + extra_line,
            })
        return res
