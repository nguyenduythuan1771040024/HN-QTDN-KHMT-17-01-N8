from odoo import models, fields


class PotentialCustomer(models.Model):
    _name = 'khach_hang.potential_customer'
    _description = 'Khách Hàng Tiềm Năng'
    _order = 'contact_date desc, id desc'

    name = fields.Char(string='Tên', required=True)
    product_type = fields.Selection([
        ('erp', 'ERP & Kế toán Kho vận'),
        ('crm', 'CRM & Bán hàng B2B'),
        ('marketing_ai', 'Marketing & AI Doanh nghiệp'),
        ('hrm_office', 'HRM, Công việc & Văn bản số'),
        ('ecommerce', 'Thương mại điện tử B2B & POS'),
        ('mobile_cloud', 'Ứng dụng Mobile & Cloud'),
        ('software', 'Giải pháp Phần mềm Tùy chỉnh'),
    ], string='Nhóm Giải Pháp Quan Tâm', default='erp')
    contact_info = fields.Char(string='Thông Tin Liên Hệ')
    source = fields.Selection([
        ('advertising', 'Quảng Cáo'),
        ('referral', 'Giới Thiệu'),
        ('self_search', 'Tự Tìm Kiếm'),
    ], string='Nguồn Khách Hàng', default='self_search')
    interest_level = fields.Selection([
        ('low', 'Thấp'),
        ('medium', 'Trung Bình'),
        ('high', 'Cao'),
    ], string='Mức Độ Quan Tâm', default='medium')
    contact_date = fields.Date(string='Ngày Liên Hệ Gần Nhất', default=fields.Date.today)
    notes = fields.Text(string='Ghi Chú')
    potential_value = fields.Float(string='Giá Trị Tiềm Năng', default=0.0)

    def action_convert_to_customer(self):
        """Chuyển đổi khách hàng tiềm năng thành khách hàng chính thức."""
        last_customer = self.env['khach_hang.customer']
        for record in self:
            contact = (record.contact_info or '').strip()
            last_customer = self.env['khach_hang.customer'].create({
                'name': record.name,
                'email': contact if '@' in contact else False,
                'phone': contact if contact and '@' not in contact else False,
                'address': record.notes or False,
            })
            record.write({'notes': f'Đã chuyển thành khách hàng #{last_customer.id}'})
        if not last_customer:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': 'Khách Hàng',
            'res_model': 'khach_hang.customer',
            'view_mode': 'form',
            'res_id': last_customer.id,
            'target': 'current',
        }
