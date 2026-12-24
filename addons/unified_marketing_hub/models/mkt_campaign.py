# -*- coding: utf-8 -*-
"""Chiến dịch Marketing hợp nhất: UTM, Budget Guardrail, Duyệt 2 lớp, QLVB tự động, Attribution ROI."""
from datetime import datetime
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
from ..services.compliance_guard import adjust_for_quiet_hours, check_recipient_compliance
from ..services.content_validator import render_safe_template
from ..services.normalizer import build_dedup_key
from ..services.tracker import compute_attributed_revenues


class MktCampaign(models.Model):
    _name = 'mkt.campaign'
    _description = 'Chiến Dịch Marketing Hợp Nhất'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Tên chiến dịch', required=True, tracking=True)
    code = fields.Char(string='Mã chiến dịch', required=True, copy=False, index=True, default='MKT-NEW')
    description = fields.Text(string='Mục tiêu & Ghi chú chiến dịch')

    # UTM chuẩn hóa
    utm_campaign = fields.Char(string='UTM Campaign', required=True, index=True)
    utm_source = fields.Char(string='UTM Source mặc định', default='dainam_mkt_hub')
    utm_medium = fields.Char(string='UTM Medium mặc định', default='omnichannel')
    fallback_url = fields.Char(
        string='URL Fallback khi hết hạn (Chống 404)',
        default='http://localhost:3000/products.html',
        help='Khi chiến dịch kết thúc/hết hạn, link tracking cũ sẽ tự chuyển hướng về URL này để không bao giờ gặp lỗi 404.',
    )

    state = fields.Selection([
        ('draft', 'Bản nháp'),
        ('pending_approval', 'Chờ duyệt Ngân sách'),
        ('approved', 'Đã duyệt'),
        ('running', 'Đang chạy'),
        ('paused', 'Tạm dừng'),
        ('done', 'Hoàn thành'),
        ('cancelled', 'Đã hủy'),
    ], string='Trạng thái', default='draft', tracking=True, group_expand='_expand_states')

    start_date = fields.Datetime(string='Ngày bắt đầu', default=fields.Datetime.now, tracking=True)
    end_date = fields.Datetime(string='Ngày kết thúc', tracking=True)

    # Phân tách quyền & Liên kết Nhân sự / Văn bản / Sản phẩm
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, required=True)
    don_vi_id = fields.Many2one('don_vi', string='Phòng ban phụ trách (QLNS)', tracking=True)
    manager_id = fields.Many2one('nhan_vien', string='Trưởng chiến dịch (QLNS)', tracking=True)
    approver_id = fields.Many2one('nhan_vien', string='Người phê duyệt ngân sách', tracking=True)
    van_ban_di_id = fields.Many2one('van_ban_di', string='Tờ trình / Quyết định (QLVB)', readonly=True)
    product_ids = fields.Many2many('khach_hang.product', 'mkt_campaign_product_rel', 'campaign_id', 'product_id', string='Sản phẩm quảng bá')
    has_out_of_stock_product = fields.Boolean(string='Có sản phẩm hết hàng', compute='_compute_stock_guard')

    # Đối tượng & Cấu hình bảo vệ
    segment_ids = fields.Many2many('mkt.segment', 'mkt_campaign_segment_rel', 'campaign_id', 'segment_id', string='Phân khúc mục tiêu')
    require_consent = fields.Boolean(
        string='Bắt buộc có Consent hợp lệ (Luật 91/2025)',
        default=True,
        help='Tắt chỉ khi gửi thông báo giao dịch/bảo trì không mang tính quảng cáo.',
    )
    audience_sanity_threshold = fields.Integer(
        string='Ngưỡng cảnh báo quy mô người nhận',
        default=5000,
        help='Nếu tổng người nhận vượt ngưỡng này hoặc chi phí dự kiến vượt ngân sách, hệ thống tự động khóa chờ duyệt 2 lớp.',
    )

    # Ngân sách & Attribution
    budget = fields.Float(string='Ngân sách phê duyệt (VNĐ)', default=10_000_000.0, tracking=True)
    media_spend = fields.Float(string='Chi phí truyền thông / Ads / Sự kiện (VNĐ)', default=0.0, tracking=True)
    estimated_cost = fields.Float(string='Chi phí ước tính tối đa (VNĐ)', compute='_compute_budget_and_audience', store=True)
    actual_cost = fields.Float(string='Chi phí thực tế đã chi (VNĐ)', compute='_compute_kpis')
    budget_exceeded = fields.Boolean(string='Vượt ngân sách', compute='_compute_budget_and_audience', store=True)
    attribution_model = fields.Selection([
        ('last_touch', 'Last-Touch (Chạm cuối — Khuyên dùng)'),
        ('first_touch', 'First-Touch (Chạm đầu)'),
        ('linear', 'Linear (Chia đều các điểm chạm)'),
    ], string='Mô hình quy kết doanh thu', default='last_touch', required=True)

    # Quan hệ con
    content_ids = fields.One2many('mkt.content', 'campaign_id', string='Nội dung đa kênh')
    flow_ids = fields.One2many('mkt.automation.flow', 'campaign_id', string='Luồng Automation')
    link_ids = fields.One2many('mkt.link.tracker', 'campaign_id', string='Link Tracking UTM')
    dispatch_ids = fields.One2many('mkt.dispatch.queue', 'campaign_id', string='Hàng đợi phát hành')
    task_ids = fields.One2many('task.management.task', 'mkt_campaign_id', string='Công việc triển khai (KPI)')

    # KPI tổng hợp
    audience_count = fields.Integer(string='Đối tượng mục tiêu (đã khử trùng)', compute='_compute_budget_and_audience', store=True)
    sent_count = fields.Integer(string='Đã gửi', compute='_compute_kpis')
    delivered_count = fields.Integer(string='Đã nhận', compute='_compute_kpis')
    open_count = fields.Integer(string='Đã mở (thật)', compute='_compute_kpis')
    click_count = fields.Integer(string='Đã click (thật)', compute='_compute_kpis')
    share_count = fields.Integer(string='Lượt share Card', compute='_compute_kpis')
    lead_count = fields.Integer(string='Lead sinh ra', compute='_compute_kpis')
    order_count = fields.Float(string='Đơn hàng quy kết', compute='_compute_kpis')
    attributed_revenue = fields.Float(string='Doanh thu quy kết (VNĐ)', compute='_compute_kpis')
    open_rate = fields.Float(string='Tỷ lệ mở (%)', compute='_compute_kpis')
    click_rate = fields.Float(string='CTR (%)', compute='_compute_kpis')
    roi_pct = fields.Float(string='ROI (%)', compute='_compute_kpis')
    dlq_open_count = fields.Integer(string='Job lỗi DLQ', compute='_compute_kpis')
    task_count = fields.Integer(string='Số công việc', compute='_compute_kpis')

    _code_unique = models.Constraint('UNIQUE(code)', 'Mã chiến dịch Marketing phải là duy nhất!')

    def _expand_states(self, states, domain):
        return ['draft', 'pending_approval', 'approved', 'running', 'paused', 'done']

    @api.constrains('start_date', 'end_date', 'budget')
    def _check_dates_and_budget(self):
        for rec in self:
            if rec.start_date and rec.end_date and rec.end_date < rec.start_date:
                raise ValidationError('Ngày kết thúc chiến dịch không thể trước ngày bắt đầu!')
            if rec.budget < 0:
                raise ValidationError('Ngân sách chiến dịch không thể âm!')

    @api.depends('product_ids.stock_quantity')
    def _compute_stock_guard(self):
        for rec in self:
            rec.has_out_of_stock_product = any((p.stock_quantity or 0) <= 0 for p in rec.product_ids)

    def _collect_deduped_audience(self, channel_type=None):
        """Gộp toàn bộ phân khúc mục tiêu và khử trùng theo (channel_type, normalized_address)."""
        self.ensure_one()
        seen = {}
        for seg in self.segment_ids:
            for item in seg.get_matched_records():
                if channel_type == 'email':
                    addr = item['email']
                elif channel_type in ('sms', 'zalo_zns'):
                    addr = item['phone']
                else:
                    addr = item['email'] or item['phone']
                if not addr:
                    continue
                key = (channel_type or 'any', addr)
                if key not in seen:
                    seen[key] = {**item, 'address': addr}
        return list(seen.values())

    @api.depends('segment_ids', 'content_ids.sms_estimated_unit_cost', 'content_ids.channel_type', 'budget')
    def _compute_budget_and_audience(self):
        for rec in self:
            all_unique = rec._collect_deduped_audience()
            rec.audience_count = len(all_unique)
            est = 0.0
            for content in rec.content_ids.filtered(lambda c: c.state != 'archived'):
                if content.channel_type in ('sms', 'zalo_zns'):
                    phones = rec._collect_deduped_audience(content.channel_type)
                    unit = content.sms_estimated_unit_cost or (content.channel_account_id.unit_cost if content.channel_account_id else 550.0)
                    est += len(phones) * unit
                elif content.channel_type == 'email':
                    emails = rec._collect_deduped_audience('email')
                    unit = content.channel_account_id.unit_cost if content.channel_account_id else 15.0
                    est += len(emails) * unit
            rec.estimated_cost = round(est, 2)
            rec.budget_exceeded = bool(rec.budget > 0 and rec.estimated_cost > rec.budget)

    def _compute_kpis(self):
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        Event = self.env['mkt.tracking.event'].sudo()
        CardInst = self.env['mkt.card.instance'].sudo()
        Lead = self.env['khach_hang.potential_customer'].sudo()
        Dlq = self.env['mkt.dlq'].sudo()
        Task = self.env['task.management.task'].sudo()

        # Tính Attribution 1 lần theo từng mô hình dùng bởi các record hiện tại
        rev_cache = {}
        for rec in self:
            model_key = rec.attribution_model or 'last_touch'
            if model_key not in rev_cache:
                rev_cache[model_key] = compute_attributed_revenues(self.env, attribution_model=model_key)

            dispatches = Dispatch.search([('campaign_id', '=', rec.id)])
            sent_states = ('sent', 'delivered', 'opened', 'clicked', 'replied')
            sent_d = dispatches.filtered(lambda d: d.state in sent_states)
            deliv_d = dispatches.filtered(lambda d: d.state in ('delivered', 'opened', 'clicked', 'replied'))

            rec.sent_count = len(sent_d)
            rec.delivered_count = len(deliv_d)
            rec.actual_cost = (rec.media_spend or 0.0) + sum(dispatches.mapped('actual_cost'))

            rec.open_count = Event.search_count([
                ('campaign_id', '=', rec.id),
                ('event_type', '=', 'open'),
                ('is_suspected_bot', '=', False),
            ])
            rec.click_count = Event.search_count([
                ('campaign_id', '=', rec.id),
                ('event_type', '=', 'click'),
                ('is_suspected_bot', '=', False),
            ])
            rec.share_count = sum(CardInst.search([('campaign_id', '=', rec.id)]).mapped('share_count'))
            rec.lead_count = Lead.search_count([('mkt_campaign_id', '=', rec.id)])

            attr = rev_cache[model_key].get(rec.id, {'revenue': 0.0, 'order_count': 0.0})
            rec.attributed_revenue = attr['revenue']
            rec.order_count = round(attr['order_count'], 2)

            denom = max(rec.delivered_count, rec.sent_count, 1)
            rec.open_rate = round((rec.open_count / denom) * 100.0, 1) if rec.sent_count else 0.0
            rec.click_rate = round((rec.click_count / denom) * 100.0, 1) if rec.sent_count else 0.0
            cost_base = rec.actual_cost if rec.actual_cost > 0 else rec.estimated_cost
            rec.roi_pct = round(((rec.attributed_revenue - cost_base) / cost_base) * 100.0, 1) if cost_base > 0 else 0.0
            rec.dlq_open_count = Dlq.search_count([('campaign_id', '=', rec.id), ('state', '=', 'open')])
            rec.task_count = Task.search_count([('mkt_campaign_id', '=', rec.id)])

    def _create_approval_van_ban_di(self):
        """Tự động sinh văn bản tờ trình / quyết định triển khai chiến dịch sang QLVB (van_ban_di)."""
        if 'van_ban_di' not in self.env:
            return
        VBD = self.env['van_ban_di'].sudo()
        for rec in self:
            if rec.van_ban_di_id:
                continue
            vals = {
                'so_van_ban_di': f'MKT-{rec.id}',
                'so_hieu_van_ban': f'QĐ-MKT/{rec.code}',
                'ten_van_ban': f'Quyết định phê duyệt chiến dịch Marketing: {rec.name}',
                'noi_nhan': rec.don_vi_id.ten_don_vi if rec.don_vi_id else 'Ban Giám Đốc & Phòng Marketing',
                'ngay_ban_hanh': fields.Date.context_today(rec),
                'nguoi_xu_ly_id': rec.manager_id.id if rec.manager_id else False,
                'trich_yeu': (
                    f'Phê duyệt triển khai chiến dịch {rec.code} ({rec.name}). '
                    f'Ngân sách: {rec.budget:,.0f} VNĐ | Chi phí ước tính: {rec.estimated_cost:,.0f} VNĐ | '
                    f'UTM: {rec.utm_campaign}.'
                ),
                'trang_thai': 'da_duyet',
                'mkt_campaign_id': rec.id,
            }
            loai = self.env['loai_van_ban'].sudo().search([], limit=1)
            if loai:
                vals['loai_van_ban_id'] = loai.id
            doc = VBD.create(vals)
            rec.van_ban_di_id = doc.id

    def action_submit_or_launch(self):
        """
        Kiểm tra Audience Sanity Check & Budget Guardrail trước khi chạy:
        - Nếu chi phí ước tính > ngân sách HOẶC quy mô vượt ngưỡng sanity -> khóa về `pending_approval`.
        - Nếu có nội dung AI chưa được duyệt (draft) -> chặn nhắc Human-in-the-loop.
        - Nếu sản phẩm quảng bá hết tồn kho -> cảnh báo chặn.
        """
        for rec in self:
            if rec.has_out_of_stock_product:
                raise UserError(
                    'Cảnh báo tồn kho: Chiến dịch đang gắn sản phẩm đã hết hàng (tồn kho = 0). '
                    'Vui lòng bổ sung tồn kho hoặc gỡ sản phẩm trước khi phát hành!'
                )
            unapproved_ai = rec.content_ids.filtered(lambda c: c.ai_generated and c.state != 'approved')
            if unapproved_ai:
                raise UserError(
                    f'Kiểm soát AI (Human-in-the-loop): Có {len(unapproved_ai)} nội dung do AI tạo '
                    f'vẫn ở trạng thái nháp/chờ duyệt. Vui lòng kiểm tra và bấm "Duyệt nội dung" trước khi chạy!'
                )
            if (rec.budget > 0 and rec.estimated_cost > rec.budget) or (rec.audience_count > rec.audience_sanity_threshold):
                rec.write({'state': 'pending_approval'})
                rec.message_post(
                    body=f'🛡️ <b>Budget Guardrail kích hoạt:</b> Chi phí ước tính ({rec.estimated_cost:,.0f} ₫) '
                         f'vượt ngân sách ({rec.budget:,.0f} ₫) hoặc vượt ngưỡng {rec.audience_sanity_threshold:,} người nhận. '
                         f'Đã khóa chuyển trạng thái <b>Chờ duyệt 2 lớp</b>.'
                )
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Kích hoạt Chốt chặn Ngân sách (Budget Guardrail)',
                        'message': 'Chi phí ước tính vượt ngân sách hoặc quy mô đối tượng quá lớn — đã chuyển sang Chờ duyệt 2 lớp.',
                        'type': 'warning',
                        'sticky': False,
                        'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
                    },
                }
            rec._create_approval_van_ban_di()
            rec.write({'state': 'running'})
            rec.message_post(body='🚀 Chiến dịch đã vượt qua Budget Guardrail và chuyển sang trạng thái <b>Đang chạy</b>.')
        return True

    def action_approve_budget(self):
        """Phê duyệt 2 lớp cho chiến dịch vượt ngân sách & tự động sinh văn bản đi QLVB."""
        if not self.env.user.has_group('unified_marketing_hub.group_marketing_manager') and not self.env.user.has_group('base.group_system'):
            raise UserError('Chỉ Quản lý Marketing hoặc Quản trị viên mới có quyền phê duyệt chiến dịch vượt ngân sách!')
        for rec in self:
            rec._create_approval_van_ban_di()
            rec.write({'state': 'approved'})
            rec.message_post(body=f'✅ <b>{self.env.user.name}</b> đã phê duyệt ngân sách chiến dịch và lưu quyết định sang QLVB.')
        return True

    def action_start_running(self):
        for rec in self:
            if rec.state == 'pending_approval':
                raise UserError('Chiến dịch đang bị khóa chờ duyệt ngân sách (Budget Guardrail). Cần phê duyệt trước khi chạy!')
            rec._create_approval_van_ban_di()
            rec.write({'state': 'running'})
        return True

    def action_pause(self):
        self.write({'state': 'paused'})

    def action_done(self):
        self.write({'state': 'done', 'end_date': fields.Datetime.now()})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_enqueue_broadcast(self, scheduled_dt=None):
        """
        Đẩy toàn bộ nội dung Email/SMS/ZNS đã duyệt của chiến dịch vào Outbox `mkt.dispatch.queue`:
        - Khử trùng liên nguồn theo (campaign_id, channel_type, normalized_address).
        - Tự động điều chỉnh Quiet Hours (07:00-22:00 giờ Asia/Ho_Chi_Minh).
        - Áp dụng fallback biến cá nhân hóa an toàn (không bao giờ in None).
        - Gắn Budget Guardrail: không cho phép enqueue nếu đang pending_approval hoặc vượt ngân sách chưa duyệt.
        """
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        CardInst = self.env['mkt.card.instance'].sudo()
        created = Dispatch.browse()
        base_sched = scheduled_dt or fields.Datetime.now()

        for rec in self:
            if rec.state == 'pending_approval':
                raise UserError('Chiến dịch đang ở trạng thái Chờ duyệt Ngân sách — không thể đưa vào hàng đợi gửi!')
            if rec.state == 'draft' and rec.budget > 0 and rec.estimated_cost > rec.budget:
                rec.write({'state': 'pending_approval'})
                raise UserError('Chi phí ước tính vượt ngân sách phê duyệt — chiến dịch đã tự động khóa sang Chờ duyệt 2 lớp!')

            contents = rec.content_ids.filtered(lambda c: c.channel_type in ('email', 'sms', 'zalo_zns') and c.state in ('approved', 'review', 'draft'))
            for content in contents:
                if content.ai_generated and content.state != 'approved':
                    raise UserError(f'Nội dung AI "{content.name}" chưa được con người duyệt — không thể enqueue!')

                audience = rec._collect_deduped_audience(content.channel_type)
                # Kiểm tra Quiet Hours cho SMS/ZNS
                sched_utc = base_sched
                if content.channel_type in ('sms', 'zalo_zns'):
                    sched_utc, _ = adjust_for_quiet_hours(base_sched)

                # Tìm Card config nếu chiến dịch có Marketing Card để nhúng link cá nhân hóa
                card_cfg = self.env['mkt.card.config'].sudo().search([('campaign_id', '=', rec.id)], limit=1)

                for person in audience:
                    norm_addr = person['address']
                    # Khử trùng cấp chiến dịch + kênh + địa chỉ chuẩn hóa (1 địa chỉ chỉ nhận 1 lần/chiến dịch/kênh)
                    dedup_key = build_dedup_key(f'camp:{rec.id}:ch:{content.channel_type}', content.channel_type, norm_addr)
                    if Dispatch.search([('dedup_key', '=', dedup_key)], limit=1):
                        continue

                    card_url = ''
                    if card_cfg:
                        inst = CardInst.get_or_create_for_recipient(
                            card_cfg,
                            customer_id=person['customer_id'],
                            lead_id=person['lead_id'],
                            recipient_name=person['name'],
                        )
                        card_url = f'/mkt/card/{inst.share_slug}'

                    ctx_vars = {
                        'name': person['name'],
                        'first_name': (person['name'].split()[-1] if person['name'] else ''),
                        'customer_name': person['name'],
                        'campaign_name': rec.name,
                        'utm_campaign': rec.utm_campaign,
                        'card_url': card_url or rec.fallback_url or 'http://localhost:3000',
                        'unsubscribe_url': f'/mkt/preferences/{dedup_key[:24]}',
                    }
                    is_html = content.channel_type == 'email'
                    rendered_subject = render_safe_template(content.subject or rec.name, ctx_vars, is_html=False)
                    raw_body = content.body_html if is_html else content.body_text
                    rendered_body = render_safe_template(raw_body or '', ctx_vars, is_html=is_html)

                    unit_cost = (
                        content.sms_estimated_unit_cost
                        if content.channel_type in ('sms', 'zalo_zns')
                        else (content.channel_account_id.unit_cost if content.channel_account_id else 15.0)
                    )

                    # Kiểm tra compliance trước (nếu vi phạm vẫn ghi log skipped_compliance minh bạch)
                    allowed, comp_code, comp_detail = check_recipient_compliance(
                        self.env, norm_addr, content.channel_type, require_consent=rec.require_consent
                    )
                    init_state = 'queued' if allowed else 'skipped_compliance'

                    job = Dispatch.create({
                        'campaign_id': rec.id,
                        'content_id': content.id,
                        'channel_account_id': content.channel_account_id.id if content.channel_account_id else False,
                        'channel_type': content.channel_type,
                        'customer_id': person['customer_id'],
                        'lead_id': person['lead_id'],
                        'recipient_name': person['name'] or 'Anh/Chị',
                        'normalized_address': norm_addr,
                        'dedup_key': dedup_key,
                        'rendered_subject': rendered_subject,
                        'rendered_body': rendered_body,
                        'unsubscribe_url': ctx_vars['unsubscribe_url'],
                        'scheduled_at': sched_utc,
                        'estimated_cost': unit_cost if allowed else 0.0,
                        'state': init_state,
                        'last_error': '' if allowed else f'[{comp_code}] {comp_detail}',
                    })
                    created |= job

        return created

    def action_enqueue_broadcast_ui(self):
        """Wrapper an toàn JSON-RPC cho nút trên Form chiến dịch."""
        created = self.action_enqueue_broadcast()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã đẩy vào Hàng đợi Outbox',
                'message': f'Đã tạo {len(created)} job mới (đã khử trùng đa nguồn & kiểm tra pháp lý VN).',
                'type': 'success' if created else 'info',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_generate_campaign_tasks(self):
        """Liên kết Task Management: tự sinh bộ công việc triển khai chiến dịch và phân bổ cho nhân sự."""
        Task = self.env['task.management.task']
        today = fields.Date.context_today(self)
        created_cnt = 0
        templates = [
            ('Thiết kế nội dung Email / SMS / Marketing Card', '2', 2),
            ('Kiểm tra phân khúc khách hàng & Bằng chứng Consent (Luật 91/2025)', '2', 3),
            ('Theo dõi Omnichannel Inbox & Đánh giá ROI phễu chuyển đổi', '1', 7),
        ]
        for rec in self:
            for title, prio, offset in templates:
                full_name = f'[{rec.code}] {title}'
                if Task.search([('mkt_campaign_id', '=', rec.id), ('name', '=', full_name)], limit=1):
                    continue
                Task.create({
                    'name': full_name,
                    'description': f'<p>Công việc triển khai chiến dịch Marketing <b>{rec.name}</b> (UTM: {rec.utm_campaign}).</p>',
                    'mkt_campaign_id': rec.id,
                    'nhan_vien_id': rec.manager_id.id if rec.manager_id else False,
                    'start_date': today,
                    'deadline': fields.Date.add(today, days=offset),
                    'priority': prio,
                    'state': 'todo',
                })
                created_cnt += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã sinh công việc triển khai',
                'message': f'Đã tạo {created_cnt} công việc mới liên kết sang Quản lý Công việc (KPI).',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_open_tasks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Công việc — {self.name}',
            'res_model': 'task.management.task',
            'view_mode': 'kanban,list,form',
            'domain': [('mkt_campaign_id', '=', self.id)],
            'context': {'default_mkt_campaign_id': self.id},
        }

    def action_open_dispatches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Hàng đợi phát hành — {self.name}',
            'res_model': 'mkt.dispatch.queue',
            'view_mode': 'list,form',
            'domain': [('campaign_id', '=', self.id)],
        }

    def action_open_dlq(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Dead-Letter Queue — {self.name}',
            'res_model': 'mkt.dlq',
            'view_mode': 'list,form',
            'domain': [('campaign_id', '=', self.id)],
        }
