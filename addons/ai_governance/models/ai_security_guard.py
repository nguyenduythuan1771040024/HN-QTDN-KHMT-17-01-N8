import base64
import json
from datetime import timedelta
from odoo import models, fields, api
from odoo.exceptions import AccessError, AccessDenied, UserError


SECRET_KEYS = ('password', 'password_crypt', 'totp_secret', 'api_key', 'token', 'secret')


class AiSecurityGuard(models.AbstractModel):
    _name = 'ai.security.guard'
    _description = 'Bộ kiểm soát bảo mật DLP & Zero-Trust cho AI'

    @api.model
    def log_event(self, action_type, model_name=None, record_ids=None, summary='', status='ok'):
        self.env['ai.audit.log'].sudo().create({
            'user_id': self.env.user.id,
            'action_type': action_type,
            'model_name': model_name or '',
            'record_ids': str(record_ids or ''),
            'summary': summary,
            'status': status,
        })

    @api.model
    def check_kill_switch_and_rate_limit(self):
        policy = self.env['ai.security.policy'].get_active_policy()
        if not policy.ai_enabled:
            self.log_event('security', summary='Yêu cầu bị chặn do Kill Switch đang tắt AI', status='blocked')
            raise UserError('Hệ thống AI đang tạm khóa theo chính sách bảo mật (Kill Switch).')

        cutoff = fields.Datetime.now() - timedelta(minutes=1)
        recent_count = self.env['ai.audit.log'].sudo().search_count([
            ('user_id', '=', self.env.user.id),
            ('create_date', '>=', cutoff),
            ('action_type', 'in', ('chat', 'ocr')),
        ])
        if recent_count >= (policy.max_requests_per_min or 20):
            self.log_event('security', summary=f'Vượt giới hạn tần suất ({recent_count} req/phút)', status='blocked')
            raise UserError('Bạn thao tác quá nhanh. Vui lòng đợi 1 phút rồi thử lại.')

    @api.model
    def validate_image_magic_bytes(self, image_b64, filename=''):
        if not image_b64:
            return None
        policy = self.env['ai.security.policy'].get_active_policy()
        max_bytes = (policy.max_image_mb or 10) * 1024 * 1024
        try:
            raw = base64.b64decode(image_b64, validate=True)
        except Exception:
            self.log_event('security', summary=f'File OCR không hợp lệ: {filename}', status='blocked')
            raise UserError('Dữ liệu ảnh OCR không hợp lệ.')

        if len(raw) > max_bytes:
            self.log_event('security', summary=f'Ảnh OCR vượt quá {policy.max_image_mb}MB', status='blocked')
            raise UserError(f'Ảnh OCR vượt quá dung lượng tối đa {policy.max_image_mb} MB.')

        # Kiểm tra Magic Bytes: chỉ cho phép PNG, JPEG, WebP (chặn SVG/HTML/EXE)
        if raw.startswith(b'\x89PNG\r\n\x1a\n'):
            return 'png'
        if raw.startswith(b'\xff\xd8\xff'):
            return 'jpeg'
        if raw.startswith(b'RIFF') and raw[8:12] == b'WEBP':
            return 'webp'

        self.log_event('security', summary=f'Chặn file không đúng định dạng ảnh an toàn: {filename}', status='blocked')
        raise UserError('Chỉ chấp nhận ảnh PNG, JPEG hoặc WebP hợp lệ (cấm SVG hoặc file giả mạo).')

    @api.model
    def mask_phone(self, phone):
        p = (phone or '').strip()
        if len(p) <= 6:
            return '***' if p else ''
        return p[:3] + '****' + p[-3:]

    @api.model
    def mask_email(self, email):
        e = (email or '').strip()
        if '@' not in e:
            return ''
        local, domain = e.split('@', 1)
        masked_local = (local[:2] + '***') if len(local) > 2 else '***'
        return f'{masked_local}@{domain}'

    @api.model
    def redact_record_dict(self, data_dict):
        policy = self.env['ai.security.policy'].get_active_policy()
        is_admin = self.env.user.has_group('base.group_system')
        clean = {}
        for k, v in (data_dict or {}).items():
            if any(sk in k.lower() for sk in SECRET_KEYS):
                continue
            if not is_admin and policy.mask_pii_for_user:
                if k == 'so_dien_thoai' and v:
                    v = self.mask_phone(str(v))
                elif k == 'email' and v:
                    v = self.mask_email(str(v))
            clean[k] = v
        return clean

    @api.model
    def get_export_limit(self):
        policy = self.env['ai.security.policy'].get_active_policy()
        if self.env.user.has_group('base.group_system'):
            return policy.max_export_rows_admin or 5000
        return policy.max_export_rows_user or 200

    @api.model
    def verify_admin_and_backup(self, operation, model_name, records, password, reason=''):
        if operation not in ('write', 'unlink'):
            raise UserError('Thao tác không hợp lệ.')

        if not self.env.user.has_group('base.group_system'):
            self.log_event(
                operation, model_name=model_name, record_ids=records.ids,
                summary='User thường cố gắng sửa/xóa dữ liệu qua AI', status='blocked',
            )
            raise AccessError('TỪ CHỐI: Người dùng thường không được phép sửa hoặc xóa dữ liệu qua AI!')

        ICP = self.env['ir.config_parameter'].sudo()
        uid = self.env.user.id
        lock_key = f'ai_governance.lock_until_{uid}'
        fail_key = f'ai_governance.fail_count_{uid}'

        lock_until_str = ICP.get_str(lock_key, '')
        if lock_until_str:
            lock_until = fields.Datetime.from_string(lock_until_str)
            if lock_until and fields.Datetime.now() < lock_until:
                raise AccessError('Tài khoản Admin bị tạm khóa quyền ghi AI 15 phút do nhập sai mật khẩu quá 3 lần.')

        policy = self.env['ai.security.policy'].get_active_policy()
        if policy.require_admin_password_on_write:
            if not password:
                raise AccessError('Bắt buộc nhập mật khẩu Admin để xác nhận sửa/xóa dữ liệu.')
            try:
                self.env.user._check_credentials({'type': 'password', 'password': password}, {'interactive': True})
                ICP.set_str(fail_key, '0')
            except AccessDenied:
                fails = int(ICP.get_str(fail_key, '0') or '0') + 1
                ICP.set_str(fail_key, str(fails))
                if fails >= 3:
                    until = fields.Datetime.to_string(fields.Datetime.now() + timedelta(minutes=15))
                    ICP.set_str(lock_key, until)
                    ICP.set_str(fail_key, '0')
                self.log_event(
                    'security', model_name=model_name, record_ids=records.ids,
                    summary=f'Admin nhập sai mật khẩu xác nhận ({fails}/3)', status='blocked',
                )
                raise AccessError(f'Mật khẩu Admin không chính xác ({fails}/3 lần).')

        # Tạo bản sao lưu (Snapshot JSON) bắt buộc trước khi sửa/xóa
        export_fields = [
            f_name for f_name, f_obj in records._fields.items()
            if f_obj.store and f_obj.type not in ('binary', 'one2many', 'many2many') and not any(sk in f_name.lower() for sk in SECRET_KEYS)
        ]
        snapshot = records.read(export_fields)
        for row in snapshot:
            for k, v in list(row.items()):
                if hasattr(v, 'isoformat'):
                    row[k] = v.isoformat()
                elif isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], int):
                    row[k] = v[0]

        backup = self.env['ai.audit.backup'].sudo().create({
            'user_id': uid,
            'operation': operation,
            'model_name': model_name,
            'record_ids_json': json.dumps(records.ids),
            'snapshot_json': json.dumps(snapshot, ensure_ascii=False),
            'reason': reason or f'AI {operation} bởi Admin',
        })
        self.log_event(
            operation, model_name=model_name, record_ids=records.ids,
            summary=f'Đã xác thực mật khẩu Admin & tạo Backup #{backup.id} cho {len(records)} bản ghi.',
            status='ok',
        )
        return backup
