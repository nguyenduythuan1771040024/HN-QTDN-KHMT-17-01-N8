# -*- coding: utf-8 -*-
"""
Lớp liên thông 2 chiều giữa Unified Marketing Hub với TOÀN BỘ phân hệ ERP hiện hữu:
- customer_management: khach_hang.customer, khach_hang.potential_customer, khach_hang.order, khach_hang.invoice, khach_hang.feedback
- task_management: task.management.task
- quan_ly_van_ban: van_ban_di
- chatbot_support: chatbot.conversation, chatbot.ai.summary
"""
import logging
import re
from odoo import models, fields, api
from odoo.exceptions import AccessError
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
    fbclid = fields.Char(string='Meta Click ID (fbclid)')
    fbc = fields.Char(string='Meta Cookie (_fbc)')
    fbp = fields.Char(string='Meta Browser ID (_fbp)')

    mkt_dnc = fields.Boolean(string='Thuộc danh sách DNC (Không quảng cáo)', default=False)
    telegram_chat_id = fields.Char(string='Telegram Chat ID')
    mkt_enable_telegram = fields.Boolean(string='Nhận tin qua Telegram', default=False)
    mkt_enable_web_push = fields.Boolean(string='Nhận thông báo trình duyệt (Web Push)', default=True)
    mkt_enable_in_app = fields.Boolean(string='Nhận thông báo In-App', default=True)
    mkt_quiet_hours_start = fields.Char(string='Giờ yên lặng từ (HH:MM)', default='22:00')
    mkt_quiet_hours_end = fields.Char(string='Giờ yên lặng đến (HH:MM)', default='07:00')

    mkt_opt_out_email = fields.Boolean(string='Hủy nhận Email Marketing', compute='_compute_marketing_prefs')
    mkt_opt_out_sms = fields.Boolean(string='Hủy nhận SMS/ZNS Marketing', compute='_compute_marketing_prefs')
    mkt_has_email_consent = fields.Boolean(string='Có Consent Email (Luật 91/2025)', compute='_compute_marketing_prefs')
    mkt_has_sms_consent = fields.Boolean(string='Có Consent SMS/ZNS (Luật 91/2025)', compute='_compute_marketing_prefs')
    mkt_has_hard_bounce = fields.Boolean(string='Cảnh báo Hard Bounce', compute='_compute_marketing_prefs')
    mkt_hard_bounce_note = fields.Char(string='Chi tiết Hard Bounce', compute='_compute_marketing_prefs')

    mkt_dispatch_ids = fields.One2many('mkt.dispatch.queue', 'customer_id', string='Lịch sử nhận tin Marketing')
    mkt_consent_ids = fields.One2many('mkt.consent.log', 'customer_id', string='Bằng chứng đồng ý (Consent Log)')
    mkt_card_ids = fields.One2many('mkt.card.instance', 'customer_id', string='Thẻ Marketing Card đã nhận')
    mkt_inapp_ids = fields.One2many('mkt.inapp.notification', 'customer_id', string='Thông báo In-App')

    @api.depends('email', 'phone')
    def _compute_normalized_contacts(self):
        for rec in self:
            rec.email_normalized = normalize_email(rec.email)
            rec.phone_e164 = normalize_phone_e164(rec.phone)

    def _compute_marketing_prefs(self):
        """Tối ưu batch query (chống N+1 trên danh sách lớn), gồm cả cờ Hard Bounce cảnh báo Sales."""
        Sup = self.env['mkt.suppression'].sudo()
        Consent = self.env['mkt.consent.log'].sudo()
        all_emails = [r.email_normalized for r in self if r.email_normalized]
        all_phones = [r.phone_e164 for r in self if r.phone_e164]
        all_addrs = list(set(all_emails + all_phones))

        sup_email_set = set()
        sup_sms_set = set()
        hb_map = {}
        if all_addrs:
            for s in Sup.search([('normalized_address', 'in', all_addrs), ('active', '=', True)]):
                if s.is_dnc or s.channel_type in ('email', 'all'):
                    sup_email_set.add(s.normalized_address)
                if s.is_dnc or s.channel_type in ('sms', 'zalo_zns', 'all'):
                    sup_sms_set.add(s.normalized_address)
                if s.reason == 'hard_bounce':
                    hb_map[s.normalized_address] = s.channel_type

        consent_email_map = {}
        consent_sms_map = {}
        if all_addrs:
            for c in Consent.search(
                [('normalized_address', 'in', all_addrs)],
                order='consent_at desc, id desc',
            ):
                addr = c.normalized_address
                if c.channel_type in ('email', 'all') and addr not in consent_email_map:
                    consent_email_map[addr] = c.action
                if c.channel_type in ('sms', 'zalo_zns', 'all') and addr not in consent_sms_map:
                    consent_sms_map[addr] = c.action

        for rec in self:
            em = rec.email_normalized
            ph = rec.phone_e164
            rec.mkt_opt_out_email = bool(rec.mkt_dnc or (em and em in sup_email_set))
            rec.mkt_opt_out_sms = bool(rec.mkt_dnc or (ph and ph in sup_sms_set))
            rec.mkt_has_email_consent = bool(em and consent_email_map.get(em) == 'granted' and not rec.mkt_opt_out_email)
            rec.mkt_has_sms_consent = bool(ph and consent_sms_map.get(ph) == 'granted' and not rec.mkt_opt_out_sms)
            hb_items = []
            if em and em in hb_map:
                hb_items.append(f'Email ({em})')
            if ph and ph in hb_map:
                hb_items.append(f'SĐT ({ph})')
            rec.mkt_has_hard_bounce = bool(hb_items)
            rec.mkt_hard_bounce_note = (
                f'Liên hệ {", ".join(hb_items)} bị từ chối vĩnh viễn (Hard Bounce) — '
                f'Đội Kinh doanh vui lòng gọi xác minh và cập nhật lại địa chỉ mới cho khách hàng.'
            ) if hb_items else ''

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
        if not self.env.user.has_group('unified_marketing_hub.group_marketing_manager') and not self.env.user.has_group('base.group_system'):
            raise AccessError('Chỉ Quản lý Marketing hoặc Quản trị viên mới được phép thực hiện khử nhận dạng PII!')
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
            # Dừng mọi luồng Automation đang chạy & xóa thẻ công khai/subscription chứa PII
            self.env['mkt.participant'].sudo()._exit_participants_for_opt_out(rec, False, '', 'all')
            self.env['mkt.card.instance'].sudo().search([('customer_id', '=', rec.id)]).write({
                'recipient_name': f'Khách hàng ẩn danh #{rec.id}',
                'rendered_image': False,
            })
            self.env['mkt.webpush.subscription'].sudo().search([('customer_id', '=', rec.id)]).write({'active': False})
            anon_vals = {
                'name': f'Khách hàng đã ẩn danh #{rec.id}',
                'email': False,
                'phone': False,
                'address': '[Đã khử nhận dạng theo Luật 91/2025/QH15]',
                'telegram_chat_id': False,
                'mkt_dnc': True,
            }
            if 'username' in rec._fields:
                anon_vals['username'] = False
            if 'password_hash' in rec._fields:
                anon_vals['password_hash'] = False
            rec.with_context(skip_mkt_automation=True).write(anon_vals)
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
    fbclid = fields.Char(string='Meta Click ID (fbclid)')
    fbc = fields.Char(string='Meta Cookie (_fbc)')
    fbp = fields.Char(string='Meta Browser ID (_fbp)')
    converted_customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng đã chuyển đổi', readonly=True)

    @api.depends('contact_info', 'notes')
    def _compute_normalized_lead_contacts(self):
        for rec in self:
            raw = (rec.contact_info or '').strip()
            notes = (rec.notes or '').strip()
            em = normalize_email(raw) if '@' in raw else ''
            ph = normalize_phone_e164(raw) if (raw and '@' not in raw) else ''
            if not ph and notes:
                m_ph = re.search(r'(?:\+84|0)[35789](?:[\s.-]?\d){8}', notes)
                if m_ph:
                    ph = normalize_phone_e164(m_ph.group(0))
            if not em and notes:
                m_em = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', notes)
                if m_em:
                    em = normalize_email(m_em.group(0))
            rec.email_normalized = em
            rec.phone_e164 = ph

    @staticmethod
    def _score_to_interest_level(score):
        """Thang chuẩn đồng bộ 2 chiều: <15 Thấp | 15–29 Trung Bình | >=30 Cao."""
        val = int(score or 0)
        if val >= 30:
            return 'high'
        if val >= 15:
            return 'medium'
        return 'low'

    @staticmethod
    def _interest_level_default_score(level):
        return {'low': 10, 'medium': 20, 'high': 40}.get(level, 20)

    @api.model_create_multi
    def create(self, vals_list):
        # Tự động ánh xạ utm_campaign -> mkt_campaign_id & đồng bộ 2 chiều lead_score <-> interest_level
        Campaign = self.env['mkt.campaign'].sudo()
        for vals in vals_list:
            if not vals.get('mkt_campaign_id') and vals.get('utm_campaign'):
                camp = Campaign.search([('utm_campaign', '=', vals['utm_campaign'])], limit=1)
                if camp:
                    vals['mkt_campaign_id'] = camp.id
            if 'lead_score' in vals and 'interest_level' not in vals:
                vals['interest_level'] = self._score_to_interest_level(vals['lead_score'])
            elif 'interest_level' in vals and 'lead_score' not in vals:
                vals['lead_score'] = self._interest_level_default_score(vals['interest_level'])
        leads = super().create(vals_list)
        # Tự động kích hoạt luồng Automation chào mừng Lead mới & bắn Meta CAPI Lead
        if not self.env.context.get('install_mode') and not self.env.context.get('skip_mkt_automation'):
            flows = self.env['mkt.automation.flow'].sudo().search([
                ('state', '=', 'running'),
                ('target_model', '=', 'khach_hang.potential_customer'),
            ])
            from ..services.meta_ads_connector import send_capi_event
            for lead in leads:
                for flow in flows:
                    flow.enroll_record(lead)
                if (lead.utm_source or '').lower() == 'facebook' or lead.fbclid:
                    try:
                        send_capi_event(
                            self.env, 'Lead', event_id=f'lead_{lead.id}',
                            lead=lead, campaign=lead.mkt_campaign_id,
                            fbc=lead.fbc or '', fbp=lead.fbp or '',
                        )
                    except Exception as e:
                        _logger.warning('[Meta CAPI Lead] %s', e)
        return leads

    def write(self, vals):
        vals = dict(vals)
        if not self.env.context.get('skip_interest_score_sync'):
            if 'lead_score' in vals and 'interest_level' not in vals:
                vals['interest_level'] = self._score_to_interest_level(vals['lead_score'])
        res = super().write(vals)
        if not self.env.context.get('skip_interest_score_sync') and 'interest_level' in vals and 'lead_score' not in vals:
            target_lvl = vals['interest_level']
            default_sc = self._interest_level_default_score(target_lvl)
            mismatched = self.filtered(lambda r: self._score_to_interest_level(r.lead_score) != target_lvl)
            if mismatched:
                super(PotentialCustomerMarketingBridge, mismatched.with_context(skip_mkt_automation=True, skip_interest_score_sync=True)).write({
                    'lead_score': default_sc,
                })
        if not self.env.context.get('install_mode') and not self.env.context.get('skip_mkt_automation'):
            if 'interest_level' in vals or 'lead_score' in vals or 'source' in vals:
                flows = self.env['mkt.automation.flow'].sudo().search([
                    ('state', '=', 'running'),
                    ('target_model', '=', 'khach_hang.potential_customer'),
                ])
                for lead in self:
                    for flow in flows:
                        flow.enroll_record(lead)
            if vals.get('interest_level') == 'high':
                from ..services.meta_ads_connector import send_capi_event
                for lead in self:
                    # P1-3 FIX: chỉ bắn QualifiedLead cho Lead từ Facebook / có fbclid
                    if (lead.utm_source or '').lower() == 'facebook' or lead.fbclid:
                        try:
                            send_capi_event(
                                self.env, 'QualifiedLead', event_id=f'qlead_{lead.id}',
                                lead=lead, campaign=lead.mkt_campaign_id,
                                fbc=lead.fbc or '', fbp=lead.fbp or '',
                            )
                        except Exception as e:
                            _logger.warning('[Meta CAPI QualifiedLead] %s', e)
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

        # Remap toàn bộ thực thể Marketing cho mọi Lead trong batch vừa chuyển đổi
        if len(self) > 1:
            for lead in self:
                target_cust = self.env['khach_hang.customer'].sudo().search([('name', '=', lead.name)], order='id desc', limit=1) or customer
                self._remap_lead_marketing_history(lead, target_cust)
        else:
            self._remap_lead_marketing_history(self, customer)

        return action

    def _remap_lead_marketing_history(self, lead, customer):
        cust_vals = {
            'mkt_campaign_id': lead.mkt_campaign_id.id if lead.mkt_campaign_id else customer.mkt_campaign_id.id,
            'utm_source': lead.utm_source or customer.utm_source or '',
            'utm_medium': lead.utm_medium or customer.utm_medium or '',
            'utm_campaign': lead.utm_campaign or customer.utm_campaign or '',
            'fbclid': lead.fbclid or customer.fbclid or '',
            'fbc': lead.fbc or customer.fbc or '',
            'fbp': lead.fbp or customer.fbp or '',
            'lead_score': max(customer.lead_score or 0, lead.lead_score or 0),
        }
        if 'notes' in customer._fields and lead.notes and not customer.notes:
            cust_vals['notes'] = lead.notes
        customer.with_context(skip_mkt_automation=True).write(cust_vals)
        lead.with_context(skip_mkt_automation=True).sudo().write({'converted_customer_id': customer.id})
        for model_name in ('mkt.participant', 'mkt.card.instance', 'mkt.consent.log', 'mkt.dispatch.queue', 'mkt.tracking.event', 'mkt.web.event', 'mkt.meta.capi.log'):
            recs = self.env[model_name].sudo().search([('lead_id', '=', lead.id)])
            if recs:
                recs.with_context(allow_consent_remap=True).write({'customer_id': customer.id})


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
                # 3. Đẩy thông báo In-App xác nhận đơn hàng ngay sang Cổng Khách Hàng (:3000)
                if order.customer_id and getattr(order.customer_id, 'mkt_enable_in_app', True):
                    self.env['mkt.inapp.notification'].sudo().create({
                        'customer_id': order.customer_id.id,
                        'campaign_id': camp.id if camp else False,
                        'event_code': 'order_update',
                        'title': f'Đơn hàng {order.name} đã được xác nhận',
                        'content': f'Cảm ơn {order.customer_id.name}! Đơn hàng {order.name} trị giá {(order.total_amount or 0):,.0f} ₫ đã được xác nhận và chuyển sang đội triển khai.',
                        'cta_url': '/account.html#orders',
                    })
                # 4. Bắn sự kiện Purchase ngược về Meta CAPI kèm fbc/fbp tăng điểm EMQ (chống trùng event_id=ord_<id>)
                try:
                    from ..services.meta_ads_connector import send_capi_event
                    cust = order.customer_id
                    send_capi_event(
                        self.env, 'Purchase', event_id=f'ord_{order.id}',
                        customer=cust, order=order, campaign=camp,
                        fbc=(cust.fbc if cust else '') or '',
                        fbp=(cust.fbp if cust else '') or '',
                        value=float(order.total_amount or 0.0), currency='VND',
                    )
                except Exception as e:
                    _logger.warning('[Meta CAPI Purchase] %s', e)
                # 5. Cộng ngược đơn hàng & doanh thu vào đúng bài Facebook Ads gốc (theo fbclid IwAR_sim_<pub_id>_...)
                try:
                    import re as _re
                    fbclid_val = (order.customer_id.fbclid if order.customer_id else '') or ''
                    pub = self.env['mkt.social.publication'].sudo().browse()
                    m_pub = _re.search(r'IwAR_sim_(\d+)', fbclid_val)
                    if m_pub:
                        pub = self.env['mkt.social.publication'].sudo().browse(int(m_pub.group(1))).exists()
                    elif camp and ((order.utm_source or '').lower() == 'facebook' or (order.customer_id and (order.customer_id.utm_source or '').lower() == 'facebook')):
                        pub = self.env['mkt.social.publication'].sudo().search([
                            ('campaign_id', '=', camp.id),
                            ('channel_type', '=', 'facebook'),
                            ('is_sponsored', '=', True),
                            ('state', '=', 'published'),
                        ], order='id desc', limit=1)
                    if pub:
                        pub.write({
                            'orders_count': (pub.orders_count or 0) + 1,
                            'attributed_revenue': (pub.attributed_revenue or 0.0) + float(order.total_amount or 0.0),
                        })
                except Exception as e:
                    _logger.warning('[FB Post Order Attribution] %s', e)
            self.env['mkt.campaign'].sudo().sync_stored_attributed_revenues()
        return res

    def action_cancel(self):
        res = super().action_cancel()
        if not self.env.context.get('install_mode'):
            # Xóa sự kiện convert gắn với đơn bị hủy để không làm sai lệch phễu & ROI
            self.env['mkt.tracking.event'].sudo().search([
                ('order_id', 'in', self.ids),
                ('event_type', '=', 'convert'),
            ]).unlink()
            self.env['mkt.campaign'].sudo().sync_stored_attributed_revenues()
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
                f'{disp_today} tin gửi hôm nay | {dlq_open} tin lỗi cần xử lý'
            )
            cur_text = latest.summary_text or ''
            if '• Marketing Hub:' in cur_text:
                cur_text = re.sub(r'\n• Marketing Hub:[^\n]*', extra_line, cur_text)
            else:
                cur_text = cur_text + extra_line
            latest.sudo().write({
                'mkt_active_campaigns': active_c,
                'mkt_dispatches_today': disp_today,
                'mkt_dlq_open': dlq_open,
                'summary_text': cur_text,
            })
        return res


class ChatbotMessageMarketingBridge(models.Model):
    _inherit = 'chatbot.message'

    @api.model_create_multi
    def create(self, vals_list):
        msgs = super().create(vals_list)
        if self.env.context.get('install_mode') or self.env.context.get('skip_mkt_automation'):
            return msgs
        from ..services.ai_marketing import classify_social_interaction
        Lead = self.env['khach_hang.potential_customer'].sudo()
        MailMsg = self.env['mail.message'].sudo()
        for msg in msgs:
            if msg.message_type != 'user' or not (msg.content or '').strip() or not msg.conversation_id:
                continue
            conv = msg.conversation_id
            author_name = conv.partner_id.name if conv.partner_id else ''
            res = classify_social_interaction(
                self.with_context(skip_ai_llm=True).env,
                msg.content,
                author_name=author_name,
            )
            intent = res.get('intent')
            # P1-1 FIX: Nếu khách mô tả lỗi hệ thống cũ nhưng đang hỏi báo giá/demo -> ưu tiên luồng bán hàng, KHÔNG tự dừng Automation!
            low_txt = (msg.content or '').lower()
            has_strong_buy = any(k in low_txt for k in ('báo giá', 'bao gia', 'demo', 'dùng thử', 'dung thu', 'mua gói', 'đăng ký', 'dang ky', 'tư vấn', 'tu van'))
            if intent == 'complaint' and has_strong_buy:
                intent = 'purchase_intent'
            if intent == 'complaint' and conv.partner_id and not conv.has_open_complaint:
                conv.sudo().write({'has_open_complaint': True})
            elif intent == 'purchase_intent':
                if conv.partner_id:
                    cust = conv.partner_id.sudo()
                    marker = f'[CHATBOT_BUY:{conv.id}]'
                    AuditLog = self.env['ai.audit.log'].sudo()
                    already = AuditLog.search_count([
                        ('model_name', '=', 'khach_hang.customer'),
                        ('summary', 'ilike', marker),
                    ])
                    if not already and hasattr(cust, 'message_post'):
                        already = MailMsg.search_count([
                            ('model', '=', 'khach_hang.customer'),
                            ('res_id', '=', cust.id),
                            ('body', 'ilike', marker),
                        ])
                    if not already:
                        cust.with_context(skip_mkt_automation=True).write({
                            'lead_score': int(cust.lead_score or 0) + 15,
                        })
                        AuditLog.create({
                            'user_id': self.env.user.id,
                            'action_type': 'write',
                            'model_name': 'khach_hang.customer',
                            'record_ids': str([cust.id]),
                            'summary': f'{marker} AI phát hiện ý định mua hàng trên Web Chatbot (+15 Lead Score): "{(msg.content or "")[:160]}"',
                            'status': 'ok',
                        })
                        if hasattr(cust, 'message_post'):
                            cust.message_post(
                                body=f'{marker} AI phát hiện ý định mua hàng trên Web Chatbot (+15 Lead Score): "{(msg.content or "")[:200]}"'
                            )
                else:
                    txt = msg.content or ''
                    m_em = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', txt)
                    m_ph = re.search(r'(?:\+84|0)[35789](?:[\s.-]?\d){8}', txt)
                    contact = (m_em.group(0) if m_em else (m_ph.group(0) if m_ph else '')).strip()
                    if contact:
                        marker = f'[CHATBOT_CONV:{conv.id}]'
                        if not Lead.search([('notes', 'ilike', marker)], limit=1):
                            Lead.create({
                                'name': f'Khách Chatbot #{conv.id}',
                                'contact_info': contact,
                                'source': 'self_search',
                                'interest_level': 'high',
                                'utm_source': 'web_chatbot',
                                'notes': f'{marker} Ý định mua hàng từ Chatbot: {txt[:240]}',
                            })
        return msgs
