# -*- coding: utf-8 -*-
"""
F3: Auto Escalation — Tự động cảnh báo và tái phân công task quá hạn (Odoo 20).
"""
from datetime import date
import html
import logging
from markupsafe import Markup
import requests
from odoo import models, fields, api

_logger = logging.getLogger(__name__)

WARN_DAYS = 1
REASSIGN_DAYS = 5


class TaskEscalation(models.Model):
    _inherit = 'task.management.task'

    days_overdue = fields.Integer(
        string='Số ngày quá hạn',
        compute='_compute_days_overdue',
        store=False,
    )
    escalation_sent = fields.Boolean(
        string='Đã gửi cảnh báo',
        default=False,
        help='True nếu đã gửi Telegram cảnh báo quá hạn lần đầu',
    )
    last_reassigned_date = fields.Date(
        string='Ngày tái phân công gần nhất',
        readonly=True,
    )

    @api.depends('deadline', 'state')
    def _compute_days_overdue(self):
        today = date.today()
        for task in self:
            if task.deadline and task.state in ('todo', 'in_progress'):
                task.days_overdue = max((today - task.deadline).days, 0)
            else:
                task.days_overdue = 0

    @api.model
    def _cron_check_overdue_tasks(self):
        """[F3] Scheduled Action — cập nhật cờ quá hạn, gửi cảnh báo và tái phân công."""
        today = date.today()
        # Cập nhật cờ is_overdue (vì stored compute chỉ tính lại khi field thay đổi)
        open_tasks = self.search([('state', 'in', ['todo', 'in_progress'])])
        open_tasks._compute_is_overdue()

        overdue_tasks = open_tasks.filtered(lambda t: t.deadline and t.deadline < today)
        if not overdue_tasks:
            _logger.info("[F3-CRON] Không có task nào quá hạn hôm nay.")
            return

        _logger.info("[F3-CRON] Tìm thấy %d task quá hạn.", len(overdue_tasks))
        for task in overdue_tasks:
            days = (today - task.deadline).days
            if days >= WARN_DAYS and not task.escalation_sent:
                self._send_escalation_alert(task, days)
                task.escalation_sent = True

            if days >= REASSIGN_DAYS:
                if not task.last_reassigned_date or (today - task.last_reassigned_date).days >= REASSIGN_DAYS:
                    self._auto_reassign(task, days)

    def _get_telegram_settings(self):
        ICP = self.env['ir.config_parameter'].sudo()
        enabled = ICP.get_bool('task_management.telegram_notify_enabled', False)
        bot_token = ICP.get_str('task_management.telegram_bot_token', '').strip()
        chat_id = ICP.get_str('task_management.telegram_chat_id', '').strip()
        return enabled, bot_token, chat_id

    def _send_telegram_html(self, bot_token, chat_id, text_html):
        try:
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            resp = requests.post(
                url,
                json={'chat_id': chat_id, 'text': text_html, 'parse_mode': 'HTML'},
                timeout=10,
            )
            if resp.status_code != 200:
                _logger.error("[F3] Telegram lỗi: %s - %s", resp.status_code, resp.text)
        except Exception as e:
            _logger.error("[F3] Telegram exception: %s", e)

    def _send_escalation_alert(self, task, days_overdue):
        enabled, bot_token, chat_id = self._get_telegram_settings()
        if not enabled or not bot_token or not chat_id:
            return

        nv_name = html.escape(task.nhan_vien_id.ho_va_ten if task.nhan_vien_id else "Chưa gán")
        kh_name = html.escape(task.partner_id.name if task.partner_id else "N/A")
        task_name = html.escape(task.name or '')
        deadline_str = html.escape(task.deadline.strftime('%d/%m/%Y') if task.deadline else "Không có")

        text = (
            f"<b>CẢNH BÁO: Task quá hạn {days_overdue} ngày!</b>\n"
            f"Task: {task_name}\n"
            f"Nhân viên: {nv_name}\n"
            f"Khách hàng: {kh_name}\n"
            f"Hạn chót: {deadline_str}\n"
            f"Trạng thái: {html.escape(task.state or '')}"
        )
        self._send_telegram_html(bot_token, chat_id, text)

    def _auto_reassign(self, task, days_overdue):
        candidates = self.env['nhan_vien'].search([
            ('trang_thai_lam_viec', '=', 'dang_lam'),
            ('id', '!=', task.nhan_vien_id.id if task.nhan_vien_id else 0),
        ], limit=100)
        if not candidates:
            return

        counts_data = self.env['task.management.task']._read_group(
            [('state', 'in', ('todo', 'in_progress')), ('nhan_vien_id', 'in', candidates.ids)],
            ['nhan_vien_id'],
            ['__count'],
        )
        task_map = {nv.id: cnt for nv, cnt in counts_data if nv}
        best = min(candidates, key=lambda nv: task_map.get(nv.id, 0))

        old_nv = task.nhan_vien_id.ho_va_ten if task.nhan_vien_id else "Chưa gán"
        new_nv = best.ho_va_ten

        task.write({
            'nhan_vien_id': best.id,
            'last_reassigned_date': date.today(),
        })
        task.message_post(
            body=Markup(
                "<b>[Tự động - F3 Escalation]</b> Task đã quá hạn %s ngày.<br/>"
                "Tái phân công từ <b>%s</b> → <b>%s</b>."
            ) % (days_overdue, old_nv, new_nv)
        )

        enabled, bot_token, chat_id = self._get_telegram_settings()
        if enabled and bot_token and chat_id:
            text = (
                f"<b>Task đã được tái phân công tự động</b>\n"
                f"Task: {html.escape(task.name or '')}\n"
                f"Từ: {html.escape(old_nv)}\n"
                f"Sang: {html.escape(new_nv)}\n"
                f"Lý do: quá hạn {days_overdue} ngày"
            )
            self._send_telegram_html(bot_token, chat_id, text)
