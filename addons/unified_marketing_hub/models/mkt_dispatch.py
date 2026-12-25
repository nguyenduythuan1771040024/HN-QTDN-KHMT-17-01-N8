# -*- coding: utf-8 -*-
"""Outbox Dispatch Queue (FOR UPDATE SKIP LOCKED + Lease + Staleness TTL) & Dead-Letter Queue (DLQ)."""
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta
from odoo import models, fields, api
from ..services.dispatcher import compute_backoff_seconds, process_dispatch_batch
from ..services.tracker import EVENT_TO_STATE, can_transition_state


class MktDispatchQueue(models.Model):
    _name = 'mkt.dispatch.queue'
    _description = 'Hàng Đợi Phát Hành Outbox (SKIP LOCKED & Khử Trùng)'
    _order = 'scheduled_at desc, id desc'

    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', index=True, ondelete='cascade')
    content_id = fields.Many2one('mkt.content', string='Nội dung mẫu', ondelete='set null')
    channel_account_id = fields.Many2one('mkt.channel.account', string='Tài khoản kênh', ondelete='set null')
    channel_type = fields.Selection([
        ('email', 'Email (SMTP)'),
        ('telegram', 'Telegram Bot'),
        ('zalo_zns', 'Zalo ZNS'),
        ('web_push', 'Web Push (VAPID)'),
        ('in_app', 'In-App Inbox'),
        ('webhook', 'Discord / Slack Webhook'),
        ('sms', 'SMS Brandname'),
        ('social', 'Social'),
        ('push', 'Web Push (Legacy)'),
    ], string='Kênh gửi', required=True, index=True)

    priority = fields.Selection([
        ('standard', 'Tiêu chuẩn'),
        ('high', 'Ưu tiên cao (Có Fallback)'),
    ], string='Mức ưu tiên', default='standard', index=True)
    ab_variant = fields.Selection([
        ('none', 'Không A/B'),
        ('A', 'Biến thể A'),
        ('B', 'Biến thể B'),
    ], string='Biến thể A/B', default='none')
    fallback_channel_type = fields.Char(string='Kênh dự phòng đã dùng', readonly=True)

    participant_id = fields.Many2one('mkt.participant', string='Participant Automation', ondelete='set null', index=True)
    trace_id = fields.Many2one('mkt.execution.trace', string='Trace Automation', ondelete='set null')
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng', index=True, ondelete='set null')
    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead', index=True, ondelete='set null')

    recipient_name = fields.Char(string='Tên người nhận')
    normalized_address = fields.Char(string='Địa chỉ chuẩn hóa (Email / E.164 / ChatID)', required=True, index=True)
    dedup_key = fields.Char(string='Khóa khử trùng SHA-256', required=True, copy=False, index=True)
    access_token = fields.Char(string='Token truy cập an toàn (HMAC)', copy=False, index=True)

    rendered_subject = fields.Char(string='Tiêu đề đã render')
    rendered_body = fields.Text(string='Nội dung đã render')
    unsubscribe_url = fields.Char(string='URL Hủy đăng ký')

    state = fields.Selection([
        ('queued', 'Đang chờ gửi'),
        ('dispatching', 'Đang xử lý gửi'),
        ('sent', 'Đã gửi cổng ngoài'),
        ('delivered', 'Đã nhận thành công'),
        ('fallback_success', 'Đã gửi qua kênh dự phòng'),
        ('opened', 'Đã mở'),
        ('clicked', 'Đã nhấn liên kết'),
        ('replied', 'Đã phản hồi'),
        ('bounced_soft', 'Lỗi tạm thời (Soft Bounce)'),
        ('bounced_hard', 'Địa chỉ không tồn tại (Hard Bounce)'),
        ('opt_out', 'Đã hủy đăng ký'),
        ('failed', 'Lỗi tạm thời (Đang chờ thử lại)'),
        ('skipped_compliance', 'Tạm dừng (Pháp lý / Exit)'),
        ('stale_pending_review', 'Trễ hạn gửi (Chờ duyệt lại)'),
        ('expired', 'Hết hạn hiệu lực (TTL)'),
        ('dlq', 'Chuyển hàng đợi xử lý lỗi'),
    ], string='Trạng thái gửi', default='queued', required=True, index=True)

    scheduled_at = fields.Datetime(string='Lịch gửi (UTC)', default=fields.Datetime.now, index=True)
    lease_until = fields.Datetime(string='Hạn khóa Lease Worker')
    sent_at = fields.Datetime(string='Thời điểm gửi', index=True)
    delivered_at = fields.Datetime(string='Thời điểm nhận')
    external_msg_id = fields.Char(string='External Message ID', index=True)

    retry_count = fields.Integer(string='Số lần thử lại', default=0)
    max_retries = fields.Integer(string='Số lần thử tối đa', default=3)
    staleness_ttl_hours = fields.Integer(string='Staleness TTL (giờ)', default=6)

    estimated_cost = fields.Float(string='Chi phí dự kiến (VNĐ)', default=0.0)
    actual_cost = fields.Float(string='Chi phí thực tế (VNĐ)', default=0.0)
    total_latency_ms = fields.Integer(string='Tổng độ trễ xử lý (ms)', default=0)
    trace_logs_json = fields.Text(string='Nhật ký truy vết từng chặng (JSON)', default='[]')
    last_error = fields.Text(string='Chi tiết lỗi / Lý do chặn')

    _dedup_key_unique = models.Constraint(
        'UNIQUE(dedup_key)',
        'Khóa khử trùng (dedup_key) đã tồn tại — chặn gửi trùng lặp cho cùng địa chỉ!',
    )

    @api.model
    def _make_access_token(self, dedup_key):
        secret = self.env['ir.config_parameter'].sudo().get_str('database.secret', 'dainam_mkt_secret')
        salt = secrets.token_hex(8)
        sig = hmac.new(secret.encode('utf-8'), f'{dedup_key}:{salt}'.encode('utf-8'), hashlib.sha256).hexdigest()[:24]
        return f'{salt}{sig}'

    @api.model_create_multi
    def create(self, vals_list):
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
        for vals in vals_list:
            if vals.get('channel_type') == 'push':
                vals['channel_type'] = 'web_push'
            if not vals.get('access_token'):
                tok = self._make_access_token(vals.get('dedup_key') or secrets.token_hex(8))
                vals['access_token'] = tok
                if not vals.get('unsubscribe_url'):
                    vals['unsubscribe_url'] = f'{base_url}/mkt/preferences/{tok}'
        return super().create(vals_list)

    def _check_runtime_exit_criteria(self):
        """Kiểm tra Exit Criteria ngay trước lúc bốc job gửi."""
        self.ensure_one()
        if self.participant_id:
            exited_state, reason = self.participant_id.check_exit_criteria()
            if exited_state:
                return reason
        # Kiểm tra bổ sung cho broadcast thông thường: nếu khách đang có khiếu nại mở ở Chatbot CSKH
        if self.customer_id:
            open_comp = self.env['chatbot.conversation'].sudo().search([
                ('partner_id', '=', self.customer_id.id),
                ('state', '=', 'active'),
                ('has_open_complaint', '=', True),
            ], limit=1)
            if open_comp:
                return f'Suppression: Khách đang có khiếu nại mở ở Chatbot CSKH ({open_comp.name}).'
        return ''

    def _handle_failure(self, error_code, error_msg, now_utc=None, is_soft_bounce=False):
        """Xử lý retry exponential backoff + jitter; vượt ngưỡng đẩy sang Dead-Letter Queue (`mkt.dlq`)."""
        self.ensure_one()
        now = now_utc or datetime.utcnow()
        new_retry = (self.retry_count or 0) + 1

        if is_soft_bounce:
            self.env['mkt.suppression'].sudo().record_soft_bounce(
                self.normalized_address, self.channel_type, threshold=5, note=error_msg
            )

        if new_retry >= (self.max_retries or 3):
            self.write({
                'state': 'dlq',
                'retry_count': new_retry,
                'lease_until': False,
                'last_error': f'[{error_code}] {error_msg}',
            })
            self.env['mkt.dlq'].sudo().create({
                'dispatch_id': self.id,
                'campaign_id': self.campaign_id.id if self.campaign_id else False,
                'channel_type': self.channel_type,
                'recipient_address': self.normalized_address,
                'error_code': error_code,
                'error_detail': error_msg,
                'attempts': new_retry,
                'payload_snapshot_json': json.dumps({
                    'subject': self.rendered_subject or '',
                    'body': (self.rendered_body or '')[:500],
                }, ensure_ascii=False),
                'state': 'open',
            })
            if self.trace_id:
                self.trace_id.write({'state': 'failed', 'result_note': f'Đẩy sang DLQ sau {new_retry} lần lỗi: {error_msg}'})
        else:
            backoff_sec = compute_backoff_seconds(new_retry)
            self.write({
                'state': 'queued',
                'retry_count': new_retry,
                'scheduled_at': now + timedelta(seconds=backoff_sec),
                'lease_until': False,
                'last_error': f'[{error_code}] Thử lại lần {new_retry}/{self.max_retries} sau {backoff_sec}s: {error_msg}',
            })

    def apply_tracking_event_state(self, event_type, occurred_at=None, is_suspected_bot=False):
        """Cập nhật trạng thái theo bảng thứ tự ưu tiên nghiêm ngặt (không ghi đè ngược)."""
        self.ensure_one()
        if is_suspected_bot:
            return False
        target_state = EVENT_TO_STATE.get(event_type)
        if not target_state:
            return False
        if not can_transition_state(self.state, target_state):
            return False
        vals = {'state': target_state}
        if target_state == 'delivered' and not self.delivered_at:
            vals['delivered_at'] = occurred_at or datetime.utcnow()
        self.write(vals)
        return True

    def action_requeue_stale(self):
        """Cho phép Quản trị viên duyệt gửi lại các job bị giữ ở trạng thái `stale_pending_review`."""
        now = fields.Datetime.now()
        self.filtered(lambda j: j.state == 'stale_pending_review').write({
            'state': 'queued',
            'scheduled_at': now,
            'last_error': 'Quản trị viên đã duyệt chạy lại sau TTL.',
        })
        return True

    def action_process_now(self):
        """Chạy Outbox Dispatcher ngay lập tức (tiện cho vận hành & demo)."""
        count = process_dispatch_batch(self.env, batch_size=100)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Outbox Dispatcher đã thực thi',
                'message': f'Đã xử lý {count} job từ hàng đợi phát hành.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    @api.model
    def _cron_process_outbox(self, batch_size=100, now_utc=None):
        return process_dispatch_batch(self.env, batch_size=batch_size, now_utc=now_utc)


class MktDeadLetterQueue(models.Model):
    _name = 'mkt.dlq'
    _description = 'Dead-Letter Queue (Hàng Đợi Lỗi Cần Xử Lý)'
    _inherit = ['mail.thread']
    _order = 'create_date desc, id desc'

    dispatch_id = fields.Many2one('mkt.dispatch.queue', string='Job Outbox gốc', required=True, ondelete='cascade')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', index=True, ondelete='set null')
    channel_type = fields.Char(string='Kênh gửi', readonly=True)
    recipient_address = fields.Char(string='Địa chỉ người nhận', readonly=True)
    error_code = fields.Char(string='Mã lỗi', readonly=True)
    error_detail = fields.Text(string='Chi tiết lỗi kỹ thuật', readonly=True)
    attempts = fields.Integer(string='Số lần thử thất bại', readonly=True)
    payload_snapshot_json = fields.Text(string='Bản chụp Payload', readonly=True)

    state = fields.Selection([
        ('open', 'Chờ xử lý (Open)'),
        ('retrying', 'Đã đưa lại vào hàng đợi'),
        ('resolved', 'Đã khắc phục'),
        ('discarded', 'Đã hủy bỏ'),
    ], string='Trạng thái DLQ', default='open', required=True, tracking=True)
    resolved_by = fields.Many2one('res.users', string='Người xử lý', readonly=True)
    resolved_at = fields.Datetime(string='Thời điểm xử lý', readonly=True)

    def action_retry_from_dlq(self):
        """Đưa job từ DLQ quay lại Outbox sau khi IT/Admin đã khắc phục lỗi Gateway/Token/Ví."""
        now = fields.Datetime.now()
        for rec in self:
            if rec.dispatch_id:
                rec.dispatch_id.sudo().write({
                    'state': 'queued',
                    'retry_count': 0,
                    'scheduled_at': now,
                    'lease_until': False,
                    'last_error': f'Retry thủ công từ DLQ #{rec.id} bởi {self.env.user.name}.',
                })
            rec.write({
                'state': 'retrying',
                'resolved_by': self.env.user.id,
                'resolved_at': now,
            })
        return True

    def action_discard(self):
        self.write({
            'state': 'discarded',
            'resolved_by': self.env.user.id,
            'resolved_at': fields.Datetime.now(),
        })
        return True

    @api.model
    def action_bulk_retry_open(self, campaign_id=False):
        """Thử lại hàng loạt toàn bộ các tin lỗi đang mở (open) trong DLQ."""
        dom = [('state', '=', 'open')]
        if campaign_id:
            dom.append(('campaign_id', '=', int(campaign_id)))
        open_recs = self.sudo().search(dom)
        if open_recs:
            open_recs.action_retry_from_dlq()
        return len(open_recs)

    @api.model
    def action_bulk_discard_open(self, campaign_id=False):
        """Hủy bỏ hàng loạt các tin lỗi đang mở (open) trong DLQ."""
        dom = [('state', '=', 'open')]
        if campaign_id:
            dom.append(('campaign_id', '=', int(campaign_id)))
        open_recs = self.sudo().search(dom)
        if open_recs:
            open_recs.action_discard()
        return len(open_recs)

    def action_bulk_retry_selected(self):
        open_recs = self.filtered(lambda r: r.state == 'open')
        count = len(open_recs)
        if open_recs:
            open_recs.action_retry_from_dlq()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã đưa lại vào hàng đợi',
                'message': f'Đã khôi phục {count} tin lỗi quay lại hàng đợi phát hành.',
                'type': 'success' if count else 'warning',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_bulk_discard_selected(self):
        open_recs = self.filtered(lambda r: r.state == 'open')
        count = len(open_recs)
        if open_recs:
            open_recs.action_discard()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã hủy bản ghi lỗi',
                'message': f'Đã đánh dấu hủy bỏ {count} tin lỗi đang mở.',
                'type': 'info' if count else 'warning',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
