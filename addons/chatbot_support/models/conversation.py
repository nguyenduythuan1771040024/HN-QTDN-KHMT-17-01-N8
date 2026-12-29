# -*- coding: utf-8 -*-
from odoo import models, fields, api
import logging
import requests

_logger = logging.getLogger(__name__)

class ChatbotConversation(models.Model):
    _name = 'chatbot.conversation'
    _description = 'Lịch sử hội thoại Chatbot'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string='Tên cuộc hội thoại', compute='_compute_name', store=True)
    
    # User info
    partner_id = fields.Many2one('khach_hang.customer', string='Khách hàng', ondelete='cascade')
    session_id = fields.Char(string='Session ID', required=True, index=True)
    user_ip = fields.Char(string='IP Address')
    user_agent = fields.Char(string='User Agent')
    
    # Conversation metadata
    message_ids = fields.One2many('chatbot.message', 'conversation_id', string='Tin nhắn')
    message_count = fields.Integer(string='Số tin nhắn', compute='_compute_message_count', store=True)
    
    state = fields.Selection([
        ('active', 'Đang hoạt động'),
        ('closed', 'Đã đóng'),
        ('archived', 'Đã lưu trữ')
    ], string='Trạng thái', default='active')
    
    start_time = fields.Datetime(string='Bắt đầu', default=fields.Datetime.now, required=True)
    end_time = fields.Datetime(string='Kết thúc')
    duration = fields.Integer(string='Thời lượng (phút)', compute='_compute_duration', store=True)
    
    # Ratings
    rating = fields.Selection([
        ('1', '⭐ Rất tệ'),
        ('2', '⭐⭐ Tệ'),
        ('3', '⭐⭐⭐ Trung bình'),
        ('4', '⭐⭐⭐⭐ Tốt'),
        ('5', '⭐⭐⭐⭐⭐ Xuất sắc')
    ], string='Đánh giá')
    feedback = fields.Text(string='Phản hồi từ khách hàng')
    
    @api.depends('partner_id', 'create_date')
    def _compute_name(self):
        for record in self:
            dt = record.create_date or record.start_time or fields.Datetime.now()
            dt_str = dt.strftime('%d/%m/%Y %H:%M')
            if record.partner_id:
                record.name = f"Chat với {record.partner_id.name} - {dt_str}"
            else:
                record.name = f"Chat khách vãng lai - {dt_str}"
    
    @api.depends('message_ids')
    def _compute_message_count(self):
        for record in self:
            record.message_count = len(record.message_ids)
    
    @api.depends('start_time', 'end_time')
    def _compute_duration(self):
        for record in self:
            if record.start_time and record.end_time:
                delta = record.end_time - record.start_time
                record.duration = int(delta.total_seconds() / 60)
            else:
                record.duration = 0
    
    def action_close_conversation(self):
        """Close the conversation"""
        self.ensure_one()
        self.write({
            'state': 'closed',
            'end_time': fields.Datetime.now()
        })

    # ── [F9] Cron: phân tích câu trả lời bị đánh giá thấp ──────────────────
    @api.model
    def _cron_analyze_low_rated_responses(self):
        """[F9] Cron hàng ngày: phân tích message bị đánh giá đến →
        Đề xuất tạo Knowledge Base draft để admin review."""
        Message = self.env['chatbot.message']
        # Lấy tất cả bot message được đánh giá thấp và chưa xử lý
        bad_msgs = Message.search([
            ('message_type', '=', 'bot'),
            ('rating', '=', 'down'),
            ('flagged_for_review', '=', False),
        ], limit=20)

        if not bad_msgs:
            _logger.info("[F9-CRON] Không có câu trả lời xấu nào cần xử lý.")
            return

        _logger.info(f"[F9-CRON] Tìm thấy {len(bad_msgs)} câu trả lời bị đánh giá xấu.")
        KB = self.env['chatbot.knowledge.base']

        for msg in bad_msgs:
            # Lấy câu hỏi liền trước của user — dùng id thay vì create_date vì
            # user message và bot message được tạo cùng giây trong 1 request
            user_msg = Message.search([
                ('conversation_id', '=', msg.conversation_id.id),
                ('message_type', '=', 'user'),
                ('id', '<', msg.id),
            ], order='id desc', limit=1)

            question_text = user_msg.content if user_msg else '(không rõ)'

            # Tạo draft KB entry — draft nằm ở trạng thái archived (active=False)
            # nên phải tắt active_test, nếu không search sẽ bỏ qua draft cũ → tạo trùng
            existing_draft = KB.with_context(active_test=False).search([
                ('name', '=', f'[F9 Draft] {question_text[:80]}')
            ], limit=1)

            if not existing_draft:
                # [AI-10] Vòng lặp tự học F9 Full-Loop: tự tra cứu SP & KB gần nhất (và LLM nếu có) để soạn sẵn câu trả lời nháp
                suggested_parts = []
                if 'khach_hang.product' in self.env:
                    prods = self.env['khach_hang.product'].sudo().search([], limit=50)
                    q_low = (question_text or '').lower()
                    q_words = [w.strip('?.,!:;()[]"\'') for w in q_low.split()]
                    q_words = [w for w in q_words if len(w) >= 2]
                    scored_p = []
                    for p in prods:
                        if not p.name:
                            continue
                        p_low = p.name.lower()
                        score = sum(2 if len(w) >= 3 else 1 for w in q_words if w in p_low)
                        if p_low in q_low:
                            score += 10
                        if score > 0:
                            scored_p.append((score, p.id, p))
                    scored_p.sort(key=lambda x: (x[0], x[1]), reverse=True)
                    for _, _, p in scored_p[:3]:
                        suggested_parts.append(
                            f'• {p.name}: Giá {(p.price or 0):,.0f} VNĐ — Tồn kho: {p.stock_quantity} — {(p.description or "")[:160]}'
                        )
                try:
                    rel_docs = KB.sudo().search_relevant_docs(question_text, top_k=2)
                    for rd in rel_docs:
                        suggested_parts.append(f'• Tham chiếu [{rd.name}]: {(rd.content_plain or rd.content or "")[:200]}')
                except Exception:
                    pass

                draft_answer = ''
                if 'ai.llm.service' in self.env and 'ai.security.guard' in self.env:
                    try:
                        guard = self.env['ai.security.guard']
                        llm = self.env['ai.llm.service']
                        cfg = llm.get_config()
                        if cfg.get('api_key') and not guard.check_monthly_token_budget().get('over_budget'):
                            safe_q = guard.mask_free_text_pii(question_text[:300])
                            ref_ctx = '\n'.join(suggested_parts)[:800]
                            res = llm._call_api(cfg, [
                                {
                                    'role': 'system',
                                    'content': (
                                        'Bạn là chuyên viên quản trị tri thức CSKH của DaiNam Tech ERP. '
                                        'Hãy biên soạn 1 bài trả lời chuẩn mực bằng tiếng Việt cho Knowledge Base gồm: '
                                        '(1) Câu trả lời trực tiếp 1–2 dòng, '
                                        '(2) 2–3 gạch đầu dòng thông tin chính xác dựa trên dữ liệu hệ thống, '
                                        '(3) Câu hướng dẫn liên hệ Hotline 1900 636 828 khi cần hỗ trợ thêm. '
                                        'KHÔNG bịa giá/chính sách, KHÔNG dùng emoji.'
                                    ),
                                },
                                {'role': 'user', 'content': f'Câu hỏi khách: "{safe_q}"\nDữ liệu tham khảo hệ thống:\n{ref_ctx}'},
                            ])
                            draft_answer = (res['choices'][0]['message'].get('content') or '').strip()
                    except Exception:
                        draft_answer = ''

                if not draft_answer:
                    if suggested_parts:
                        draft_answer = (
                            'Đề xuất câu trả lời chuẩn (AI tổng hợp từ dữ liệu ERP — Admin rà soát trước khi kích hoạt):\n'
                            + '\n'.join(suggested_parts)
                        )
                    else:
                        draft_answer = (
                            f'Đề xuất khung trả lời cho câu hỏi "{question_text[:120]}":\n'
                            'Kính chào Quý khách, DaiNam Tech xin phản hồi thông tin chính thức như sau: '
                            '[Admin điền chi tiết chính sách / bảng giá cụ thể và bấm Duyệt & Kích hoạt KB].'
                        )

                KB.create({
                    'name': f'[F9 Draft] {question_text[:80]}',
                    'content': (
                        f'<p><b>Câu hỏi của khách:</b> {question_text}</p>'
                        f'<p><b>Câu trả lời cũ (bị đánh giá thấp):</b> {msg.content}</p>'
                        f'<hr/><p><b>Đề xuất câu trả lời mới (AI F9 Draft):</b></p><p>{draft_answer.replace(chr(10), "<br/>")}</p>'
                    ),
                    'keywords': question_text[:200],
                    'active': False,   # Draft — cần admin duyệt & kích hoạt 1-click
                    'priority': '2',
                })
                _logger.info(f"[F9] Tạo KB draft kèm đề xuất trả lời từ câu hỏi #{msg.id}")

            # Đánh dấu đã xử lý
            msg.flagged_for_review = True

        _logger.info(f"[F9-CRON] Hoàn thành. Đã xử lý {len(bad_msgs)} câu trả lời.")


class ChatbotMessage(models.Model):
    _name = 'chatbot.message'
    _description = 'Tin nhắn Chatbot'
    _order = 'create_date asc'

    conversation_id = fields.Many2one('chatbot.conversation', string='Cuộc hội thoại', required=True, ondelete='cascade')

    message_type = fields.Selection([
        ('user', 'Từ người dùng'),
        ('bot', 'Từ chatbot'),
        ('system', 'Hệ thống')
    ], string='Loại tin nhắn', required=True)

    content = fields.Text(string='Nội dung', required=True)

    # RAG metadata (for bot messages)
    retrieved_docs = fields.Text(string='Tài liệu truy xuất (JSON)', help='IDs của knowledge base documents được sử dụng')
    confidence_score = fields.Float(string='Độ tin cậy', help='Confidence score của câu trả lời')

    # Gemini API metadata
    model_used = fields.Char(string='Model sử dụng', default='gemini-1.5-flash')
    tokens_used = fields.Integer(string='Tokens sử dụng')
    response_time = fields.Float(string='Thời gian phản hồi (s)')

    # [F9] User feedback on specific bot message ────────────────────────
    is_helpful = fields.Boolean(string='Hữu ích?')
    rating = fields.Selection([
        ('up',   'Tốt (Hữu ích)'),
        ('down', 'Chưa tốt (Cần cải thiện)'),
    ], string='Đánh giá tin nhắn',
       help='KH đánh giá câu trả lời này của bot')
    flagged_for_review = fields.Boolean(
        default=False,
        help='True nếu đã được [F9] xử lý → tạo KB draft'
    )
