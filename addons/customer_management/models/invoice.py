from datetime import timedelta
from odoo import models, fields


class CustomerInvoice(models.Model):
    _name = 'khach_hang.invoice'
    _description = 'Hóa Đơn & Công Nợ Khách Hàng'
    _order = 'invoice_date desc, id desc'

    name = fields.Char(string='Số Hóa Đơn', required=True)
    order_id = fields.Many2one('khach_hang.order', string='Đơn Hàng Gốc', ondelete='set null')
    customer_id = fields.Many2one('khach_hang.customer', string='Khách Hàng', required=True)
    salesperson_id = fields.Many2one('nhan_vien', string='Nhân Viên Phụ Trách')
    amount_total = fields.Float(string='Số Tiền (VNĐ)', required=True)
    invoice_date = fields.Date(string='Ngày Lập', default=fields.Date.context_today)
    due_date = fields.Date(string='Hạn Thanh Toán', default=lambda self: fields.Date.today() + timedelta(days=15))
    paid_date = fields.Date(string='Ngày Thanh Toán', readonly=True)
    state = fields.Selection([
        ('unpaid', 'Chưa Thanh Toán'),
        ('paid', 'Đã Thanh Toán'),
        ('overdue', 'Quá Hạn'),
        ('cancelled', 'Đã Hủy'),
    ], string='Trạng Thái', default='unpaid')

    def action_mark_paid(self):
        self.write({'state': 'paid', 'paid_date': fields.Date.today()})

    def action_mark_overdue(self):
        self.write({'state': 'overdue'})
