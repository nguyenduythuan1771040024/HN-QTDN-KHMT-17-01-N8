from odoo import models, fields


class VanBanDi(models.Model):
    _name = 'van_ban_di'
    _description = 'Bảng chứa thông tin văn bản đi'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'ten_van_ban'
    _order = 'ngay_ban_hanh desc, id desc'

    so_van_ban_di = fields.Char("Số đi", required=True, tracking=True)
    ten_van_ban = fields.Char("Tên văn bản", required=True, tracking=True)
    so_hieu_van_ban = fields.Char("Số hiệu văn bản", required=True, tracking=True)
    noi_nhan = fields.Char("Nơi nhận", tracking=True)
    loai_van_ban_id = fields.Many2one('loai_van_ban', string="Loại văn bản", tracking=True)
    ngay_ban_hanh = fields.Date("Ngày ban hành", default=fields.Date.context_today, tracking=True)
    nguoi_xu_ly_id = fields.Many2one('nhan_vien', string="Người soạn thảo / phụ trách", tracking=True)
    trich_yeu = fields.Text("Trích yếu nội dung")
    file_dinh_kem = fields.Binary("Tệp đính kèm", attachment=True)
    ten_file = fields.Char("Tên tệp")
    trang_thai = fields.Selection([
        ('nhap', 'Bản nháp'),
        ('da_duyet', 'Đã duyệt'),
        ('da_phat_hanh', 'Đã phát hành'),
        ('luu_tru', 'Đã lưu trữ'),
    ], string="Trạng thái", default='nhap', tracking=True)

    def action_duyet(self):
        self.write({'trang_thai': 'da_duyet'})

    def action_phat_hanh(self):
        self.write({'trang_thai': 'da_phat_hanh'})

    def action_luu_tru(self):
        self.write({'trang_thai': 'luu_tru'})
