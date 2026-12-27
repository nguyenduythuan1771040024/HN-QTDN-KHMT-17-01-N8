# -*- coding: utf-8 -*-
"""
1st-Party Web Telemetry & Identity Resolution (Tuân thủ Luật 91/2025/QH15):
- mkt.web.event: sự kiện hành vi thô (visitor_id ẩn danh, IP SHA-256 salted, lọc Bot, savepoint chống IntegrityError).
- mkt.traffic.daily: rollup theo múi giờ Việt Nam (Asia/Ho_Chi_Minh), dọn log thô theo batch chỉ sau khi rollup.
"""
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from psycopg2 import IntegrityError
from odoo import api, fields, models
from ..services.tracker import detect_suspected_bot

_logger = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))

VALID_WEB_EVENTS = {
    'page_view',
    'view_product',
    'add_to_cart',
    'remove_from_cart',
    'begin_checkout',
    'search',
    'contact_submit',
    'register',
    'purchase',
}


def _hash_ip(env, ip_address):
    ip = (ip_address or '').strip()
    if not ip:
        return ''
    secret = env['ir.config_parameter'].sudo().get_str('database.secret', 'dainam_mkt_secret')
    return hashlib.sha256(f'{secret}:ip:{ip}'.encode('utf-8')).hexdigest()[:32]


def _detect_device_type(user_agent):
    ua = (user_agent or '').lower()
    if not ua:
        return 'desktop'
    if 'ipad' in ua or 'tablet' in ua:
        return 'tablet'
    if any(k in ua for k in ('mobile', 'android', 'iphone', 'ipod')):
        return 'mobile'
    return 'desktop'


class MktWebEvent(models.Model):
    _name = 'mkt.web.event'
    _description = 'Sự kiện Hành vi Website (1st-Party Web Telemetry)'
    _order = 'occurred_at desc, id desc'

    event_id = fields.Char(string='Event ID (Idempotent)', required=True, index=True)
    visitor_id = fields.Char(string='Visitor ID (Ẩn danh)', required=True, index=True)
    session_id = fields.Char(string='Session ID', index=True)
    event_type = fields.Selection([
        ('page_view', 'Xem trang (Page View)'),
        ('view_product', 'Xem sản phẩm (View Content)'),
        ('add_to_cart', 'Thêm giỏ hàng (Add to Cart)'),
        ('remove_from_cart', 'Xóa khỏi giỏ hàng'),
        ('begin_checkout', 'Bắt đầu đặt hàng (Initiate Checkout)'),
        ('search', 'Tìm kiếm sản phẩm'),
        ('contact_submit', 'Gửi form liên hệ (Lead)'),
        ('register', 'Đăng ký tài khoản'),
        ('purchase', 'Hoàn tất đơn hàng (Purchase)'),
    ], string='Loại sự kiện', required=True, index=True)
    page_path = fields.Char(string='Đường dẫn trang')
    referrer = fields.Char(string='Referrer')
    device_type = fields.Selection([
        ('desktop', 'Desktop'),
        ('mobile', 'Mobile'),
        ('tablet', 'Tablet'),
    ], string='Thiết bị', default='desktop')

    utm_source = fields.Char(string='UTM Source', index=True)
    utm_medium = fields.Char(string='UTM Medium')
    utm_campaign = fields.Char(string='UTM Campaign', index=True)
    fbclid = fields.Char(string='Meta Click ID (fbclid)')
    gclid = fields.Char(string='Google Click ID (gclid)')
    fbc = fields.Char(string='Meta Cookie (_fbc)')
    fbp = fields.Char(string='Meta Browser ID (_fbp)')

    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch quy kết', ondelete='set null', index=True)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng đã định danh', ondelete='set null', index=True)
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead đã định danh', ondelete='set null', index=True)
    product_id = fields.Many2one('khach_hang.product', string='Sản phẩm liên quan', ondelete='set null')
    value = fields.Float(string='Giá trị (VNĐ)', default=0.0)
    search_query = fields.Char(string='Từ khóa tìm kiếm')
    ip_hash = fields.Char(string='IP Hash (SHA-256)')
    is_suspected_bot = fields.Boolean(string='Nghi ngờ Bot', default=False, index=True)
    occurred_at = fields.Datetime(string='Thời điểm xảy ra', default=fields.Datetime.now, required=True, index=True)
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    _event_id_unique = models.Constraint(
        'UNIQUE(event_id)',
        'event_id của sự kiện Web phải duy nhất để chống đếm trùng!',
    )

    @api.model
    def record_web_event(self, payload, user_agent='', ip_address=''):
        """Tiếp nhận 1 sự kiện telemetry ẩn danh — lọc Bot, băm IP SHA-256, idempotent an toàn đa worker."""
        if not isinstance(payload, dict):
            return False, 'invalid_payload'
        ev_type = str(payload.get('event_type') or '').strip()
        if ev_type not in VALID_WEB_EVENTS:
            return False, 'invalid_event_type'
        event_id = str(payload.get('event_id') or '').strip()[:96]
        visitor_id = str(payload.get('visitor_id') or '').strip()[:96]
        if not event_id or not visitor_id:
            return False, 'missing_ids'

        existing = self.sudo().search([('event_id', '=', event_id)], limit=1)
        if existing:
            return existing, 'deduped'

        is_bot, _ = detect_suspected_bot(ev_type, user_agent=user_agent)
        utm_campaign = str(payload.get('utm_campaign') or '').strip()[:120]
        utm_source = str(payload.get('utm_source') or '').strip()[:120]
        utm_medium = str(payload.get('utm_medium') or '').strip()[:120]

        # P0-3 FIX: ánh xạ utm_campaign trong phạm vi công ty hiện tại & kế thừa company_id từ camp
        camp_id = False
        comp_id = self.env.company.id
        if utm_campaign:
            camp = self.env['mkt.campaign'].sudo().search([
                ('utm_campaign', '=', utm_campaign),
                '|', ('company_id', '=', False), ('company_id', 'in', self.env.companies.ids),
            ], order='company_id desc, id desc', limit=1)
            if camp:
                camp_id = camp.id
                if camp.company_id:
                    comp_id = camp.company_id.id

        product_id = False
        raw_pid = payload.get('product_id')
        if raw_pid:
            try:
                pid = int(raw_pid)
                if self.env['khach_hang.product'].sudo().browse(pid).exists():
                    product_id = pid
            except (TypeError, ValueError):
                product_id = False

        raw_val = 0.0
        if payload.get('value') is not None:
            try:
                raw_val = max(0.0, float(payload.get('value') or 0.0))
            except (TypeError, ValueError):
                raw_val = 0.0

        device = str(payload.get('device_type') or '').strip().lower()
        if device not in ('desktop', 'mobile', 'tablet'):
            device = _detect_device_type(user_agent)

        vals = {
            'event_id': event_id,
            'visitor_id': visitor_id,
            'session_id': str(payload.get('session_id') or '').strip()[:96] or False,
            'event_type': ev_type,
            'page_path': str(payload.get('page_path') or '').strip()[:255] or '/',
            'referrer': str(payload.get('referrer') or '').strip()[:255] or False,
            'device_type': device,
            'utm_source': utm_source or False,
            'utm_medium': utm_medium or False,
            'utm_campaign': utm_campaign or False,
            'fbclid': str(payload.get('fbclid') or '').strip()[:255] or False,
            'gclid': str(payload.get('gclid') or '').strip()[:255] or False,
            'fbc': str(payload.get('fbc') or '').strip()[:255] or False,
            'fbp': str(payload.get('fbp') or '').strip()[:255] or False,
            'campaign_id': camp_id,
            'product_id': product_id,
            'value': raw_val,
            'search_query': str(payload.get('search_query') or '').strip()[:120] or False,
            'ip_hash': _hash_ip(self.env, ip_address),
            'is_suspected_bot': bool(is_bot),
            'occurred_at': fields.Datetime.now(),
            'company_id': comp_id,
        }
        # P1-7 FIX: savepoint bắt IntegrityError chống race condition beacon/retry song song
        try:
            with self.env.cr.savepoint():
                rec = self.sudo().create(vals)
            return rec, 'created'
        except IntegrityError:
            dup = self.sudo().search([('event_id', '=', event_id)], limit=1)
            return dup, 'deduped'

    @api.model
    def bind_visitor_identity(self, visitor_id, customer_id=False, lead_id=False):
        """Identity Resolution: nối ngược toàn bộ hành vi 30 ngày của visitor_id vào Customer/Lead."""
        vid = (visitor_id or '').strip()[:96]
        if not vid or (not customer_id and not lead_id):
            return 0
        cutoff = fields.Datetime.now() - timedelta(days=30)
        dom = [('visitor_id', '=', vid), ('occurred_at', '>=', cutoff)]
        evs = self.sudo().search(dom, order='occurred_at desc, id desc')
        if not evs:
            return 0
        update_vals = {}
        if customer_id:
            update_vals['customer_id'] = int(customer_id)
        if lead_id:
            update_vals['lead_id'] = int(lead_id)
        if update_vals:
            evs.write(update_vals)

        # P1-B FIX: backfill Meta click/browser IDs & UTM từ web event mới nhất vào Customer/Lead
        latest_fbclid = next((e.fbclid for e in evs if e.fbclid), '')
        latest_fbc = next((e.fbc for e in evs if e.fbc), '')
        latest_fbp = next((e.fbp for e in evs if e.fbp), '')
        latest_utm_src = next((e.utm_source for e in evs if e.utm_source), '')
        latest_utm_med = next((e.utm_medium for e in evs if e.utm_medium), '')
        latest_utm_cmp = next((e.utm_campaign for e in evs if e.utm_campaign), '')
        latest_camp_id = next((e.campaign_id.id for e in evs if e.campaign_id), False)

        for model_name, rec_id in (('khach_hang.customer', customer_id), ('khach_hang.potential_customer', lead_id)):
            if not rec_id:
                continue
            target = self.env[model_name].sudo().browse(int(rec_id)).exists()
            if not target:
                continue
            attr_vals = {}
            if latest_fbclid:
                attr_vals['fbclid'] = latest_fbclid
            if latest_fbc:
                attr_vals['fbc'] = latest_fbc
            if latest_fbp:
                attr_vals['fbp'] = latest_fbp
            if not target.utm_source and latest_utm_src:
                attr_vals['utm_source'] = latest_utm_src
            if not target.utm_medium and latest_utm_med:
                attr_vals['utm_medium'] = latest_utm_med
            if not target.utm_campaign and latest_utm_cmp:
                attr_vals['utm_campaign'] = latest_utm_cmp
            if not target.mkt_campaign_id and latest_camp_id:
                attr_vals['mkt_campaign_id'] = latest_camp_id
            if attr_vals:
                target.with_context(skip_mkt_automation=True).write(attr_vals)
        return len(evs)


class MktTrafficDaily(models.Model):
    _name = 'mkt.traffic.daily'
    _description = 'Tổng hợp Traffic & Phễu Web theo ngày'
    _order = 'date desc, page_views desc'

    date = fields.Date(string='Ngày', required=True, index=True)
    source = fields.Char(string='Nguồn kênh', default='direct', index=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', ondelete='set null', index=True)
    device_type = fields.Selection([
        ('desktop', 'Desktop'),
        ('mobile', 'Mobile'),
        ('tablet', 'Tablet'),
    ], string='Thiết bị', default='desktop')
    page_views = fields.Integer(string='Lượt xem trang', default=0)
    unique_visitors = fields.Integer(string='Khách duy nhất', default=0)
    product_views = fields.Integer(string='Xem sản phẩm', default=0)
    add_to_carts = fields.Integer(string='Thêm giỏ hàng', default=0)
    checkouts = fields.Integer(string='Bắt đầu thanh toán', default=0)
    leads = fields.Integer(string='Lead form', default=0)
    orders = fields.Integer(string='Đơn hàng', default=0)
    revenue = fields.Float(string='Doanh thu (VNĐ)', default=0.0)
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    @api.model
    def _cron_rollup_and_prune_traffic(self, days_back=2, prune_days=90):
        """Rollup non-bot theo múi giờ Việt Nam (Asia/Ho_Chi_Minh) và xóa batch log thô > 90 ngày."""
        Event = self.env['mkt.web.event'].sudo()
        now_utc = datetime.utcnow().replace(tzinfo=timezone.utc)
        now_vn = now_utc.astimezone(VN_TZ)
        start_vn_date = (now_vn - timedelta(days=max(0, int(days_back) - 1))).date()
        start_utc_dt = datetime.combine(start_vn_date, datetime.min.time(), tzinfo=VN_TZ).astimezone(timezone.utc).replace(tzinfo=None)

        evs = Event.search([
            ('is_suspected_bot', '=', False),
            ('occurred_at', '>=', start_utc_dt),
        ])

        buckets = {}
        for ev in evs:
            occ_dt = ev.occurred_at or now_utc.replace(tzinfo=None)
            ev_vn_date = occ_dt.replace(tzinfo=timezone.utc).astimezone(VN_TZ).date()
            src = (ev.utm_source or ('direct' if not ev.referrer else 'referral')).strip().lower()[:64]
            camp_id = ev.campaign_id.id if ev.campaign_id else False
            dev = ev.device_type or 'desktop'
            comp_id = ev.company_id.id if ev.company_id else self.env.company.id
            key = (ev_vn_date, src, camp_id, dev, comp_id)
            b = buckets.setdefault(key, {
                'visitors': set(),
                'page_views': 0,
                'product_views': 0,
                'add_to_carts': 0,
                'checkouts': 0,
                'leads': 0,
                'orders': 0,
                'revenue': 0.0,
            })
            b['visitors'].add(ev.visitor_id)
            if ev.event_type == 'page_view':
                b['page_views'] += 1
            elif ev.event_type == 'view_product':
                b['product_views'] += 1
            elif ev.event_type == 'add_to_cart':
                b['add_to_carts'] += 1
            elif ev.event_type == 'begin_checkout':
                b['checkouts'] += 1
            elif ev.event_type == 'contact_submit':
                b['leads'] += 1
            elif ev.event_type == 'purchase':
                b['orders'] += 1
                b['revenue'] += float(ev.value or 0.0)

        # P1-8 FIX: xóa các dòng rollup cũ trong cửa sổ ngày vừa tính trước khi upsert lại (tránh kẹt dòng bot)
        self.sudo().search([('date', '>=', start_vn_date)]).unlink()
        upserted = 0
        for (ev_date, src, camp_id, dev, comp_id), b in buckets.items():
            self.sudo().create({
                'date': ev_date,
                'source': src,
                'campaign_id': camp_id,
                'device_type': dev,
                'company_id': comp_id,
                'page_views': b['page_views'],
                'unique_visitors': len(b['visitors']),
                'product_views': b['product_views'],
                'add_to_carts': b['add_to_carts'],
                'checkouts': b['checkouts'],
                'leads': b['leads'],
                'orders': b['orders'],
                'revenue': b['revenue'],
            })
            upserted += 1

        # Dọn log thô > prune_days theo batch an toàn (tối đa 500 dòng/lần)
        prune_cutoff = now_utc.replace(tzinfo=None) - timedelta(days=int(prune_days))
        old_evs = Event.search([('occurred_at', '<', prune_cutoff)], limit=500)
        pruned = len(old_evs)
        if old_evs:
            old_evs.unlink()
        _logger.info('[MKT Traffic Rollup] Upserted %s daily rows (VN TZ), pruned %s raw events > %sd.', upserted, pruned, prune_days)
        return {'upserted': upserted, 'pruned': pruned}
