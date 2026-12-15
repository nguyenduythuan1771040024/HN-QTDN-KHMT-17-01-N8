from collections import defaultdict
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError


class OrderLine(models.Model):
    _name = 'khach_hang.order.line'
    _description = 'Chi Tiết Đơn Hàng'

    order_id = fields.Many2one('khach_hang.order', string='Đơn Hàng', required=True, ondelete='cascade')
    product_id = fields.Many2one('khach_hang.product', string='Sản Phẩm', required=True)
    quantity = fields.Integer(string='Số Lượng', default=1, required=True)
    unit_price = fields.Float(string='Đơn Giá', related='product_id.price', readonly=False, store=True)
    subtotal = fields.Float(string='Thành Tiền', compute='_compute_subtotal', store=True)

    @api.depends('quantity', 'unit_price')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = (line.quantity or 0) * (line.unit_price or 0.0)

    @api.constrains('quantity')
    def _check_quantity(self):
        for line in self:
            if (line.quantity or 0) < 1:
                raise ValidationError('Số lượng sản phẩm trong đơn hàng phải lớn hơn hoặc bằng 1.')


class Order(models.Model):
    _name = 'khach_hang.order'
    _description = 'Đơn Hàng'
    _order = 'date_order desc, id desc'

    name = fields.Char(string='Mã Đơn Hàng', required=True)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách Hàng', required=True)
    salesperson_id = fields.Many2one('nhan_vien', string='Nhân Viên Phụ Trách (QLNS)')
    order_line_ids = fields.One2many('khach_hang.order.line', 'order_id', string='Chi Tiết Sản Phẩm')
    product_ids = fields.Many2many('khach_hang.product', string='Sản Phẩm (Nhanh)')
    total_amount = fields.Float(string='Tổng Tiền', compute='_compute_total_amount', store=True)
    date_order = fields.Datetime(string='Ngày Đặt Hàng', default=fields.Datetime.now)
    state = fields.Selection([
        ('draft', 'Nháp'),
        ('confirmed', 'Xác Nhận'),
        ('shipping', 'Đang Giao'),
        ('done', 'Hoàn Thành'),
        ('cancel', 'Đã Hủy'),
    ], string='Trạng Thái', default='draft')
    delivery_date = fields.Date(string='Ngày Giao Hàng Dự Kiến')
    delivery_days = fields.Integer(string='Số Ngày Giao Hàng', compute='_compute_delivery_days')
    stock_deducted = fields.Boolean(string='Đã Trừ Tồn Kho', default=False, readonly=True)
    invoice_id = fields.Many2one('khach_hang.invoice', string='Hóa Đơn Công Nợ', readonly=True)
    van_ban_di_id = fields.Many2one('van_ban_di', string='Chứng Từ / Hợp Đồng (QLVB)', readonly=True)

    @api.depends('order_line_ids.subtotal', 'product_ids.price')
    def _compute_total_amount(self):
        for record in self:
            if record.order_line_ids:
                record.total_amount = sum(record.order_line_ids.mapped('subtotal'))
            else:
                record.total_amount = sum(product.price for product in record.product_ids)

    @api.depends('date_order', 'delivery_date')
    def _compute_delivery_days(self):
        for record in self:
            if record.date_order and record.delivery_date:
                order_date = record.date_order.date() if hasattr(record.date_order, 'date') else fields.Date.from_string(record.date_order)
                delivery_date = fields.Date.from_string(record.delivery_date)
                record.delivery_days = (delivery_date - order_date).days
            else:
                record.delivery_days = 0

    def _get_item_quantities(self):
        """Gộp số lượng theo từng sản phẩm để kiểm tra & trừ tồn kho chính xác."""
        self.ensure_one()
        totals = defaultdict(int)
        if self.order_line_ids:
            for line in self.order_line_ids:
                if line.product_id:
                    totals[line.product_id] += max(line.quantity or 0, 1)
        else:
            for prod in self.product_ids:
                totals[prod] += 1
        return list(totals.items())

    def action_confirm(self):
        Invoice = self.env['khach_hang.invoice']
        VBD = self.env['van_ban_di'] if 'van_ban_di' in self.env else None
        for record in self:
            if record.state != 'draft':
                continue
            items = record._get_item_quantities()
            # 1. Kiểm tra tồn kho gộp theo sản phẩm trước khi trừ
            if not record.stock_deducted and items:
                for prod, qty in items:
                    if prod.stock_quantity < qty:
                        raise UserError(
                            f'Không đủ tồn kho cho sản phẩm "{prod.name}" '
                            f'(Còn: {prod.stock_quantity}, Cần: {qty}).'
                        )
                for prod, qty in items:
                    prod.stock_quantity -= qty
                record.stock_deducted = True

            # 2. Tự động sinh Hóa đơn công nợ
            if not record.invoice_id:
                inv = Invoice.create({
                    'name': f'INV-{record.name}',
                    'order_id': record.id,
                    'customer_id': record.customer_id.id,
                    'salesperson_id': record.salesperson_id.id if record.salesperson_id else False,
                    'amount_total': record.total_amount,
                    'state': 'unpaid',
                })
                record.invoice_id = inv.id

            # 3. Tự động lưu chứng từ hợp đồng sang QLVB (van_ban_di)
            if not record.van_ban_di_id and VBD is not None:
                vbd_vals = {
                    'so_van_ban_di': f'HD-{record.id}',
                    'so_hieu_van_ban': f'HD/{record.name}',
                    'ten_van_ban': f'Hợp đồng đơn hàng {record.name} - {record.customer_id.name}',
                    'noi_nhan': record.customer_id.name,
                }
                if 'ngay_ban_hanh' in VBD._fields:
                    vbd_vals['ngay_ban_hanh'] = fields.Date.context_today(record)
                if 'nguoi_xu_ly_id' in VBD._fields and record.salesperson_id:
                    vbd_vals['nguoi_xu_ly_id'] = record.salesperson_id.id
                if 'loai_van_ban_id' in VBD._fields:
                    loai_hd = self.env['loai_van_ban'].search([('ma_loai_van_ban', '=', 'HDKT')], limit=1)
                    if loai_hd:
                        vbd_vals['loai_van_ban_id'] = loai_hd.id
                doc = VBD.create(vbd_vals)
                record.van_ban_di_id = doc.id

            record.state = 'confirmed'

    def action_ship(self):
        self.write({'state': 'shipping'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        for record in self:
            if record.stock_deducted:
                for prod, qty in record._get_item_quantities():
                    prod.stock_quantity += qty
                record.stock_deducted = False
            if record.invoice_id and record.invoice_id.state == 'unpaid':
                record.invoice_id.state = 'cancelled'
            record.state = 'cancel'
