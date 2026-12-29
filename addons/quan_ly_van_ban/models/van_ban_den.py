import base64
import io
import re
from datetime import date, timedelta
from markupsafe import Markup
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

    # [AI-09] Trích xuất & Tóm tắt tự động văn bản PDF/Text + Đề xuất người xử lý
    ai_summary = fields.Text(string="Tóm tắt tự động (AI)")
    ai_suggested_handler_id = fields.Many2one('nhan_vien', string="Người xử lý AI đề xuất")
    ai_extract_note = fields.Char(string="Ghi chú trích xuất AI", readonly=True)

    def action_dang_xu_ly(self):
        self.write({'trang_thai': 'dang_xu_ly'})

    def action_hoan_thanh(self):
        self.write({'trang_thai': 'hoan_thanh'})

    def action_luu_tru(self):
        self.write({'trang_thai': 'luu_tru'})

    def _extract_raw_attachment_bytes(self):
        self.ensure_one()
        if not self.file_dinh_kem:
            return b''
        val = self.file_dinh_kem
        if hasattr(val, 'content') and val.content is not None:
            return val.content
        if isinstance(val, (bytes, bytearray)):
            try:
                return base64.b64decode(val)
            except Exception:
                return bytes(val)
        return base64.b64decode(str(val))

    def _suggest_handler_from_text(self, text_hint):
        if 'task.management.task' in self.env:
            nv, _sc, reason = self.env['task.management.task'].suggest_best_assignee(
                task_title=self.ten_van_ban or '',
                description=text_hint or '',
            )
            return nv, reason
        nv = self.env['nhan_vien'].sudo().search([('trang_thai_lam_viec', '=', 'dang_lam')], limit=1)
        return nv, (f'Đề xuất {nv.ho_va_ten}' if nv else '')

    def action_ai_extract_attachment(self):
        """[AI-09] Đọc tệp PDF (PyPDF2) hoặc văn bản đính kèm, trích xuất số hiệu/nơi gửi/tóm tắt & đề xuất người xử lý."""
        self.ensure_one()
        raw = self._extract_raw_attachment_bytes()
        extracted_text = ''
        source_mode = 'metadata'

        if raw:
            fname = (self.ten_file or '').lower()
            if raw.startswith(b'%PDF') or fname.endswith('.pdf'):
                try:
                    import PyPDF2
                    reader = PyPDF2.PdfReader(io.BytesIO(raw))
                    pages_txt = []
                    for page in reader.pages[:10]:
                        pages_txt.append(page.extract_text() or '')
                    extracted_text = '\n'.join(pages_txt).strip()
                    source_mode = f'PDF ({len(reader.pages)} trang)'
                except Exception as e:
                    source_mode = f'PDF lỗi đọc ({str(e)[:60]})'
            elif raw.startswith(b'\x89PNG') or raw.startswith(b'\xff\xd8\xff'):
                source_mode = 'Ảnh (PNG/JPEG)'
                if 'ai.llm.service' in self.env:
                    cfg = self.env['ai.llm.service'].get_config()
                    if not cfg.get('api_key'):
                        self.write({
                            'ai_extract_note': 'Tệp là ảnh scan — vui lòng nhập Vision API Key trong Cài đặt → Trợ lý AI & OCR để OCR tự động hoặc tải tệp PDF có lớp văn bản.',
                        })
                        return {
                            'type': 'ir.actions.client',
                            'tag': 'display_notification',
                            'params': {
                                'title': 'Cần Vision API Key cho ảnh scan',
                                'message': 'Hệ thống đã nhận diện tệp ảnh; hãy cấu hình API Key LLM để OCR ảnh hoặc tải tệp PDF văn bản.',
                                'type': 'warning',
                                'sticky': False,
                            },
                        }
            else:
                try:
                    extracted_text = raw.decode('utf-8', errors='ignore').strip()
                    source_mode = 'Tệp văn bản UTF-8'
                except Exception:
                    extracted_text = ''

        basis_text = extracted_text or f'{self.ten_van_ban or ""}\n{self.trich_yeu or ""}'.strip()
        vals = {}

        # Trích xuất Regex thông minh: Số hiệu & Nơi gửi
        if extracted_text:
            m_so = re.search(r'(?:Số|So\s*hieu|Số\s*hiệu)\s*[:.]?\s*([0-9A-Za-z][0-9A-Za-z/_.-]{2,30})', extracted_text, re.IGNORECASE)
            if m_so and (not self.so_hieu_van_ban or self.so_hieu_van_ban.upper() in ('NEW', 'TBD', 'DRAFT')):
                vals['so_hieu_van_ban'] = m_so.group(1).strip()
            m_org = re.search(
                r'(?:Đơn vị gửi|Don vi gui|Nơi gửi|Noi gui|Cơ quan ban hành|Co quan ban hanh|Công ty|Cong ty)\s*[:.]?\s*([^\n]{4,90})',
                extracted_text,
                re.IGNORECASE,
            )
            if m_org and not self.noi_gui_den:
                vals['noi_gui_den'] = m_org.group(1).strip()

        # Tóm tắt 3 câu / dòng có nghĩa đầu tiên (hoặc nâng cấp bằng LLM + DLP nếu có API Key)
        lines = [ln.strip() for ln in basis_text.splitlines() if len(ln.strip()) >= 8]
        summary = ' • '.join(lines[:3])[:500] if lines else (self.ten_van_ban or '')
        if extracted_text and 'ai.llm.service' in self.env and 'ai.security.guard' in self.env:
            try:
                guard = self.env['ai.security.guard']
                llm = self.env['ai.llm.service']
                cfg = llm.get_config()
                if cfg.get('api_key') and not guard.check_monthly_token_budget().get('over_budget'):
                    safe_txt = guard.mask_free_text_pii(extracted_text[:2000])
                    res = llm._call_api(cfg, [
                        {
                            'role': 'system',
                            'content': (
                                'Bạn là thư ký tổng hợp văn bản hành chính của DaiNam Tech ERP. '
                                'Tóm tắt chính xác nội dung văn bản thành đúng 3 dòng ngắn gọn (tiếng Việt chuẩn hành chính, không dùng ký tự Markdown cầu kỳ hay emoji):\n'
                                '- Mục đích: ...\n'
                                '- Yêu cầu chính: ...\n'
                                '- Thời hạn / Lưu ý: ...'
                            ),
                        },
                        {'role': 'user', 'content': safe_txt},
                    ])
                    ai_s = (res['choices'][0]['message'].get('content') or '').strip()
                    if ai_s:
                        summary = ai_s[:800]
            except Exception:
                pass

        nv, handler_reason = self._suggest_handler_from_text(basis_text)
        vals['ai_summary'] = summary
        if not self.trich_yeu and summary:
            vals['trich_yeu'] = summary
        if nv:
            vals['ai_suggested_handler_id'] = nv.id
            if not self.nguoi_xu_ly_id:
                vals['nguoi_xu_ly_id'] = nv.id
        vals['ai_extract_note'] = f'Đã phân tích từ {source_mode}. {handler_reason}'
        self.write(vals)
        self.message_post(body=Markup('<b>AI Trích xuất văn bản (%s):</b> %s') % (source_mode, summary[:300]))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'AI đã trích xuất & tóm tắt văn bản',
                'message': vals['ai_extract_note'],
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_create_handling_task(self):
        """[AI-09] 1-click tạo Công việc xử lý văn bản giao đúng nhân sự AI đề xuất."""
        self.ensure_one()
        if 'task.management.task' not in self.env:
            return False
        handler = self.nguoi_xu_ly_id or self.ai_suggested_handler_id
        if not handler:
            handler, _ = self._suggest_handler_from_text(self.ai_summary or self.trich_yeu or self.ten_van_ban)
        today = date.today()
        task = self.env['task.management.task'].create({
            'name': f'Xử lý văn bản [{self.so_hieu_van_ban}]: {self.ten_van_ban}',
            'description': (
                f'<p><b>Số đến:</b> {self.so_van_ban_den} | <b>Số hiệu:</b> {self.so_hieu_van_ban}</p>'
                f'<p><b>Nơi gửi:</b> {self.noi_gui_den or "Chưa rõ"}</p>'
                f'<p><b>Tóm tắt AI / Trích yếu:</b> {self.ai_summary or self.trich_yeu or ""}</p>'
            ),
            'nhan_vien_id': handler.id if handler else False,
            'start_date': today,
            'deadline': today + timedelta(days=3),
            'priority': '2',
            'state': 'todo',
        })
        if self.trang_thai == 'moi':
            self.write({'trang_thai': 'dang_xu_ly', 'nguoi_xu_ly_id': handler.id if handler else self.nguoi_xu_ly_id.id})
        return {
            'type': 'ir.actions.act_window',
            'name': 'Công việc xử lý văn bản',
            'res_model': 'task.management.task',
            'view_mode': 'form',
            'res_id': task.id,
            'target': 'current',
        }
