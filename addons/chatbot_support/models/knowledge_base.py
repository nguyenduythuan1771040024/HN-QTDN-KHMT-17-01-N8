# -*- coding: utf-8 -*-
import base64
import html
import io
import json
import logging
import re
from html.parser import HTMLParser
from odoo import models, fields, api
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


def _read_pdf_pages(pdf_bytes):
    """Extract text from PDF supporting both pypdf (Python 3.13+) and PyPDF2."""
    PdfReader = None
    try:
        from pypdf import PdfReader as _PdfReader
        PdfReader = _PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader as _PdfReader
            PdfReader = _PdfReader
        except ImportError:
            raise ValidationError("Cần cài đặt thư viện pypdf hoặc PyPDF2 để import PDF.")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages_text = []
    for page in reader.pages:
        text = page.extract_text() or ''
        if text.strip():
            pages_text.append(text)
    return len(reader.pages), "\n\n".join(pages_text)


class ChatbotKnowledgeBase(models.Model):
    _name = 'chatbot.knowledge.base'
    _description = 'Knowledge Base cho Chatbot'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, create_date desc, id desc'

    name = fields.Char(string='Tiêu đề', required=True, tracking=True)
    content = fields.Html(string='Nội dung', tracking=True, help='Nội dung sẽ được tự động điền khi import PDF')
    content_plain = fields.Text(string='Nội dung (Plain Text)', compute='_compute_content_plain', store=True)

    category = fields.Selection([
        ('faq', 'FAQ - Câu hỏi thường gặp'),
        ('product', 'Thông tin sản phẩm'),
        ('policy', 'Chính sách & Quy định'),
        ('guide', 'Hướng dẫn sử dụng'),
        ('other', 'Khác'),
    ], string='Danh mục', default='faq', required=True, tracking=True)

    keywords = fields.Char(string='Từ khóa', help='Các từ khóa cách nhau bởi dấu phẩy')
    priority = fields.Selection([
        ('0', 'Thấp'),
        ('1', 'Trung bình'),
        ('2', 'Cao'),
        ('3', 'Rất cao'),
    ], string='Độ ưu tiên', default='1')

    active = fields.Boolean(string='Kích hoạt', default=True)

    embedding_vector = fields.Text(string='Vector Embedding', readonly=True)
    embedding_model = fields.Char(string='Embedding Model', readonly=True, default='models/gemini-embedding-001')

    source_type = fields.Selection([
        ('manual', 'Nhập thủ công'),
        ('product', 'Từ sản phẩm'),
        ('order', 'Từ đơn hàng'),
        ('import', 'Import file'),
    ], string='Nguồn', default='manual')

    product_id = fields.Many2one('khach_hang.product', string='Sản phẩm liên quan', ondelete='cascade')

    pdf_file = fields.Binary(string='File PDF', attachment=True, help='Upload file PDF để tự động trích xuất nội dung')
    pdf_filename = fields.Char(string='Tên file PDF')

    usage_count = fields.Integer(string='Số lần sử dụng', default=0, readonly=True)
    last_used = fields.Datetime(string='Lần dùng cuối', readonly=True)

    @api.depends('content')
    def _compute_content_plain(self):
        class MLStripper(HTMLParser):
            def __init__(self):
                super().__init__()
                self.reset()
                self.strict = False
                self.convert_charrefs = True
                self.text = []

            def handle_data(self, d):
                self.text.append(d)

            def get_data(self):
                return ''.join(self.text)

        for record in self:
            if record.content:
                s = MLStripper()
                s.feed(record.content)
                record.content_plain = s.get_data()
            else:
                record.content_plain = ''

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get('install_mode'):
            records._generate_embedding_silent()
        return records

    def write(self, vals):
        result = super().write(vals)
        if ('content' in vals or 'content_plain' in vals) and not self.env.context.get('install_mode'):
            self._generate_embedding_silent()
        return result

    def _generate_embedding_silent(self):
        try:
            config = self.env['chatbot.config'].sudo().get_active_config()
        except Exception:
            return
        if not config.gemini_api_key:
            return
        for record in self:
            if not record.content_plain:
                continue
            vector = config.generate_embedding(record.content_plain)
            if vector:
                record.sudo().write({
                    'embedding_vector': json.dumps(vector),
                    'embedding_model': config.embedding_model,
                })

    def action_generate_embedding(self):
        self.ensure_one()
        self._generate_embedding_silent()
        success = bool(self.embedding_vector)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Thành công' if success else 'Thất bại',
                'message': 'Đã tạo embedding cho tài liệu này' if success
                else 'Không tạo được embedding — kiểm tra Gemini API Key trong cấu hình Chatbot',
                'type': 'success' if success else 'danger',
            },
        }

    def increment_usage(self):
        self.ensure_one()
        self.sudo().write({
            'usage_count': self.usage_count + 1,
            'last_used': fields.Datetime.now(),
        })

    def action_import_pdf(self):
        self.ensure_one()
        if not self.pdf_file:
            raise ValidationError("Vui lòng upload file PDF trước!")
        try:
            pdf_data = base64.b64decode(self.pdf_file)
            page_count, full_text = _read_pdf_pages(pdf_data)
            if not full_text.strip():
                raise ValidationError("Không thể trích xuất text từ PDF. File có thể là ảnh scan.")

            paragraphs = re.split(r'\n\n+', full_text)
            chunks, current_chunk, current_length = [], [], 0
            max_chunk_words = 500
            for para in paragraphs:
                para = para.strip()
                if not para:
                    continue
                words = len(para.split())
                if current_length + words > max_chunk_words and current_chunk:
                    chunks.append('\n\n'.join(current_chunk))
                    current_chunk = [para]
                    current_length = words
                else:
                    current_chunk.append(para)
                    current_length += words
            if current_chunk:
                chunks.append('\n\n'.join(current_chunk))

            if len(chunks) == 1:
                self.write({
                    'content': f'<pre>{html.escape(chunks[0])}</pre>',
                    'source_type': 'import',
                })
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Thành công!',
                        'message': f'Đã import {page_count} trang từ PDF: {self.pdf_filename}',
                        'type': 'success',
                    },
                }

            base_name = self.name or (self.pdf_filename or 'Tài liệu').replace('.pdf', '')
            self.write({
                'name': f'{base_name} (Phần 1/{len(chunks)})',
                'content': f'<pre>{html.escape(chunks[0])}</pre>',
                'source_type': 'import',
            })
            create_vals = [{
                'name': f'{base_name} (Phần {i}/{len(chunks)})',
                'content': f'<pre>{html.escape(chunk)}</pre>',
                'category': self.category,
                'priority': self.priority,
                'keywords': self.keywords,
                'source_type': 'import',
                'pdf_filename': self.pdf_filename,
            } for i, chunk in enumerate(chunks[1:], 2)]
            if create_vals:
                self.create(create_vals)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Thành công!',
                    'message': f'Đã import {page_count} trang và tạo {len(chunks)} chunks từ PDF: {self.pdf_filename}',
                    'type': 'success',
                },
            }
        except ValidationError:
            raise
        except Exception as e:
            raise ValidationError(f"Lỗi khi import PDF: {e}")
