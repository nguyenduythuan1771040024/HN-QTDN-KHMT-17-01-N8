from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    ai_assistant_base_url = fields.Char(
        string='LLM Base URL (OpenAI-compatible)',
        config_parameter='ai_assistant.base_url',
        default='https://api.openai.com/v1',
        help='Endpoint API chuẩn OpenAI (ví dụ: https://api.openai.com/v1 hoặc OpenRouter / Groq / Ollama).',
    )
    ai_assistant_api_key = fields.Char(
        string='LLM API Key',
        config_parameter='ai_assistant.api_key',
        help='Khóa bí mật API. Nếu để trống, Trợ lý AI sẽ tự động dùng Local ERP ORM Engine (0 chi phí).',
    )
    ai_assistant_model_name = fields.Char(
        string='Tên Model LLM',
        config_parameter='ai_assistant.model_name',
        default='gpt-4o-mini',
        help='Tên model hỗ trợ tool calling / vision (ví dụ: gpt-4o-mini, gemini-2.5-flash...).',
    )
