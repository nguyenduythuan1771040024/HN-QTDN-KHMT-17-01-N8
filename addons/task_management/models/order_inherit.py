# -*- coding: utf-8 -*-
from datetime import date
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class OrderTaskIntegration(models.Model):
    _inherit = 'khach_hang.order'

    task_ids = fields.One2many('task.management.task', 'order_id', string='Công việc liên quan')

    ORDER_TO_TASK_STATE = {
        'draft': {'state': 'todo', 'progress': 0},
        'confirmed': {'state': 'todo', 'progress': 20},
        'shipping': {'state': 'in_progress', 'progress': 70},
        'done': {'state': 'done', 'progress': 100},
        'cancel': {'state': 'cancel', 'progress': 0},
    }

    def _find_available_nhan_vien(self):
        """Tìm nhân viên đang làm việc và có ít task nhất (1 câu _read_group, không N+1)."""
        NV = self.env['nhan_vien']
        candidates = NV.search([('trang_thai_lam_viec', '=', 'dang_lam')], limit=50)
        if not candidates:
            candidates = NV.search([], limit=50)
        if not candidates:
            return False

        counts_data = self.env['task.management.task']._read_group(
            [('state', 'in', ('todo', 'in_progress')), ('nhan_vien_id', 'in', candidates.ids)],
            ['nhan_vien_id'],
            ['__count'],
        )
        task_map = {nv.id: cnt for nv, cnt in counts_data if nv}
        return min(candidates, key=lambda nv: task_map.get(nv.id, 0))

    def _suggest_priority(self, order):
        total = order.total_amount or 0
        days = (order.delivery_date - date.today()).days if order.delivery_date else None
        if total > 50_000_000 or (days is not None and days < 2):
            return '3'
        if total > 10_000_000 or (days is not None and days < 5):
            return '2'
        if total > 2_000_000 or (days is not None and days < 14):
            return '1'
        return '0'

    def _update_related_tasks(self, order_state):
        mapping = self.ORDER_TO_TASK_STATE.get(order_state)
        if not mapping:
            return
        for order in self:
            if order.task_ids:
                order.task_ids.write(mapping)

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        if self.env.context.get('install_mode') or self.env.context.get('skip_auto_task'):
            return orders
        Task = self.env['task.management.task']
        today = date.today()
        for order in orders:
            nv = order.salesperson_id or self._find_available_nhan_vien()
            if nv and not order.salesperson_id:
                order.salesperson_id = nv.id
            start_dt = min(today, order.delivery_date) if order.delivery_date else today
            Task.create({
                'name': f"Xử lý đơn hàng: {order.name}",
                'description': (
                    f"<p>Đơn hàng <b>{order.name}</b> — Khách hàng: "
                    f"{order.customer_id.name if order.customer_id else 'N/A'} — "
                    f"Tổng: {order.total_amount:,.0f} ₫</p>"
                ),
                'partner_id': order.customer_id.id if order.customer_id else False,
                'order_id': order.id,
                'nhan_vien_id': nv.id if nv else False,
                'start_date': start_dt,
                'deadline': order.delivery_date,
                'priority': self._suggest_priority(order),
                'state': 'todo',
                'progress': 0,
            })
        return orders

    def action_confirm(self):
        res = super().action_confirm()
        self._update_related_tasks('confirmed')
        return res

    def action_ship(self):
        res = super().action_ship()
        self._update_related_tasks('shipping')
        return res

    def action_done(self):
        res = super().action_done()
        self._update_related_tasks('done')
        return res

    def action_cancel(self):
        res = super().action_cancel()
        self._update_related_tasks('cancel')
        return res
