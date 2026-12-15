# -*- coding: utf-8 -*-
from datetime import datetime
import json
import logging
import math
import os
import re
import time
import requests
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


def _cosine_similarity(vec_a, vec_b):
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _get_jwt_customer():
    """Return authenticated customer from Authorization: Bearer <jwt> if present."""
    try:
        from odoo.addons.customer_management.controllers.auth import get_current_customer
        return get_current_customer()
    except Exception:
        return None


def _is_internal_staff():
    uid = request.session.uid if request.session else None
    if not uid:
        return False
    user = request.env['res.users'].sudo().browse(uid)
    return bool(user.exists() and user.has_group('base.group_user'))


class ChatbotController(http.Controller):

    @http.route('/chatbot', type='http', auth='public', website=False, csrf=False)
    def chatbot_page(self, **kwargs):
        chat_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'src', 'chat.html')
        with open(chat_path, 'r', encoding='utf-8') as f:
            return f.read()

    @http.route('/chatbot/api/chat', type='jsonrpc', auth='public', methods=['POST'], csrf=False, cors='*')
    def chat(self, message, session_id=None, partner_id=None, **kwargs):
        return self._process_chat(message, session_id=session_id, use_commerce_intent=False, extra=kwargs)

    @http.route('/chatbot/api/chat/v2', type='jsonrpc', auth='public', methods=['POST'], csrf=False, cors='*')
    def chat_v2(self, message, session_id=None, partner_id=None, **kwargs):
        return self._process_chat(message, session_id=session_id, use_commerce_intent=True, extra=kwargs)

    def _process_chat(self, message, session_id=None, use_commerce_intent=False, extra=None):
        try:
            message = str(message or '').strip()
            if not message:
                return {'success': False, 'error': 'Tin nhắn không được để trống.', 'response': 'Vui lòng nhập nội dung câu hỏi.'}

            jwt_customer = _get_jwt_customer()
            staff = _is_internal_staff()
            verified_partner_id = jwt_customer.id if jwt_customer else None

            conversation = self._get_or_create_conversation(session_id, verified_partner_id, extra or {})

            request.env['chatbot.message'].sudo().create({
                'conversation_id': conversation.id,
                'message_type': 'user',
                'content': message[:2000],
            })

            intent = self._detect_intent(message) if use_commerce_intent else 'general_question'
            commerce_context = (
                self._handle_commerce_intent(intent, message, jwt_customer=jwt_customer, is_staff=staff)
                if use_commerce_intent else ''
            )

            bot_response, metadata = self._get_bot_response(
                message, conversation, commerce_context=commerce_context, jwt_customer=jwt_customer, is_staff=staff
            )

            bot_message = request.env['chatbot.message'].sudo().create({
                'conversation_id': conversation.id,
                'message_type': 'bot',
                'content': bot_response,
                'retrieved_docs': json.dumps(metadata.get('retrieved_docs', [])),
                'confidence_score': metadata.get('confidence_score', 0.0),
                'model_used': metadata.get('model_used', 'local-rag'),
                'response_time': metadata.get('response_time', 0.0),
            })

            res = {
                'success': True,
                'response': bot_response,
                'conversation_id': conversation.id,
                'message_id': bot_message.id,
                'metadata': metadata,
            }
            if use_commerce_intent:
                res['intent'] = intent
            return res
        except Exception as e:
            _logger.error("Chatbot error: %s", e, exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'response': 'Xin lỗi, đã có lỗi xảy ra. Vui lòng thử lại sau.',
            }

    @http.route('/chatbot/api/welcome', type='jsonrpc', auth='public', methods=['POST'], csrf=False, cors='*')
    def get_welcome_message(self, **kwargs):
        try:
            config = request.env['chatbot.config'].sudo().get_active_config()
            return {'success': True, 'message': config.welcome_message}
        except Exception:
            return {'success': True, 'message': 'Xin chào! Tôi là trợ lý AI của DaiNam Digital Solutions. Tôi có thể giúp gì cho bạn?'}

    @http.route('/chatbot/api/rate', type='jsonrpc', auth='public', methods=['POST'], csrf=False, cors='*')
    def rate_conversation(self, conversation_id, rating, feedback=None, session_id=None, **kwargs):
        try:
            if not session_id:
                return {'success': False, 'error': 'Thiếu session_id xác thực cuộc hội thoại'}
            conversation = request.env['chatbot.conversation'].sudo().search([
                ('id', '=', int(conversation_id)),
                ('session_id', '=', str(session_id)),
            ], limit=1)
            if not conversation:
                return {'success': False, 'error': 'Conversation not found'}
            rating_str = str(rating)
            if rating_str not in ('1', '2', '3', '4', '5'):
                return {'success': False, 'error': 'Đánh giá phải từ 1 đến 5'}
            conversation.write({'rating': rating_str, 'feedback': (feedback or '')[:1000]})
            return {'success': True}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    @http.route('/chatbot/api/rate-message', type='jsonrpc', auth='public', methods=['POST'], csrf=False, cors='*')
    def rate_message(self, message_id, rating, session_id=None, **kwargs):
        """[F9] Đánh giá từng câu trả lời bot ('up' / 'down') để cron tự tổng hợp KB draft."""
        try:
            if not session_id or rating not in ('up', 'down'):
                return {'success': False, 'error': 'Tham số không hợp lệ'}
            msg = request.env['chatbot.message'].sudo().search([
                ('id', '=', int(message_id)),
                ('message_type', '=', 'bot'),
                ('conversation_id.session_id', '=', str(session_id)),
            ], limit=1)
            if not msg:
                return {'success': False, 'error': 'Message not found'}
            msg.write({'rating': rating, 'is_helpful': rating == 'up'})
            return {'success': True}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    @http.route('/chatbot/api/dashboard', type='jsonrpc', auth='user', methods=['POST'], csrf=False)
    def get_dashboard_data(self, **kwargs):
        try:
            summary = request.env['chatbot.ai.summary'].sudo().get_latest_summary()
            return {'success': True, 'data': summary}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def _get_or_create_conversation(self, session_id, partner_id, request_data):
        Conversation = request.env['chatbot.conversation'].sudo()
        if not session_id:
            session_id = f"session_{datetime.now().timestamp()}"
        conversation = Conversation.search([('session_id', '=', session_id), ('state', '=', 'active')], limit=1)
        if not conversation:
            vals = {
                'session_id': str(session_id)[:120],
                'user_ip': request.httprequest.remote_addr,
                'user_agent': (request.httprequest.headers.get('User-Agent') or '')[:250],
            }
            if partner_id:
                vals['partner_id'] = partner_id
            conversation = Conversation.create(vals)
        elif partner_id and not conversation.partner_id:
            conversation.write({'partner_id': partner_id})
        return conversation

    def _get_bot_response(self, user_message, conversation, commerce_context='', jwt_customer=None, is_staff=False):
        start_time = time.time()
        try:
            config = request.env['chatbot.config'].sudo().get_active_config()
            retrieved_docs, confidence_score = self._retrieve_documents(user_message, config)
            kb_context = self._build_context(retrieved_docs)
            live_context = self._get_live_data(user_message, jwt_customer=jwt_customer, is_staff=is_staff)

            context_parts = []
            if commerce_context:
                context_parts.append(commerce_context)
            context_parts.append(kb_context)
            if live_context:
                context_parts.append(live_context)
            full_context = "\n\n".join(p for p in context_parts if p)

            response, model_used = self._generate_response(
                user_message, full_context, config, conversation,
                retrieved_docs=retrieved_docs, live_context=live_context, commerce_context=commerce_context,
            )
            for doc in retrieved_docs:
                doc.increment_usage()

            return response, {
                'retrieved_docs': [doc.id for doc in retrieved_docs],
                'confidence_score': confidence_score,
                'model_used': model_used,
                'response_time': round(time.time() - start_time, 3),
            }
        except Exception as e:
            _logger.error("RAG error: %s", e, exc_info=True)
            try:
                config = request.env['chatbot.config'].sudo().get_active_config()
                fallback = config.fallback_message
            except Exception:
                fallback = 'Xin lỗi, hệ thống đang bận. Vui lòng liên hệ hotline 1900 636 828.'
            return fallback, {'error': str(e)}

    def _get_live_data(self, user_message, jwt_customer=None, is_staff=False):
        """Chỉ truy vấn dữ liệu được phép theo vai trò (Zero-Trust, không lộ PII ra công khai)."""
        live_parts = []
        msg_lower = user_message.lower()

        # 1. Dữ liệu công khai: Danh mục & bảng giá sản phẩm
        if any(kw in msg_lower for kw in ('sản phẩm', 'product', 'dịch vụ', 'giá', 'gói', 'báo giá', 'phần mềm', 'website', 'app', 'erp', 'crm')):
            Product = request.env['khach_hang.product'].sudo()
            products = Product.search([], limit=10)
            if products:
                total = Product.search_count([])
                lines = [f"=== DANH MỤC SẢN PHẨM CÔNG KHAI ({total} sản phẩm) ==="]
                for p in products:
                    lines.append(f"- {p.name}: {(p.price or 0):,.0f} VNĐ (Tồn kho: {p.stock_quantity})")
                live_parts.append("\n".join(lines))

        # 2. Đơn hàng cá nhân: CHỈ trả về đơn của chính khách hàng đã đăng nhập JWT
        if jwt_customer and any(kw in msg_lower for kw in ('đơn hàng', 'đơn', 'order', 'mua', 'đặt', 'giao')):
            orders = request.env['khach_hang.order'].sudo().search(
                [('customer_id', '=', jwt_customer.id)], order='create_date desc', limit=5
            )
            if orders:
                lines = [f"=== ĐƠN HÀNG CỦA BẠN ({jwt_customer.name}) ==="]
                for o in orders:
                    lines.append(f"- {o.name}: Tổng={(o.total_amount or 0):,.0f} VNĐ, Trạng thái={o.state}")
                live_parts.append("\n".join(lines))

        # 3. Dữ liệu nội bộ ERP: CHỈ dành cho nhân viên đã đăng nhập phiên Odoo (không public)
        if is_staff:
            if any(kw in msg_lower for kw in ('công việc', 'task', 'tiến độ')) and 'task.management.task' in request.env:
                Task = request.env['task.management.task'].sudo()
                tasks = Task.search([], limit=5, order='id desc')
                if tasks:
                    lines = [f"=== CÔNG VIỆC NỘI BỘ (tổng {Task.search_count([])}) ==="]
                    for t in tasks:
                        lines.append(f"- {t.name}: {t.state} ({t.progress}%)")
                    live_parts.append("\n".join(lines))

        return "\n\n".join(live_parts)

    def _retrieve_documents(self, query, config):
        semantic_docs, semantic_score = self._retrieve_documents_semantic(query, config)
        if semantic_docs:
            return semantic_docs, semantic_score
        return self._retrieve_documents_keyword(query, config)

    def _retrieve_documents_semantic(self, query, config):
        KnowledgeBase = request.env['chatbot.knowledge.base'].sudo()
        if not config.gemini_api_key:
            return KnowledgeBase, 0.0
        docs_with_embedding = KnowledgeBase.search([('active', '=', True), ('embedding_vector', '!=', False)])
        if not docs_with_embedding:
            return KnowledgeBase, 0.0
        query_vector = config.generate_embedding(query)
        if not query_vector:
            return KnowledgeBase, 0.0
        scored = []
        for doc in docs_with_embedding:
            try:
                doc_vector = json.loads(doc.embedding_vector)
            except (ValueError, TypeError):
                continue
            score = _cosine_similarity(query_vector, doc_vector)
            if score >= config.similarity_threshold:
                scored.append((score, doc))
        if not scored:
            return KnowledgeBase, 0.0
        scored.sort(key=lambda t: t[0], reverse=True)
        top = scored[:config.top_k_results]
        return KnowledgeBase.browse([doc.id for _, doc in top]), top[0][0]

    def _retrieve_documents_keyword(self, query, config):
        KnowledgeBase = request.env['chatbot.knowledge.base'].sudo()
        docs = KnowledgeBase.search([
            ('active', '=', True),
            '|', '|',
            ('name', 'ilike', query),
            ('content_plain', 'ilike', query),
            ('keywords', 'ilike', query),
        ], limit=config.top_k_results, order='priority desc, usage_count desc')
        if docs:
            return docs, 0.65

        stop_words = {'là', 'gì', 'của', 'cho', 'tôi', 'bạn', 'có', 'không', 'thế', 'nào', 'xin', 'chào', 'hỏi', 'về'}
        query_words = [w for w in re.findall(r'\w+', query.lower()) if len(w) >= 2 and w not in stop_words]
        doc_scores = {}
        for word in query_words[:8]:
            word_docs = KnowledgeBase.search([
                ('active', '=', True),
                '|', '|',
                ('name', 'ilike', word),
                ('content_plain', 'ilike', word),
                ('keywords', 'ilike', word),
            ])
            for d in word_docs:
                doc_scores[d.id] = doc_scores.get(d.id, 0) + 1
        if not doc_scores:
            return KnowledgeBase, 0.0
        sorted_ids = sorted(doc_scores, key=lambda did: doc_scores[did], reverse=True)[:config.top_k_results]
        docs = KnowledgeBase.browse(sorted_ids)
        confidence = round(0.35 + 0.3 * min(max(doc_scores.values()) / max(len(query_words), 1), 1.0), 2)
        return docs, confidence

    def _build_context(self, documents):
        if not documents:
            return ""
        context_parts, total_chars = [], 0
        for i, doc in enumerate(documents, 1):
            content = (doc.content_plain or "").strip()
            doc_text = f"=== TÀI LIỆU {i}: {doc.name} ===\n{content}\n"
            if total_chars + len(doc_text) > 8000:
                break
            context_parts.append(doc_text)
            total_chars += len(doc_text)
        return "\n".join(context_parts)

    def _get_conversation_history(self, conversation, limit=5):
        messages = request.env['chatbot.message'].sudo().search(
            [('conversation_id', '=', conversation.id)],
            order='id desc',
            limit=limit * 2 + 1,
        )
        # Bỏ tin nhắn user vừa lưu gần nhất để tránh trùng lặp trong prompt
        ordered = list(reversed(messages))
        if ordered and ordered[-1].message_type == 'user':
            ordered = ordered[:-1]
        return ordered[-(limit * 2):]

    def _build_prompt(self, user_message, context, history, config):
        history_lines = []
        for msg in history:
            speaker = 'Khách hàng' if msg.message_type == 'user' else 'Trợ lý'
            history_lines.append(f"- {speaker}: {(msg.content or '')[:300]}")
        history_block = "\n".join(history_lines) if history_lines else "(Mở đầu hội thoại)"

        return f"""{config.system_prompt}

LỊCH SỬ HỘI THOẠI GẦN ĐÂY:
{history_block}

THÔNG TIN TỪ KNOWLEDGE BASE VÀ DANH MỤC CÔNG KHAI:
{context or 'Không có tài liệu phù hợp.'}

QUY TẮC:
- Trả lời bằng tiếng Việt ngắn gọn, chính xác dựa trên tài liệu ở trên.
- Không bịa đặt và không tiết lộ thông tin cá nhân của khách hàng khác.

Câu hỏi của khách hàng: {user_message}"""

    def _local_rag_reply(self, retrieved_docs, live_context, commerce_context, config):
        """Trả lời hữu ích trực tiếp từ Knowledge Base / sản phẩm công khai khi chưa cấu hình API Key."""
        parts = []
        if commerce_context:
            parts.append(commerce_context)
        if retrieved_docs:
            for doc in retrieved_docs[:2]:
                snippet = re.sub(r'\s+', ' ', (doc.content_plain or '').strip())[:450]
                parts.append(f"• {doc.name}: {snippet}")
        elif live_context:
            parts.append(live_context)
        if parts:
            return "\n\n".join(parts)
        return config.fallback_message

    def _generate_response(self, user_message, context, config, conversation,
                           retrieved_docs=None, live_context='', commerce_context=''):
        history = self._get_conversation_history(conversation, limit=5)
        prompt = self._build_prompt(user_message, context, history, config)

        if config.gemini_api_key:
            try:
                return self._call_gemini_api(prompt, config), config.gemini_model
            except Exception as e:
                _logger.warning("Gemini API lỗi, chuyển sang fallback: %s", e)

        try:
            unified = config.call_unified_llm(prompt)
            if unified:
                return unified, 'unified-llm'
        except Exception as e:
            _logger.info("Unified LLM chưa cấu hình/không khả dụng, dùng Local RAG: %s", e)

        return self._local_rag_reply(retrieved_docs, live_context, commerce_context, config), 'local-rag'

    def _call_gemini_api(self, prompt, config):
        api_key = (config.gemini_api_key or '').strip()
        if not api_key:
            raise ValueError("Thiếu Gemini API Key")
        model = config.gemini_model or 'gemini-2.5-flash'
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": config.temperature, "maxOutputTokens": config.max_tokens},
        }
        response = requests.post(url, json=payload, headers={'Content-Type': 'application/json'}, timeout=30)
        response.raise_for_status()
        result = response.json()
        candidates = result.get('candidates') or []
        if candidates and candidates[0].get('content', {}).get('parts'):
            return candidates[0]['content']['parts'][0].get('text', '').strip()
        raise ValueError("Invalid response from Gemini API")

    # ==================== F7: CONVERSATIONAL COMMERCE ====================

    def _detect_intent(self, message):
        msg = message.lower()
        if any(kw in msg for kw in ('đơn hàng của tôi', 'kiểm tra đơn', 'xem đơn', 'trạng thái đơn', 'đơn #', 'ord', 'mã đơn', 'giao hàng chưa')):
            return 'check_order'
        if any(kw in msg for kw in ('tìm sản phẩm', 'xem sản phẩm', 'có sản phẩm', 'dưới', 'triệu', 'giá', 'tư vấn sản phẩm', 'sản phẩm nào')):
            return 'search_product'
        if any(kw in msg for kw in ('đổi trả', 'hoàn tiền', 'khiếu nại', 'hỗ trợ', 'bị lỗi', 'liên hệ nhân viên')):
            return 'request_support'
        if any(kw in msg for kw in ('khách hàng rủi ro', 'churn', 'rời bỏ', 'kh nguy cơ')):
            return 'churn_risk_check'
        return 'general_question'

    def _handle_commerce_intent(self, intent, message, jwt_customer=None, is_staff=False):
        if intent == 'check_order':
            return self._handle_check_order(message, jwt_customer=jwt_customer, is_staff=is_staff)
        if intent == 'search_product':
            return self._handle_search_product(message)
        if intent == 'request_support':
            return self._handle_request_support()
        if intent == 'churn_risk_check':
            return self._handle_churn_risk_check(is_staff=is_staff)
        return ""

    def _handle_check_order(self, message, jwt_customer=None, is_staff=False):
        if not jwt_customer and not is_staff:
            return (
                "=== TRA CỨU ĐƠN HÀNG ===\n"
                "Để bảo mật thông tin đơn hàng, vui lòng đăng nhập tài khoản khách hàng trên cổng web "
                "để tra cứu trạng thái đơn hàng của bạn."
            )
        Order = request.env['khach_hang.order'].sudo()
        base_domain = [] if is_staff else [('customer_id', '=', jwt_customer.id)]
        code_match = re.search(r'(ORD[-/]?\d+|DH[-/]?\d+)', message.upper())
        orders = Order.search(base_domain + [('name', 'ilike', code_match.group(1))], limit=3) if code_match else Order.browse()
        if not orders:
            orders = Order.search(base_domain, order='create_date desc', limit=5)
        if not orders:
            return "=== TRA CỨU ĐƠN HÀNG ===\nBạn chưa có đơn hàng nào trong hệ thống."

        state_label = {
            'draft': 'Chờ xác nhận', 'confirmed': 'Đã xác nhận',
            'shipping': 'Đang giao', 'done': 'Hoàn thành', 'cancel': 'Đã hủy',
        }
        lines = ["=== THÔNG TIN ĐƠN HÀNG CỦA BẠN ==="]
        for o in orders:
            lines.append(
                f"• Mã: {o.name} | Trạng thái: {state_label.get(o.state, o.state)} | "
                f"Tổng: {(o.total_amount or 0):,.0f} VNĐ"
            )
        return "\n".join(lines)

    def _handle_search_product(self, message):
        Product = request.env['khach_hang.product'].sudo()
        price_match = re.search(r'dưới\s*([\d]+(?:[.,][\d]+)?)\s*(triệu|tr|nghìn|k)?', message.lower())
        max_price = None
        if price_match:
            raw_num = price_match.group(1).replace(',', '.')
            try:
                val = float(raw_num)
            except ValueError:
                val = None
            if val is not None:
                unit = price_match.group(2) or ''
                if 'triệu' in unit or 'tr' in unit:
                    max_price = val * 1_000_000
                elif 'nghìn' in unit or 'k' in unit:
                    max_price = val * 1_000
                else:
                    max_price = val

        domain = []
        if max_price is not None:
            domain.append(('price', '<=', max_price))

        stop = {'tìm', 'sản', 'phẩm', 'nào', 'giá', 'bao', 'nhiêu', 'dưới', 'triệu', 'rẻ', 'đắt', 'mua', 'cho', 'xem', 'vấn', 'nghìn'}
        keywords = [w for w in re.findall(r'\w+', message.lower()) if len(w) > 2 and w not in stop and not w.isdigit()][:2]
        if len(keywords) == 1:
            domain.append(('name', 'ilike', keywords[0]))
        elif len(keywords) > 1:
            domain.extend(['|'] * (len(keywords) - 1))
            for kw in keywords:
                domain.append(('name', 'ilike', kw))

        products = Product.search(domain, limit=5, order='price asc')
        if not products:
            return "=== TÌM KIẾM SẢN PHẨM ===\nKhông tìm thấy sản phẩm phù hợp với yêu cầu."

        lines = ["=== SẢN PHẨM GỢI Ý ==="]
        for p in products:
            lines.append(f"• {p.name}: {(p.price or 0):,.0f} VNĐ")
        if max_price is not None:
            lines.append(f"(Lọc theo ngân sách ≤ {max_price:,.0f} VNĐ)")
        return "\n".join(lines)

    def _handle_request_support(self):
        return (
            "=== HỖ TRỢ KHÁCH HÀNG ===\n"
            "Để được hỗ trợ nhanh nhất, vui lòng:\n"
            "1. Cung cấp mã đơn hàng (ví dụ: ORD001)\n"
            "2. Mô tả vấn đề cụ thể\n"
            "3. Đội ngũ CSKH sẽ phản hồi trong vòng 2 giờ làm việc\n"
            "Hotline: 1900 636 828 | Email: cskh@dainamtech.vn"
        )

    def _handle_churn_risk_check(self, is_staff=False):
        if not is_staff:
            return "=== THÔNG BÁO BẢO MẬT ===\nDữ liệu phân tích khách hàng rủi ro chỉ dành cho nhân viên nội bộ đã đăng nhập ERP."
        Customer = request.env['khach_hang.customer'].sudo()
        high_risk = Customer.search([('churn_risk_label', '=', 'high')], limit=5, order='churn_risk_score desc')
        if not high_risk:
            return "=== CHURN RISK ===\nHiện không có khách hàng nào ở mức rủi ro cao."
        lines = ["=== KHÁCH HÀNG RỦI RO CAO ==="]
        for c in high_risk:
            lines.append(
                f"• {c.name}: Score={c.churn_risk_score:.1f}% | "
                f"Lý do: {c.churn_reason or 'N/A'} | "
                f"NV phụ trách: {c.nhan_vien_phu_trach_id.ho_va_ten if c.nhan_vien_phu_trach_id else 'Chưa gán'}"
            )
        return "\n".join(lines)
