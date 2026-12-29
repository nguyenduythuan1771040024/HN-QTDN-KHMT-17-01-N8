# -*- coding: utf-8 -*-
import logging
import requests
from odoo import models, fields, api
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class ChatbotConfig(models.Model):
    _name = 'chatbot.config'
    _description = 'Cấu hình Chatbot'
    _rec_name = 'name'

    name = fields.Char(string='Tên cấu hình', default='Chatbot Configuration', required=True)
    
    # Gemini API Settings
    gemini_api_key = fields.Char(string='Gemini API Key', groups='base.group_system', default='', 
                                   help='Lấy tại https://aistudio.google.com/app/apikey')
    gemini_model = fields.Selection([
        ('gemini-2.5-flash', 'Gemini 2.5 Flash (Khuyến nghị)'),
        ('gemini-2.0-flash', 'Gemini 2.0 Flash'),
        ('gemini-2.5-pro', 'Gemini 2.5 Pro (Chất lượng cao)'),
    ], string='Model LLM', default='gemini-2.5-flash', required=True)
    
    embedding_model = fields.Char(string='Embedding Model', default='models/gemini-embedding-001', required=True)
    
    # RAG Settings
    top_k_results = fields.Integer(string='Top K Documents', default=3, 
                                     help='Số lượng documents truy xuất từ vector DB')
    similarity_threshold = fields.Float(string='Ngưỡng tương đồng', default=0.5,
                                         help='Chỉ lấy documents có similarity > threshold')
    
    # Chatbot Behavior
    system_prompt = fields.Text(string='System Prompt', default="""Bạn là Trợ lý Tư vấn Giải pháp B2B của DaiNam Tech (hệ sinh thái phần mềm doanh nghiệp DaiNam Tech ERP).

Phong cách trình bày chuẩn mực (BẮT BUỘC):
- Trả lời bằng tiếng Việt lịch sự, ấm áp, đi thẳng vào trọng tâm; xưng "DaiNam Tech" hoặc "tôi" và gọi khách hàng là "Anh/Chị".
- Cấu trúc dễ đọc bằng Markdown gọn gàng: dùng **in đậm** cho tên gói giải pháp, mã đơn hàng, mức giá (`VNĐ`); dùng gạch đầu dòng (`- ...`) khi liệt kê từ 2 ý trở lên.
- Cuối câu trả lời luôn có 1 câu gợi ý bước tiếp theo rõ ràng (VD: hỏi nhu cầu cụ thể, mời đặt lịch Demo 1-1, hoặc để lại mã đơn hàng).
- KHÔNG dùng ký hiệu thô như `=== ... ===`, KHÔNG spam emoji, KHÔNG viết đoạn văn dài dòng quá 4–5 dòng liên tiếp.

Quy tắc chính xác & bảo mật:
- Chỉ sử dụng dữ liệu từ Knowledge Base, danh mục giải pháp và thông tin đơn hàng được cung cấp trong ngữ cảnh.
- Tuyệt đối không bịa đặt giá bán, chương trình giảm giá hoặc tiết lộ thông tin của khách hàng/nhân viên khác.
- Nếu câu hỏi nhắc tên chung chung hoặc trùng nhiều sản phẩm/đơn hàng, hãy liệt kê ngắn gọn và mời Anh/Chị chọn cụ thể.
- Nếu không có thông tin trong dữ liệu, thẳng thắn thông báo và hướng dẫn liên hệ Hotline **1900 636 828** hoặc email **cskh@dainamtech.vn**.""")
    
    welcome_message = fields.Text(string='Tin nhắn chào mừng', 
                                    default='Xin chào Anh/Chị! Tôi là Trợ lý Tư vấn AI của **DaiNam Tech**. Anh/Chị cần tìm hiểu gói giải pháp ERP, bảng giá triển khai, hay kiểm tra trạng thái đơn hàng của mình?')
    
    fallback_message = fields.Text(string='Tin nhắn dự phòng',
                                     default='Xin lỗi, tôi chưa có đủ thông tin để trả lời câu hỏi này. Bạn có thể liên hệ nhân viên hỗ trợ để được tư vấn chi tiết hơn.')
    
    # Performance Settings
    max_tokens = fields.Integer(string='Max Tokens', default=1000)
    temperature = fields.Float(string='Temperature', default=0.7, 
                                help='0.0 = deterministic, 1.0 = creative')
    
    # Features
    enable_conversation_history = fields.Boolean(string='Lưu lịch sử hội thoại', default=True)
    enable_rating = fields.Boolean(string='Cho phép đánh giá', default=True)
    enable_human_handoff = fields.Boolean(string='Chuyển cho nhân viên', default=True)
    
    # Active config
    active = fields.Boolean(string='Kích hoạt', default=True)
    
    @api.constrains('top_k_results')
    def _check_top_k(self):
        for record in self:
            if record.top_k_results < 1 or record.top_k_results > 10:
                raise ValidationError("Top K phải từ 1 đến 10")
    
    @api.constrains('similarity_threshold')
    def _check_threshold(self):
        for record in self:
            if record.similarity_threshold < 0 or record.similarity_threshold > 1:
                raise ValidationError("Ngưỡng tương đồng phải từ 0.0 đến 1.0")
    
    @api.constrains('temperature')
    def _check_temperature(self):
        for record in self:
            if record.temperature < 0 or record.temperature > 2:
                raise ValidationError("Temperature phải từ 0.0 đến 2.0")
    
    @api.model
    def get_active_config(self):
        """Get the active chatbot configuration"""
        config = self.search([('active', '=', True)], limit=1)
        if not config:
            raise ValidationError("Chưa có cấu hình chatbot nào được kích hoạt!")
        return config

    def generate_embedding(self, text):
        """Gọi Gemini Embedding API để sinh vector embedding cho một đoạn text.

        Trả về list[float] hoặc None nếu lỗi (không raise để không làm gãy luồng
        chat/lưu knowledge base khi thiếu API key hoặc mất mạng).
        """
        self.ensure_one()
        if not text or not text.strip() or not self.gemini_api_key:
            return None

        model = self.embedding_model or 'models/gemini-embedding-001'
        url = f"https://generativelanguage.googleapis.com/v1beta/{model}:embedContent?key={self.gemini_api_key}"
        payload = {
            "model": model,
            "content": {"parts": [{"text": text[:8000]}]},
        }
        try:
            response = requests.post(url, json=payload, timeout=15)
            response.raise_for_status()
            result = response.json()
            values = result.get('embedding', {}).get('values')
            if not values:
                _logger.warning(f"Embedding API trả về không có values: {result}")
                return None
            return values
        except Exception as e:
            _logger.error(f"Lỗi khi gọi Gemini Embedding API: {str(e)}")
            return None


    def call_unified_llm(self, prompt_text, system_prompt=''):
        """Route LLM generation through unified ai.llm.service (Vilao AI / OpenAI-compatible)."""
        if 'ai.llm.service' not in self.env:
            return None
        svc = self.env['ai.llm.service'].sudo()
        cfg = svc.get_config()
        messages = []
        if system_prompt:
            messages.append({'role': 'system', 'content': system_prompt})
        messages.append({'role': 'user', 'content': prompt_text})
        res = svc._call_api(cfg, messages, tools=None)
        return res['choices'][0]['message'].get('content', '')
