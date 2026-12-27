from datetime import date
import re
from odoo import Command, models, fields, api
from odoo.exceptions import AccessError, ValidationError


class NhanVien(models.Model):
    _name = 'nhan_vien'
    _description = 'Bảng chứa thông tin nhân viên'
    _rec_name = 'ho_va_ten'
    _order = 'id asc'

    ma_dinh_danh = fields.Char(
        "Mã định danh (CCCD)",
        required=True,
        help="Số định danh cá nhân / Căn cước công dân 12 chữ số (VD: 031205018890)",
    )
    ho_ten_dem = fields.Char("Họ tên đệm", required=True)
    ten = fields.Char("Tên", required=True)
    ho_va_ten = fields.Char("Họ và tên", compute="_compute_ho_va_ten", store=True)
    gioi_tinh = fields.Selection([
        ('nam', 'Nam'),
        ('nu', 'Nữ'),
    ], string="Giới tính", default='nam')

    ngay_sinh = fields.Date("Ngày sinh")
    que_quan = fields.Char("Quê quán")
    email = fields.Char("Email")
    so_dien_thoai = fields.Char("Số điện thoại")
    lich_su_cong_tac_ids = fields.One2many(
        "lich_su_cong_tac",
        inverse_name="nhan_vien_id",
        string="Danh sách lịch sử công tác",
    )
    tuoi = fields.Integer("Tuổi", compute="_compute_tuoi", store=True)
    anh = fields.Binary("Ảnh")
    danh_sach_chung_chi_bang_cap_ids = fields.One2many(
        "danh_sach_chung_chi_bang_cap",
        inverse_name="nhan_vien_id",
        string="Danh sách chứng chỉ bằng cấp",
    )
    so_nguoi_bang_tuoi = fields.Integer(
        "Số người bằng tuổi", compute="_compute_so_nguoi_bang_tuoi",
    )
    user_id = fields.Many2one('res.users', string='Tài khoản Odoo', copy=False)
    trang_thai_lam_viec = fields.Selection([
        ('dang_lam', 'Đang làm việc'),
        ('nghi_viec', 'Đã nghỉ việc'),
    ], string='Trạng thái làm việc', default='dang_lam')
    don_vi_hien_tai_id = fields.Many2one(
        'don_vi', string='Phòng ban hiện tại',
        compute='_compute_cong_tac_hien_tai', store=True, index=True,
    )
    chuc_vu_hien_tai_id = fields.Many2one(
        'chuc_vu', string='Chức vụ hiện tại',
        compute='_compute_cong_tac_hien_tai', store=True, index=True,
    )

    _ma_dinh_danh_unique = models.Constraint(
        'UNIQUE(ma_dinh_danh)', 'Mã định danh phải là duy nhất'
    )

    @api.depends('tuoi', 'ma_dinh_danh')
    def _compute_so_nguoi_bang_tuoi(self):
        ages = {r.tuoi for r in self if r.tuoi}
        if not ages:
            for record in self:
                record.so_nguoi_bang_tuoi = 0
            return
        grouped = self._read_group([('tuoi', 'in', list(ages))], ['tuoi'], ['__count'])
        age_counts = {age: cnt for age, cnt in grouped if age}
        for record in self:
            if record.tuoi:
                record.so_nguoi_bang_tuoi = max(age_counts.get(record.tuoi, 0) - 1, 0)
            else:
                record.so_nguoi_bang_tuoi = 0

    @api.depends("ho_ten_dem", "ten")
    def _compute_ho_va_ten(self):
        for record in self:
            record.ho_va_ten = ' '.join(filter(None, (record.ho_ten_dem, record.ten)))

    @api.depends("lich_su_cong_tac_ids", "lich_su_cong_tac_ids.don_vi_id", "lich_su_cong_tac_ids.chuc_vu_id", "lich_su_cong_tac_ids.loai_chuc_vu")
    def _compute_cong_tac_hien_tai(self):
        for record in self:
            recs = record.lich_su_cong_tac_ids
            main = recs.filtered(lambda r: r.loai_chuc_vu == 'Chính')
            chosen = (main[-1] if main else (recs[-1] if recs else False))
            record.don_vi_hien_tai_id = chosen.don_vi_id if chosen else False
            record.chuc_vu_hien_tai_id = chosen.chuc_vu_id if chosen else False

    @api.depends("ngay_sinh")
    def _compute_tuoi(self):
        today = date.today()
        for record in self:
            if record.ngay_sinh:
                age = today.year - record.ngay_sinh.year
                if (today.month, today.day) < (record.ngay_sinh.month, record.ngay_sinh.day):
                    age -= 1
                record.tuoi = max(age, 0)
            else:
                record.tuoi = 0

    @api.constrains('ma_dinh_danh')
    def _check_ma_dinh_danh(self):
        for record in self:
            val = (record.ma_dinh_danh or '').strip()
            if not re.fullmatch(r'\d{12}', val):
                raise ValidationError(
                    "Mã định danh (CCCD) phải gồm đúng 12 chữ số (VD: 031205018890)."
                )

    @api.constrains('ngay_sinh', 'tuoi')
    def _check_tuoi(self):
        for record in self:
            if record.ngay_sinh and record.tuoi < 18:
                raise ValidationError("Tuổi nhân viên không được bé hơn 18.")

    def action_create_user_account(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Chỉ Quản trị viên (Admin) mới có quyền tạo tài khoản đăng nhập cho nhân viên.')
        Users = self.env['res.users'].sudo()
        group_user = self.env.ref('base.group_user')
        for rec in self:
            if rec.user_id:
                continue
            if rec.email and '@' in rec.email:
                login = re.sub(r'[^a-z0-9._-]', '', rec.email.split('@', 1)[0].lower())
            else:
                login = f'nv{rec.id:04d}'
            if not login:
                login = f'nv{rec.id:04d}'
            existing = Users.search([('login', '=', login)], limit=1)
            if existing:
                rec.user_id = existing.id
            else:
                new_user = Users.create({
                    'name': rec.ho_va_ten or login,
                    'login': login,
                    'password': f'{login}@2026',
                    'email': rec.email or f'{login}@dainamtech.vn',
                    'group_ids': [Command.set([group_user.id])],
                })
                rec.user_id = new_user.id
        return True
