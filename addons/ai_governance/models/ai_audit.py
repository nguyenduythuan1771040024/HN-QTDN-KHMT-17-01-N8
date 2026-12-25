import json
from datetime import timedelta
from odoo import models, fields, api
from odoo.exceptions import AccessError, UserError


class AiAuditLog(models.Model):
    _name = 'ai.audit.log'
    _description = 'Nhật ký kiểm toán AI (Bất biến)'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', string='Người dùng', default=lambda self: self.env.user, required=True, readonly=True)
    action_type = fields.Selection([
        ('chat', 'Hỏi đáp AI'),
        ('tool', 'Truy vấn Tool'),
        ('ocr', 'OCR Tài liệu'),
        ('export', 'Xuất Excel/CSV'),
        ('create', 'Tạo bản ghi'),
        ('write', 'Sửa bản ghi'),
        ('unlink', 'Xóa bản ghi'),
        ('cache', 'Trả lời từ Cache (0đ)'),
        ('security', 'Cảnh báo bảo mật'),
    ], string='Loại hành động', required=True, readonly=True)
    model_name = fields.Char(string='Model tác động', readonly=True)
    record_ids = fields.Char(string='ID bản ghi', readonly=True)
    tokens_used = fields.Integer(string='Tokens', default=0, readonly=True)
    summary = fields.Text(string='Chi tiết', readonly=True)
    status = fields.Selection([
        ('ok', 'Thành công'),
        ('blocked', 'Bị chặn'),
        ('error', 'Lỗi'),
    ], string='Trạng thái', default='ok', readonly=True)

    def write(self, vals):
        raise AccessError('Nhật ký kiểm toán AI là bất biến (Append-Only), không được phép sửa!')

    def unlink(self):
        raise AccessError('Nhật ký kiểm toán AI là bất biến (Append-Only), không được phép xóa!')


class AiAuditBackup(models.Model):
    _name = 'ai.audit.backup'
    _description = 'Bản sao lưu dữ liệu trước khi AI sửa/xóa'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', string='Admin thực hiện', required=True, readonly=True)
    operation = fields.Selection([
        ('write', 'Trước khi Sửa'),
        ('unlink', 'Trước khi Xóa'),
    ], string='Thao tác', required=True, readonly=True)
    model_name = fields.Char(string='Model', required=True, readonly=True)
    record_ids_json = fields.Text(string='Danh sách ID', required=True, readonly=True)
    snapshot_json = fields.Text(string='Dữ liệu Snapshot (JSON)', required=True, readonly=True)
    reason = fields.Char(string='Lý do thay đổi', readonly=True)
    restored = fields.Boolean(string='Đã khôi phục', default=False, readonly=True)

    def action_restore(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Chỉ Admin mới có quyền khôi phục bản sao lưu.')
        if self.model_name not in self.env:
            raise UserError(f'Model {self.model_name} không tồn tại.')
        Target = self.env[self.model_name]
        rows = json.loads(self.snapshot_json or '[]')
        skip_fields = {'create_uid', 'create_date', 'write_uid', 'write_date', 'display_name', '__last_update'}
        writable_fields = {
            f_name for f_name, f_obj in Target._fields.items()
            if f_obj.store and f_name not in skip_fields and not (f_obj.compute and not f_obj.inverse)
        }
        restored_count = 0
        for row in rows:
            rec_id = row.pop('id', None)
            clean_row = {k: v for k, v in row.items() if k in writable_fields}
            existing = Target.browse(rec_id) if rec_id else Target.browse()
            if existing.exists():
                if clean_row:
                    existing.write(clean_row)
            else:
                Target.create(clean_row)
            restored_count += 1
        super(AiAuditBackup, self).write({'restored': True})
        self.env['ai.audit.log'].sudo().create({
            'user_id': self.env.user.id,
            'action_type': 'security',
            'model_name': self.model_name,
            'record_ids': self.record_ids_json,
            'summary': f'Admin khôi phục {restored_count} bản ghi từ Backup #{self.id}',
            'status': 'ok',
        })
        return True


class AiResponseCache(models.Model):
    _name = 'ai.response.cache'
    _description = 'Bộ nhớ đệm câu trả lời AI (Tiết kiệm Request)'
    _order = 'id desc'

    cache_key = fields.Char(string='Khóa Cache', required=True, index=True)
    reply = fields.Text(string='Câu trả lời')
    payload_json = fields.Text(string='Payload JSON')

    @api.model
    def purge_expired(self, ttl_minutes=10):
        cutoff = fields.Datetime.now() - timedelta(minutes=ttl_minutes)
        self.sudo().search([('create_date', '<', cutoff)]).unlink()


class AiSecurityPolicy(models.Model):
    _name = 'ai.security.policy'
    _description = 'Chính sách Bảo mật & Kill Switch AI'

    name = fields.Char(string='Tên chính sách', default='Chính sách Bảo mật AI Mặc định', required=True)
    ai_enabled = fields.Boolean(string='Bật hệ thống AI (Kill Switch)', default=True)
    enable_domain_gate = fields.Boolean(string='Chặn câu hỏi ngoài lề ERP (Tốn 0 request)', default=True)
    enable_prompt_injection_guard = fields.Boolean(string='Chặn tấn công Prompt Injection / Lộ bí mật (0đ)', default=True)
    enable_response_cache = fields.Boolean(string='Bật Cache câu trả lời lặp lại (10 phút)', default=True)
    mask_pii_for_user = fields.Boolean(string='Che SĐT/Email khi User thường truy vấn', default=True)
    max_requests_per_min = fields.Integer(string='Giới hạn request / phút / user', default=20)
    daily_quota_user = fields.Integer(string='Hạn mức lượt/ngày (User thường)', default=30)
    monthly_token_budget = fields.Integer(string='Ngân sách Token LLM / tháng (0 = không giới hạn)', default=500000)
    max_export_rows_user = fields.Integer(string='Giới hạn dòng Export (User thường)', default=200)
    max_export_rows_admin = fields.Integer(string='Giới hạn dòng Export (Admin)', default=5000)
    max_image_mb = fields.Integer(string='Dung lượng ảnh OCR tối đa (MB)', default=10)
    require_admin_password_on_write = fields.Boolean(string='Bắt buộc mật khẩu Admin khi sửa/xóa', default=True)

    @api.model
    def get_active_policy(self):
        rec = self.sudo().search([], limit=1)
        if not rec:
            rec = self.sudo().create({'name': 'Chính sách Bảo mật AI Mặc định'})
        return rec
