from odoo import models, fields

class CareActivity(models.Model):
    _name = 'khach_hang.care_activity'
    _description = 'Hoạt Động Chăm Sóc'
    _order = 'care_date desc'

    customer_id = fields.Many2one('khach_hang.customer', string='Khách Hàng', required=True)
    care_date = fields.Date(string='Ngày Chăm Sóc', required=True)
    care_staff = fields.Many2one('res.users', string='Tài Khoản Thực Hiện', default=lambda self: self.env.user)
    nhan_vien_id = fields.Many2one('nhan_vien', string='Nhân Viên Phụ Trách (QLNS)')
    contact_method = fields.Selection([
        ('phone', 'Điện Thoại'),
        ('email', 'Email'),
        ('direct', 'Gặp Trực Tiếp'),
    ], string='Hình Thức Liên Hệ', required=True)
    notes = fields.Text(string='Ghi Chú')
