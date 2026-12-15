# -*- coding: utf-8 -*-
from datetime import date
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class TaskManagement(models.Model):
    _name = 'task.management.task'
    _description = 'Quản lý Công Việc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, deadline asc, id desc'

    name = fields.Char(string='Tên công việc', required=True, tracking=True)
    description = fields.Html(string='Mô tả chi tiết')

    partner_id = fields.Many2one('khach_hang.customer', string='Khách hàng', tracking=True)
    order_id = fields.Many2one('khach_hang.order', string='Đơn hàng liên quan', tracking=True, ondelete='cascade')
    nhan_vien_id = fields.Many2one('nhan_vien', string='Người thực hiện', tracking=True)

    start_date = fields.Date(string='Ngày bắt đầu', default=fields.Date.context_today)
    deadline = fields.Date(string='Hạn chót', tracking=True)

    progress = fields.Integer(string='Tiến độ (%)', default=0)
    estimated_hours = fields.Float(string='Giờ dự kiến', default=4.0)
    actual_hours = fields.Float(string='Giờ thực tế', default=0.0)
    is_overdue = fields.Boolean(string='Quá hạn', compute='_compute_is_overdue', store=True)

    priority = fields.Selection([
        ('0', 'Thấp'),
        ('1', 'Trung bình'),
        ('2', 'Cao'),
        ('3', 'Rất quan trọng'),
    ], string='Độ ưu tiên', default='1')

    state = fields.Selection([
        ('todo', 'Cần làm'),
        ('in_progress', 'Đang thực hiện'),
        ('done', 'Hoàn thành'),
        ('cancel', 'Hủy bỏ'),
    ], string='Trạng thái', default='todo', tracking=True, group_expand='_expand_states')

    @api.depends('deadline', 'state')
    def _compute_is_overdue(self):
        today = date.today()
        for rec in self:
            rec.is_overdue = bool(rec.deadline and rec.deadline < today and rec.state in ('todo', 'in_progress'))

    @api.constrains('start_date', 'deadline')
    def _check_dates(self):
        for record in self:
            if record.deadline and record.start_date and record.deadline < record.start_date:
                raise ValidationError("Lỗi Logic: Hạn chót phải sau ngày bắt đầu!")

    @api.onchange('state')
    def _onchange_state(self):
        state_progress = {
            'todo': 0,
            'in_progress': 50,
            'done': 100,
            'cancel': 0,
        }
        if self.state in state_progress:
            self.progress = state_progress[self.state]

    def _expand_states(self, states, domain):
        return [key for key, _ in type(self).state.selection]

    def action_todo(self):
        self.write({'state': 'todo', 'progress': 0})

    def action_in_progress(self):
        self.write({'state': 'in_progress', 'progress': 50})

    def action_done(self):
        CareActivity = self.env['khach_hang.care_activity']
        today = fields.Date.context_today(self)
        for rec in self:
            rec.write({'state': 'done', 'progress': 100})
            if rec.partner_id:
                CareActivity.create({
                    'customer_id': rec.partner_id.id,
                    'nhan_vien_id': rec.nhan_vien_id.id if rec.nhan_vien_id else False,
                    'care_date': today,
                    'contact_method': 'phone',
                    'notes': (
                        f'Công việc "{rec.name}" đã hoàn thành. '
                        f'Nhân viên thực hiện: {rec.nhan_vien_id.ho_va_ten if rec.nhan_vien_id else "Chưa phân công"}'
                    ),
                })

    def action_cancel(self):
        self.write({'state': 'cancel', 'progress': 0})
