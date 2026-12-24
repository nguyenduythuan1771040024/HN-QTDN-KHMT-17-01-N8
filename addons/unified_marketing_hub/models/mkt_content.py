# -*- coding: utf-8 -*-
"""Content Studio đa kênh (Email HTML, SMS/Zalo ZNS, Social Post, Card) + AI Draft qua DLP."""
import json
from odoo import models, fields, api
from odoo.exceptions import UserError
from ..services.content_validator import check_email_html, preflight_social_post, validate_zns_template
from ..services.normalizer import analyze_sms_segments, normalize_sms_smart_chars


class MktContent(models.Model):
    _name = 'mkt.content'
    _description = 'Nội Dung Marketing Đa Kênh (Email / SMS / ZNS / Social / Card)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'campaign_id desc, id desc'

    name = fields.Char(string='Tên mẫu nội dung', required=True, tracking=True)
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', required=True, ondelete='cascade', index=True)
    channel_type = fields.Selection([
        ('email', 'Email Marketing (HTML)'),
        ('sms', 'SMS Brandname'),
        ('zalo_zns', 'Zalo ZNS'),
        ('social', 'Social Post (Đa nền tảng)'),
        ('card', 'Dynamic Marketing Card'),
        ('push', 'Web Push Notification'),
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

    @api.depends('channel_type', 'body_html', 'body_text', 'channel_account_id.unit_cost',
                 'zns_template_id', 'zns_template_approved', 'zns_param_schema_json', 'media_count', 'media_size_mb')
    def _compute_content_validation(self):
        for rec in self:
            warnings = []
            rec.html_size_kb = 0.0
            rec.email_clipping_risk = False
            rec.has_smart_chars = False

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
                pf = preflight_social_post('facebook', rec.body_text, rec.media_count, rec.media_size_mb)
                warnings.extend(pf['errors'] + pf['warnings'])

            rec.validation_warnings = '\n'.join(f'• {w}' for w in warnings) if warnings else ''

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
            rec.message_post(body=f'✅ <b>{self.env.user.name}</b> đã kiểm duyệt và phê duyệt nội dung phát hành.')
        return True

    def action_generate_ai_copy(self, goal_hint=''):
        """
        Sinh nội dung Marketing thông qua Trợ lý AI & Kiểm soát AI (DLP):
        - Kiểm tra Kill Switch & Rate Limit qua `ai.security.guard`.
        - Che dấu toàn bộ PII trước khi gửi prompt ra LLM ngoài.
        - Ép buộc kết quả lưu ở trạng thái `draft` (Human-in-the-loop) và ghi `ai.audit.log`.
        """
        guard = self.env['ai.security.guard']
        guard.check_kill_switch_and_rate_limit()
        llm = self.env['ai.llm.service']
        cfg = llm.get_config()

        for rec in self:
            # Che dấu PII trong dữ liệu ngữ cảnh trước khi ghép prompt
            safe_ctx = guard.redact_record_dict({
                'campaign': rec.campaign_id.name or '',
                'channel': rec.channel_type,
                'products': ', '.join(rec.campaign_id.product_ids.mapped('name')[:4]) or 'DaiNam Tech ERP',
                'goal': goal_hint or rec.campaign_id.description or 'Tăng chuyển đổi khách hàng doanh nghiệp',
            })
            prompt_summary = (
                f"Soạn nội dung {safe_ctx['channel']} cho chiến dịch '{safe_ctx['campaign']}', "
                f"sản phẩm: {safe_ctx['products']}. Mục tiêu: {safe_ctx['goal']}."
            )

            generated_subject = ''
            generated_body = ''

            if cfg.get('api_key'):
                try:
                    sys_msg = (
                        'Bạn là chuyên gia Marketing B2B cho DaiNam Tech ERP. '
                        'Trả lời bằng JSON {"subject": "...", "body": "..."}. '
                        'Không bịa đặt mức giảm giá vô căn cứ. Luôn dùng biến {{ name | default:"Anh/Chị" }}.'
                    )
                    res = llm._call_api(cfg, [
                        {'role': 'system', 'content': sys_msg},
                        {'role': 'user', 'content': prompt_summary},
                    ])
                    raw = res['choices'][0]['message'].get('content', '').strip()
                    raw = raw.strip('`').lstrip('json').strip()
                    parsed = json.loads(raw)
                    generated_subject = parsed.get('subject') or ''
                    generated_body = parsed.get('body') or ''
                except Exception:
                    generated_subject = ''
                    generated_body = ''

            # Local Marketing Copy Engine fallback (chạy mượt 100% khi không có API Key ngoài)
            if not generated_body:
                prod_str = safe_ctx['products']
                if rec.channel_type == 'email':
                    generated_subject = f'[{rec.campaign_id.code}] Giải pháp {prod_str} dành riêng cho {{{{ name | default:"Anh/Chị" }}}}'
                    generated_body = (
                        f'<div style="font-family:Inter,Arial,sans-serif;color:#1e293b;max-width:640px;margin:auto;padding:24px;background:#ffffff;border:1px solid #e5ecf3;border-radius:12px;">'
                        f'<p style="color:#2d8a7e;font-weight:600;font-size:12px;letter-spacing:0.06em;text-transform:uppercase;">DAINAM TECH ERP • {rec.campaign_id.code}</p>'
                        f'<h2 style="color:#1e293b;margin:8px 0 16px;">Xin chào {{{{ name | default:"Anh/Chị" }}}},</h2>'
                        f'<p>DaiNam Tech trân trọng giới thiệu chương trình <b>{rec.campaign_id.name}</b> dành cho doanh nghiệp quan tâm tới <b>{prod_str}</b>.</p>'
                        f'<p>Hệ thống giúp tự động hóa quy trình CRM, Kho, Hóa đơn, Công việc KPI và Trợ lý AI có kiểm soát bảo mật.</p>'
                        f'<p style="margin:24px 0;"><a href="{{{{ card_url }}}}" style="background:#3b6790;color:#fff;padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:600;">Xem Thẻ Ưu Đãi Cá Nhân Hóa</a></p>'
                        f'<p style="font-size:12px;color:#64748b;">Nếu không muốn nhận thêm tin, vui lòng <a href="{{{{ unsubscribe_url }}}}">Hủy đăng ký tại đây</a>.</p>'
                        f'</div>'
                    )
                elif rec.channel_type in ('sms', 'zalo_zns'):
                    generated_subject = f'SMS {rec.campaign_id.code}'
                    # Cố tình tối ưu GSM-7 không dấu để minh họa tiết kiệm chi phí 1 segment (<160 chars)
                    generated_body = (
                        f'DaiNam Tech kinh chao {{{{ name | default:"Anh/Chi" }}}}. '
                        f'Kham pha giai phap {prod_str[:32]} trong chien dich {rec.campaign_id.code}. '
                        f'Chi tiet: {{{{ card_url }}}}. Soan TC gui 19001234 de tu choi.'
                    )
                else:
                    generated_subject = f'Ra mắt {rec.campaign_id.name} — {prod_str}'
                    generated_body = (
                        f'🚀 {rec.campaign_id.name}\n\n'
                        f'Tối ưu vận hành doanh nghiệp toàn diện cùng {prod_str} trên nền tảng DaiNam Tech ERP.\n'
                        f'✅ Tự động hóa đa kênh • ✅ Kiểm soát AI DLP • ✅ Đo lường ROI thời gian thực.\n'
                        f'👉 Đăng ký trải nghiệm ngay tại cổng DaiNam Tech! #DaiNamERP #ChuyenDoiSo'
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
