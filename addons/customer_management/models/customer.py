import hashlib
import hmac
import secrets
from collections import Counter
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
    ai_upsell_summary = fields.Text(
        string='Gợi ý Bán chéo / Nâng cấp (AI)',
        compute='_compute_ai_upsell',
    )

    _username_unique = models.Constraint('UNIQUE(username)', 'Tên đăng nhập đã tồn tại!')

    @api.depends('order_ids')
    def _compute_order_count(self):
        for record in self:
            record.order_count = len(record.order_ids)

    def get_ai_upsell_recommendations(self, limit=3):
        """[AI-07] Gợi ý Next-Best-Product bằng phân tích đồng xuất hiện (co-occurrence) từ lịch sử đơn hàng thật."""
        self.ensure_one()
        Order = self.env['khach_hang.order'].sudo()
        Product = self.env['khach_hang.product'].sudo()

        my_orders = self.order_ids.filtered(lambda o: o.state != 'cancel')
        bought_ids = set()
        for o in my_orders:
            bought_ids.update(o.order_line_ids.mapped('product_id').ids)
            bought_ids.update(o.product_ids.ids)

        all_orders = Order.search([('state', '!=', 'cancel')], limit=500)
        co_scores = Counter()
        pop_scores = Counter()
        for o in all_orders:
            pids = set(o.order_line_ids.mapped('product_id').ids) | set(o.product_ids.ids)
            for pid in pids:
                pop_scores[pid] += 1
            if bought_ids and (pids & bought_ids):
                for pid in pids - bought_ids:
                    co_scores[pid] += 1

        candidates = Product.search([('id', 'not in', list(bought_ids)), ('stock_quantity', '>', 0)])
        if not candidates:
            candidates = Product.search([('id', 'not in', list(bought_ids))])

        ranked = sorted(
            candidates,
            key=lambda p: (co_scores.get(p.id, 0), pop_scores.get(p.id, 0), p.price or 0.0),
            reverse=True,
        )[:limit]

        results = []
        for p in ranked:
            co = co_scores.get(p.id, 0)
            pop = pop_scores.get(p.id, 0)
            if co > 0:
                reason = f'{co} khách hàng doanh nghiệp mua cùng nhóm gói đã chọn thêm sản phẩm này'
            elif pop > 0:
                reason = f'Gói giải pháp bán chạy ({pop} đơn hàng), phù hợp để mở rộng hệ sinh thái'
            else:
                reason = 'Giải pháp bổ trợ còn sẵn trong danh mục mà khách hàng chưa sử dụng'
            results.append({
                'product_id': p.id,
                'name': p.name,
                'price': p.price or 0.0,
                'stock': p.stock_quantity or 0,
                'reason': reason,
            })
        return results

    def _compute_ai_upsell(self):
        for rec in self:
            if not rec.id:
                rec.ai_upsell_summary = ''
                continue
            recs = rec.get_ai_upsell_recommendations(limit=3)
            if not recs:
                rec.ai_upsell_summary = 'Khách hàng đã sở hữu toàn bộ danh mục giải pháp hiện có.'
            else:
                lines = [
                    f'{idx}. {r["name"]} ({r["price"]:,.0f} ₫) — {r["reason"]}.'
                    for idx, r in enumerate(recs, start=1)
                ]
                rec.ai_upsell_summary = '\n'.join(lines)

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
