import hashlib
import hmac
import secrets
from odoo import models, fields, api
from odoo.exceptions import ValidationError


PBKDF2_ITERATIONS = 200_000


class Customer(models.Model):
    _name = 'khach_hang.customer'
    _description = 'Khách Hàng'

    name = fields.Char(string='Tên', required=True)
    email = fields.Char(string='Email')
    phone = fields.Char(string='Điện Thoại')
    address = fields.Text(string='Địa Chỉ')

    # Authentication fields
    username = fields.Char(string='Tên đăng nhập', index=True)
    password_hash = fields.Char(string='Mật khẩu (hash)', readonly=True)

    nhan_vien_phu_trach_id = fields.Many2one('nhan_vien', string='Nhân viên phụ trách')
    order_ids = fields.One2many('khach_hang.order', 'customer_id', string='Đơn Hàng')
    feedback_ids = fields.One2many('khach_hang.feedback', 'customer_id', string='Phản Hồi')
    care_activity_ids = fields.One2many('khach_hang.care_activity', 'customer_id', string='Hoạt Động Chăm Sóc')
    order_count = fields.Integer(
        string='Số Đơn Hàng',
        compute='_compute_order_count',
        store=True,
    )

    _username_unique = models.Constraint('UNIQUE(username)', 'Tên đăng nhập đã tồn tại!')

    @api.depends('order_ids')
    def _compute_order_count(self):
        for record in self:
            record.order_count = len(record.order_ids)

    def _hash_password(self, password):
        """Hash password with PBKDF2-HMAC-SHA256 and random salt."""
        salt = secrets.token_hex(16)
        dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), PBKDF2_ITERATIONS)
        return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"

    def _verify_password(self, password):
        """Verify password against stored hash (supports PBKDF2 and legacy SHA-256)."""
        if not self.password_hash or not password:
            return False
        try:
            parts = self.password_hash.split('$')
            if len(parts) == 4 and parts[0] == 'pbkdf2_sha256':
                iterations = int(parts[1])
                salt, expected_hex = parts[2], parts[3]
                dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), iterations)
                return hmac.compare_digest(dk.hex(), expected_hex)
            if len(parts) == 2:
                salt, expected_hex = parts
                actual_hex = hashlib.sha256((password + salt).encode('utf-8')).hexdigest()
                return hmac.compare_digest(actual_hex, expected_hex)
            return False
        except Exception:
            return False

    def set_password(self, password):
        """Set password for customer."""
        if not password or len(password) < 6:
            raise ValidationError("Mật khẩu phải có ít nhất 6 ký tự!")
        self.password_hash = self._hash_password(password)
