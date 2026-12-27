# -*- coding: utf-8 -*-
"""
Visual Workflow Automation Engine:
- Flow Versioning (`mkt.flow.version`): khóa chỉnh sửa graph khi đang active, drain khách cũ an toàn.
- Idempotency cứng: SQL `UNIQUE(participant_id, node_id)` trên `mkt.execution.trace`.
- Chống Infinite Loop: context `skip_mkt_automation=True`, `max_entry_per_record`, `reentry_cooldown_hours`.
- Exit Criteria thời gian thực: dừng ngay khi khách mua hàng (Goal Met), Opt-out, hoặc có khiếu nại mở ở Chatbot CSKH.
"""
import ast
import json
import logging
import urllib.request
from datetime import datetime, timedelta
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
from ..services.compliance_guard import adjust_for_quiet_hours, check_recipient_compliance
from ..services.content_validator import is_safe_public_url, render_safe_template, safe_urlopen
from ..services.normalizer import build_dedup_key, normalize_email, normalize_phone_e164

_logger = logging.getLogger(__name__)


class MktAutomationFlow(models.Model):
    _name = 'mkt.automation.flow'
    _description = 'Luồng Tự Động Hóa Marketing Đa Kênh (Automation Flow)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Tên luồng Automation', required=True, tracking=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch cha', required=True, ondelete='cascade', index=True)
    segment_id = fields.Many2one('mkt.segment', string='Phân khúc đầu vào (Trigger Segment)')
    target_model = fields.Selection([
        ('khach_hang.potential_customer', 'Khách Hàng Tiềm Năng (Lead)'),
        ('khach_hang.customer', 'Khách Hàng Chính Thức (CRM)'),
    ], string='Model đối tượng đích', required=True, default='khach_hang.potential_customer')
    entry_domain = fields.Text(
        string='Điều kiện đầu vào bổ sung (Domain)',
        default='[]',
        help="VD: [('interest_level', '=', 'high')] hoặc [('churn_risk_label', '=', 'high')]",
    )

    state = fields.Selection([
        ('draft', 'Bản nháp'),
        ('running', 'Đang chạy tự động'),
        ('paused', 'Tạm dừng'),
        ('archived', 'Lưu trữ'),
    ], string='Trạng thái', default='draft', tracking=True)

    # Anti-Infinite Loop & Exit Criteria
    max_entry_per_record = fields.Integer(string='Số lần vào luồng tối đa / khách', default=1)
    reentry_cooldown_hours = fields.Integer(string='Thời gian chờ vào lại (giờ)', default=72)
    exit_on_order = fields.Boolean(string='Tự thoát khi khách chốt/xác nhận đơn hàng (Goal Met)', default=True)
    exit_on_complaint = fields.Boolean(string='Tự thoát khi có khiếu nại mở (Chatbot / Feedback tiêu cực)', default=True)
    exit_on_opt_out = fields.Boolean(string='Tự thoát ngay khi khách Opt-out / DNC', default=True)

    version_ids = fields.One2many('mkt.flow.version', 'flow_id', string='Danh sách phiên bản (Flow Versioning)')
    active_version_id = fields.Many2one('mkt.flow.version', string='Phiên bản đang hoạt động', copy=False)
    participant_ids = fields.One2many('mkt.participant', 'flow_id', string='Đối tượng tham gia')

    total_participants = fields.Integer(string='Tổng tham gia', compute='_compute_participant_stats')
    active_participants = fields.Integer(string='Đang chạy', compute='_compute_participant_stats')
    completed_participants = fields.Integer(string='Hoàn tất', compute='_compute_participant_stats')
    exited_participants = fields.Integer(string='Đã thoát (Goal/Suppress)', compute='_compute_participant_stats')

    @api.depends('participant_ids.state')
    def _compute_participant_stats(self):
        for rec in self:
            ps = rec.participant_ids
            rec.total_participants = len(ps)
            rec.active_participants = len(ps.filtered(lambda p: p.state == 'running'))
            rec.completed_participants = len(ps.filtered(lambda p: p.state == 'completed'))
            rec.exited_participants = len(ps.filtered(lambda p: p.state.startswith('exited_')))

    @api.model_create_multi
    def create(self, vals_list):
        flows = super().create(vals_list)
        Version = self.env['mkt.flow.version']
        for flow in flows:
            if not flow.version_ids:
                v1 = Version.create({
                    'flow_id': flow.id,
                    'version_number': 1,
                    'state': 'draft',
                })
                flow.active_version_id = v1.id
        return flows

    def action_activate_flow(self):
        for rec in self:
            ver = rec.active_version_id or rec.version_ids[:1]
            if not ver or not ver.node_ids:
                raise UserError('Vui lòng thêm ít nhất 1 bước (Node) trong phiên bản luồng trước khi kích hoạt!')
            # Các version active trước đó chuyển sang draining để khách cũ chạy hết an toàn
            other_active = rec.version_ids.filtered(lambda v: v.id != ver.id and v.state == 'active')
            if other_active:
                other_active.write({'state': 'draining'})
            ver.write({'state': 'active'})
            rec.write({'state': 'running', 'active_version_id': ver.id})
        return True

    def action_pause_flow(self):
        self.write({'state': 'paused'})

    def action_create_new_version(self):
        """Clone cấu trúc đồ thị hiện tại sang Version mới (Draft) trong khi version cũ tiếp tục drain an toàn."""
        self.ensure_one()
        src = self.active_version_id or self.version_ids.sorted('version_number')[-1:]
        next_num = max(self.version_ids.mapped('version_number') or [0]) + 1
        new_ver = self.env['mkt.flow.version'].create({
            'flow_id': self.id,
            'version_number': next_num,
            'state': 'draft',
            'graph_layout_json': src.graph_layout_json if src else '{}',
        })
        if src:
            node_map = {}
            # Tạo lần lượt các node gốc trước, node con sau
            remaining = list(src.node_ids.sorted('id'))
            for _ in range(len(remaining) + 2):
                if not remaining:
                    break
                next_rem = []
                for node in remaining:
                    if node.parent_node_id and node.parent_node_id.id not in node_map:
                        next_rem.append(node)
                        continue
                    cloned = node.with_context(allow_locked_clone=True).copy({
                        'flow_version_id': new_ver.id,
                        'parent_node_id': node_map.get(node.parent_node_id.id, False) if node.parent_node_id else False,
                    })
                    node_map[node.id] = cloned.id
                remaining = next_rem
        return new_ver

    def action_create_new_version_ui(self):
        """Wrapper an toàn JSON-RPC cho nút Tạo Version mới trên Form Flow."""
        new_ver = self.action_create_new_version()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã tạo phiên bản đồ thị mới',
                'message': f'Đã nhân bản sang {new_ver.name} (Draft) để chỉnh sửa an toàn.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _get_entry_domain_list(self):
        self.ensure_one()
        if not self.entry_domain:
            return []
        try:
            dom = ast.literal_eval(self.entry_domain.strip())
            return dom if isinstance(dom, list) else []
        except Exception:
            return []

    def _record_matches_entry(self, record):
        self.ensure_one()
        if not record or not record.exists():
            return False
        dom = self._get_entry_domain_list()
        if not dom:
            return True
        return bool(self.env[self.target_model].sudo().search_count([('id', '=', record.id)] + dom))

    def enroll_record(self, record, now_utc=None):
        """
        Đưa 1 bản ghi (Customer hoặc Lead) vào luồng Automation với đầy đủ lớp chống vòng lặp vô hạn:
        - Nếu context có `skip_mkt_automation=True` -> bỏ qua ngay.
        - Kiểm tra `max_entry_per_record` và `reentry_cooldown_hours`.
        - Khởi tạo `mkt.participant` và lập lịch các node gốc (`trigger_type == 'begin'`).
        """
        self.ensure_one()
        if self.env.context.get('skip_mkt_automation'):
            return self.env['mkt.participant']
        if self.state != 'running' or not self.active_version_id:
            return self.env['mkt.participant']
        if record._name != self.target_model:
            return self.env['mkt.participant']
        if not self._record_matches_entry(record):
            return self.env['mkt.participant']

        now = now_utc or datetime.utcnow()
        Participant = self.env['mkt.participant'].sudo()
        existing_all = Participant.search([
            ('flow_id', '=', self.id),
            ('target_model', '=', self.target_model),
            ('res_id', '=', record.id),
        ], order='entered_at desc, id desc')

        # Đang chạy trong luồng -> không enroll trùng
        if existing_all.filtered(lambda p: p.state == 'running'):
            return self.env['mkt.participant']
        # Vượt số lần vào tối đa (anti-infinite loop)
        if len(existing_all) >= max(1, self.max_entry_per_record or 1):
            return self.env['mkt.participant']
        # Kiểm tra cooldown
        if existing_all and self.reentry_cooldown_hours > 0:
            last_p = existing_all[0]
            if last_p.entered_at and (now - last_p.entered_at) < timedelta(hours=self.reentry_cooldown_hours):
                return self.env['mkt.participant']

        p_vals = {
            'flow_id': self.id,
            'flow_version_id': self.active_version_id.id,
            'target_model': self.target_model,
            'res_id': record.id,
            'customer_id': record.id if self.target_model == 'khach_hang.customer' else False,
            'lead_id': record.id if self.target_model == 'khach_hang.potential_customer' else False,
            'state': 'running',
            'entry_count': len(existing_all) + 1,
            'entered_at': now,
            'last_entry_at': now,
        }
        participant = Participant.create(p_vals)
        # Lập lịch toàn bộ node bắt đầu (parent_node_id = False & trigger_type = 'begin')
        root_nodes = self.active_version_id.node_ids.filtered(lambda n: not n.parent_node_id and n.trigger_type == 'begin')
        for node in root_nodes:
            participant._schedule_node(node, base_time=now)
        return participant

    def action_enroll_matching_records(self):
        """Quét đối tượng khớp Segment + Entry Domain để đưa vào luồng Automation."""
        enrolled = 0
        for flow in self:
            if flow.state != 'running':
                continue
            Model = self.env[flow.target_model].sudo()
            if flow.segment_id:
                items = flow.segment_id.get_matched_records()
                ids = [
                    i['customer_id'] if flow.target_model == 'khach_hang.customer' else i['lead_id']
                    for i in items
                ]
                ids = [x for x in ids if x]
                candidates = Model.browse(ids)
            else:
                candidates = Model.search(flow._get_entry_domain_list(), limit=200)
            for rec in candidates:
                if flow.enroll_record(rec):
                    enrolled += 1
        return enrolled

    def action_enroll_matching_records_ui(self):
        """Wrapper an toàn JSON-RPC cho nút Quét & Nạp đối tượng trên Form Flow."""
        count = self.action_enroll_matching_records()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Quét & Nạp đối tượng Automation',
                'message': f'Đã nạp thêm {count} đối tượng hợp lệ mới vào luồng.',
                'type': 'success' if count else 'info',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    @api.model
    def _handle_behavior_event(self, trigger_type, customer_id=False, lead_id=False, campaign_id=False, parent_node_id=False):
        """Khi có sự kiện thực (opened / clicked / replied / shared_card / converted), kích hoạt nhánh con tương ứng."""
        Participant = self.env['mkt.participant'].sudo()
        dom = [('state', '=', 'running')]
        if customer_id:
            dom.append(('customer_id', '=', customer_id))
        elif lead_id:
            dom.append(('lead_id', '=', lead_id))
        else:
            return 0
        if campaign_id:
            dom.append(('flow_id.campaign_id', '=', campaign_id))

        participants = Participant.search(dom)
        scheduled = 0
        now = datetime.utcnow()
        for part in participants:
            child_dom = [
                ('flow_version_id', '=', part.flow_version_id.id),
                ('trigger_type', '=', trigger_type),
            ]
            if parent_node_id:
                child_dom.append(('parent_node_id', '=', parent_node_id))
            nodes = self.env['mkt.workflow.node'].sudo().search(child_dom)
            for node in nodes:
                # Chỉ kích hoạt nếu node cha (nếu có) đã hoàn tất
                if node.parent_node_id:
                    parent_done = part.trace_ids.filtered(lambda t: t.node_id.id == node.parent_node_id.id and t.state == 'done')
                    if not parent_done:
                        continue
                if part._schedule_node(node, base_time=now):
                    scheduled += 1
        return scheduled

    @api.model
    def _cron_run_automation_engine(self, now_utc=None):
        """Cron trung tâm quét enroll mới, kiểm tra timeout nhánh `not_opened` và thực thi các trace đến hạn."""
        now = now_utc or datetime.utcnow()
        running_flows = self.sudo().search([('state', '=', 'running')])
        running_flows.action_enroll_matching_records()

        # 1. Đánh thức nhánh `not_opened` / `timeout` cho các participant của luồng ĐANG CHẠY
        Participant = self.env['mkt.participant'].sudo()
        for part in Participant.search([('state', '=', 'running'), ('flow_id.state', '=', 'running')]):
            done_traces = part.trace_ids.filtered(lambda t: t.state == 'done' and t.executed_at)
            for dt_trace in done_traces:
                timeout_children = part.flow_version_id.node_ids.filtered(
                    lambda n: n.parent_node_id.id == dt_trace.node_id.id and n.trigger_type in ('not_opened', 'timeout')
                )
                for child in timeout_children:
                    due_at = dt_trace.executed_at + child._get_delay_timedelta()
                    if now < due_at:
                        continue
                    if child.trigger_type == 'not_opened' and dt_trace.dispatch_id:
                        if dt_trace.dispatch_id.state in ('opened', 'clicked', 'replied'):
                            continue
                    part._schedule_node(child, base_time=now, force_immediate=True)

        # 2. Thực thi các trace đến hạn (CHỈ của luồng đang ở trạng thái running)
        due_traces = self.env['mkt.execution.trace'].sudo().search([
            ('state', '=', 'scheduled'),
            ('scheduled_at', '<=', now),
            ('participant_id.flow_id.state', '=', 'running'),
        ], order='scheduled_at asc, id asc', limit=100)
        for trace in due_traces:
            trace.execute_step(now_utc=now)
        return len(due_traces)


class MktFlowVersion(models.Model):
    _name = 'mkt.flow.version'
    _description = 'Phiên Bản Đồ Thị Workflow Automation (Flow Versioning)'
    _order = 'flow_id, version_number desc'

    name = fields.Char(string='Tên phiên bản', compute='_compute_name', store=True)
    flow_id = fields.Many2one('mkt.automation.flow', string='Luồng Automation', required=True, ondelete='cascade', index=True)
    version_number = fields.Integer(string='Số phiên bản', required=True, default=1)
    state = fields.Selection([
        ('draft', 'Nháp (Có thể chỉnh sửa)'),
        ('active', 'Đang chạy (Khóa cấu trúc)'),
        ('draining', 'Đang rút khách cũ (Draining)'),
        ('retired', 'Đã ngừng'),
    ], string='Trạng thái phiên bản', default='draft', required=True)
    is_locked = fields.Boolean(string='Khóa chỉnh sửa cấu trúc', compute='_compute_is_locked')
    graph_layout_json = fields.Text(string='Tọa độ Canvas JSON', default='{}')
    node_ids = fields.One2many('mkt.workflow.node', 'flow_version_id', string='Các bước (Nodes)')

    _flow_ver_unique = models.Constraint(
        'UNIQUE(flow_id, version_number)',
        'Số phiên bản trong cùng một luồng Automation phải là duy nhất!',
    )

    @api.depends('flow_id.name', 'version_number')
    def _compute_name(self):
        for rec in self:
            rec.name = f'{rec.flow_id.name or "Flow"} (v{rec.version_number})'

    @api.depends('state')
    def _compute_is_locked(self):
        for rec in self:
            rec.is_locked = rec.state in ('active', 'draining', 'retired')


class MktWorkflowNode(models.Model):
    _name = 'mkt.workflow.node'
    _description = 'Bước Hành Động / Rẽ Nhánh Trong Workflow Automation'
    _order = 'flow_version_id, id'

    name = fields.Char(string='Tên bước (Node)', required=True)
    flow_version_id = fields.Many2one('mkt.flow.version', string='Phiên bản luồng', required=True, ondelete='cascade', index=True)
    flow_id = fields.Many2one('mkt.automation.flow', related='flow_version_id.flow_id', store=True)
    parent_node_id = fields.Many2one('mkt.workflow.node', string='Node cha', ondelete='cascade')

    trigger_type = fields.Selection([
        ('begin', 'Bắt đầu luồng (Entry)'),
        ('opened', 'Khi đã Mở Email'),
        ('clicked', 'Khi đã Click liên kết (Lọc Bot)'),
        ('not_opened', 'Nếu KHÔNG mở sau thời gian chờ'),
        ('replied', 'Khi đã Phản hồi'),
        ('shared_card', 'Khi chia sẻ Marketing Card'),
        ('converted', 'Khi chuyển đổi thành công'),
        ('timeout', 'Sau khoảng thời gian trễ (Delay)'),
    ], string='Điều kiện kích hoạt', required=True, default='begin')

    delay_value = fields.Integer(string='Thời gian chờ', default=0)
    delay_unit = fields.Selection([
        ('minutes', 'Phút'),
        ('hours', 'Giờ'),
        ('days', 'Ngày'),
    ], string='Đơn vị chờ', default='hours')

    action_type = fields.Selection([
        ('send_email', 'Gửi Email Marketing'),
        ('send_sms', 'Gửi SMS / Zalo ZNS'),
        ('send_telegram', 'Gửi Telegram Bot'),
        ('send_in_app', 'Gửi thông báo In-App'),
        ('send_web_push', 'Gửi Web Push trình duyệt'),
        ('send_card', 'Tạo & Gửi Thẻ Marketing cá nhân hóa'),
        ('social_post', 'Đăng bài Social theo lịch'),
        ('update_lead_score', 'Cập nhật điểm tương tác & Mức quan tâm'),
        ('create_task', 'Tự động tạo Công việc KPI'),
        ('create_care_activity', 'Ghi Hoạt động Chăm sóc CRM'),
        ('convert_lead', 'Tự động chuyển Lead thành Khách hàng'),
        ('webhook', 'Gửi Discord / Slack / Custom Webhook'),
    ], string='Hành động thực thi', required=True, default='send_email')

    content_id = fields.Many2one('mkt.content', string='Nội dung sử dụng')
    card_config_id = fields.Many2one('mkt.card.config', string='Cấu hình Card (nếu gửi Card)')
    action_config_json = fields.Text(
        string='Cấu hình tham số hành động (JSON)',
        default='{}',
        help='VD: {"score_delta": 20, "interest_level": "high"} hoặc {"task_title": "Gọi tư vấn Lead nóng", "priority": "3"}',
    )

    # Tọa độ trên Visual Workflow Builder Canvas
    pos_x = fields.Integer(string='Tọa độ X', default=80)
    pos_y = fields.Integer(string='Tọa độ Y', default=80)

    @api.constrains('parent_node_id', 'flow_version_id')
    def _check_parent_node_graph(self):
        for rec in self:
            if not rec.parent_node_id:
                continue
            if rec.parent_node_id.id == rec.id:
                raise ValidationError('Bước không thể tự trỏ làm bước cha của chính nó!')
            if rec.parent_node_id.flow_version_id.id != rec.flow_version_id.id:
                raise ValidationError('Bước cha phải thuộc cùng phiên bản luồng!')
            visited = {rec.id}
            cur = rec.parent_node_id
            while cur:
                if cur.id in visited:
                    raise ValidationError('Đồ thị kịch bản chứa chu trình vòng lặp (cycle) — vui lòng chọn lại bước cha!')
                visited.add(cur.id)
                cur = cur.parent_node_id

    def _check_version_unlocked(self):
        if self.env.context.get('install_mode') or self.env.context.get('allow_locked_clone'):
            return
        for rec in self:
            if rec.flow_version_id and rec.flow_version_id.state in ('active', 'draining', 'retired'):
                raise UserError(
                    f'Phiên bản "{rec.flow_version_id.name}" đang chạy nên đã khóa chỉnh sửa cấu trúc. '
                    f'Hãy bấm "Tạo bản nháp mới" để chỉnh sửa an toàn!'
                )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('install_mode') and not self.env.context.get('allow_locked_clone'):
            Ver = self.env['mkt.flow.version'].sudo()
            for vals in vals_list:
                vid = vals.get('flow_version_id')
                if vid:
                    ver = Ver.browse(int(vid))
                    if ver.exists() and ver.state in ('active', 'draining', 'retired'):
                        raise UserError(
                            f'Phiên bản "{ver.name}" đang chạy nên không thể thêm bước mới. '
                            f'Hãy bấm "Tạo bản nháp mới" trước khi chỉnh sửa!'
                        )
        return super().create(vals_list)

    def write(self, vals):
        structural_fields = {'name', 'parent_node_id', 'trigger_type', 'delay_value', 'delay_unit', 'action_type', 'content_id', 'card_config_id', 'action_config_json'}
        if structural_fields.intersection(vals.keys()):
            self._check_version_unlocked()
        return super().write(vals)

    def unlink(self):
        self._check_version_unlocked()
        return super().unlink()

    def _get_delay_timedelta(self):
        self.ensure_one()
        val = max(0, int(self.delay_value or 0))
        if self.delay_unit == 'minutes':
            return timedelta(minutes=val)
        if self.delay_unit == 'days':
            return timedelta(days=val)
        return timedelta(hours=val)


class MktParticipant(models.Model):
    _name = 'mkt.participant'
    _description = 'Đối Tượng Tham Gia Luồng Automation'
    _order = 'entered_at desc, id desc'

    flow_id = fields.Many2one('mkt.automation.flow', string='Luồng Automation', required=True, ondelete='cascade', index=True)
    flow_version_id = fields.Many2one('mkt.flow.version', string='Phiên bản đang chạy', required=True, ondelete='cascade')
    target_model = fields.Selection([
        ('khach_hang.potential_customer', 'Khách Hàng Tiềm Năng'),
        ('khach_hang.customer', 'Khách Hàng Chính Thức'),
    ], string='Model gốc', required=True)
    res_id = fields.Integer(string='ID bản ghi gốc', required=True, index=True)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', index=True, ondelete='set null')
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead', index=True, ondelete='set null')
    display_recipient = fields.Char(string='Đối tượng', compute='_compute_display_recipient')

    state = fields.Selection([
        ('running', 'Đang chạy trong luồng'),
        ('completed', 'Hoàn thành luồng'),
        ('exited_goal', 'Đã thoát — Đạt mục tiêu (Đã mua hàng)'),
        ('exited_opt_out', 'Đã thoát — Khách Opt-out / DNC'),
        ('exited_complaint', 'Đã thoát — Có khiếu nại mở (CSKH)'),
        ('exited_invalid', 'Đã thoát — Hồ sơ bị xóa/hủy'),
        ('stopped', 'Đã dừng thủ công'),
    ], string='Trạng thái', default='running', required=True, index=True)

    entry_count = fields.Integer(string='Lần tham gia thứ', default=1)
    entered_at = fields.Datetime(string='Thời điểm vào luồng', default=fields.Datetime.now)
    last_entry_at = fields.Datetime(string='Lần vào gần nhất', default=fields.Datetime.now)
    exited_reason = fields.Char(string='Lý do thoát luồng')
    trace_ids = fields.One2many('mkt.execution.trace', 'participant_id', string='Lịch sử thực thi từng bước')

    @api.depends('customer_id', 'lead_id', 'res_id')
    def _compute_display_recipient(self):
        for rec in self:
            if rec.customer_id:
                rec.display_recipient = f'{rec.customer_id.name} (KH #{rec.customer_id.id})'
            elif rec.lead_id:
                rec.display_recipient = f'{rec.lead_id.name} (Lead #{rec.lead_id.id})'
            else:
                rec.display_recipient = f'{rec.target_model} #{rec.res_id}'

    def _get_live_record(self):
        """Kiểm tra hồ sơ còn tồn tại (ưu tiên Customer nếu Lead đã được convert & remap)."""
        self.ensure_one()
        if self.customer_id and self.customer_id.exists():
            return self.customer_id
        if self.lead_id and self.lead_id.exists():
            return self.lead_id
        rec = self.env[self.target_model].sudo().browse(self.res_id)
        return rec if rec.exists() else False

    def _get_contact_info(self):
        self.ensure_one()
        rec = self._get_live_record()
        if not rec:
            return {'name': '', 'email': '', 'phone': ''}
        if rec._name == 'khach_hang.customer':
            return {
                'name': rec.name or '',
                'email': normalize_email(rec.email),
                'phone': normalize_phone_e164(rec.phone),
            }
        contact = (rec.contact_info or '').strip()
        return {
            'name': rec.name or '',
            'email': normalize_email(rec.email_normalized or (contact if '@' in contact else '')),
            'phone': normalize_phone_e164(rec.phone_e164 or (contact if contact and '@' not in contact else '')),
        }

    def check_exit_criteria(self):
        """
        Kiểm tra toàn bộ điều kiện thoát khẩn cấp tại thời điểm thực thi:
        1. Hồ sơ đã bị xóa -> exited_invalid
        2. Khách đã Opt-out / DNC -> exited_opt_out
        3. Khách đã chốt/xác nhận đơn hàng sau khi vào luồng -> exited_goal
        4. Khách có khiếu nại mở ở Chatbot CSKH hoặc Feedback tiêu cực chưa trả lời -> exited_complaint
        """
        self.ensure_one()
        if self.state != 'running':
            return self.state, self.exited_reason or 'Luồng đã dừng'

        rec = self._get_live_record()
        if not rec:
            self._force_exit('exited_invalid', 'Hồ sơ gốc không còn tồn tại trong CRM.')
            return 'exited_invalid', self.exited_reason

        flow = self.flow_id
        info = self._get_contact_info()

        # 1. Opt-out / DNC
        if flow.exit_on_opt_out:
            addrs = [a for a in (info['email'], info['phone']) if a]
            if addrs:
                sup = self.env['mkt.suppression'].sudo().search([
                    ('normalized_address', 'in', addrs),
                    ('active', '=', True),
                ], limit=1)
                if sup:
                    self._force_exit('exited_opt_out', f'Khách đã Opt-out/DNC ({sup.reason}).')
                    return 'exited_opt_out', self.exited_reason

        # 2. Goal Met — đã xác nhận/hoàn thành đơn hàng ĐẶT MỚI sau khi vào luồng
        # (dùng date_order thay vì write_date để tránh việc sửa ghi chú đơn cũ đá oan khách khỏi luồng)
        if flow.exit_on_order and self.customer_id:
            Order = self.env['khach_hang.order'].sudo()
            won_order = Order.search([
                ('customer_id', '=', self.customer_id.id),
                ('state', 'in', ('confirmed', 'shipping', 'done')),
                '|',
                ('date_order', '>=', self.entered_at),
                '&',
                ('date_order', '=', False),
                ('create_date', '>=', self.entered_at),
            ], limit=1)
            if won_order:
                self._force_exit('exited_goal', f'Đạt mục tiêu: khách đã xác nhận đơn hàng {won_order.name}.')
                return 'exited_goal', self.exited_reason

        # 3. Khiếu nại mở bên Chatbot CSKH hoặc phản hồi tiêu cực chưa xử lý
        if flow.exit_on_complaint and self.customer_id:
            open_complaint = self.env['chatbot.conversation'].sudo().search([
                ('partner_id', '=', self.customer_id.id),
                ('state', '=', 'active'),
                ('has_open_complaint', '=', True),
            ], limit=1)
            if open_complaint:
                self._force_exit('exited_complaint', f'Tạm dừng: khách đang có khiếu nại mở ({open_complaint.name}).')
                return 'exited_complaint', self.exited_reason

            neg_fb = self.env['khach_hang.feedback'].sudo().search([
                ('customer_id', '=', self.customer_id.id),
                ('sentiment', '=', 'negative'),
                ('answer', '=', False),
            ], limit=1)
            if neg_fb:
                self._force_exit('exited_complaint', f'Tạm dừng: khách có phản hồi tiêu cực chưa được xử lý (#{neg_fb.id}).')
                return 'exited_complaint', self.exited_reason

        return None, ''

    def _force_exit(self, new_state, reason):
        self.ensure_one()
        self.write({'state': new_state, 'exited_reason': reason})
        pending = self.trace_ids.filtered(lambda t: t.state == 'scheduled')
        if pending:
            pending.write({'state': 'cancelled', 'result_note': reason})
        # Hủy luôn các job chưa gửi trong hàng đợi Outbox thuộc participant này
        queued_jobs = self.env['mkt.dispatch.queue'].sudo().search([
            ('participant_id', '=', self.id),
            ('state', '=', 'queued'),
        ])
        if queued_jobs:
            queued_jobs.write({'state': 'skipped_compliance', 'last_error': reason})

    def _schedule_node(self, node, base_time=None, force_immediate=False):
        """Lập lịch 1 node cho participant (đảm bảo idempotency không bao giờ tạo trùng trace)."""
        self.ensure_one()
        Trace = self.env['mkt.execution.trace'].sudo()
        if Trace.search([('participant_id', '=', self.id), ('node_id', '=', node.id)], limit=1):
            return False
        now = base_time or datetime.utcnow()
        sched = now if force_immediate else (now + node._get_delay_timedelta())
        return Trace.create({
            'participant_id': self.id,
            'node_id': node.id,
            'state': 'scheduled',
            'scheduled_at': sched,
        })

    @api.model
    def _exit_participants_for_opt_out(self, customer_id, lead_id, normalized_address, channel_type):
        dom = [('state', '=', 'running'), ('flow_id.exit_on_opt_out', '=', True)]
        if customer_id:
            dom.append(('customer_id', '=', customer_id.id))
        elif lead_id:
            dom.append(('lead_id', '=', lead_id.id))
        else:
            # Tìm theo địa chỉ liên hệ
            parts = self.search(dom)
            for p in parts:
                info = p._get_contact_info()
                if normalized_address in (info['email'], info['phone']):
                    p._force_exit('exited_opt_out', f'Khách rút lại đồng ý kênh {channel_type}.')
            return
        for p in self.search(dom):
            p._force_exit('exited_opt_out', f'Khách rút lại đồng ý kênh {channel_type}.')

    @api.model
    def _exit_participants_for_goal_order(self, customer, order_name):
        if not customer:
            return
        parts = self.search([
            ('customer_id', '=', customer.id),
            ('state', '=', 'running'),
            ('flow_id.exit_on_order', '=', True),
        ])
        for p in parts:
            p._force_exit('exited_goal', f'Đạt mục tiêu: khách đã xác nhận đơn hàng {order_name}.')


class MktExecutionTrace(models.Model):
    _name = 'mkt.execution.trace'
    _description = 'Nhật Ký Thực Thi Từng Bước Automation (Idempotent UNIQUE)'
    _order = 'scheduled_at desc, id desc'

    participant_id = fields.Many2one('mkt.participant', string='Đối tượng tham gia', required=True, ondelete='cascade', index=True)
    flow_id = fields.Many2one('mkt.automation.flow', related='participant_id.flow_id', store=True)
    node_id = fields.Many2one('mkt.workflow.node', string='Bước (Node)', required=True, ondelete='cascade', index=True)
    state = fields.Selection([
        ('scheduled', 'Đã lập lịch'),
        ('running', 'Đang chạy'),
        ('done', 'Hoàn thành'),
        ('skipped', 'Bỏ qua (Compliance/Filter)'),
        ('cancelled', 'Đã hủy (Exit Criteria)'),
        ('failed', 'Thất bại'),
    ], string='Trạng thái', default='scheduled', required=True, index=True)

    scheduled_at = fields.Datetime(string='Thời gian dự kiến chạy', required=True, index=True)
    executed_at = fields.Datetime(string='Thời điểm thực thi', readonly=True)
    dispatch_id = fields.Many2one('mkt.dispatch.queue', string='Job phát hành liên kết', readonly=True)
    result_note = fields.Text(string='Ghi chú kết quả')

    _participant_node_unique = models.Constraint(
        'UNIQUE(participant_id, node_id)',
        'Idempotency Violation: Mỗi đối tượng chỉ được thực thi tối đa 1 lần cho mỗi Node trong phiên bản luồng!',
    )

    def execute_step(self, now_utc=None):
        """Thực thi an toàn 1 bước Automation kèm kiểm tra Exit Criteria & chống Infinite Loop."""
        self.ensure_one()
        if self.state != 'scheduled':
            return False

        now = now_utc or datetime.utcnow()
        part = self.participant_id
        node = self.node_id
        flow = part.flow_id

        # 1. Kiểm tra Exit Criteria thời gian thực trước khi chạy
        exited_state, exit_reason = part.check_exit_criteria()
        if exited_state:
            if self.state == 'scheduled':
                self.write({'state': 'cancelled', 'executed_at': now, 'result_note': exit_reason})
            return False

        rec = part._get_live_record()
        info = part._get_contact_info()
        action_cfg = {}
        if node.action_config_json:
            try:
                action_cfg = json.loads(node.action_config_json)
            except Exception:
                action_cfg = {}

        self.write({'state': 'running'})

        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
        portal_url = self.env['ir.config_parameter'].sudo().get_str('mkt.web_portal_url', 'http://localhost:3000').rstrip('/')

        def _maybe_complete():
            executed_ids = set(part.trace_ids.filtered(lambda t: t.state in ('done', 'skipped', 'cancelled', 'failed')).mapped('node_id').ids)
            pending_any = bool(part.trace_ids.filtered(lambda t: t.state in ('scheduled', 'running')))
            waiting_kids = bool(part.flow_version_id.node_ids.filtered(
                lambda n: n.parent_node_id.id in executed_ids and n.id not in executed_ids
            ))
            if not pending_any and not waiting_kids and part.state == 'running':
                part.write({'state': 'completed'})

        try:
            # --- Nhóm hành động phát hành kênh (Email / SMS / ZNS / Telegram / In-App / Web Push / Card) ---
            if node.action_type in ('send_email', 'send_sms', 'send_telegram', 'send_in_app', 'send_web_push', 'send_card'):
                content = node.content_id
                if content and content.ai_generated and content.state != 'approved':
                    self.write({'state': 'skipped', 'executed_at': now, 'result_note': f'Nội dung AI "{content.name}" chưa được duyệt.'})
                    _maybe_complete()
                    return False

                if node.action_type == 'send_sms':
                    ch_type = 'zalo_zns' if (content and content.channel_type == 'zalo_zns') else 'sms'
                    addr = info['phone']
                elif node.action_type == 'send_telegram':
                    ch_type = 'telegram'
                    addr = (getattr(part.customer_id, 'telegram_chat_id', '') or '').strip() if part.customer_id else ''
                elif node.action_type in ('send_in_app', 'send_web_push'):
                    ch_type = 'in_app' if node.action_type == 'send_in_app' else 'web_push'
                    addr = f'{ch_type}:cust_{part.customer_id.id}' if part.customer_id else (info['email'] or info['phone'])
                else:
                    ch_type = 'email'
                    addr = info['email']

                if not addr:
                    self.write({'state': 'skipped', 'executed_at': now, 'result_note': f'Thiếu địa chỉ {ch_type} hợp lệ.'})
                    _maybe_complete()
                    return False

                camp_cat = flow.campaign_id.campaign_category or 'promotional'
                allowed, ccode, cdetail = check_recipient_compliance(
                    self.env, addr, ch_type,
                    require_consent=bool(flow.campaign_id.require_consent),
                    now_utc=now,
                    customer=part.customer_id if part.customer_id else None,
                    campaign_category=camp_cat,
                    check_fatigue=True,
                )
                if not allowed:
                    self.write({'state': 'skipped', 'executed_at': now, 'result_note': f'[{ccode}] {cdetail}'})
                    _maybe_complete()
                    return False

                card_url = flow.campaign_id.fallback_url or f'{portal_url}/products.html'
                if node.action_type == 'send_card' or node.card_config_id:
                    card_cfg = node.card_config_id or self.env['mkt.card.config'].sudo().search(
                        [('campaign_id', '=', flow.campaign_id.id)], limit=1
                    )
                    if card_cfg:
                        inst = self.env['mkt.card.instance'].sudo().get_or_create_for_recipient(
                            card_cfg,
                            customer_id=part.customer_id.id if part.customer_id else False,
                            lead_id=part.lead_id.id if part.lead_id else False,
                            recipient_name=info['name'],
                        )
                        card_url = f'{base_url}/mkt/card/{inst.share_slug}'

                dedup_key = build_dedup_key(f'flow:{flow.id}:v:{part.flow_version_id.id}:n:{node.id}', ch_type, addr)
                Dispatch = self.env['mkt.dispatch.queue'].sudo()
                existing_job = Dispatch.search([('dedup_key', '=', dedup_key)], limit=1)
                if existing_job:
                    self.write({'state': 'done', 'executed_at': now, 'dispatch_id': existing_job.id, 'result_note': 'Đã có job idempotent.'})
                    return True

                access_tok = Dispatch._make_access_token(dedup_key)
                unsub_abs = f'{base_url}/mkt/preferences/{access_tok}'
                ctx_vars = {
                    'name': info['name'],
                    'first_name': (info['name'].split()[-1] if info['name'] else ''),
                    'customer_name': info['name'],
                    'campaign_name': flow.campaign_id.name,
                    'card_url': card_url,
                    'unsubscribe_url': unsub_abs,
                }
                is_html = ch_type == 'email'
                subj = render_safe_template(content.subject if content else node.name, ctx_vars, is_html=False)
                raw_body = (content.body_html if is_html else content.body_text) if content else f'Xin chào {{{{ name | default:"Anh/Chị" }}}}, mời xem: {card_url}'
                rendered_body = render_safe_template(raw_body, ctx_vars, is_html=is_html)

                sched_utc = now
                if camp_cat == 'promotional' and ch_type in ('sms', 'zalo_zns', 'telegram', 'web_push'):
                    q_start = (getattr(part.customer_id, 'mkt_quiet_hours_start', '') or '22:00') if part.customer_id else '22:00'
                    q_end = (getattr(part.customer_id, 'mkt_quiet_hours_end', '') or '07:00') if part.customer_id else '07:00'
                    sched_utc, _ = adjust_for_quiet_hours(now, start_hhmm=q_start, end_hhmm=q_end)

                ch_acc = content.channel_account_id if (content and content.channel_account_id) else self.env['mkt.channel.account'].sudo().search([('channel_type', '=', ch_type), ('active', '=', True)], limit=1)
                job = Dispatch.create({
                    'campaign_id': flow.campaign_id.id,
                    'content_id': content.id if content else False,
                    'channel_account_id': ch_acc.id if ch_acc else False,
                    'channel_type': ch_type,
                    'priority': 'high' if action_cfg.get('priority') == 'high' else 'standard',
                    'participant_id': part.id,
                    'trace_id': self.id,
                    'customer_id': part.customer_id.id if part.customer_id else False,
                    'lead_id': part.lead_id.id if part.lead_id else False,
                    'recipient_name': info['name'] or 'Anh/Chị',
                    'normalized_address': addr,
                    'dedup_key': dedup_key,
                    'access_token': access_tok,
                    'rendered_subject': subj,
                    'rendered_body': rendered_body,
                    'unsubscribe_url': unsub_abs,
                    'scheduled_at': sched_utc,
                    'estimated_cost': content.sms_estimated_unit_cost if (content and ch_type in ('sms', 'zalo_zns')) else (15.0 if ch_type == 'email' else 0.0),
                    'state': 'queued',
                })
                self.write({'state': 'done', 'executed_at': now, 'dispatch_id': job.id, 'result_note': f'Đã đẩy vào hàng đợi gửi (#{job.id}).'})

            # --- Đăng bài Social Post ---
            elif node.action_type == 'social_post':
                pubs = self.env['mkt.social.publication'].sudo().search([
                    ('content_id', '=', node.content_id.id),
                    ('state', 'in', ('draft', 'scheduled')),
                ]) if node.content_id else self.env['mkt.social.publication'].sudo().browse()
                if pubs:
                    pubs.action_publish_single_channel()
                    self.write({'state': 'done', 'executed_at': now, 'result_note': f'Đã phát hành {len(pubs)} bài Social.'})
                else:
                    self.write({'state': 'skipped', 'executed_at': now, 'result_note': 'Không có bài đăng Social nào đang chờ.'})

            # --- Cập nhật Lead Score / Mức quan tâm (đồng bộ cả 2 chuẩn khóa delta & score_delta) ---
            elif node.action_type == 'update_lead_score':
                raw_delta = action_cfg.get('score_delta') if action_cfg.get('score_delta') is not None else action_cfg.get('delta', 15)
                delta = int(raw_delta or 15)
                write_vals = {'lead_score': (rec.lead_score or 0) + delta}
                if rec._name == 'khach_hang.potential_customer' and action_cfg.get('interest_level'):
                    write_vals['interest_level'] = action_cfg['interest_level']
                rec.with_context(skip_mkt_automation=True).sudo().write(write_vals)
                self.write({'state': 'done', 'executed_at': now, 'result_note': f'Đã cập nhật Lead Score (+{delta}) với cờ skip_mkt_automation.'})

            # --- Tạo Task KPI liên kết task_management (đồng bộ cả task_title & task_name) ---
            elif node.action_type == 'create_task':
                Task = self.env['task.management.task'].sudo()
                OrderModel = self.env['khach_hang.order'].sudo()
                nv = OrderModel._find_available_nhan_vien() if hasattr(OrderModel, '_find_available_nhan_vien') else False
                title = (action_cfg.get('task_title') or action_cfg.get('task_name') or '').strip() or f'[Marketing] Chăm sóc: {info["name"]}'
                Task.with_context(skip_mkt_automation=True).create({
                    'name': title,
                    'description': f'<p>Tự động tạo từ Automation <b>{flow.name}</b> — Bước: {node.name}.</p>',
                    'partner_id': part.customer_id.id if part.customer_id else False,
                    'mkt_campaign_id': flow.campaign_id.id,
                    'mkt_node_id': node.id,
                    'nhan_vien_id': nv.id if nv else (flow.campaign_id.manager_id.id if flow.campaign_id.manager_id else False),
                    'start_date': fields.Date.context_today(self),
                    'deadline': fields.Date.add(fields.Date.context_today(self), days=int(action_cfg.get('deadline_days', 2))),
                    'priority': str(action_cfg.get('priority', '2')),
                    'state': 'todo',
                })
                self.write({'state': 'done', 'executed_at': now, 'result_note': f'Đã tạo Task KPI: {title}.'})

            # --- Ghi Hoạt động Chăm sóc CRM ---
            elif node.action_type == 'create_care_activity':
                if part.customer_id:
                    self.env['khach_hang.care_activity'].sudo().create({
                        'customer_id': part.customer_id.id,
                        'care_date': fields.Date.context_today(self),
                        'nhan_vien_id': flow.campaign_id.manager_id.id if flow.campaign_id.manager_id else False,
                        'contact_method': 'email',
                        'notes': action_cfg.get('note') or f'[Automation {flow.name}] Hoàn tất bước {node.name}.',
                    })
                self.write({'state': 'done', 'executed_at': now, 'result_note': 'Đã ghi nhận hoạt động chăm sóc CRM.'})

            # --- Tự động chuyển Lead -> Customer ---
            elif node.action_type == 'convert_lead':
                if part.lead_id and not part.customer_id:
                    part.lead_id.with_context(skip_mkt_automation=True).sudo().action_convert_to_customer()
                self.write({'state': 'done', 'executed_at': now, 'result_note': 'Đã chuyển đổi Lead thành Khách hàng chính thức.'})

            # --- Gọi Webhook ngoài (Discord / Slack / Custom) có kiểm soát SSRF ---
            elif node.action_type == 'webhook':
                url = (action_cfg.get('url') or '').strip()
                if not is_safe_public_url(url):
                    self.write({'state': 'failed', 'executed_at': now, 'result_note': f'Chặn SSRF: URL webhook không hợp lệ ({url}).'})
                    _maybe_complete()
                    return False
                payload = json.dumps({'flow': flow.name, 'node': node.name, 'recipient': info['name']}).encode('utf-8')
                req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'}, method='POST')
                with safe_urlopen(req, timeout=10) as resp:
                    self.write({'state': 'done', 'executed_at': now, 'result_note': f'Webhook HTTP {resp.status}'})

            else:
                self.write({'state': 'done', 'executed_at': now, 'result_note': f'Đã hoàn tất hành động {node.action_type}.'})

            # Lập lịch nhánh con dạng `timeout` thuần (không phụ thuộc open/click)
            direct_children = part.flow_version_id.node_ids.filtered(
                lambda n: n.parent_node_id.id == node.id and n.trigger_type == 'timeout'
            )
            for child in direct_children:
                part._schedule_node(child, base_time=now)

            # Chỉ đánh dấu hoàn thành khi KHÔNG còn bước con chưa chạy hoặc nhánh song song đang chờ
            _maybe_complete()

            return True
        except Exception as e:
            _logger.exception('[MKT Automation] Lỗi khi chạy trace #%s', self.id)
            self.write({'state': 'failed', 'executed_at': now, 'result_note': str(e)[:400]})
            _maybe_complete()
            return False
