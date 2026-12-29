# -*- coding: utf-8 -*-
"""
Động cơ AI Marketing Hybrid 2 tầng (Offline thông minh 100% + nâng cấp LLM qua DLP khi có API Key):
- AI-02: Chấm điểm Spam & Tuân thủ NĐ 91/2020 (0-100) + Sinh Biến thể A/B Testing (khóa Draft).
- AI-03: Phân loại Ý định Social Inbox (Hỏi mua / Khiếu nại / Hỗ trợ / Khen / Spam) + Gợi ý trả lời 1-click.
- AI-04: Chuyển câu mô tả Tiếng Việt tự nhiên -> Bộ lọc Phân khúc No-Code an toàn (Whitelist, không eval).
- AI-05: Gợi ý Khung giờ Vàng gửi tin (STO) + Độ tin cậy Z-test A/B (`math.erfc`) + Chẩn đoán ROI chiến dịch.
"""
import html
import json
import math
import re
import secrets
import unicodedata
from datetime import datetime, timedelta, timezone

from odoo import fields
from odoo.exceptions import UserError
from odoo.tools import html_sanitize

from .content_validator import find_broken_links_in_html, find_invalid_template_vars
from .normalizer import analyze_sms_segments
from .tracker import compute_attributed_revenues, order_window_domain

VN_TZ = timezone(timedelta(hours=7))

SPAM_TRIGGER_PHRASES = (
    'miễn phí 100%', 'mien phi 100%', 'kiếm tiền nhanh', 'kiem tien nhanh',
    'click ngay lập tức', 'khuyến mãi sốc nhất', 'trúng thưởng lớn', 'free money',
    'act now', 'buy now!!!', '100% free', 'làm giàu không khó', 'giảm giá sập sàn',
)

SOCIAL_INTENT_RULES = (
    ('complaint', (
        'lỗi', 'chậm', 'tệ', 'lừa đảo', 'hoàn tiền', 'hủy hợp đồng', 'không hỗ trợ',
        'bực mình', 'thất vọng', 'khiếu nại', 'treo', 'hỏng', 'kém', 'mất dữ liệu', 'quá lâu',
    )),
    ('spam', (
        'vay vốn', 'vay tiền', 'cờ bạc', 'tuyển ctv tại nhà', 'nhận việc online thu nhập',
        'chơi game đổi thưởng', 'link bio', 'kết bạn kiếm tiền',
    )),
    ('purchase_intent', (
        'báo giá', 'bao gia', 'giá bao nhiêu', 'gia bao nhieu', 'tư vấn', 'tu van',
        'demo', 'dùng thử', 'dung thu', 'mua gói', 'đăng ký', 'dang ky', 'triển khai',
        'hợp đồng', 'gói erp', 'liên hệ mình', 'inbox giá', 'ib giá', 'chi phí',
    )),
    ('praise', (
        'tuyệt vời', 'rất tốt', 'hài lòng', 'chuyên nghiệp', 'cảm ơn', 'cam on',
        'đẹp quá', 'nhanh gọn', 'ổn định', 'xuất sắc', 'ưng ý',
    )),
    ('support', (
        'hướng dẫn', 'huong dan', 'cách dùng', 'cài đặt', 'đăng nhập', 'quên mật khẩu',
        'hỗ trợ', 'ho tro', 'kỹ thuật', 'cập nhật', 'tài liệu', 'xuất hóa đơn',
    )),
)


def _strip_accents(text):
    s = str(text or '').replace('đ', 'd').replace('Đ', 'D')
    nfkd = unicodedata.normalize('NFKD', s)
    return ''.join(ch for ch in nfkd if not unicodedata.combining(ch))


def _extract_llm_tokens(res):
    if not isinstance(res, dict):
        return 0
    usage = res.get('usage') or {}
    try:
        return max(0, int(usage.get('total_tokens') or 0))
    except Exception:
        return 0


# =============================================================================
# AI-02: CHẤM ĐIỂM DELIVERABILITY / SPAM & SINH BIẾN THỂ B (A/B TESTING)
# =============================================================================

def score_content_deliverability(channel_type, subject='', body_html='', body_text='', html_size_kb=0.0, sms_info=None):
    """Chấm điểm chất lượng & khả năng vào hộp thư chính (0-100) + cảnh báo tuân thủ NĐ 91/2020."""
    score = 100
    issues = []
    subj = str(subject or '').strip()
    body = str(body_html if channel_type == 'email' else body_text or '')
    full_low = (subj + ' ' + body).lower()

    if not subj and channel_type in ('email', 'in_app', 'web_push'):
        score -= 18
        issues.append('Thiếu tiêu đề — làm giảm mạnh tỷ lệ mở của khách hàng.')
    elif len(subj) > 78 and channel_type == 'email':
        score -= 6
        issues.append(f'Tiêu đề dài {len(subj)} ký tự (>78 ký tự) — có thể bị cắt mất phần cuối trên điện thoại.')

    # Kiểm tra viết HOA toàn bộ tiêu đề (dấu hiệu Spam filter)
    alpha_chars = [c for c in subj if c.isalpha()]
    if len(alpha_chars) >= 8:
        upper_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
        if upper_ratio >= 0.7:
            score -= 14
            issues.append('Tiêu đề viết IN HOA quá nhiều (>70%) — dễ bị bộ lọc Gmail/Outlook đẩy vào mục Spam.')

    if '!!!' in full_low or '???' in full_low:
        score -= 8
        issues.append('Lạm dụng nhiều dấu chấm than/hỏi liên tiếp (!!! / ???) — tăng điểm Spam.')

    matched_spam = [p for p in SPAM_TRIGGER_PHRASES if p in full_low]
    if matched_spam:
        score -= min(24, 12 * len(matched_spam))
        issues.append(f'Chứa cụm từ nhạy cảm với bộ lọc Spam: {", ".join(matched_spam[:3])}.')

    bad_vars = find_invalid_template_vars(subj + '\n' + body)
    if bad_vars:
        score -= 20
        issues.append(f'Biến cá nhân hóa gõ sai tên: {", ".join("{{ " + v + " }}" for v in bad_vars)}.')

    if channel_type == 'email':
        if html_size_kb and html_size_kb > 102.0:
            score -= 15
            issues.append(f'Dung lượng HTML {html_size_kb:.1f} KB (>102 KB) — nguy cơ Gmail cắt mất nút Hủy đăng ký.')
        broken = find_broken_links_in_html(body)
        if broken:
            score -= 12
            issues.append(broken[0])
        if 'unsubscribe' not in full_low and 'hủy đăng ký' not in full_low and 'từ chối' not in full_low:
            score -= 10
            issues.append('Chưa thấy link Hủy đăng ký tường minh (NĐ 91/2020) — hệ thống sẽ tự chèn chân trang.')
    elif channel_type in ('sms', 'zalo_zns'):
        info = sms_info or analyze_sms_segments(body)
        if info.get('encoding') == 'UCS-2':
            score -= 14
            issues.append(f'Tin nhắn dùng bảng mã UCS-2 ({info.get("segment_count", 1)} phân đoạn) — chi phí cao gấp ~2.2 lần GSM-7.')
        if info.get('segment_count', 1) > 2:
            score -= 10
            issues.append(f'Tin nhắn quá dài ({info.get("segment_count")} phân đoạn) — nên rút gọn dưới 160 ký tự.')
        if 'tc' not in full_low and 'tu choi' not in full_low and 'từ chối' not in full_low:
            score -= 8
            issues.append('Nên bổ sung cú pháp từ chối (VD: Soan TC gui 19001234) để chuẩn NĐ 91/2020.')

    score = max(0, min(100, int(score)))
    if score >= 85:
        grade = 'A'
    elif score >= 70:
        grade = 'B'
    elif score >= 55:
        grade = 'C'
    else:
        grade = 'D'
    return {
        'score': score,
        'grade': grade,
        'issues': issues,
    }


def generate_ab_variant_b(env, content_a):
    """Sinh Biến thể B đối chứng cho A/B Testing (DLP + ép state='draft' Human-in-the-loop)."""
    guard = env['ai.security.guard']
    guard.check_kill_switch_and_rate_limit()
    llm = env['ai.llm.service']
    cfg = llm.get_config()
    budget_info = guard.check_monthly_token_budget()

    if content_a.ab_variant == 'none':
        content_a.write({'ab_variant': 'A', 'ab_split_pct': 50})

    camp = content_a.campaign_id
    safe_camp = guard.mask_free_text_pii(camp.name or 'DaiNam Tech ERP')
    safe_subj_a = guard.mask_free_text_pii(content_a.subject or '')
    safe_prods = guard.mask_free_text_pii(', '.join(camp.product_ids.mapped('name')[:3]) or 'Giải pháp DaiNam Tech ERP')

    gen_subj = ''
    gen_body = ''
    tokens_used = 0

    if cfg.get('api_key') and not budget_info.get('over_budget'):
        try:
            if content_a.channel_type == 'email':
                ch_rule = (
                    'Trường "body" là HTML gọn gàng dùng inline CSS chuẩn B2B (font sạch, không emoji), '
                    'có lời chào {{ name | default:"Quý Đối tác" }}, 2–3 điểm lợi ích đo lường được, '
                    'nút CTA <a href="{{ card_url }}" data-dn-cta="1" style="display:inline-block;background:#0f766e;color:#ffffff;padding:12px 24px;border-radius:999px;text-decoration:none;font-weight:700;">...</a> '
                    'và liên kết <a href="{{ unsubscribe_url }}">hủy đăng ký</a>.'
                )
            elif content_a.channel_type == 'sms':
                ch_rule = (
                    'Trường "body" là tin nhắn SMS tiếng Việt KHÔNG DẤU (chuẩn GSM-7 <= 155 ký tự), '
                    'bắt đầu bằng [DAINAM TECH], có biến {{ name | default:"Quy khach" }} và kết thúc bằng "Soan TC gui 19006868 de tu choi.".'
                )
            else:
                ch_rule = (
                    'Trường "body" là văn bản gọn gàng 3–5 dòng (không emoji rườm rà), có {{ name | default:"Quý Đối tác" }} và {{ card_url }}.'
                )
            sys_msg = (
                'Bạn là chuyên gia tối ưu chuyển đổi A/B Testing B2B IT của DaiNam Tech ERP. '
                'Hãy tạo BIẾN THỂ B khác hẳn góc tiếp cận của Biến thể A (nhấn mạnh ROI thực tế, rút gọn thao tác & kêu gọi đặt lịch Demo 1-1). '
                f'Trả về DUY NHẤT 1 đối tượng JSON {{"subject": "...", "body": "..."}}. {ch_rule} '
                'Không dùng từ khóa spam, không bịa mức giảm giá vô căn cứ.'
            )
            user_msg = (
                f'Kênh: {content_a.channel_type}. Chiến dịch: {safe_camp}. Sản phẩm: {safe_prods}. '
                f'Tiêu đề Bản A: "{safe_subj_a}". Hãy tạo Biến thể B ấn tượng và khác biệt hơn.'
            )
            res = llm._call_api(cfg, [
                {'role': 'system', 'content': sys_msg},
                {'role': 'user', 'content': user_msg},
            ])
            tokens_used = _extract_llm_tokens(res)
            raw = (res['choices'][0]['message'].get('content') or '').strip()
            parsed = _ensure_json_dict(raw) or {}
            gen_subj = (parsed.get('subject') or '').strip()
            gen_body = (parsed.get('body') or '').strip()
        except Exception:
            gen_subj = ''
            gen_body = ''

    # Local B2B IT Variant B Copy Engine (chắc chắn chạy 100% không cần API Key)
    if not gen_body:
        camp_esc = html.escape(safe_camp)
        prod_esc = html.escape(safe_prods)
        if content_a.channel_type == 'email':
            gen_subj = f'Tối ưu 40% thời gian vận hành cùng {safe_prods} — {{{{ name | default:"Quý Đối tác" }}}}'
            gen_body = (
                f'<p style="margin:0 0 12px;">Kính gửi <strong>{{{{ name | default:"Quý Đối tác" }}}}</strong>,</p>'
                f'<p style="margin:0 0 16px;color:#334155;">Doanh nghiệp của Anh/Chị đang mất nhiều giờ mỗi tuần để tổng hợp báo cáo thủ công? '
                f'Trong chương trình <strong>{camp_esc}</strong>, DaiNam Tech mang đến lộ trình triển khai nhanh <strong>{prod_esc}</strong>:</p>'
                f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border-collapse:separate;border-spacing:8px 0;"><tr>'
                f'<td width="33%" style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#0f766e;">3.2x</div><div style="font-size:11px;color:#475569;">ROI kỳ vọng</div></td>'
                f'<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#1e40af;">-40%</div><div style="font-size:11px;color:#475569;">Giờ nhập liệu</div></td>'
                f'<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#0f172a;">1-1</div><div style="font-size:11px;color:#475569;">Kỹ sư đồng hành</div></td>'
                f'</tr></table>'
                f'<div style="text-align:center;margin:18px 0 16px;"><a href="{{{{ card_url }}}}" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#0f766e 0%,#1e40af 100%);background-color:#0f766e;color:#ffffff;padding:12px 26px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13.5px;">Nhận Suất Demo 1-1 Ngay &rarr;</a></div>'
                f'<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{{{ unsubscribe_url }}}}" style="color:#475569;text-decoration:underline;">tùy chỉnh kênh nhận tin hoặc hủy đăng ký</a> bất kỳ lúc nào.</p>'
            )
        elif content_a.channel_type in ('sms', 'zalo_zns'):
            gen_subj = f'SMS Ban B - {camp.code}'
            ascii_prod = _strip_accents(safe_prods)[:24]
            gen_body = (
                f'[DAINAM TECH] Tang {{{{ name | default:"Quy khach" }}}} lich Demo 1-1 {ascii_prod} '
                f'({camp.code}): {{{{ card_url }}}}. Soan TC gui 19006868 de tu choi.'
            )
        else:
            gen_subj = f'Đặc quyền {safe_prods} — {safe_camp}'
            gen_body = (
                f'Kính chào {{{{ name | default:"Quý Đối tác" }}}},\n\n'
                f'✓ Chương trình: {safe_camp}\n'
                f'✓ Giải pháp: {safe_prods} (tối ưu 40% thời gian vận hành)\n'
                f'✓ Hỗ trợ Demo 1-1 miễn phí cùng kỹ sư CNTT DaiNam Tech\n\n'
                f'Bấm xem chi tiết ngay: {{{{ card_url }}}}'
            )

    vals = {
        'name': f'{content_a.name} — Biến thể B (AI)',
        'campaign_id': camp.id,
        'channel_type': content_a.channel_type,
        'channel_account_id': content_a.channel_account_id.id if content_a.channel_account_id else False,
        'ab_variant': 'B',
        'ab_split_pct': 50,
        'subject': gen_subj or f'[Bản B] {content_a.subject or content_a.name}',
        'ai_generated': True,
        'ai_prompt_used': f'[A/B Variant B từ #{content_a.id}] Chiến dịch: {safe_camp}',
        'state': 'draft',  # BẮT BUỘC chờ con người duyệt
    }
    if content_a.channel_type == 'email':
        vals['body_html'] = gen_body
    else:
        vals['body_text'] = gen_body

    rec_b = env['mkt.content'].create(vals)
    guard.log_event(
        'chat',
        model_name='mkt.content',
        record_ids=[rec_b.id],
        summary=f'[AI-02] Tạo Biến thể B từ mẫu #{content_a.id} (khóa Draft): {rec_b.name}',
        status='ok',
        tokens_used=tokens_used,
    )
    return rec_b


# =============================================================================
# AI-03: PHÂN LOẠI Ý ĐỊNH SOCIAL INBOX & GỢI Ý CÂU TRẢ LỜI 1-CLICK
# =============================================================================

def classify_social_interaction(env, content, author_name=''):
    """Phân loại ý định bình luận/tin nhắn Social và sinh sẵn câu trả lời gợi ý chuyên nghiệp."""
    text = str(content or '').strip()
    low = text.lower()
    low_ascii = _strip_accents(low)
    who = (author_name or 'Anh/Chị').strip()

    intent = 'support'
    sentiment = 'neutral'
    for cand_intent, kws in SOCIAL_INTENT_RULES:
        matched = False
        for kw in kws:
            kw_low = kw.lower()
            if re.search(rf'(?<!\w){re.escape(kw_low)}(?!\w)', low, flags=re.UNICODE):
                matched = True
                break
            if ' ' in kw_low or len(kw_low) >= 5:
                kw_ascii = _strip_accents(kw_low)
                if re.search(rf'(?<!\w){re.escape(kw_ascii)}(?!\w)', low_ascii, flags=re.UNICODE):
                    matched = True
                    break
        if matched:
            intent = cand_intent
            break

    if intent == 'complaint':
        sentiment = 'negative'
    elif intent in ('purchase_intent', 'praise'):
        sentiment = 'positive'

    reply_templates = {
        'purchase_intent': (
            f'Chào {who}, cảm ơn bạn đã quan tâm tới giải pháp DaiNam Tech ERP! '
            f'Đội ngũ tư vấn đã ghi nhận yêu cầu báo giá/demo và sẽ gửi bảng chi tiết kèm lịch trải nghiệm 1-1 cho bạn ngay hôm nay. '
            f'Bạn vui lòng để lại SĐT hoặc Email để chuyên viên hỗ trợ nhanh nhất nhé.'
        ),
        'complaint': (
            f'Chào {who}, DaiNam Tech thành thật xin lỗi về trải nghiệm chưa tốt mà bạn đang gặp phải. '
            f'Hệ thống đã tự động chuyển phản ánh của bạn sang đội CSKH ưu tiên xử lý ngay và tạm dừng mọi tin quảng cáo liên quan. '
            f'Kỹ thuật viên sẽ liên hệ kiểm tra khắc phục trong vòng 30 phút tới.'
        ),
        'support': (
            f'Chào {who}, cảm ơn bạn đã nhắn tin cho DaiNam Tech! '
            f'Đội ngũ hỗ trợ kỹ thuật đã tiếp nhận câu hỏi của bạn và sẽ gửi hướng dẫn từng bước chi tiết ngay trong ít phút.'
        ),
        'praise': (
            f'Cảm ơn {who} đã tin tưởng và đánh giá tích cực giải pháp DaiNam Tech ERP! '
            f'Chúc doanh nghiệp của bạn vận hành ngày càng hiệu quả — nếu cần mở rộng thêm phân hệ nào, đội ngũ luôn sẵn sàng đồng hành.'
        ),
        'spam': '',
    }
    suggested_reply = reply_templates.get(intent, reply_templates['support'])

    # Nếu có API Key và chưa vượt ngân sách token (và không phải spam/install_mode), nâng cấp câu trả lời tự nhiên
    if intent != 'spam' and env and not env.context.get('install_mode') and not env.context.get('skip_ai_llm'):
        try:
            guard = env['ai.security.guard']
            llm = env['ai.llm.service']
            cfg = llm.get_config()
            if cfg.get('api_key') and not guard.check_monthly_token_budget().get('over_budget'):
                safe_text = guard.mask_free_text_pii(text[:350])
                res = llm._call_api(cfg, [
                    {
                        'role': 'system',
                        'content': (
                            'Bạn là chuyên viên chăm sóc khách hàng B2B IT của DaiNam Tech ERP. '
                            'Viết 1 câu trả lời lịch sự, ấm áp, đi thẳng vào giải pháp (2–3 câu tiếng Việt) cho tương tác mạng xã hội sau. '
                            'Nếu là hỏi mua/báo giá: mời để lại SĐT/Email hoặc đặt lịch Demo 1-1. '
                            'Nếu là khiếu nại: xin lỗi chân thành và cam kết kỹ thuật kiểm tra ngay trong 30 phút. '
                            'KHÔNG bịa đặt mức giá/khuyến mãi, KHÔNG dùng emoji rườm rà.'
                        ),
                    },
                    {'role': 'user', 'content': f'Khách: {who}. Ý định: {intent}. Nội dung: "{safe_text}"'},
                ])
                ai_reply = (res['choices'][0]['message'].get('content') or '').strip()
                if ai_reply:
                    suggested_reply = ai_reply[:600]
                guard.log_event(
                    'chat',
                    model_name='mkt.social.interaction',
                    summary=f'[AI-03] Gợi ý trả lời Social Inbox (intent={intent})',
                    status='ok',
                    tokens_used=_extract_llm_tokens(res),
                )
        except Exception:
            pass

    return {
        'intent': intent,
        'sentiment': sentiment,
        'suggested_reply': suggested_reply,
    }


# =============================================================================
# AI-04: TẠO PHÂN KHÚC KHÁCH HÀNG TỪ MÔ TẢ TIẾNG VIỆT (NL -> NO-CODE FILTERS)
# =============================================================================

def parse_vietnamese_to_segment_filters(env, prompt_text):
    """
    Chuyển mô tả tiếng Việt tự nhiên thành các trường Bộ lọc No-Code (whitelist) của `mkt.segment`.
    Tuyệt đối KHÔNG dùng eval() hay domain tự do -> an toàn 100% và xem trước được tệp ngay lập tức.
    """
    raw = str(prompt_text or '').strip()
    low = raw.lower()
    low_ascii = _strip_accents(low)
    reasons = []

    vals = {
        'target_model': 'khach_hang.customer',
        'preset_rule': 'custom',
        'is_dynamic': True,
        'use_visual_filters': True,
        'filter_churn_risk': 'any',
        'filter_min_orders': 0,
        'filter_min_lead_score': 0,
        'filter_dormant_days': 0,
        'filter_lead_interest': 'any',
        'filter_lead_source': 'any',
        'filter_require_channel': 'any',
    }

    # 1. Nhận diện nhanh các preset chuyên sâu B2B
    if any(k in low_ascii for k in ('hoa don chua thanh toan', 'no qua han', 'cong no', 'chua tra tien')):
        vals['preset_rule'] = 'unpaid_invoice_customers'
        vals['use_visual_filters'] = False
        return {'vals': vals, 'summary': 'Áp dụng phân khúc B2B: Khách hàng có Hóa đơn chưa thanh toán / quá hạn.'}

    # 2. Nguồn đối tượng (Khách hàng / Lead / Cả hai)
    is_lead = any(k in low_ascii for k in ('lead', 'tiem nang', 'chua mua hang', 'khach moi'))
    is_cust = any(k in low_ascii for k in ('khach hang', 'don hang', 'roi bo', 'churn', 'ngu dong', 'vip', 'da mua'))
    if is_lead and is_cust and any(k in low_ascii for k in ('va lead', 'hop nhat', 'ca hai', 'toan bo')):
        vals['target_model'] = 'both'
        reasons.append('Đối tượng: Hợp nhất Khách hàng & Lead')
    elif is_lead and not is_cust:
        vals['target_model'] = 'khach_hang.potential_customer'
        reasons.append('Đối tượng: Khách hàng tiềm năng (Lead)')
    else:
        vals['target_model'] = 'khach_hang.customer'
        reasons.append('Đối tượng: Khách hàng chính thức (CRM)')

    # 3. Nguy cơ rời bỏ (Churn Risk)
    if any(k in low_ascii for k in ('roi bo cao', 'churn cao', 'churn high', 'nguy co cao', 'sap roi bo')):
        vals['filter_churn_risk'] = 'high'
        reasons.append('Nguy cơ rời bỏ: Cao')
    elif any(k in low_ascii for k in ('roi bo trung binh', 'churn medium', 'nguy co trung binh')):
        vals['filter_churn_risk'] = 'medium'
        reasons.append('Nguy cơ rời bỏ: Trung bình')
    elif any(k in low_ascii for k in ('on dinh', 'rui ro thap', 'churn low')):
        vals['filter_churn_risk'] = 'low'
        reasons.append('Nguy cơ rời bỏ: Thấp (Ổn định)')

    # 4. Số đơn hàng tối thiểu
    m_ord = re.search(r'(?:tu|tren|it nhat|>=|>)\s*(\d+)\s*don', low_ascii)
    if not m_ord:
        m_ord = re.search(r'(\d+)\s*don\s*(?:hang)?\s*(?:tro len)?', low_ascii)
    if m_ord:
        n_ord = max(1, int(m_ord.group(1)))
        vals['filter_min_orders'] = n_ord
        reasons.append(f'Số đơn hàng >= {n_ord}')
    elif 'vip' in low_ascii:
        vals['filter_min_orders'] = 1
        reasons.append('Khách VIP (Số đơn hàng >= 1)')

    # 5. Số ngày ngủ đông / chưa quay lại mua
    m_dorm = re.search(r'(\d+)\s*ngay', low_ascii)
    if m_dorm and any(k in low_ascii for k in ('ngu dong', 'chua mua', 'chua quay lai', 'khong phat sinh', 'lau')):
        days = max(1, int(m_dorm.group(1)))
        vals['filter_dormant_days'] = days
        reasons.append(f'Ngủ đông >= {days} ngày chưa mua mới')
    elif 'ngu dong' in low_ascii:
        vals['filter_dormant_days'] = 60
        reasons.append('Ngủ đông >= 60 ngày chưa mua mới')

    # 6. Điểm tương tác (Lead Score)
    m_score = re.search(r'(?:diem|score)[^0-9]{0,16}(\d+)', low_ascii)
    if m_score:
        sc = max(1, int(m_score.group(1)))
        vals['filter_min_lead_score'] = sc
        reasons.append(f'Điểm tương tác >= {sc}')

    # 7. Mức quan tâm & nguồn Lead
    if any(k in low_ascii for k in ('quan tam cao', 'lead nong', 'hot lead')):
        vals['filter_lead_interest'] = 'high'
        reasons.append('Mức quan tâm Lead: Cao')
    elif 'quan tam trung binh' in low_ascii:
        vals['filter_lead_interest'] = 'medium'
        reasons.append('Mức quan tâm Lead: Trung bình')

    if any(k in low_ascii for k in ('quang cao', 'marketing', 'ads', 'facebook', 'linkedin')):
        vals['filter_lead_source'] = 'advertising'
        reasons.append('Nguồn Lead: Quảng cáo / Marketing')
    elif any(k in low_ascii for k in ('tu tim', 'website', 'web', 'google')):
        vals['filter_lead_source'] = 'self_search'
        reasons.append('Nguồn Lead: Tự tìm kiếm / Website')
    elif 'gioi thieu' in low_ascii or 'referral' in low_ascii:
        vals['filter_lead_source'] = 'referral'
        reasons.append('Nguồn Lead: Giới thiệu')

    # 8. Điều kiện kênh liên hệ bắt buộc
    if 'telegram' in low_ascii:
        vals['filter_require_channel'] = 'telegram'
        reasons.append('Bắt buộc có Telegram Chat ID')
    elif any(k in low_ascii for k in ('zalo', 'sms', 'so dien thoai', 'sdt')):
        vals['filter_require_channel'] = 'phone'
        reasons.append('Bắt buộc có SĐT hợp lệ (E.164)')
    elif 'email' in low_ascii:
        vals['filter_require_channel'] = 'email'
        reasons.append('Bắt buộc có Email hợp lệ')

    return {
        'vals': vals,
        'summary': 'AI đã phân tích tiêu chí: ' + ' | '.join(reasons),
    }


# =============================================================================
# AI-05: GỢI Ý KHUNG GIỜ VÀNG (STO) + Z-TEST A/B + CHẨN ĐOÁN ROI
# =============================================================================

def _two_proportion_z_confidence(s1, n1, s2, n2):
    """Tính độ tin cậy thống kê (0-99.9%) cho A/B Testing bằng Two-Proportion Z-test (chỉ dùng math.erfc)."""
    if n1 < 1 or n2 < 1:
        return 0.0
    p1 = s1 / n1
    p2 = s2 / n2
    p_pool = (s1 + s2) / (n1 + n2)
    se = math.sqrt(max(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2), 0.0))
    if se <= 1e-9:
        return 0.0
    z = abs(p1 - p2) / se
    p_val = math.erfc(z / math.sqrt(2.0))
    conf = round(max(0.0, min(99.9, (1.0 - p_val) * 100.0)), 1)
    return conf


def analyze_send_time_and_roi(env, campaign):
    """Phân tích khung giờ vàng gửi tin (STO), độ tin cậy Z-test A/B và chẩn đoán nguyên nhân ROI/CTR."""
    Event = env['mkt.tracking.event'].sudo()
    Dispatch = env['mkt.dispatch.queue'].sudo()

    # 1. Send-Time Optimization (Histogram 07:00 - 21:00 giờ VN từ tương tác thật)
    events = Event.search([
        ('campaign_id', '=', campaign.id),
        ('event_type', 'in', ('open', 'click', 'reply')),
        ('is_suspected_bot', '=', False),
    ], limit=500)
    scope_label = 'dữ liệu tương tác của chiến dịch này'
    if len(events) < 5:
        events = Event.search([
            ('event_type', 'in', ('open', 'click', 'reply')),
            ('is_suspected_bot', '=', False),
        ], limit=1000)
        scope_label = 'lịch sử tương tác toàn hệ thống'

    hour_buckets = {}
    for ev in events:
        if not ev.occurred_at:
            continue
        dt_utc = ev.occurred_at.replace(tzinfo=timezone.utc) if ev.occurred_at.tzinfo is None else ev.occurred_at
        hr_vn = dt_utc.astimezone(VN_TZ).hour
        if 7 <= hr_vn <= 21:
            hour_buckets[hr_vn] = hour_buckets.get(hr_vn, 0) + 1

    if hour_buckets:
        best_hour = max(hour_buckets.items(), key=lambda kv: (kv[1], -abs(kv[0] - 9)))[0]
        total_ev = sum(hour_buckets.values())
        share_pct = round((hour_buckets[best_hour] / max(total_ev, 1)) * 100.0, 1)
        sto_note = (
            f'Khung giờ vàng đề xuất: {best_hour:02d}:00 – {best_hour + 1:02d}:00 (giờ VN), '
            f'chiếm {share_pct}% lượt mở/nhấn thật dựa trên {total_ev} tương tác ({scope_label}).'
        )
    else:
        best_hour = 9
        sto_note = (
            'Chưa có đủ lịch sử tương tác — đề xuất khung giờ vàng chuẩn B2B IT Việt Nam: '
            '09:00 – 10:00 (Thứ 3 – Thứ 5, sau giờ họp đầu ngày).'
        )

    # 2. A/B Testing Statistical Confidence (Z-Test)
    ab_perf = campaign.get_ab_performance()
    n_a = ab_perf['A']['sent']
    n_b = ab_perf['B']['sent']
    if (ab_perf['A']['clicked'] + ab_perf['B']['clicked']) > 0:
        conf_pct = _two_proportion_z_confidence(ab_perf['A']['clicked'], n_a, ab_perf['B']['clicked'], n_b)
        metric_name = 'tỷ lệ Click (CTR)'
    else:
        conf_pct = _two_proportion_z_confidence(ab_perf['A']['opened'], n_a, ab_perf['B']['opened'], n_b)
        metric_name = 'tỷ lệ Mở (Open Rate)'

    if n_a == 0 and n_b == 0:
        ab_verdict = 'Chiến dịch chưa có dữ liệu phát hành A/B.'
    elif min(n_a, n_b) < 5:
        ab_verdict = (
            f'Bản {ab_perf["recommended_winner"]} đang dẫn trước theo {metric_name} '
            f'(độ tin cậy {conf_pct}%, cỡ mẫu A={n_a}, B={n_b} còn nhỏ — nên thu thêm tương tác trước khi chốt).'
        )
    elif conf_pct >= 90.0:
        ab_verdict = (
            f'Biến thể {ab_perf["recommended_winner"]} thắng rõ rệt theo {metric_name} '
            f'với độ tin cậy thống kê {conf_pct}% — khuyến nghị chốt ngay để gửi nhóm Holdout!'
        )
    else:
        ab_verdict = (
            f'Biến thể {ab_perf["recommended_winner"]} đang nhỉnh hơn theo {metric_name} '
            f'(độ tin cậy {conf_pct}% < 90%) — có thể theo dõi thêm hoặc chọn thủ công.'
        )

    # 3. Chẩn đoán nguyên nhân ROI / CTR & Đề xuất hành động
    diagnostics = []
    bot_cnt = Event.search_count([('campaign_id', '=', campaign.id), ('is_suspected_bot', '=', True)])
    real_cnt = Event.search_count([('campaign_id', '=', campaign.id), ('is_suspected_bot', '=', False)])
    if bot_cnt > 0 and (bot_cnt / max(bot_cnt + real_cnt, 1)) >= 0.25:
        diagnostics.append(f'Tỷ lệ click/mở từ Mail Scanner (Bot) cao ({bot_cnt} lượt) — số liệu báo cáo đã tự lọc sạch để phản ánh đúng thực tế.')

    skipped_cnt = Dispatch.search_count([('campaign_id', '=', campaign.id), ('state', '=', 'skipped_compliance')])
    if skipped_cnt > 0:
        diagnostics.append(f'Có {skipped_cnt} lượt bị chặn do thiếu Consent / tắt kênh / chạm ngưỡng mỏi tin — cân nhắc bổ sung kênh In-App hoặc chiến dịch xin Consent.')

    ucs2_contents = campaign.content_ids.filtered(lambda c: c.channel_type in ('sms', 'zalo_zns') and c.sms_encoding == 'UCS-2')
    if ucs2_contents:
        diagnostics.append(f'Có {len(ucs2_contents)} mẫu SMS dùng bảng mã UCS-2 làm đội chi phí — nên chuẩn hóa về GSM-7 không dấu trong Studio.')

    if campaign.roi_pct >= 100.0:
        diagnostics.append(f'ROI đạt {campaign.roi_pct:.1f}% (vượt điểm hòa vốn gấp đôi) — nên nhân bản chiến dịch hoặc mở rộng tệp phân khúc tương tự.')
    elif campaign.sent_count > 0 and campaign.lead_count == 0:
        diagnostics.append('Đã phát hành nhưng chưa phát sinh Lead CRM — kiểm tra lại lời kêu gọi hành động (CTA) và điểm chất lượng nội dung trên Studio.')

    if not diagnostics:
        diagnostics.append('Các chỉ số vận hành chiến dịch ổn định, không phát hiện điểm nghẽn bất thường.')

    return {
        'best_hour_vn': best_hour,
        'sto_note': sto_note,
        'ab_confidence_pct': conf_pct,
        'ab_verdict': ab_verdict,
        'diagnostics': diagnostics,
    }


# =============================================================================
# AI-06: AI CAMPAIGN BRIEF COPILOT & AI EXECUTIVE DIGEST (HYBRID + GOVERNANCE)
# =============================================================================

_GOAL_META = {
    'lead_gen': {
        'label': 'Thu hút Lead chất lượng (B2B)',
        'category': 'promotional',
        'utm_prefix': 'lead_gen',
        'cta_a': 'Đăng ký tư vấn 1-1',
        'cta_b': 'Nhận demo trực tiếp hôm nay',
    },
    'revenue_scale': {
        'label': 'Mở rộng doanh số & ROAS',
        'category': 'promotional',
        'utm_prefix': 'scale_rev',
        'cta_a': 'Xem bảng giá ưu đãi',
        'cta_b': 'Chốt gói triển khai sớm',
    },
    'cart_recovery': {
        'label': 'Thu hồi giỏ hàng bỏ quên',
        'category': 'promotional',
        'utm_prefix': 'cart_rec',
        'cta_a': 'Hoàn tất đơn hàng của bạn',
        'cta_b': 'Giữ ưu đãi trước khi hết hạn',
    },
    'retention_winback': {
        'label': 'Chăm sóc lại & Giữ chân khách cũ',
        'category': 'promotional',
        'utm_prefix': 'winback',
        'cta_a': 'Nhận rà soát hệ thống miễn phí',
        'cta_b': 'Đặt lịch chuyên gia 1-1',
    },
    'product_launch': {
        'label': 'Ra mắt sản phẩm / phiên bản mới',
        'category': 'promotional',
        'utm_prefix': 'launch',
        'cta_a': 'Khám phá tính năng mới',
        'cta_b': 'Trải nghiệm sớm phiên bản 2026',
    },
}


def _ensure_json_dict(raw_text):
    raw = str(raw_text or '').strip()
    if raw.startswith('```'):
        raw = raw.strip('`').strip()
        if raw.lower().startswith('json'):
            raw = raw[4:].strip()
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, dict) else {}


def generate_campaign_plan_from_brief(
    env,
    brief_text,
    goal='lead_gen',
    budget=10_000_000.0,
    target_roas=3.0,
    product_ids=None,
    channels=None,
    manager_id=False,
):
    """
    AI Campaign Brief Copilot:
    - Chặn Kill Switch, Rate Limit, Prompt Injection, Token Budget & che PII (ai_governance).
    - Tự đọc Learning Log quá khứ & lọc sản phẩm còn hàng (stock_quantity > 0).
    - Tạo mkt.campaign ở trạng thái `draft` (ab_test_sample_pct=20%), gắn phân khúc mục tiêu + [Auto] loại trừ.
    - Tạo sẵn Biến thể A + B (`draft`, chấm điểm Spam/NĐ 91), SMS/In-App tùy chọn, Card & Task KPI.
    """
    brief = str(brief_text or '').strip()
    if len(brief) < 6:
        raise UserError('Vui lòng nhập mô tả mục tiêu chiến dịch (tối thiểu 6 ký tự).')

    guard = env['ai.security.guard']
    guard.check_kill_switch_and_rate_limit()
    inj_msg = guard.check_prompt_injection(brief)
    if inj_msg:
        raise UserError(inj_msg)

    goal_key = goal if goal in _GOAL_META else 'lead_gen'
    gmeta = _GOAL_META[goal_key]
    budget_val = max(1_000_000.0, float(budget or 10_000_000.0))
    roas_val = max(0.5, float(target_roas or 3.0))
    company = env.company
    comp_dom = ['|', ('company_id', '=', False), ('company_id', '=', company.id)]

    # 1. Đọc bộ nhớ Learning Log gần nhất để kế thừa kênh/giờ thắng (ưu tiên chiến dịch đã qua Learning Phase)
    learn_rows = env['mkt.learning.log'].sudo().search(
        comp_dom + [('learning_phase_ready', '=', True)], order='roas desc, analyzed_at desc', limit=5
    )
    if not learn_rows:
        learn_rows = env['mkt.learning.log'].sudo().search(comp_dom, order='roas desc, analyzed_at desc', limit=5)
    win_ch = 'email'
    win_hr = '09:00–10:00'
    hist_roas = 0.0
    if learn_rows:
        win_ch = learn_rows[0].winning_channel or 'email'
        win_hr = learn_rows[0].winning_hour_vn or '09:00–10:00'
        roas_list = [r.roas for r in learn_rows if r.roas > 0]
        hist_roas = round(sum(roas_list) / len(roas_list), 2) if roas_list else 0.0

    # 2. Lọc sản phẩm còn hàng (không bao giờ chọn sản phẩm hết kho)
    Product = env['khach_hang.product'].sudo()
    in_stock_domain = [('stock_quantity', '>', 0)]
    if product_ids:
        clean_pids = [int(pid) for pid in product_ids if str(pid).isdigit()]
        chosen_prods = Product.search([('id', 'in', clean_pids)] + in_stock_domain) if clean_pids else Product.browse()
    else:
        chosen_prods = Product.browse()
    if not chosen_prods:
        all_in_stock = Product.search(in_stock_domain, limit=25)
        brief_low_ascii = _strip_accents(brief.lower())
        matched_prods = all_in_stock.filtered(
            lambda p: any(tok in brief_low_ascii for tok in _strip_accents((p.name or '').lower()).split() if len(tok) >= 4)
        )[:2]
        chosen_prods = matched_prods or all_in_stock[:2]

    prod_names = ', '.join(chosen_prods.mapped('name')[:3]) or 'Giải pháp DaiNam Tech ERP'

    # 3. Mask PII TRƯỚC khi tạo tên phân khúc (P0-1 FIX) & gắn tệp Loại trừ [Auto]
    safe_brief = guard.mask_free_text_pii(brief)
    Seg = env['mkt.segment'].sudo()
    parsed_seg = parse_vietnamese_to_segment_filters(env, safe_brief)
    seg_vals = dict(parsed_seg['vals'])
    seg_name = f'[AI] {safe_brief[:42].strip()}'
    existing_seg = Seg.search([('name', '=', seg_name), ('company_id', '=', company.id)], limit=1)
    if existing_seg:
        target_seg = existing_seg
    else:
        seg_vals.update({'name': seg_name, 'company_id': company.id})
        target_seg = Seg.create(seg_vals)

    excl_seg = Seg.search([
        ('name', '=', '[Auto] Loại trừ Đã mua / CX âm / DNC'),
        ('company_id', '=', company.id),
    ], limit=1)
    if not excl_seg:
        excl_seg = Seg.create({
            'name': '[Auto] Loại trừ Đã mua / CX âm / DNC',
            'target_model': 'khach_hang.customer',
            'preset_rule': 'custom',
            'is_dynamic': False,
            'company_id': company.id,
        })

    # 4. Hybrid LLM / Local B2B IT Strategist
    safe_prods = guard.mask_free_text_pii(prod_names)
    llm = env['ai.llm.service']
    cfg = llm.get_config()
    budget_info = guard.check_monthly_token_budget()
    tokens_used = 0
    mode_used = 'local_hybrid'
    plan_data = {}

    if cfg.get('api_key') and not budget_info.get('over_budget') and not env.context.get('skip_ai_llm'):
        try:
            sys_msg = (
                'Bạn là Giám đốc Marketing B2B IT (CMO) của DaiNam Tech ERP. '
                'Từ brief chiến dịch, hãy trả về DUY NHẤT 1 đối tượng JSON hợp lệ có các khóa: '
                'campaign_name, rationale, email_subject_a, email_body_a, email_subject_b, email_body_b, '
                'sms_text, card_header, card_cta. '
                'YÊU CẦU CHẤT LƯỢNG:\n'
                '- email_body_a và email_body_b là HTML sạch dùng inline CSS chuẩn doanh nghiệp (KHÔNG emoji), có lời chào {{ name | default:"Quý Đối tác" }}, '
                '2–3 gạch đầu dòng lợi ích đo lường được, nút CTA <a href="{{ card_url }}" data-dn-cta="1" style="display:inline-block;background:#1e40af;color:#ffffff;padding:12px 24px;border-radius:999px;text-decoration:none;font-weight:700;">...</a> '
                'và liên kết <a href="{{ unsubscribe_url }}">hủy đăng ký</a>.\n'
                '- sms_text là tiếng Việt KHÔNG DẤU (GSM-7 <= 155 ký tự), bắt đầu bằng [DAINAM TECH] và kết thúc bằng "Soan TC gui 19006868 de tu choi.".\n'
                '- rationale ngắn gọn 3 gạch đầu dòng chiến lược.\n'
                '- Không dùng từ khóa spam, không bịa khuyến mãi vô căn cứ, tuân thủ Nghị định 91/2020/NĐ-CP.'
            )
            user_msg = (
                f'Mục tiêu: {gmeta["label"]}. Brief: "{safe_brief}". '
                f'Sản phẩm còn hàng: {safe_prods}. Ngân sách: {budget_val:,.0f} VNĐ. '
                f'ROAS mục tiêu: {roas_val:.1f}x. Kênh thắng lịch sử: {win_ch} ({win_hr}).'
            )
            res = llm._call_api(cfg, [
                {'role': 'system', 'content': sys_msg},
                {'role': 'user', 'content': user_msg},
            ])
            tokens_used = _extract_llm_tokens(res)
            plan_data = _ensure_json_dict(res['choices'][0]['message'].get('content') or '')
            if plan_data.get('campaign_name') and plan_data.get('email_body_a'):
                mode_used = 'llm'
        except Exception:
            plan_data = {}

    suffix = secrets.token_hex(2).upper()
    camp_code = f'MKT-AI-{fields.Date.context_today(env.user).strftime("%y%m%d")}-{suffix}'
    brief_low = brief.lower()
    utm_src = 'facebook' if ('facebook' in brief_low or 'meta' in brief_low or 'fb ' in brief_low) else 'dainam_mkt_hub'
    utm_med = 'cpc' if utm_src == 'facebook' else 'omnichannel'

    camp_name = (plan_data.get('campaign_name') or '').strip()[:120] or f'[AI] {gmeta["label"]} — {prod_names[:48]}'
    rationale_text = (plan_data.get('rationale') or '').strip()
    if not rationale_text:
        hist_line = (
            f'Kế thừa bộ nhớ học máy: kênh hiệu quả nhất "{win_ch}", giờ vàng {win_hr} (ROAS lịch sử TB {hist_roas:.2f}x).'
            if learn_rows else
            'Chưa có lịch sử Learning Log — áp dụng cấu hình chuẩn B2B IT VN (khung giờ vàng 09:00–10:00, Holdout A/B 20%).'
        )
        rationale_text = (
            f'Mục tiêu: {gmeta["label"]} | Ngân sách: {budget_val:,.0f} ₫ | ROAS mục tiêu: {roas_val:.1f}x.\n'
            f'Sản phẩm chọn lọc (còn hàng): {safe_prods}.\n'
            f'Phân khúc mục tiêu: {parsed_seg["summary"]}\n'
            f'An toàn tự động: Đã gắn tệp loại trừ "{excl_seg.name}", khóa Draft chờ duyệt & bật Learning Phase 3 ngày.\n'
            f'{hist_line}'
        )

    prod_esc = html.escape(safe_prods)
    subj_a = (plan_data.get('email_subject_a') or '').strip() or f'[{camp_code}] Giải pháp {safe_prods[:42]} cho {{{{ name | default:"Anh/Chị" }}}}'
    body_a = (plan_data.get('email_body_a') or '').strip() or (
        f'<p>Kính chào <b>{{{{ name | default:"Anh/Chị" }}}}</b>,</p>'
        f'<p>Trong chiến dịch <b>{html.escape(camp_name)}</b>, DaiNam Tech đề xuất giải pháp <b>{prod_esc}</b> '
        f'giúp chuẩn hóa dữ liệu CRM, bán hàng và Marketing trên một nền tảng duy nhất.</p>'
        f'<p style="margin:16px 0;"><a href="{{{{ card_url }}}}" style="background:#1f7a6c;color:#fff;padding:10px 20px;border-radius:8px;text-decoration:none;font-weight:600;">{html.escape(gmeta["cta_a"])}</a></p>'
        f'<p style="font-size:12px;color:#64748b;">Không còn nhu cầu? <a href="{{{{ unsubscribe_url }}}}">Hủy đăng ký tại đây</a>.</p>'
    )
    subj_b = (plan_data.get('email_subject_b') or '').strip() or f'Tối ưu hiệu quả vận hành cùng {safe_prods[:40]} — {{{{ name | default:"Anh/Chị" }}}}'
    body_b = (plan_data.get('email_body_b') or '').strip() or (
        f'<p>Chào <b>{{{{ name | default:"Anh/Chị" }}}}</b>,</p>'
        f'<p>Tiết kiệm thời gian tổng hợp báo cáo thủ công và theo dõi sát ROAS thực với <b>{prod_esc}</b>.</p>'
        f'<ul><li>Tự động hóa phễu Marketing – CRM – Đơn hàng.</li><li>Bảo vệ dữ liệu cá nhân theo Luật 91/2025/QH15.</li></ul>'
        f'<p style="margin:16px 0;"><a href="{{{{ card_url }}}}" style="background:#2f5578;color:#fff;padding:10px 20px;border-radius:8px;text-decoration:none;font-weight:600;">{html.escape(gmeta["cta_b"])}</a></p>'
        f'<p style="font-size:12px;color:#64748b;">Từ chối nhận tin: <a href="{{{{ unsubscribe_url }}}}">Hủy đăng ký tại đây</a>.</p>'
    )
    if 'unsubscribe' not in body_a.lower() and 'hủy đăng ký' not in body_a.lower():
        body_a += '<p style="font-size:12px;color:#64748b;"><a href="{{ unsubscribe_url }}">Hủy đăng ký tại đây</a>.</p>'
    if 'unsubscribe' not in body_b.lower() and 'hủy đăng ký' not in body_b.lower():
        body_b += '<p style="font-size:12px;color:#64748b;"><a href="{{ unsubscribe_url }}">Hủy đăng ký tại đây</a>.</p>'

    # P0-1 FIX: Sanitize HTML sinh bởi LLM/Hybrid chống Stored XSS
    body_a = str(html_sanitize(body_a, sanitize_style=True, strip_classes=False))
    body_b = str(html_sanitize(body_b, sanitize_style=True, strip_classes=False))
    camp_name = re.sub(r'<[^>]+>', '', camp_name).strip()[:120]
    subj_a = re.sub(r'<[^>]+>', '', subj_a).strip()[:200]
    subj_b = re.sub(r'<[^>]+>', '', subj_b).strip()[:200]

    # 5. Tạo chiến dịch nháp (draft) & nội dung A/B (draft)
    camp = env['mkt.campaign'].create({
        'name': camp_name,
        'code': camp_code,
        'utm_campaign': f'ai_{gmeta["utm_prefix"]}_{suffix.lower()}',
        'utm_source': utm_src,
        'utm_medium': utm_med,
        'campaign_category': gmeta['category'],
        'require_consent': True,
        'budget': budget_val,
        'target_roas': roas_val,
        'min_learning_days': 3,
        'ab_test_sample_pct': 20,
        'ai_generated': True,
        'ai_brief_summary': rationale_text,
        'description': safe_brief,
        'manager_id': manager_id or False,
        'product_ids': [(6, 0, chosen_prods.ids)] if chosen_prods else [],
        'segment_ids': [(6, 0, [target_seg.id])],
        'exclude_segment_ids': [(6, 0, [excl_seg.id])],
        'company_id': company.id,
        'state': 'draft',
    })

    Ch = env['mkt.channel.account'].sudo()
    ch_email = Ch.search([('channel_type', '=', 'email'), ('active', '=', True)], limit=1)
    Content = env['mkt.content'].sudo()
    Content.create({
        'name': f'Email Bản A — {camp.code}',
        'campaign_id': camp.id,
        'channel_type': 'email',
        'channel_account_id': ch_email.id if ch_email else False,
        'ab_variant': 'A',
        'ab_split_pct': 50,
        'subject': subj_a,
        'body_html': body_a,
        'ai_generated': True,
        'ai_prompt_used': f'[AI Copilot {mode_used}] {safe_brief[:200]}',
        'state': 'draft',
    })
    Content.create({
        'name': f'Email Bản B — {camp.code}',
        'campaign_id': camp.id,
        'channel_type': 'email',
        'channel_account_id': ch_email.id if ch_email else False,
        'ab_variant': 'B',
        'ab_split_pct': 50,
        'subject': subj_b,
        'body_html': body_b,
        'ai_generated': True,
        'ai_prompt_used': f'[AI Copilot {mode_used}] {safe_brief[:200]}',
        'state': 'draft',
    })

    req_channels = [str(c).lower() for c in (channels or [])]
    if 'sms' in req_channels:
        ch_sms = Ch.search([('channel_type', '=', 'sms'), ('active', '=', True)], limit=1)
        ascii_prod = _strip_accents(safe_prods)[:24]
        sms_txt = _strip_accents(plan_data.get('sms_text') or '') or (
            f'DaiNam Tech: {{{{ name | default:"Anh/Chi" }}}} xem giai phap {ascii_prod} ({camp.code}): '
            f'{{{{ card_url }}}}. Soan TC gui 19001234 de tu choi.'
        )
        if 'tc' not in sms_txt.lower():
            sms_txt = sms_txt.rstrip('. ') + '. Soan TC gui 19001234 de tu choi.'
        Content.create({
            'name': f'SMS — {camp.code}',
            'campaign_id': camp.id,
            'channel_type': 'sms',
            'channel_account_id': ch_sms.id if ch_sms else False,
            'subject': f'SMS {camp.code}',
            'body_text': sms_txt[:158],
            'ai_generated': True,
            'ai_prompt_used': f'[AI Copilot {mode_used}] SMS draft',
            'state': 'draft',
        })
    if 'in_app' in req_channels:
        ch_inapp = Ch.search([('channel_type', '=', 'in_app'), ('active', '=', True)], limit=1)
        Content.create({
            'name': f'In-App — {camp.code}',
            'campaign_id': camp.id,
            'channel_type': 'in_app',
            'channel_account_id': ch_inapp.id if ch_inapp else False,
            'subject': camp_name[:80],
            'body_text': safe_brief[:280],
            'ai_generated': True,
            'state': 'draft',
        })

    env['mkt.card.config'].sudo().create({
        'name': f'Thẻ VIP — {camp.code}',
        'campaign_id': camp.id,
        'layout_theme': 'nordic_slate',
        'header_template': (plan_data.get('card_header') or f'{prod_names[:42]}')[:80],
        'subheader_template': safe_brief[:135],
        'cta_label': (plan_data.get('card_cta') or gmeta['cta_a'])[:32],
    })
    camp.action_generate_campaign_tasks()

    guard.log_event(
        'create',
        model_name='mkt.campaign',
        record_ids=[camp.id],
        summary=f'[AI-06 Brief Copilot ({mode_used})] Tạo chiến dịch nháp {camp.code} (ROAS mục tiêu {roas_val:.1f}x, {len(chosen_prods)} SP còn hàng).',
        status='ok',
        tokens_used=tokens_used,
    )
    return camp


def generate_ai_executive_digest(env, company_ids=None, window_days=30):
    """Tổng hợp báo cáo điều hành AI (Blended MER, Meta ROAS/EMQ, tỷ lệ duyệt AI, điểm nghẽn & 3 hành động cần duyệt)."""
    guard = env['ai.security.guard']
    guard.check_kill_switch_and_rate_limit()

    cids = list(company_ids) if company_ids else [env.company.id]
    comp_dom = ['|', ('company_id', '=', False), ('company_id', 'in', cids)]
    cutoff = datetime.utcnow() - timedelta(days=int(window_days or 30))

    ins_rows = env['mkt.ads.insight.daily'].sudo().search(comp_dom + [('date', '>=', cutoff.date())])
    disp_dom = ['|', ('campaign_id', '=', False), '|', ('campaign_id.company_id', '=', False), ('campaign_id.company_id', 'in', cids)]
    disp_rows = env['mkt.dispatch.queue'].sudo().search(disp_dom + [('create_date', '>=', cutoff)])
    Order = env['khach_hang.order'].sudo()
    ord_dom = order_window_domain(cutoff)
    if 'company_id' in Order._fields:
        ord_dom += ['|', ('company_id', '=', False), ('company_id', 'in', cids)]
    ord_rows = Order.search(ord_dom)

    ads_spend = sum(ins_rows.mapped('spend'))
    dispatch_cost = sum(disp_rows.mapped('actual_cost'))
    total_spend = ads_spend + dispatch_cost
    total_rev = sum(ord_rows.mapped('total_amount'))
    blended_mer = round(total_rev / total_spend, 2) if total_spend > 0 else 0.0

    attr_map = compute_attributed_revenues(env, attribution_model='last_touch', order_since=cutoff)
    meta_cids = list(set(ins_rows.mapped('campaign_id').ids))
    meta_rev = sum(attr_map.get(cid, {}).get('revenue', 0.0) for cid in meta_cids)
    meta_roas = round(meta_rev / ads_spend, 2) if ads_spend > 0 else 0.0

    capi_rows = env['mkt.meta.capi.log'].sudo().search(comp_dom + [('occurred_at', '>=', cutoff)])
    avg_emq = round(sum(capi_rows.mapped('emq_score')) / len(capi_rows), 1) if capi_rows else 0.0

    Rec = env['mkt.optimization.recommendation'].sudo()
    applied_cnt = Rec.search_count(comp_dom + [('state', '=', 'applied')])
    dismissed_cnt = Rec.search_count(comp_dom + [('state', '=', 'dismissed')])
    decided = applied_cnt + dismissed_cnt
    approval_rate = round((applied_cnt / decided) * 100.0, 1) if decided > 0 else 0.0

    prio_rank = {'high': 0, 'medium': 1, 'low': 2}
    pending_recs = sorted(
        Rec.search(comp_dom + [('state', '=', 'pending')], order='id desc', limit=20),
        key=lambda r: (prio_rank.get(r.priority, 9), -r.id),
    )[:3]
    learn_rows = env['mkt.learning.log'].sudo().search(comp_dom + [('analyzed_at', '>=', cutoff)], order='analyzed_at desc, id desc', limit=6)
    bottlenecks = {}
    for l in learn_rows:
        if l.bottleneck_code and l.bottleneck_code != 'healthy':
            bottlenecks[l.bottleneck_code] = bottlenecks.get(l.bottleneck_code, 0) + 1
    top_bn = sorted(bottlenecks.items(), key=lambda kv: -kv[1])[:3]

    metrics = {
        'window_days': int(window_days or 30),
        'total_revenue': round(total_rev, 0),
        'total_spend': round(total_spend, 0),
        'ads_spend': round(ads_spend, 0),
        'blended_mer': blended_mer,
        'meta_roas': meta_roas,
        'avg_emq': avg_emq,
        'applied_count': applied_cnt,
        'dismissed_count': dismissed_cnt,
        'ai_approval_rate': approval_rate,
        'pending_count': len(pending_recs),
    }

    lines = [
        f'### Báo cáo Điều hành AI Marketing ({metrics["window_days"]} ngày gần nhất)',
        f'- **Hiệu quả tổng thể:** Doanh thu thực ERP **{total_rev:,.0f} VNĐ** | Chi phí Marketing **{total_spend:,.0f} VNĐ** | Blended MER **{blended_mer:.2f}x**',
        f'- **Meta Ads & Tín hiệu CAPI:** Chi phí **{ads_spend:,.0f} VNĐ** | ROAS Meta **{meta_roas:.2f}x** | EMQ TB **{avg_emq:.1f}/10** ({len(capi_rows)} sự kiện CAPI)',
        f'- **Độ tin cậy AI MOps:** Tỷ lệ duyệt đề xuất **{approval_rate:.1f}%** ({applied_cnt} đã áp dụng / {dismissed_cnt} bỏ qua)',
    ]
    if top_bn:
        lines.append('- **Điểm nghẽn cần theo dõi:** ' + ', '.join(f'`{k}` ({v})' for k, v in top_bn))
    if pending_recs:
        lines.append('- **Ưu tiên duyệt ngay:**')
        for idx, r in enumerate(pending_recs, 1):
            lines.append(f'  {idx}. **[{r.priority.upper()}]** {r.title} ({r.campaign_id.code or r.campaign_id.name})')
    else:
        lines.append('> **Trạng thái:** Không còn đề xuất nào đang chờ duyệt — hệ thống vận hành ổn định.')
    digest_text = '\n'.join(lines)

    tokens_used = 0
    mode_used = 'local_hybrid'
    llm = env['ai.llm.service']
    cfg = llm.get_config()
    if cfg.get('api_key') and not guard.check_monthly_token_budget().get('over_budget') and not env.context.get('skip_ai_llm'):
        try:
            res = llm._call_api(cfg, [
                {
                    'role': 'system',
                    'content': (
                        'Bạn là Giám đốc Tăng trưởng (VP Growth) báo cáo nhanh cho CEO DaiNam Tech ERP.\n'
                        'Viết bản tóm tắt tiếng Việt sắc bén bằng Markdown gồm 3 ý ngắn gọn:\n'
                        '- **Hiệu quả tổng thể & Blended MER**\n'
                        '- **Meta Ads & Chất lượng tín hiệu CAPI**\n'
                        '- **Hành động ưu tiên cần CEO duyệt ngay**\n'
                        'Kết thúc bằng 1 dòng blockquote `> **Khuyến nghị điều hành:** ...`.\n'
                        'BẮT BUỘC GIỮ NGUYÊN 100% số liệu đã cung cấp, KHÔNG bịa thêm số, KHÔNG dùng emoji.'
                    ),
                },
                {'role': 'user', 'content': digest_text},
            ])
            tokens_used = _extract_llm_tokens(res)
            ai_txt = (res['choices'][0]['message'].get('content') or '').strip()
            if ai_txt:
                digest_text = ai_txt
                mode_used = 'llm'
        except Exception:
            pass

    guard.log_event(
        'chat',
        model_name='mkt.learning.log',
        summary=f'[AI-06 Executive Digest ({mode_used})] MER={blended_mer:.2f}x, Meta ROAS={meta_roas:.2f}x, Approval={approval_rate:.1f}%',
        status='ok',
        tokens_used=tokens_used,
    )
    return {
        'digest_text': digest_text,
        'metrics': metrics,
        'mode': mode_used,
        'generated_at': fields.Datetime.to_string(fields.Datetime.now()),
    }
