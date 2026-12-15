import json
import uuid
from datetime import timedelta
from odoo import models, fields, api


class AiChatSession(models.Model):
    _name = 'ai.chat.session'
    _description = 'Phiên trò chuyện AI'
    _order = 'write_date desc, id desc'

    name = fields.Char(string='Tiêu đề', default='Cuộc trò chuyện mới', required=True)
    user_id = fields.Many2one('res.users', string='Người dùng', default=lambda self: self.env.user, required=True)
    message_ids = fields.One2many('ai.chat.message', 'session_id', string='Tin nhắn')


class AiChatMessage(models.Model):
    _name = 'ai.chat.message'
    _description = 'Tin nhắn Chatbot AI'
    _order = 'id asc'

    session_id = fields.Many2one('ai.chat.session', string='Phiên chat', required=True, ondelete='cascade')
    role = fields.Selection([
        ('user', 'Người dùng'),
        ('assistant', 'Trợ lý AI'),
    ], string='Vai trò', required=True)
    content = fields.Text(string='Nội dung')
    image_data = fields.Binary(string='Ảnh đính kèm', attachment=False)
    image_filename = fields.Char(string='Tên file ảnh')
    structured_json = fields.Text(string='Dữ liệu có cấu trúc (JSON)')

    def to_frontend_dict(self):
        self.ensure_one()
        payload = {}
        if self.structured_json:
            try:
                payload = json.loads(self.structured_json)
            except Exception:
                payload = {}
        img_url = False
        if self.image_data:
            b64 = self.image_data.decode('utf-8') if isinstance(self.image_data, bytes) else self.image_data
            ext = 'png'
            if self.image_filename and '.' in self.image_filename:
                ext = self.image_filename.rsplit('.', 1)[-1].lower()
                if ext == 'jpg':
                    ext = 'jpeg'
            img_url = f'data:image/{ext};base64,{b64}'
        return {
            'id': self.id,
            'role': self.role,
            'content': self.content or '',
            'image_url': img_url,
            'image_filename': self.image_filename or '',
            'payload': payload,
            'create_date': fields.Datetime.to_string(self.create_date) if self.create_date else '',
        }


class AiExportCache(models.Model):
    _name = 'ai.export.cache'
    _description = 'Bộ nhớ đệm xuất Excel/CSV từ AI'
    _order = 'id desc'

    token = fields.Char(string='Token', default=lambda self: uuid.uuid4().hex, required=True, index=True)
    title = fields.Char(string='Tên báo cáo', default='bao_cao_ai')
    columns_json = fields.Text(string='Danh sách cột', required=True)
    rows_json = fields.Text(string='Dữ liệu dòng', required=True)
    row_count = fields.Integer(string='Số dòng')

    @api.model
    def create_export(self, title, columns, rows):
        # Dọn các cache cũ quá 2 giờ
        cutoff = fields.Datetime.now() - timedelta(hours=2)
        self.sudo().search([('create_date', '<', cutoff)]).unlink()
        rec = self.create({
            'title': title,
            'columns_json': json.dumps(columns, ensure_ascii=False),
            'rows_json': json.dumps(rows, ensure_ascii=False),
            'row_count': len(rows),
        })
        return {
            'token': rec.token,
            'title': rec.title,
            'row_count': rec.row_count,
        }
