# -*- coding: utf-8 -*-
"""Content Studio đa kênh (Email HTML, SMS/Zalo ZNS, Social Post, Card) + AI Draft qua DLP."""
import html
import json
from markupsafe import Markup
from odoo import models, fields, api
from odoo.exceptions import UserError
from odoo.tools.mail import html_sanitize
from ..services.content_validator import check_email_html, preflight_social_post, validate_zns_template
from ..services.normalizer import analyze_sms_segments, normalize_sms_smart_chars
from ..services.ai_marketing import generate_ab_variant_b, score_content_deliverability


class MktContent(models.Model):
    _name = 'mkt.content'
    _description = 'Nội Dung Marketing Đa Kênh (Email / SMS / ZNS / Social / Card)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'campaign_id desc, id desc'

    name = fields.Char(string='Tên mẫu nội dung', required=True, tracking=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', required=True, ondelete='cascade', index=True)
    channel_type = fields.Selection([
        ('email', 'Email Marketing (HTML)'),
        ('telegram', 'Telegram Bot'),
        ('zalo_zns', 'Zalo ZNS'),
        ('web_push', 'Web Push Trình duyệt'),
        ('in_app', 'Thông báo In-App'),
        ('webhook', 'Discord / Slack Webhook'),
        ('sms', 'SMS Brandname'),
        ('social', 'Social Post (Đa nền tảng)'),
        ('card', 'Dynamic Marketing Card'),
        ('push', 'Web Push (Legacy)'),
    ], string='Kênh phát hành', required=True, default='email', tracking=True)
    channel_account_id = fields.Many2one('mkt.channel.account', string='Tài khoản kênh phát hành')

    # A/B Testing
    ab_variant = fields.Selection([
        ('none', 'Không A/B'),
        ('A', 'Biến thể A'),
        ('B', 'Biến thể B'),
    ], string='Biến thể A/B Testing', default='none')
    ab_split_pct = fields.Integer(string='Tỷ lệ chia lưu lượng (%)', default=50)

    # Nội dung
    subject = fields.Char(string='Tiêu đề Email / Bài đăng')
    body_html = fields.Html(string='Nội dung Email HTML', sanitize=False)
    body_text = fields.Text(string='Nội dung văn bản (SMS / ZNS / Social / Push)')

    # Phân tích Email
    html_size_kb = fields.Float(string='Dung lượng HTML (KB)', compute='_compute_content_validation')
    email_clipping_risk = fields.Boolean(string='Cảnh báo Gmail Clipping (>102KB)', compute='_compute_content_validation')

    # Phân tích SMS / Zalo ZNS (GSM-7 vs UCS-2)
    sms_encoding = fields.Char(string='Bảng mã SMS', compute='_compute_sms_stored_metrics', store=True)
    sms_char_count = fields.Integer(string='Số ký tự SMS', compute='_compute_sms_stored_metrics', store=True)
    sms_segment_count = fields.Integer(string='Số Segment / tin', compute='_compute_sms_stored_metrics', store=True)
    sms_estimated_unit_cost = fields.Float(string='Chi phí ước tính / khách (VNĐ)', compute='_compute_sms_stored_metrics', store=True)
    has_smart_chars = fields.Boolean(string='Có ký tự rác từ Word', compute='_compute_content_validation')

    # Zalo ZNS validation
    zns_template_id = fields.Char(string='Mã Template Zalo ZNS')
    zns_template_approved = fields.Boolean(string='Template ZNS đã được Zalo duyệt', default=False)
    zns_param_schema_json = fields.Text(string='Schema tham số ZNS (JSON)', default='{"customer_name": "string"}')

    # Social Media pre-flight
    media_count = fields.Integer(string='Số lượng ảnh / video đính kèm', default=0)
    media_size_mb = fields.Float(string='Tổng dung lượng Media (MB)', default=0.0)
    validation_warnings = fields.Text(string='Cảnh báo kiểm định nội dung', compute='_compute_content_validation')
    deliverability_score = fields.Integer(string='Điểm chất lượng & Chống Spam (/100)', compute='_compute_content_validation')
    deliverability_grade = fields.Char(string='Xếp hạng nội dung', compute='_compute_content_validation')

    # AI Governance & Human-in-the-loop
    ai_generated = fields.Boolean(string='Sinh bởi Trợ lý AI', default=False, readonly=True)
    ai_prompt_used = fields.Text(string='Yêu cầu đã gửi AI (đã che PII)', readonly=True)
    state = fields.Selection([
        ('draft', 'Bản nháp (Chờ kiểm duyệt)'),
        ('review', 'Đang kiểm duyệt'),
        ('approved', 'Đã duyệt phát hành'),
        ('archived', 'Lưu trữ'),
    ], string='Trạng thái kiểm duyệt', default='draft', tracking=True)

    card_config_ids = fields.One2many('mkt.card.config', 'content_id', string='Cấu hình Marketing Card')
    social_publication_ids = fields.One2many('mkt.social.publication', 'content_id', string='Lịch phát hành Social theo kênh')

    @api.depends('channel_type', 'body_text', 'channel_account_id.unit_cost')
    def _compute_sms_stored_metrics(self):
        for rec in self:
            if rec.channel_type in ('sms', 'zalo_zns'):
                unit = rec.channel_account_id.unit_cost if rec.channel_account_id else 550.0
                sms_info = analyze_sms_segments(rec.body_text, unit_cost=unit)
                rec.sms_encoding = sms_info['encoding']
                rec.sms_char_count = sms_info['char_count']
                rec.sms_segment_count = sms_info['segment_count']
                rec.sms_estimated_unit_cost = sms_info['estimated_cost']
            else:
                rec.sms_encoding = 'GSM-7'
                rec.sms_char_count = 0
                rec.sms_segment_count = 0
                rec.sms_estimated_unit_cost = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('channel_type') == 'push':
                vals['channel_type'] = 'web_push'
            if vals.get('body_html'):
                vals['body_html'] = html_sanitize(
                    vals['body_html'],
                    strip_style=False,
                    strip_classes=False,
                    sanitize_attributes=True,
                    sanitize_style=False,
                )
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('channel_type') == 'push':
            vals['channel_type'] = 'web_push'
        if vals.get('body_html'):
            vals['body_html'] = html_sanitize(
                vals['body_html'],
                strip_style=False,
                strip_classes=False,
                sanitize_attributes=True,
                sanitize_style=False,
            )
        return super().write(vals)

    @api.depends('channel_type', 'subject', 'body_html', 'body_text', 'channel_account_id.unit_cost', 'channel_account_id.channel_type',
                 'zns_template_id', 'zns_template_approved', 'zns_param_schema_json', 'media_count', 'media_size_mb')
    def _compute_content_validation(self):
        for rec in self:
            warnings = []
            rec.html_size_kb = 0.0
            rec.email_clipping_risk = False
            rec.has_smart_chars = False
            sms_info = None

            if rec.channel_type == 'email':
                info = check_email_html(rec.body_html)
                rec.html_size_kb = info['size_kb']
                rec.email_clipping_risk = info['clipping_risk']
                warnings.extend(info['warnings'])
            elif rec.channel_type in ('sms', 'zalo_zns'):
                unit = rec.channel_account_id.unit_cost if rec.channel_account_id else 550.0
                sms_info = analyze_sms_segments(rec.body_text, unit_cost=unit)
                rec.has_smart_chars = sms_info['has_smart_chars']
                warnings.extend(sms_info['warnings'])
                if rec.channel_type == 'zalo_zns':
                    warnings.extend(validate_zns_template(rec.zns_template_id, rec.zns_template_approved, rec.zns_param_schema_json))
            elif rec.channel_type == 'social':
                platform = rec.channel_account_id.channel_type if (rec.channel_account_id and rec.channel_account_id.channel_type in ('facebook', 'instagram', 'linkedin', 'youtube', 'zalo_oa')) else 'facebook'
                pf = preflight_social_post(platform, rec.body_text, rec.media_count, rec.media_size_mb)
                warnings.extend(pf['errors'] + pf['warnings'])

            deliv = score_content_deliverability(
                rec.channel_type,
                subject=rec.subject,
                body_html=rec.body_html,
                body_text=rec.body_text,
                html_size_kb=rec.html_size_kb,
                sms_info=sms_info,
            )
            rec.deliverability_score = deliv['score']
            rec.deliverability_grade = deliv['grade']
            for iss in deliv['issues']:
                if iss not in warnings:
                    warnings.append(iss)

            rec.validation_warnings = '\n'.join(f'• {w}' for w in warnings) if warnings else ''

    def action_generate_ab_variant_b(self):
        """AI-02: Sinh nhanh Biến thể B đối chứng cho A/B Testing (luôn khóa Draft chờ duyệt)."""
        self.ensure_one()
        rec_b = generate_ab_variant_b(self.env, self)
        return rec_b

    def action_clean_smart_chars(self):
        """Chuẩn hóa ký tự thông minh copy từ Word về ASCII GSM-7 giúp giảm chi phí SMS."""
        for rec in self:
            if rec.body_text:
                rec.body_text = normalize_sms_smart_chars(rec.body_text)
        return True

    def action_approve_content(self):
        """Phê duyệt Human-in-the-loop trước khi phát hành."""
        for rec in self:
            if rec.channel_type == 'zalo_zns':
                errs = validate_zns_template(rec.zns_template_id, rec.zns_template_approved, rec.zns_param_schema_json)
                if errs:
                    raise UserError('Không thể duyệt mẫu Zalo ZNS:\n' + '\n'.join(errs))
            rec.write({'state': 'approved'})
            rec.message_post(body=Markup('<b>%s</b> đã kiểm duyệt và phê duyệt nội dung phát hành.') % self.env.user.name)
        return True

    def action_generate_ai_copy(self, goal_hint=''):
        """
        Sinh nội dung Marketing thông qua Trợ lý AI & Kiểm soát AI (DLP):
        - Kiểm tra Kill Switch & Rate Limit qua `ai.security.guard`.
        - Che dấu toàn bộ PII (Email, SĐT, CCCD) trong văn bản tự do trước khi gửi LLM ngoài.
        - Ép buộc kết quả lưu ở trạng thái `draft` (Human-in-the-loop) và ghi `ai.audit.log`.
        """
        guard = self.env['ai.security.guard']
        guard.check_kill_switch_and_rate_limit()
        llm = self.env['ai.llm.service']
        cfg = llm.get_config()

        for rec in self:
            raw_goal = goal_hint or rec.campaign_id.description or 'Tăng chuyển đổi khách hàng doanh nghiệp'
            safe_ctx = {
                'campaign': guard.mask_free_text_pii(rec.campaign_id.name or ''),
                'channel': rec.channel_type,
                'products': guard.mask_free_text_pii(', '.join(rec.campaign_id.product_ids.mapped('name')[:4]) or 'DaiNam Tech ERP'),
                'goal': guard.mask_free_text_pii(raw_goal),
            }
            prompt_summary = (
                f"Soạn nội dung {safe_ctx['channel']} cho chiến dịch '{safe_ctx['campaign']}', "
                f"sản phẩm: {safe_ctx['products']}. Mục tiêu: {safe_ctx['goal']}."
            )

            generated_subject = ''
            generated_body = ''

            if cfg.get('api_key'):
                try:
                    if rec.channel_type == 'email':
                        sys_msg = (
                            'Bạn là chuyên gia Marketing B2B cho DaiNam Tech ERP. '
                            'Trả lời DUY NHẤT bằng JSON hợp lệ {"subject": "...", "body": "..."} (không giải thích thêm, không emoji). '
                            'Trong đó "body" là đoạn HTML gọn gàng dùng inline CSS chuẩn doanh nghiệp, có lời chào {{ name | default:"Quý Đối tác" }}, '
                            '3 gạch đầu dòng lợi ích cốt lõi đo lường được, 1 nút CTA <a href="{{ card_url }}" data-dn-cta="1" style="display:inline-block;background:#1e40af;color:#fff;padding:12px 24px;border-radius:999px;text-decoration:none;font-weight:700;">...</a> '
                            'và 1 dòng nhỏ có liên kết <a href="{{ unsubscribe_url }}">hủy đăng ký</a>. Không bịa giảm giá vô căn cứ.'
                        )
                    elif rec.channel_type == 'sms':
                        sys_msg = (
                            'Bạn là chuyên gia Marketing B2B cho DaiNam Tech ERP. '
                            'Trả lời DUY NHẤT bằng JSON hợp lệ {"subject": "...", "body": "..."}. '
                            '"body" là tin nhắn SMS tiếng Việt KHÔNG DẤU (chuẩn GSM-7 <= 155 ký tự), bắt đầu bằng [DAINAM TECH], '
                            'chứa biến {{ name | default:"Quy khach" }} và kết thúc bằng "Soan TC gui 19006868 de tu choi.".'
                        )
                    elif rec.channel_type in ('in_app', 'web_push'):
                        sys_msg = (
                            'Bạn là chuyên gia Marketing B2B cho DaiNam Tech ERP. '
                            'Trả lời DUY NHẤT bằng JSON hợp lệ {"subject": "...", "body": "..."} (không emoji rườm rà). '
                            '"subject" ngắn gọn <= 55 ký tự hấp dẫn; "body" súc tích 1–2 câu (<= 140 ký tự), '
                            'có biến {{ name | default:"Quý Đối tác" }} và lời kêu gọi xem chi tiết trên Cổng Khách hàng.'
                        )
                    else:
                        sys_msg = (
                            'Bạn là chuyên gia Marketing B2B cho DaiNam Tech ERP. '
                            'Trả lời DUY NHẤT bằng JSON hợp lệ {"subject": "...", "body": "..."} (không giải thích thêm, không emoji rườm rà). '
                            '"body" trình bày mạch lạc 3–5 dòng (gồm lời chào {{ name | default:"Quý Đối tác" }}, 2–3 ý lợi ích bằng dấu ✓ và đường dẫn {{ card_url }}). '
                            'Không bịa đặt mức giảm giá vô căn cứ.'
                        )
                    res = llm._call_api(cfg, [
                        {'role': 'system', 'content': sys_msg},
                        {'role': 'user', 'content': prompt_summary},
                    ])
                    raw = (res['choices'][0]['message'].get('content') or '').strip()
                    from ..services.ai_marketing import _ensure_json_dict
                    parsed = _ensure_json_dict(raw) or {}
                    generated_subject = (parsed.get('subject') or '').strip()
                    generated_body = (parsed.get('body') or '').strip()
                except Exception:
                    generated_subject = ''
                    generated_body = ''

            # Local Marketing Copy Engine fallback (chạy mượt 100% khi không có API Key ngoài)
            if not generated_body:
                prod_str = html.escape(safe_ctx['products'])
                camp_safe = html.escape(rec.campaign_id.name or '')
                code_safe = html.escape(rec.campaign_id.code or '')
                if rec.channel_type == 'email':
                    generated_subject = f'[{rec.campaign_id.code}] Giải pháp {safe_ctx["products"]} dành cho {{{{ name | default:"Quý Đối tác" }}}}'
                    generated_body = (
                        f'<p style="margin:0 0 12px;">Kính gửi <strong>{{{{ name | default:"Quý Đối tác" }}}}</strong>,</p>'
                        f'<p style="margin:0 0 16px;color:#334155;">Trong chương trình <strong>{camp_safe}</strong> ({code_safe}), '
                        f'DaiNam Tech giới thiệu giải pháp <strong>{prod_str}</strong> giúp doanh nghiệp tối ưu vận hành trên một nền tảng duy nhất.</p>'
                        f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border-collapse:separate;border-spacing:8px 0;"><tr>'
                        f'<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#1e40af;">-40%</div><div style="font-size:11px;color:#475569;">Chi phí vận hành</div></td>'
                        f'<td width="33%" style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#0f766e;">11</div><div style="font-size:11px;color:#475569;">Phân hệ ERP</div></td>'
                        f'<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 8px;text-align:center;"><div style="font-size:17px;font-weight:800;color:#0f172a;">91/2025</div><div style="font-size:11px;color:#475569;">Chuẩn DLP</div></td>'
                        f'</tr></table>'
                        f'<div style="text-align:center;margin:18px 0 16px;"><a href="{{{{ card_url }}}}" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);background-color:#1e40af;color:#ffffff;padding:12px 26px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13.5px;">Xem Thẻ Ưu Đãi &amp; Đặt lịch Demo &rarr;</a></div>'
                        f'<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{{{ unsubscribe_url }}}}" style="color:#475569;text-decoration:underline;">tùy chỉnh kênh nhận tin hoặc hủy đăng ký</a> bất kỳ lúc nào.</p>'
                    )
                elif rec.channel_type == 'sms':
                    generated_subject = f'SMS {rec.campaign_id.code}'
                    generated_body = (
                        f'[DAINAM TECH] Tang {{{{ name | default:"Quy khach" }}}} uu dai {safe_ctx["products"][:24]} '
                        f'({rec.campaign_id.code}). Chi tiet: {{{{ card_url }}}}. Soan TC gui 19006868 de tu choi.'
                    )
                elif rec.channel_type == 'zalo_zns':
                    generated_subject = f'Ưu đãi {safe_ctx["products"]}'
                    generated_body = (
                        f'DaiNam Tech trân trọng gửi tặng {{{{ name | default:"Quý Đối tác" }}}} gói tư vấn & ưu đãi triển khai '
                        f'{safe_ctx["products"]} trong chương trình {rec.campaign_id.name}. Nhấn xem chi tiết để kích hoạt đặc quyền.'
                    )
                elif rec.channel_type == 'telegram':
                    generated_subject = f'Đặc quyền {rec.campaign_id.name}'
                    generated_body = (
                        f'Kính chào {{{{ name | default:"Quý Đối tác" }}}},\n\n'
                        f'✓ Giải pháp trọng tâm: {safe_ctx["products"]}\n'
                        f'✓ Giảm tới 40% thao tác thủ công & đồng bộ CRM 6 kênh\n'
                        f'✓ Bảo mật dữ liệu DLP tuân thủ Luật 91/2025/QH15\n\n'
                        f'Mở Thẻ Đặc Quyền ngay để đặt lịch Demo 1-1 cùng kỹ sư DaiNam Tech.'
                    )
                elif rec.channel_type == 'in_app':
                    generated_subject = f'Đặc quyền {safe_ctx["products"][:36]}'
                    generated_body = (
                        f'Tặng gói tư vấn 1-1 & ưu đãi 20% triển khai {safe_ctx["products"]} '
                        f'dành riêng cho {{{{ name | default:"Quý khách" }}}}.'
                    )
                elif rec.channel_type == 'web_push':
                    generated_subject = f'Ưu đãi mới: {safe_ctx["products"][:32]}'
                    generated_body = (
                        f'Tối ưu 40% chi phí vận hành cùng DaiNam ERP 20. Bấm xem chi tiết ưu đãi tháng này.'
                    )
                else:
                    generated_subject = f'{rec.campaign_id.name} — {safe_ctx["products"]}'
                    generated_body = (
                        f'Đừng để dữ liệu phân tán làm chậm tăng trưởng của doanh nghiệp!\n\n'
                        f'Khám phá {safe_ctx["products"]} trên nền tảng DaiNam Tech ERP 20:\n'
                        f'✓ Tự động hóa đa kênh & theo dõi ROI thời gian thực\n'
                        f'✓ Bảo mật dữ liệu chuẩn DLP (Luật 91/2025/QH15)\n'
                        f'✓ Hỗ trợ triển khai & đào tạo 1-1 từ đội ngũ kỹ sư\n\n'
                        f'Để lại bình luận "DEMO" hoặc nhấn nút bên dưới để nhận tư vấn ngay.\n'
                        f'#DaiNamTech #ERP20 #ChuyenDoiSoB2B'
                    )

            vals = {
                'subject': generated_subject or rec.subject,
                'ai_generated': True,
                'ai_prompt_used': prompt_summary,
                'state': 'draft',  # BẮT BUỘC ở draft chờ Human-in-the-loop duyệt!
            }
            if rec.channel_type == 'email':
                vals['body_html'] = generated_body
            else:
                vals['body_text'] = generated_body
            rec.write(vals)
            guard.log_event(
                'chat',
                model_name='mkt.content',
                record_ids=[rec.id],
                summary=f'[Marketing AI Draft] Sinh nội dung {rec.channel_type} (đã che PII, khóa Draft): {rec.name}',
                status='ok',
            )
        return True
