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

    def _analyze_sentiment_local(self, text):
        """[AI-06] Bộ phân tích cảm xúc tiếng Việt Hybrid (chạy 100% Offline không cần API Key)."""
        raw = (text or '').strip()
        if not raw:
            return {'label': 'neutral', 'score': 0.0, 'reason': 'Không có nội dung văn bản.'}
        low = raw.lower()
        neg_phrases = (
            'không tốt', 'chưa tốt', 'không hài lòng', 'chưa hài lòng', 'không ổn', 'chưa ổn',
            'không hỗ trợ', 'chậm quá', 'quá chậm', 'rất tệ', 'quá tệ', 'hoàn tiền', 'hủy hợp đồng',
            'bị lỗi', 'gặp lỗi', 'treo máy', 'thất vọng', 'khiếu nại', 'bực mình', 'mất dữ liệu',
            'sai sót', 'khó dùng', 'quá lâu', 'kém chất lượng', 'không nhận được',
        )
        neg_words = ('lỗi', 'chậm', 'tệ', 'hỏng', 'treo', 'kém', 'bực', 'phiền', 'khó chịu', 'chán')
        pos_phrases = (
            'rất tốt', 'tuyệt vời', 'rất hài lòng', 'hài lòng', 'chuyên nghiệp', 'nhanh chóng',
            'nhiệt tình', 'dễ sử dụng', 'dễ dùng', 'ổn định', 'xuất sắc', 'rất đẹp', 'cảm ơn',
            'hữu ích', 'đáng tiền', 'ưng ý', 'hỗ trợ tốt',
        )
        pos_words = ('tốt', 'nhanh', 'đẹp', 'tiện', 'mượt', 'ổn')

        neg_hits = [p for p in neg_phrases if p in low]
        pos_hits = [p for p in pos_phrases if p in low]
        # Nếu có cụm phủ định ("không tốt", "chưa hài lòng"), tránh cộng điểm dương cho từ con bên trong
        masked = low
        for nh in neg_hits:
            masked = masked.replace(nh, ' ')
        for nw in neg_words:
            if nw in masked and nw not in neg_hits:
                neg_hits.append(nw)
        for pw in pos_words:
            if pw in masked and not any(pw in ph for ph in pos_hits):
                pos_hits.append(pw)

        pos_score = len(pos_hits) * 0.45
        neg_score = len(neg_hits) * 0.55
        net = max(-1.0, min(1.0, round(pos_score - neg_score, 2)))
        if net <= -0.25:
            return {
                'label': 'negative',
                'score': net,
                'reason': f'Phát hiện tín hiệu tiêu cực/phản ánh: {", ".join(neg_hits[:3])}.',
            }
        if net >= 0.25:
            return {
                'label': 'positive',
                'score': net,
                'reason': f'Phát hiện tín hiệu tích cực/hài lòng: {", ".join(pos_hits[:3])}.',
            }
        return {
            'label': 'neutral',
            'score': net,
            'reason': 'Nội dung mang tính hỏi thông tin hoặc trung lập.',
        }

    def _analyze_sentiment(self, text):
        """[F4 / AI-06] Phân tích cảm xúc Hybrid: ưu tiên LLM khi có Key, tự động fallback bộ tiếng Việt Offline."""
        if not text or not text.strip():
            return None
        if self.env.context.get('install_mode') or self.env.context.get('skip_sentiment_analysis'):
            return None

        config = self.env['chatbot.config'].sudo().search([('active', '=', True)], limit=1) if 'chatbot.config' in self.env else False
        if config and config.gemini_api_key:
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
                _logger.warning("[F4] Gemini sentiment lỗi, chuyển sang Hybrid Offline: %s", e)

        return self._analyze_sentiment_local(text)

    def action_reanalyze_sentiment(self):
        for rec in self:
            if rec.question:
                rec._apply_sentiment(rec.question)
        return True

    def action_ai_draft_reply(self):
        """[AI-06] Soạn nháp câu trả lời khách hàng (kết hợp đơn hàng gần nhất & tri thức KB, không tự gửi email trước khi duyệt)."""
        for rec in self:
            cust_name = rec.customer_id.name if rec.customer_id else 'Quý khách'
            last_order = self.env['khach_hang.order'].sudo().search(
                [('customer_id', '=', rec.customer_id.id), ('state', '!=', 'cancel')],
                order='id desc',
                limit=1,
            ) if rec.customer_id else False
            order_hint = f' (liên quan đơn hàng {last_order.name})' if last_order else ''

            kb_snippet = ''
            if 'chatbot.knowledge.base' in self.env and rec.question:
                try:
                    kb_docs = self.env['chatbot.knowledge.base'].sudo().search_relevant_docs(rec.question, top_k=1)
                    if kb_docs:
                        kb_snippet = (kb_docs[0].content or '').strip()[:260]
                except Exception:
                    kb_snippet = ''

            if not rec.sentiment and rec.question:
                rec._apply_sentiment(rec.question)

            draft = ''
            if 'ai.llm.service' in self.env and 'ai.security.guard' in self.env:
                try:
                    guard = self.env['ai.security.guard']
                    llm = self.env['ai.llm.service']
                    cfg = llm.get_config()
                    if cfg.get('api_key') and not guard.check_monthly_token_budget().get('over_budget'):
                        safe_q = guard.mask_free_text_pii(rec.question or '')
                        res = llm._call_api(cfg, [
                            {
                                'role': 'system',
                                'content': (
                                    'Bạn là chuyên viên CSKH cao cấp của DaiNam Tech ERP. '
                                    'Soạn 1 thư phản hồi chuyên nghiệp bằng tiếng Việt văn bản thuần (KHÔNG dùng Markdown `**`/`###`, KHÔNG dùng emoji) để gửi trực tiếp qua email cho khách hàng:\n'
                                    '1) Lời chào lịch sự ("Kính chào ...")\n'
                                    '2) Ghi nhận cụ thể phản hồi (nếu tiêu cực: xin lỗi chân thành & nêu phương án xử lý rõ ràng; nếu tích cực: cảm ơn trân trọng)\n'
                                    '3) Cam kết thời gian hỗ trợ tiếp theo & lời kết "Trân trọng,\nĐội ngũ CSKH DaiNam Tech".\n'
                                    'Độ dài tối đa 4–6 câu súc tích, không bịa đặt chính sách ngoài tri thức KB.'
                                ),
                            },
                            {
                                'role': 'user',
                                'content': f'Khách: {cust_name}{order_hint}. Cảm xúc: {rec.sentiment or "neutral"}. Phản hồi: "{safe_q}". Tri thức KB: "{kb_snippet}"',
                            },
                        ])
                        draft = (res['choices'][0]['message'].get('content') or '').strip()
                except Exception:
                    draft = ''

            if not draft:
                if rec.sentiment == 'negative':
                    draft = (
                        f'Kính chào {cust_name},\n\n'
                        f'DaiNam Tech chân thành xin lỗi về sự bất tiện mà Anh/Chị đang gặp phải{order_hint}. '
                        f'Đội ngũ kỹ thuật & CSKH đã tiếp nhận phản ánh và ưu tiên kiểm tra khắc phục ngay trong hôm nay.\n'
                        + (f'Thông tin hỗ trợ nhanh: {kb_snippet}\n' if kb_snippet else '')
                        + 'Chuyên viên phụ trách sẽ liên hệ trực tiếp để xác nhận kết quả xử lý với Anh/Chị. Trân trọng!'
                    )
                elif rec.sentiment == 'positive':
                    draft = (
                        f'Kính chào {cust_name},\n\n'
                        f'DaiNam Tech rất cảm ơn Anh/Chị đã tin tưởng và gửi đánh giá tích cực{order_hint}! '
                        f'Đây là động lực lớn để đội ngũ tiếp tục hoàn thiện giải pháp ERP.\n'
                        f'Nếu doanh nghiệp cần hỗ trợ mở rộng thêm tính năng mới, Anh/Chị vui lòng liên hệ bất cứ lúc nào. Trân trọng!'
                    )
                else:
                    draft = (
                        f'Kính chào {cust_name},\n\n'
                        f'Cảm ơn Anh/Chị đã liên hệ với bộ phận CSKH DaiNam Tech{order_hint}.\n'
                        + (f'Về câu hỏi của Anh/Chị, chúng tôi xin gửi thông tin tham khảo: {kb_snippet}\n' if kb_snippet else 'Chúng tôi đã tiếp nhận yêu cầu và đang kiểm tra chi tiết để phản hồi chính xác nhất.\n')
                        + 'Nếu cần trao đổi trực tiếp, Anh/Chị có thể phản hồi ngay tại đây hoặc gọi Hotline hỗ trợ. Trân trọng!'
                    )

            rec.with_context(skip_sentiment_analysis=True, skip_feedback_email=True).write({
                'answer': draft,
                'supporter': rec.supporter.id or self.env.user.id,
            })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'AI đã soạn nháp câu trả lời',
                'message': 'Vui lòng rà soát nội dung ở ô Câu Trả Lời trước khi lưu gửi cho khách hàng.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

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
        if vals.get('answer') and not self.env.context.get('install_mode') and not self.env.context.get('skip_feedback_email'):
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
