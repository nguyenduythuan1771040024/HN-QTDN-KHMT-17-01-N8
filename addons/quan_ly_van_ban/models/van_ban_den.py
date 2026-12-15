from odoo import models, fields


class VanBanDen(models.Model):
    _name = 'van_ban_den'
    _description = 'Bảng chứa thông tin văn bản đến'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'ten_van_ban'
    _order = 'ngay_den desc, id desc'

    so_van_ban_den = fields.Char("Số đến", required=True, tracking=True)
    ten_van_ban = fields.Char("Tên văn bản", required=True, tracking=True)
    so_hieu_van_ban = fields.Char("Số hiệu văn bản", required=True, tracking=True)
    noi_gui_den = fields.Char("Nơi gửi đến", tracking=True)
    loai_van_ban_id = fields.Many2one('loai_van_ban', string="Loại văn bản", tracking=True)
    ngay_den = fields.Date("Ngày đến", default=fields.Date.context_today, tracking=True)
    nguoi_xu_ly_id = fields.Many2one('nhan_vien', string="Người phụ trách xử lý", tracking=True)
    trich_yeu = fields.Text("Trích yếu nội dung")
    file_dinh_kem = fields.Binary("Tệp đính kèm", attachment=True)
    ten_file = fields.Char("Tên tệp")
    trang_thai = fields.Selection([
        ('moi', 'Mới tiếp nhận'),
        ('dang_xu_ly', 'Đang xử lý'),
        ('hoan_thanh', 'Đã hoàn thành'),
        ('luu_tru', 'Đã lưu trữ'),
    ], string="Trạng thái", default='moi', tracking=True)

    def action_dang_xu_ly(self):
        self.write({'trang_thai': 'dang_xu_ly'})

    def action_hoan_thanh(self):
        self.write({'trang_thai': 'hoan_thanh'})

    def action_luu_tru(self):
        self.write({'trang_thai': 'luu_tru'})
