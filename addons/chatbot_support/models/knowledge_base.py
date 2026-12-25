# -*- coding: utf-8 -*-
import base64
import html
import io
import json
import logging
import math
import re
import unicodedata
from html.parser import HTMLParser
from odoo import models, fields, api
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

VN_RAG_STOPWORDS = {
    'là', 'gì', 'của', 'cho', 'tôi', 'mình', 'bạn', 'có', 'không', 'thế', 'nào', 'xin', 'chào',
    'hỏi', 'về', 'và', 'hay', 'hoặc', 'nhưng', 'với', 'trong', 'ở', 'tại', 'từ', 'đến', 'để',
    'được', 'bị', 'đã', 'đang', 'sẽ', 'này', 'đó', 'kia', 'các', 'những', 'một', 'nhiều', 'ít',
    'nhất', 'rất', 'quá', 'lắm', 'hãy', 'giúp', 'vui', 'lòng', 'nhé', 'nhỉ', 'ạ', 'ơi', 'vậy',
    'sao', 'ai', 'đâu', 'bao', 'nhiêu', 'mấy', 'khi', 'làm', 'tốt', 'giỏi', 'xem', 'tìm', 'biết',
    'the', 'is', 'are', 'a', 'an', 'to', 'of', 'in', 'for', 'on', 'and', 'or',
}


def _rag_strip_accents(text):
    if not text:
        return ''
    s = str(text).replace('đ', 'd').replace('Đ', 'D')
    norm = unicodedata.normalize('NFKD', s)
    return ''.join(ch for ch in norm if not unicodedata.combining(ch)).lower()


def _rag_tokenize(text, ascii_fold=False):
    if not text:
        return []
    s = _rag_strip_accents(text) if ascii_fold else str(text).lower()
    return [w for w in re.findall(r'[^\W_]+', s, flags=re.UNICODE) if len(w) >= 2]


def _rag_bigrams(tokens):
    return [f'{tokens[i]} {tokens[i + 1]}' for i in range(len(tokens) - 1)]


def _cosine_similarity(vec_a, vec_b):
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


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
        if any(k in vals for k in ('name', 'keywords', 'content', 'content_plain')) and not self.env.context.get('install_mode'):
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
            text_to_embed = f"{record.name or ''}\n{record.keywords or ''}\n{record.content_plain or ''}".strip()
            if not text_to_embed:
                continue
            vector = config.generate_embedding(text_to_embed)
            if vector:
                record.sudo().write({
                    'embedding_vector': json.dumps(vector),
                    'embedding_model': config.embedding_model,
                })

    @api.model
    def hybrid_search(self, query, top_k=3, min_score=0.25, config=None):
        """
        Truy xuất Hybrid RAG chuẩn tiếng Việt (kết hợp Semantic Vector + Whole-Word BM25/TF-IDF + Bigram):
        - Dùng ranh giới từ chính xác: từ ngắn như "an" KHÔNG BAO GIỜ khớp nhầm vào "thanh toán", "bảo hành", "nhân viên".
        - Tự động kết hợp điểm Semantic Cosine (khi có Gemini API Key & embedding_vector) với điểm Lexical BM25/Bigram.
        - Áp ngưỡng liên quan tối thiểu (`min_score`) để không bao giờ trả bừa tài liệu lạc đề!
        """
        raw_q = (query or '').strip()
        if not raw_q:
            return []

        docs = self.sudo().search([('active', '=', True)])
        if not docs:
            return []

        if config is None:
            try:
                config = self.env['chatbot.config'].sudo().get_active_config()
            except Exception:
                config = None

        # 1. Điểm Semantic Embedding (nếu cấu hình có Gemini API Key và tài liệu có vector)
        semantic_scores = {}
        if config and config.gemini_api_key:
            docs_with_vec = docs.filtered(lambda d: bool(d.embedding_vector))
            if docs_with_vec:
                q_vec = config.generate_embedding(raw_q)
                if q_vec:
                    for d in docs_with_vec:
                        try:
                            d_vec = json.loads(d.embedding_vector)
                        except (ValueError, TypeError):
                            continue
                        sim = _cosine_similarity(q_vec, d_vec)
                        if sim >= (config.similarity_threshold or 0.5):
                            semantic_scores[d.id] = sim

        # 2. Điểm Lexical Whole-Word BM25 + Bigram tiếng Việt (chạy mượt 100% không cần API Key)
        q_exact = [w for w in _rag_tokenize(raw_q, ascii_fold=False) if w not in VN_RAG_STOPWORDS]
        q_ascii = [
            _rag_strip_accents(w) for w in q_exact
            if len(w) >= 4 or any(ord(c) > 127 for c in w)
        ]
        q_bigrams_exact = set(_rag_bigrams(_rag_tokenize(raw_q, ascii_fold=False)))
        q_bigrams_ascii = set(_rag_bigrams(_rag_tokenize(raw_q, ascii_fold=True)))

        # Nếu câu hỏi không có từ khóa có nghĩa nào (chỉ có stopwords hoặc từ quá ngắn mơ hồ)
        if not q_exact and not semantic_scores:
            return []

        # Tính Document Frequency (IDF) trên toàn kho KB
        n_docs = len(docs)
        doc_token_cache = {}
        df_exact = {}
        for d in docs:
            name_toks = _rag_tokenize(d.name, ascii_fold=False)
            kw_toks = _rag_tokenize(d.keywords, ascii_fold=False)
            body_toks = _rag_tokenize(d.content_plain, ascii_fold=False)
            all_exact_set = set(name_toks) | set(kw_toks) | set(body_toks)
            all_ascii_set = set(_rag_tokenize(f"{d.name or ''} {d.keywords or ''} {d.content_plain or ''}", ascii_fold=True))
            bigrams_ex = set(_rag_bigrams(name_toks)) | set(_rag_bigrams(kw_toks)) | set(_rag_bigrams(body_toks))
            bigrams_as = set(_rag_bigrams(_rag_tokenize(f"{d.name or ''} {d.keywords or ''} {d.content_plain or ''}", ascii_fold=True)))
            doc_token_cache[d.id] = {
                'name_exact': set(name_toks),
                'kw_exact': set(kw_toks),
                'body_exact': set(body_toks),
                'all_ascii': all_ascii_set,
                'bigrams_ex': bigrams_ex,
                'bigrams_as': bigrams_as,
            }
            for tok in all_exact_set:
                df_exact[tok] = df_exact.get(tok, 0) + 1

        results = []
        max_possible_lex = max(
            sum(math.log(1.0 + (n_docs + 1.0) / (df_exact.get(w, 0) + 1.0)) * 3.0 for w in set(q_exact)),
            1.0,
        )

        for d in docs:
            tc = doc_token_cache[d.id]
            lex_raw = 0.0
            matched_terms = 0

            for w in set(q_exact):
                idf = math.log(1.0 + (n_docs + 1.0) / (df_exact.get(w, 0) + 1.0))
                w_score = 0.0
                if w in tc['name_exact']:
                    w_score = max(w_score, 3.0)
                if w in tc['kw_exact']:
                    w_score = max(w_score, 2.6)
                if w in tc['body_exact']:
                    w_score = max(w_score, 1.2)
                # Khớp không dấu an toàn chỉ khi từ >= 4 ký tự (tránh "an" khớp "ăn"/"ân")
                if w_score == 0.0 and len(w) >= 4:
                    w_as = _rag_strip_accents(w)
                    if w_as in tc['all_ascii']:
                        w_score = 1.0
                if w_score > 0.0:
                    matched_terms += 1
                    lex_raw += w_score * idf

            # Thưởng khớp cụm 2 từ liên tiếp (bigram) — rất chuẩn cho tiếng Việt ("bảo hành", "thanh toán", "giờ làm")
            bigram_hits = len(q_bigrams_exact & tc['bigrams_ex'])
            if bigram_hits == 0 and q_bigrams_ascii:
                bigram_hits = len(q_bigrams_ascii & tc['bigrams_as']) * 0.7
            lex_raw += bigram_hits * 2.2

            # Chống thổi phồng điểm khi câu hỏi nhiều từ nhưng chỉ trúng duy nhất 1 từ chung chung trong thân bài
            # (VD: "Nam nào làm tốt nhất?" trúng mỗi chữ "Nam" trong "Đại Nam" / "Nam Từ Liêm")
            unique_q_len = len(set(q_exact))
            title_or_kw_hit = any((w in tc['name_exact'] or w in tc['kw_exact']) for w in set(q_exact))
            if unique_q_len >= 2 and matched_terms <= 1 and bigram_hits == 0 and not title_or_kw_hit:
                lex_norm = 0.0
            else:
                coverage = (matched_terms / max(unique_q_len, 1)) if q_exact else 0.0
                lex_norm = min(1.0, (lex_raw / max_possible_lex) * 0.75 + coverage * 0.35 + (0.04 * int(d.priority or 0))) if (matched_terms > 0 or bigram_hits > 0) else 0.0

            sem_score = semantic_scores.get(d.id, 0.0)
            if sem_score > 0.0 and lex_norm > 0.0:
                final_score = round(0.65 * sem_score + 0.35 * lex_norm, 3)
                method = 'hybrid-vector+bm25'
            elif sem_score > 0.0:
                final_score = round(sem_score, 3)
                method = 'semantic-vector'
            else:
                final_score = round(lex_norm, 3)
                method = 'bm25-bigram-vn'

            if final_score >= min_score:
                results.append({
                    'doc': d,
                    'score': final_score,
                    'method': method,
                    'matched_terms': matched_terms,
                })

        results.sort(key=lambda item: (-item['score'], -int(item['doc'].priority or 0), -item['doc'].usage_count))
        return results[:top_k]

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

    def action_reindex_all_embeddings(self):
        """Tạo lại Vector Embedding hàng loạt cho toàn bộ bài Knowledge Base đang kích hoạt."""
        config = self.env['chatbot.config'].sudo().get_active_config()
        if not config.gemini_api_key:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Chưa cấu hình Gemini API Key',
                    'message': 'Vui lòng nhập Gemini API Key trong Cấu hình Chatbot để tạo Vector Embedding. Hệ thống vẫn đang dùng Hybrid BM25 tiếng Việt cục bộ.',
                    'type': 'warning',
                },
            }
        active_docs = self.sudo().search([('active', '=', True)])
        ok_cnt = 0
        for doc in active_docs:
            doc._generate_embedding_silent()
            if doc.embedding_vector:
                ok_cnt += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Hoàn tất Re-index Embedding',
                'message': f'Đã tạo vector embedding thành công cho {ok_cnt}/{len(active_docs)} tài liệu Knowledge Base.',
                'type': 'success' if ok_cnt else 'warning',
            },
        }

    def action_sync_products_to_kb(self):
        """Đồng bộ toàn bộ danh mục sản phẩm ERP vào Knowledge Base để RAG trả lời chính xác."""
        if 'khach_hang.product' not in self.env:
            return False
        KB = self.sudo()
        products = self.env['khach_hang.product'].sudo().search([])
        created, updated = 0, 0
        for p in products:
            cat_name = p.category_id.name if p.category_id else 'Giải pháp doanh nghiệp'
            content_html = (
                f"<h3>{html.escape(p.name or '')}</h3>"
                f"<p><strong>Danh mục:</strong> {html.escape(cat_name)} | "
                f"<strong>Giá bán:</strong> {(p.price or 0):,.0f} VNĐ | "
                f"<strong>Tồn kho hiện tại:</strong> {p.stock_quantity or 0}</p>"
                f"<p>{html.escape(p.description or 'Giải pháp phần mềm doanh nghiệp của DaiNam Tech.')}</p>"
            )
            kws = f"{p.name}, {cat_name}, báo giá, sản phẩm, gói giải pháp"
            existing = KB.with_context(active_test=False).search([('product_id', '=', p.id)], limit=1)
            if existing:
                existing.write({
                    'name': f'Sản phẩm: {p.name}',
                    'category': 'product',
                    'source_type': 'product',
                    'keywords': kws,
                    'content': content_html,
                    'active': True,
                })
                updated += 1
            else:
                KB.create({
                    'name': f'Sản phẩm: {p.name}',
                    'category': 'product',
                    'source_type': 'product',
                    'product_id': p.id,
                    'keywords': kws,
                    'priority': '2',
                    'content': content_html,
                })
                created += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đồng bộ Sản phẩm vào RAG hoàn tất',
                'message': f'Đã tạo mới {created} và cập nhật {updated} tài liệu sản phẩm trong Knowledge Base.',
                'type': 'success',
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

    def action_approve_and_activate(self):
        """[AI-10] Admin duyệt và kích hoạt nhanh bản nháp KB (từ F9 tự học) vào tri thức Chatbot CSKH."""
        self.write({'active': True})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Đã duyệt & kích hoạt tri thức KB',
                'message': f'Đã đưa {len(self)} tài liệu vào kho tri thức hoạt động của Chatbot CSKH.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
