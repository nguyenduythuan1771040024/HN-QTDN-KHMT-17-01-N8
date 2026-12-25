import math
from collections import defaultdict
from datetime import datetime, timedelta
from odoo import models, fields, api


class ProductCategory(models.Model):
    _name = 'khach_hang.product.category'
    _description = 'Danh Mục Sản Phẩm'

    name = fields.Char(string='Tên Danh Mục', required=True)
    description = fields.Text(string='Mô Tả')


class Product(models.Model):
    _name = 'khach_hang.product'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Sản phẩm'

    name = fields.Char(string='Tên', required=True, tracking=True)
    price = fields.Float(string='Giá', required=True)
    description = fields.Text(string='Mô Tả')
    category_id = fields.Many2one('khach_hang.product.category', string='Danh Mục Sản Phẩm')

    stock_quantity = fields.Integer(string='Số Lượng Tồn Kho', default=0, tracking=True)
    stock_alert_threshold = fields.Integer(string='Ngưỡng Cảnh Báo Tồn Kho', default=10)
    is_low_stock = fields.Boolean(string='Tồn Kho Thấp', compute='_compute_is_low_stock', store=True)

    # [AI-07] Dự báo nhu cầu kho & Đề xuất nhập hàng 90 ngày
    ai_avg_daily_sales = fields.Float(
        string='Tốc độ bán / ngày (90 ngày)',
        compute='_compute_ai_inventory_forecast',
        digits=(6, 2),
    )
    ai_days_until_stockout = fields.Integer(
        string='Dự kiến hết hàng sau (ngày)',
        compute='_compute_ai_inventory_forecast',
        help='Số ngày dự kiến bán hết tồn kho theo tốc độ tiêu thụ 90 ngày gần nhất (999 = chưa có phát sinh bán).',
    )
    ai_suggested_restock_qty = fields.Integer(
        string='Đề xuất nhập bổ sung (AI)',
        compute='_compute_ai_inventory_forecast',
        help='Số lượng khuyến nghị nhập thêm để đáp ứng tối thiểu 30 ngày bán hàng + ngưỡng đệm an toàn.',
    )

    @api.depends('stock_quantity', 'stock_alert_threshold')
    def _compute_is_low_stock(self):
        for p in self:
            p.is_low_stock = p.stock_quantity <= p.stock_alert_threshold

    def _compute_ai_inventory_forecast(self):
        """[AI-07] Tính toán hàng loạt tốc độ bán 90 ngày, số ngày dự kiến hết kho & đề xuất nhập hàng (không N+1)."""
        cutoff = datetime.utcnow() - timedelta(days=90)
        sold_map = defaultdict(int)
        if self.ids:
            lines = self.env['khach_hang.order.line'].sudo().search([
                ('product_id', 'in', self.ids),
                ('order_id.state', '!=', 'cancel'),
                ('order_id.date_order', '>=', cutoff),
            ])
            for ln in lines:
                sold_map[ln.product_id.id] += max(ln.quantity or 0, 1)
            # Bổ sung các đơn dùng product_ids nhanh chưa có order_line_ids
            quick_orders = self.env['khach_hang.order'].sudo().search([
                ('state', '!=', 'cancel'),
                ('date_order', '>=', cutoff),
                ('order_line_ids', '=', False),
                ('product_ids', 'in', self.ids),
            ])
            for qo in quick_orders:
                for p in qo.product_ids:
                    if p.id in self.ids:
                        sold_map[p.id] += 1

        for p in self:
            sold_90d = sold_map.get(p.id, 0)
            avg_daily = round(sold_90d / 90.0, 2)
            p.ai_avg_daily_sales = avg_daily
            stock = max(0, int(p.stock_quantity or 0))
            if stock == 0:
                p.ai_days_until_stockout = 0
            elif avg_daily > 0:
                p.ai_days_until_stockout = min(999, int(stock / avg_daily))
            else:
                p.ai_days_until_stockout = 999

            thresh = max(1, int(p.stock_alert_threshold or 10))
            target_stock = max(thresh * 2, int(math.ceil(avg_daily * 30.0)) + thresh)
            p.ai_suggested_restock_qty = max(0, target_stock - stock) if (stock <= thresh or p.ai_days_until_stockout <= 21) else 0

    def _sync_chatbot_kb_products(self):
        """[AI-10] Tự động đồng bộ giá & tồn kho sản phẩm sang tri thức Chatbot CSKH khi cập nhật."""
        if self.env.context.get('install_mode') or 'chatbot.knowledge.base' not in self.env:
            return
        KB = self.env['chatbot.knowledge.base'].sudo()
        for p in self:
            kb_name = f'[SP] {p.name}'
            status_txt = f'Còn {p.stock_quantity} bản quyền/đơn vị' if (p.stock_quantity or 0) > 0 else 'Tạm hết hàng'
            content = (
                f'Sản phẩm / Gói giải pháp: {p.name}\n'
                f'Danh mục: {p.category_id.name if p.category_id else "Giải pháp ERP"}\n'
                f'Giá niêm yết hiện tại: {(p.price or 0):,.0f} VNĐ\n'
                f'Tình trạng kho: {status_txt}\n'
                f'Mô tả: {(p.description or "Giải pháp chuẩn DaiNam Tech ERP.")[:400]}'
            )
            existing = KB.with_context(active_test=False).search([('name', '=', kb_name)], limit=1)
            vals = {
                'name': kb_name,
                'content': content,
                'keywords': f'{p.name}, giá {p.name}, mua {p.name}, tồn kho {p.name}',
                'active': True,
                'priority': '2',
            }
            if existing:
                existing.write(vals)
            else:
                KB.create(vals)

    def write(self, vals):
        res = super().write(vals)
        if any(k in vals for k in ('name', 'price', 'stock_quantity', 'description')):
            self._sync_chatbot_kb_products()
        return res

    @api.constrains('stock_quantity')
    def _check_stock_alert(self):
        for product in self:
            if product.stock_quantity < product.stock_alert_threshold:
                model_id = self.env['ir.model']._get('khach_hang.product').id
                self.env['mail.activity'].create({
                    'res_model_id': model_id,
                    'res_id': product.id,
                    'activity_type_id': self.env.ref('mail.mail_activity_data_warning').id,
                    'summary': f'Cảnh Báo Tồn Kho Thấp: {product.name}',
                    'note': f'Số lượng tồn kho ({product.stock_quantity}) dưới ngưỡng cảnh báo ({product.stock_alert_threshold}).',
                    'user_id': self.env.user.id,
                })