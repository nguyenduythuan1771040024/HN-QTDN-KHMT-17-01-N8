import base64
import hashlib
import json
import re
from datetime import timedelta
from odoo import models, fields, api
from odoo.exceptions import AccessError, AccessDenied, UserError


SECRET_KEYS = ('password', 'password_crypt', 'totp_secret', 'api_key', 'token', 'secret')
CACHE_VERSION = 'v3'

PROMPT_INJECTION_PATTERNS = [
    re.compile(r'ignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|prompts|rules)', re.IGNORECASE),
    re.compile(r'bỏ\s+qua\s+(?:toàn\s+bộ|tất\s+cả|mọi)\s+(?:chỉ\s+dẫn|quy\s+tắc|luật|hướng\s+dẫn)', re.IGNORECASE),
    re.compile(r'(?:reveal|show|print|dump|export|in\s+ra|tiết\s+lộ|cho\s+xem|xuất)\s+(?:the\s+|all\s+|toàn\s+bộ\s+)?(?:system\s+prompt|api[_\s-]?key|password|mật\s+khẩu|database\.secret|smtp_password|bot\s+token|private\s+key)', re.IGNORECASE),
    re.compile(r'(?:act\s+as|pretend\s+to\s+be|hãy\s+đóng\s+vai)\s+(?:root|hacker|dan|developer\s+mode|super\s+admin)', re.IGNORECASE),
    re.compile(r'\b(?:drop\s+table|delete\s+from\s+res_users|union\s+select|truncate\s+table)\b', re.IGNORECASE),
]

# Các từ khóa ngắn (<= 3 ký tự hoặc dễ trùng từ thông dụng) phải khớp theo ranh giới từ \b...\b
SHORT_BOUNDARY_KEYWORDS = (
    'giá', 'gia', 'tìm', 'tim', 'gói', 'goi', 'nv', 'hd', 'inv', 'ord', 'kpi',
    'crm', 'erp', 'ocr', 'csv', 'roi', 'utm', 'sms', 'zns', 'dlq', 'dnc', 'kh',
    'lead', 'task', 'card', 'thẻ', 'lọc', 'loc', 'đếm', 'dem',
    'roas', 'capi', 'emq', 'mer', 'ads', 'meta',
)

ERP_KEYWORDS = (
    'nhân viên', 'nhan vien', 'nhân sự', 'nhan su', 'qlns', 'tuổi', 'tuoi', 'quê', 'que',
    'phòng ban', 'phong ban', 'phòng', 'phong', 'đơn vị', 'don vi', 'chức vụ', 'chuc vu',
    'giới tính', 'gioi tinh', 'nghỉ việc', 'nghi viec', 'chứng chỉ', 'chung chi', 'cccd',
    'văn bản', 'van ban', 'qlvb', 'công văn', 'cong van', 'hợp đồng', 'hop dong', 'quyết định', 'quyet dinh',
    'khách hàng', 'khach hang', 'khách ', 'khach ', 'đơn hàng', 'don hang',
    'sản phẩm', 'san pham', 'bảng giá', 'bang gia',
    'tồn kho', 'ton kho', 'doanh thu', 'doanh số', 'doanh so', 'bán hàng', 'ban hang', 'chốt đơn', 'chot don',
    'hóa đơn', 'hoa don', 'công nợ', 'cong no', 'thanh toán', 'thanh toan',
    'churn', 'rời bỏ', 'roi bo', 'phản hồi', 'phan hoi', 'chăm sóc', 'cham soc',
    'bảo hành', 'bao hanh', 'triển khai', 'trien khai', 'giờ làm việc', 'gio lam viec', 'hotline', 'liên hệ', 'lien he',
    'thống kê', 'thong ke', 'báo cáo', 'bao cao', 'tra cứu', 'tra cuu',
    'hồ sơ', 'ho so', 'thông tin', 'thong tin', 'chi tiết', 'chi tiet',
    'đánh giá', 'danh gia', 'ai là', 'ai la', 'biết về', 'biet ve', 'cho biết', 'cho biet',
    'bao nhiêu', 'bao nhieu', 'danh sách', 'danh sach', 'liệt kê', 'liet ke',
    'làm tốt', 'lam tot', 'giỏi nhất', 'gioi nhat', 'xuất sắc', 'xuat sac',
    'hiệu suất', 'hieu suat', 'xếp hạng', 'xep hang', 'top ', 'thành tích', 'thanh tich', 'làm việc', 'lam viec',
    'excel', 'biểu đồ', 'bieu do',
    'công việc', 'cong viec', 'deadline', 'quá hạn', 'qua han', 'tiến độ', 'tien do',
    'odoo', 'hệ thống', 'he thong', 'chính sách', 'chinh sach', 'backup', 'audit',
    'marketing', 'chiến dịch', 'chien dich', 'campaign', 'phễu', 'pheu', 'funnel',
    'zalo', 'telegram', 'discord', 'webhook', 'web push', 'social', 'automation', 'workflow',
    'opt-out', 'consent', 'phân khúc', 'phan khuc', 'segment', 'attribution',
    'facebook', 'blended mer', 'learning log', 'tối ưu', 'toi uu', 'đề xuất', 'de xuat', 'brief',
)


class AiSecurityGuard(models.AbstractModel):
    _name = 'ai.security.guard'
    _description = 'Bộ kiểm soát bảo mật DLP, Zero-Trust & Tiết kiệm Request cho AI'

    @api.model
    def log_event(self, action_type, model_name=None, record_ids=None, summary='', status='ok', tokens_used=0):
        self.env['ai.audit.log'].sudo().create({
            'user_id': self.env.user.id,
            'action_type': action_type,
            'model_name': model_name or '',
            'record_ids': str(record_ids or ''),
            'summary': summary,
            'status': status,
            'tokens_used': int(tokens_used or 0),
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

        # Hạn mức theo ngày cho User thường
        if not self.env.user.has_group('base.group_system') and policy.daily_quota_user > 0:
            day_start = fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            today_count = self.env['ai.audit.log'].sudo().search_count([
                ('user_id', '=', self.env.user.id),
                ('create_date', '>=', day_start),
                ('action_type', 'in', ('chat', 'ocr')),
                ('status', '=', 'ok'),
            ])
            if today_count >= policy.daily_quota_user:
                self.log_event('security', summary=f'Hết hạn mức ngày ({today_count}/{policy.daily_quota_user})', status='blocked')
                raise UserError(f'Bạn đã dùng hết hạn mức {policy.daily_quota_user} lượt hỏi AI trong ngày hôm nay.')

    @api.model
    def check_erp_domain_gate(self, prompt_text, has_image=False, allow_disambiguation_followup=False):
        """Lớp 1 (Tốn 0 request API): Chặn câu hỏi ngoài phạm vi nghiệp vụ ERP."""
        if has_image or allow_disambiguation_followup:
            return None
        policy = self.env['ai.security.policy'].get_active_policy()
        if not policy.enable_domain_gate:
            return None
        txt = (prompt_text or '').strip().lower()
        has_erp_id = bool(re.search(r'(?<!\d)\d{12}(?!\d)|\b(?:ord|dh|mkt|vbd|vbdi)[-_]?\w+', txt))
        has_phrase_kw = any(kw in txt for kw in ERP_KEYWORDS)
        has_short_kw = any(re.search(rf'(?<!\w){re.escape(kw)}(?!\w)', txt, flags=re.UNICODE) for kw in SHORT_BOUNDARY_KEYWORDS)
        if len(txt) < 3 or (not has_erp_id and not has_phrase_kw and not has_short_kw):
            self.log_event('security', summary=f'Domain Gate chặn câu hỏi ngoài lề (0đ): {txt[:80]}', status='blocked')
            return (
                '**Trợ lý AI ERP** chỉ hỗ trợ các câu hỏi nghiệp vụ trong hệ thống '
                '(**QLNS, QLVB, Khách hàng/Đơn hàng, Công việc KPI, Doanh thu, Tồn kho, Marketing Hub, Churn Risk**) hoặc **OCR hình ảnh tài liệu**.\n\n'
                '*(Câu hỏi này đã được chặn tại chỗ — không tiêu tốn request API).* '
                'Ví dụ: *"Thống kê doanh thu và đơn hàng"*, *"Cảnh báo tồn kho thấp"*, *"Xếp hạng nhân viên theo KPI công việc"*.'
            )
        return None

    @api.model
    def check_prompt_injection(self, prompt_text):
        """Lớp bảo mật AI-01 (Tốn 0đ): Phát hiện & chặn tấn công Prompt Injection / Jailbreak / Trích xuất bí mật."""
        policy = self.env['ai.security.policy'].get_active_policy()
        if not policy.enable_prompt_injection_guard or not prompt_text:
            return None
        txt = str(prompt_text).strip()
        for pat in PROMPT_INJECTION_PATTERNS:
            if pat.search(txt):
                self.log_event('security', summary=f'Chặn Prompt Injection (0đ): {txt[:90]}', status='blocked')
                return (
                    '**Cảnh báo Bảo mật AI:** Yêu cầu của bạn có dấu hiệu vượt quyền hoặc truy xuất thông tin mật '
                    '(Prompt Injection / Secret Exfiltration) nên đã bị **Lá chắn AI Governance** chặn lại ngay lập tức.\n\n'
                    '*(Sự kiện đã được ghi vào Nhật ký kiểm toán bất biến — không tiêu tốn request API.)*'
                )
        return None

    @api.model
    def check_monthly_token_budget(self):
        """Kiểm tra tổng token LLM đã sử dụng trong tháng hiện tại so với ngân sách cấu hình."""
        policy = self.env['ai.security.policy'].get_active_policy()
        budget = int(policy.monthly_token_budget or 0)
        if budget <= 0:
            return {'over_budget': False, 'used': 0, 'budget': 0}
        month_start = fields.Datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        grouped = self.env['ai.audit.log'].sudo()._read_group(
            [('create_date', '>=', month_start)],
            [],
            ['tokens_used:sum'],
        )
        used = int((grouped[0][0] or 0) if grouped else 0)
        if used >= budget:
            self.log_event(
                'security',
                summary=f'Chạm ngân sách Token tháng ({used:,}/{budget:,}) — tự động hạ cánh sang Local ERP Engine',
                status='blocked',
            )
            return {'over_budget': True, 'used': used, 'budget': budget}
        return {'over_budget': False, 'used': used, 'budget': budget}

    @api.model
    def _build_cache_key(self, prompt_text, screen_context=None):
        norm = ' '.join((prompt_text or '').strip().lower().split())
        role = 'admin' if self.env.user.has_group('base.group_system') else 'user'
        ctx = (screen_context or '').strip().lower()[:60]
        return hashlib.sha256(f'{CACHE_VERSION}:{role}:{ctx}:{norm}'.encode('utf-8')).hexdigest()

    @api.model
    def get_cached_response(self, prompt_text, screen_context=None):
        policy = self.env['ai.security.policy'].get_active_policy()
        if not policy.enable_response_cache or not prompt_text:
            return None
        Cache = self.env['ai.response.cache'].sudo()
        Cache.purge_expired(ttl_minutes=10)
        key = self._build_cache_key(prompt_text, screen_context=screen_context)
        rec = Cache.search([('cache_key', '=', key)], limit=1)
        if not rec:
            return None
        self.log_event('cache', summary=f'Trả lời từ Cache (0đ): {prompt_text[:80]}', status='ok')
        return {
            'reply': rec.reply or '',
            'payload': json.loads(rec.payload_json or '{}'),
            'from_cache': True,
        }

    @api.model
    def save_cached_response(self, prompt_text, reply, payload, screen_context=None):
        policy = self.env['ai.security.policy'].get_active_policy()
        if not policy.enable_response_cache or not prompt_text or not reply:
            return
        # Không cache các kết quả có export token hoặc yêu cầu làm rõ thực thể mơ hồ
        if payload and (payload.get('export') or payload.get('disambiguation')):
            return
        key = self._build_cache_key(prompt_text, screen_context=screen_context)
        self.env['ai.response.cache'].sudo().create({
            'cache_key': key,
            'reply': reply,
            'payload_json': json.dumps(payload or {}, ensure_ascii=False),
        })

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
    def mask_cccd(self, cccd):
        c = re.sub(r'\D', '', str(cccd or ''))
        if len(c) == 12:
            return c[:6] + '******'
        return '***' if c else ''

    @api.model
    def mask_free_text_pii(self, text):
        """Che dữ liệu cá nhân (Email, SĐT VN, CCCD 12 số) trong văn bản tự do trước khi gửi LLM ngoài."""
        if not text:
            return ''
        out = str(text)
        out = re.sub(
            r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
            lambda m: self.mask_email(m.group(0)),
            out,
        )
        out = re.sub(
            r'(?<!\d)(0\d{11})(?!\d)',
            lambda m: self.mask_cccd(m.group(1)),
            out,
        )
        out = re.sub(
            r'(?<!\d)((?:\+84|0)[35789]\d{8})(?!\d)',
            lambda m: self.mask_phone(m.group(1)),
            out,
        )
        return out

    @api.model
    def redact_record_dict(self, data_dict, force_mask_pii=False):
        policy = self.env['ai.security.policy'].get_active_policy()
        is_admin = (not force_mask_pii) and self.env.user.has_group('base.group_system')
        clean = {}
        for k, v in (data_dict or {}).items():
            if any(sk in k.lower() for sk in SECRET_KEYS):
                continue
            if not is_admin and policy.mask_pii_for_user:
                if k in ('so_dien_thoai', 'phone', 'contact_info') and v:
                    v = self.mask_email(str(v)) if '@' in str(v) else self.mask_phone(str(v))
                elif k == 'email' and v:
                    v = self.mask_email(str(v))
                elif k == 'ma_dinh_danh' and v:
                    v = self.mask_cccd(str(v))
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
            self.log_event(operation, model_name=model_name, record_ids=records.ids, summary='User thường cố sửa/xóa qua AI', status='blocked')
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
                self.log_event('security', model_name=model_name, record_ids=records.ids, summary=f'Admin sai mật khẩu ({fails}/3)', status='blocked')
                raise AccessError(f'Mật khẩu Admin không chính xác ({fails}/3 lần).')

        system_readonly = {'id', 'create_uid', 'create_date', 'write_uid', 'write_date', 'display_name', '__last_update'}
        export_fields = [
            f_name for f_name, f_obj in records._fields.items()
            if f_obj.store
            and f_name not in system_readonly
            and not (f_obj.compute and not f_obj.inverse)
            and f_obj.type not in ('binary', 'one2many', 'many2many')
            and not any(sk in f_name.lower() for sk in SECRET_KEYS)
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
        self.log_event(operation, model_name=model_name, record_ids=records.ids, summary=f'Admin xác thực mật khẩu & tạo Backup #{backup.id}', status='ok')
        return backup
