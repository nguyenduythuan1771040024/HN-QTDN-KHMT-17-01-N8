import json
import logging
import requests
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class Feedback(models.Model):
    _name = 'khach_hang.feedback'
    _description = 'Phản Hồi'
    _inherit = ['mail.thread']

    customer_id = fields.Many2one('khach_hang.customer', string='Khách Hàng', required=True)
    question = fields.Text(string='Câu Hỏi', required=True)
    supporter = fields.Many2one('res.users', string='Nhân Viên Hỗ Trợ')
    answer = fields.Text(string='Câu Trả Lời')

    # [F4] Sentiment Analysis fields
    sentiment = fields.Selection([
        ('positive', 'Tích cực'),
        ('neutral', 'Trung lập'),
        ('negative', 'Tiêu cực'),
    ], string='Cảm xúc', readonly=True, tracking=True)

    sentiment_score = fields.Float(
        string='Điểm cảm xúc',
        digits=(4, 2),
        readonly=True,
        help='-1.0 = rất tiêu cực | 0.0 = trung lập | +1.0 = rất tích cực',
    )
    sentiment_reason = fields.Char(
        string='Giải thích AI',
        readonly=True,
        help='Lý do AI đưa ra nhận xét cảm xúc',
    )

    def _analyze_sentiment(self, text):
        """[F4] Gọi Gemini để phân tích cảm xúc của text phản hồi."""
        if not text or not text.strip():
            return None
        if self.env.context.get('install_mode') or self.env.context.get('skip_sentiment_analysis'):
            return None
        if 'chatbot.config' not in self.env:
            return None

        config = self.env['chatbot.config'].sudo().search([('active', '=', True)], limit=1)
        if not config or not config.gemini_api_key:
            return None

        prompt = f"""Phân tích cảm xúc của đoạn văn bản sau đây (ngôn ngữ tiếng Việt):

\"{text[:500]}\"

Trả về JSON chính xác theo đúng định dạng sau (không thêm bất kỳ text nào khác):
{{"label": "positive|neutral|negative", "score": 0.0, "reason": "giải thích ngắn"}}"""

        try:
            model = config.gemini_model or 'gemini-2.0-flash'
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={config.gemini_api_key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": 150, "temperature": 0.1},
            }
            resp = requests.post(url, json=payload, timeout=10)
            resp.raise_for_status()

            ai_text = (
                resp.json()
                .get('candidates', [{}])[0]
                .get('content', {})
                .get('parts', [{}])[0]
                .get('text', '').strip()
            )
            ai_text = ai_text.strip('`').strip()
            if ai_text.startswith('json'):
                ai_text = ai_text[4:].strip()

            result = json.loads(ai_text)
            label = result.get('label', 'neutral')
            if label not in ('positive', 'neutral', 'negative'):
                label = 'neutral'
            score = max(-1.0, min(1.0, float(result.get('score', 0.0))))
            reason = str(result.get('reason', ''))[:200]
            return {'label': label, 'score': score, 'reason': reason}
        except Exception as e:
            _logger.warning("[F4] Sentiment analysis lỗi: %s", e)
            return None

    def _apply_sentiment(self, text_content):
        result = self._analyze_sentiment(text_content)
        if result:
            self.with_context(skip_sentiment_analysis=True).sudo().write({
                'sentiment': result['label'],
                'sentiment_score': result['score'],
                'sentiment_reason': result['reason'],
            })

    @api.model_create_multi
    def create(self, vals_list):
        feedbacks = super().create(vals_list)
        if not self.env.context.get('install_mode') and not self.env.context.get('skip_sentiment_analysis'):
            for fb in feedbacks:
                if fb.question and not fb.sentiment:
                    fb._apply_sentiment(fb.question)
        return feedbacks

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get('skip_sentiment_analysis') and ('question' in vals or 'answer' in vals):
            for rec in self:
                combined = ' '.join(filter(None, [rec.question, rec.answer]))
                rec._apply_sentiment(combined)
        if vals.get('answer') and not self.env.context.get('install_mode'):
            for rec in self:
                if rec.customer_id.email:
                    rec._send_feedback_email()
        return result

    def _send_feedback_email(self):
        template = self.env.ref('customer_management.mail_template_feedback_response', raise_if_not_found=False)
        if not template:
            _logger.warning("Không tìm thấy mail template customer_management.mail_template_feedback_response")
            return
        for rec in self:
            try:
                template.send_mail(rec.id, force_send=False)
            except Exception as e:
                _logger.warning("Không thể gửi email phản hồi cho feedback #%s: %s", rec.id, e)
