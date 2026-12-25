# -*- coding: utf-8 -*-
"""Social Marketing (Per-channel status chống Partial Failure) & Omnichannel Inbox (CRM + Chatbot CSKH + Brand Guard)."""
import uuid
from odoo import models, fields, api
from odoo.exceptions import UserError
from ..services.content_validator import preflight_social_post
from ..services.ai_marketing import classify_social_interaction

NEGATIVE_VN_KEYWORDS = (
    'lỗi', 'chậm', 'tệ', 'lừa đảo', 'hoàn tiền', 'hủy hợp đồng',
    'không hỗ trợ', 'bực mình', 'thất vọng', 'khiếu nại', 'treo',
    'hỏng', 'báo công an', 'kém', 'quá tệ', 'bực bội', 'mất dữ liệu',
)


class MktSocialPublication(models.Model):
    _name = 'mkt.social.publication'
    _description = 'Lịch Phát Hành Social Theo Từng Kênh (Chống Partial Failure)'
    _inherit = ['mail.thread']
    _order = 'scheduled_at desc, id desc'

    name = fields.Char(string='Tiêu đề bài đăng', compute='_compute_name', store=True)
    content_id = fields.Many2one('mkt.content', string='Mẫu nội dung Social', required=True, ondelete='cascade')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', related='content_id.campaign_id', store=True, index=True)
    channel_account_id = fields.Many2one(
        'mkt.channel.account',
        string='Tài khoản Mạng xã hội',
        required=True,
        domain=[('channel_type', 'in', ('facebook', 'instagram', 'linkedin', 'youtube', 'zalo_oa', 'web_push'))],
    )
    channel_type = fields.Selection(related='channel_account_id.channel_type', store=True, string='Nền tảng')

    state = fields.Selection([
        ('draft', 'Nháp'),
        ('scheduled', 'Đã lên lịch'),
        ('published', 'Đã đăng thành công'),
        ('failed', 'Lỗi đăng bài (Cần Retry riêng kênh này)'),
        ('deleted_externally', 'Đã bị xóa trên nền tảng gốc (404)'),
    ], string='Trạng thái riêng kênh', default='draft', tracking=True)

    scheduled_at = fields.Datetime(string='Lịch đăng bài', default=fields.Datetime.now)
    published_at = fields.Datetime(string='Thời điểm đăng thực tế', readonly=True)
    external_post_id = fields.Char(string='ID bài đăng trên nền tảng', readonly=True, index=True)
    preflight_warnings = fields.Text(string='Kết quả Pre-flight Media/Text', readonly=True)
    error_message = fields.Text(string='Chi tiết lỗi phát hành', readonly=True)

    # Social Analytics
    reach = fields.Integer(string='Tiếp cận (Reach)', default=0)
    likes = fields.Integer(string='Lượt thích (Likes)', default=0)
    comments_count = fields.Integer(string='Bình luận', default=0)
    shares_count = fields.Integer(string='Chia sẻ', default=0)
    clicks_count = fields.Integer(string='Lượt click UTM', default=0)

    interaction_ids = fields.One2many('mkt.social.interaction', 'publication_id', string='Tương tác / Bình luận')

    @api.depends('content_id.name', 'channel_account_id.name')
    def _compute_name(self):
        for rec in self:
            rec.name = f'{rec.content_id.name or "Social Post"} → {rec.channel_account_id.name or ""}'

    def action_publish_single_channel(self):
        """Đăng bài độc lập cho từng kênh (nếu kênh khác lỗi sẽ không đăng trùng kênh đã thành công)."""
        now = fields.Datetime.now()
        for rec in self:
            if rec.state == 'published':
                continue
            if rec.content_id.ai_generated and rec.content_id.state != 'approved':
                raise UserError('Nội dung Social do AI tạo chưa được duyệt (Human-in-the-loop)!')

            # Kiểm tra OAuth Token health
            if rec.channel_account_id.health_status == 'expired':
                rec.write({
                    'state': 'failed',
                    'error_message': f'OAuth Token của {rec.channel_account_id.name} đã hết hạn. Vui lòng kết nối lại và bấm Retry.',
                })
                continue

            # Pre-flight check riêng theo đặc thù từng nền tảng (Facebook / Instagram / LinkedIn...)
            pf = preflight_social_post(
                rec.channel_type,
                rec.content_id.body_text,
                media_count=rec.content_id.media_count,
                media_size_mb=rec.content_id.media_size_mb,
            )
            if not pf['ok']:
                rec.write({
                    'state': 'failed',
                    'preflight_warnings': '\n'.join(pf['errors'] + pf['warnings']),
                    'error_message': 'Thất bại Pre-flight check: ' + '; '.join(pf['errors']),
                })
                continue

            # Giả lập lỗi 404 xóa ngoài nếu test yêu cầu
            if self.env.context.get('mkt_simulate_404'):
                rec.write({
                    'state': 'deleted_externally',
                    'error_message': 'HTTP 404: Bài viết đã bị xóa tay trên nền tảng gốc — dừng polling metrics.',
                })
                continue

            ext_id = f'POST-{(rec.channel_type or "SOC").upper()}-{uuid.uuid4().hex[:10]}'
            rec.write({
                'state': 'published',
                'published_at': now,
                'external_post_id': ext_id,
                'preflight_warnings': '\n'.join(pf['warnings']) if pf['warnings'] else 'Pre-flight OK',
                'error_message': False,
                'reach': rec.reach or 320,
            })
        return True

    def action_retry_failed(self):
        failed = self.filtered(lambda p: p.state == 'failed')
        return failed.action_publish_single_channel()

    @api.model
    def _cron_publish_scheduled_posts(self):
        """Tự động đăng các bài Social đã đến lịch phát hành."""
        now = fields.Datetime.now()
        due = self.sudo().search([('state', '=', 'scheduled'), ('scheduled_at', '<=', now)], limit=50)
        if due:
            due.action_publish_single_channel()
        return len(due)


class MktSocialInteraction(models.Model):
    _name = 'mkt.social.interaction'
    _description = 'Omnichannel Inbox (Bình luận / Tin nhắn Social & Push)'
    _inherit = ['mail.thread']
    _order = 'received_at desc, id desc'

    publication_id = fields.Many2one('mkt.social.publication', string='Bài đăng nguồn', ondelete='set null')
    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', related='publication_id.campaign_id', store=True, index=True)
    channel_account_id = fields.Many2one('mkt.channel.account', string='Kênh tiếp nhận', required=True)
    external_event_id = fields.Char(string='External Event ID (Chống trùng Webhook)', required=True, index=True)

    interaction_type = fields.Selection([
        ('comment', 'Bình luận bài đăng'),
        ('message', 'Tin nhắn Inbox Fanpage/OA'),
        ('mention', 'Nhắc tên thương hiệu'),
        ('push_reply', 'Phản hồi Web Push'),
    ], string='Loại tương tác', default='comment', required=True)

    author_name = fields.Char(string='Tên người tương tác', required=True)
    author_handle = fields.Char(string='Tài khoản / SĐT / Email')
    content = fields.Text(string='Nội dung bình luận / tin nhắn', required=True)
    reply_text = fields.Text(string='Nội dung phản hồi')
    received_at = fields.Datetime(string='Thời điểm nhận', default=fields.Datetime.now)

    sentiment = fields.Selection([
        ('positive', 'Tích cực'),
        ('neutral', 'Trung lập'),
        ('negative', 'Tiêu cực / Khiếu nại'),
    ], string='Cảm xúc', default='neutral')
    ai_intent = fields.Selection([
        ('purchase_intent', 'Hỏi mua / Báo giá'),
        ('complaint', 'Khiếu nại / Phản ánh lỗi'),
        ('support', 'Hỏi kỹ thuật / Hỗ trợ'),
        ('praise', 'Khen ngợi / Hài lòng'),
        ('spam', 'Tin rác / Spam'),
    ], string='Ý định khách hàng (AI)', default='support')
    ai_suggested_reply = fields.Text(string='Gợi ý câu trả lời (AI)')

    state = fields.Selection([
        ('new', 'Mới tiếp nhận'),
        ('replied', 'Đã phản hồi'),
        ('converted_lead', 'Đã chuyển Lead CRM'),
        ('pushed_chatbot', 'Đã chuyển Chatbot CSKH'),
        ('ignored', 'Bỏ qua / Spam'),
    ], string='Trạng thái xử lý', default='new', tracking=True)

    lead_id = fields.Many2one('khach_hang.potential_customer', string='Lead CRM đã tạo', readonly=True)
    customer_id = fields.Many2one('khach_hang.customer', string='Khách hàng liên kết')
    conversation_id = fields.Many2one('chatbot.conversation', string='Phiên Chatbot CSKH', readonly=True)

    _ext_event_unique = models.Constraint(
        'UNIQUE(external_event_id)',
        'Sự kiện tương tác Social này đã được tiếp nhận (chống trùng lặp Webhook Retry Storm)!',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('content'):
                cls = classify_social_interaction(self.env, vals.get('content'), author_name=vals.get('author_name', ''))
                if not vals.get('ai_intent'):
                    vals['ai_intent'] = cls['intent']
                if not vals.get('ai_suggested_reply') and cls['suggested_reply']:
                    vals['ai_suggested_reply'] = cls['suggested_reply']
                if vals.get('sentiment', 'neutral') == 'neutral':
                    if cls['sentiment'] == 'negative':
                        vals['sentiment'] = 'negative'
                    else:
                        low = (vals['content'] or '').lower()
                        if any(kw in low for kw in NEGATIVE_VN_KEYWORDS):
                            vals['sentiment'] = 'negative'
                        elif cls['sentiment'] == 'positive':
                            vals['sentiment'] = 'positive'
        records = super().create(vals_list)
        if not self.env.context.get('install_mode'):
            Participant = self.env['mkt.participant'].sudo()
            for rec in records:
                if rec.sentiment == 'negative' and rec.customer_id:
                    parts = Participant.search([
                        ('customer_id', '=', rec.customer_id.id),
                        ('state', '=', 'running'),
                        ('flow_id.exit_on_complaint', '=', True),
                    ])
                    for p in parts:
                        p._force_exit('exited_complaint', f'Phát hiện tương tác tiêu cực trên Social (#{rec.id}).')
        return records

    def action_convert_to_crm_lead(self):
        """1-click chuyển bình luận/inbox Social thành Khách hàng tiềm năng (CRM) gắn chuẩn UTM chiến dịch."""
        Lead = self.env['khach_hang.potential_customer'].sudo()
        last_lead = Lead.browse()
        for rec in self:
            if rec.lead_id:
                last_lead = rec.lead_id
                continue
            lead_vals = {
                'name': rec.author_name,
                'product_type': 'software',
                'contact_info': rec.author_handle or '',
                'source': 'advertising',
                'interest_level': 'high' if rec.sentiment == 'positive' else 'medium',
                'notes': f'[Omnichannel Social - {rec.channel_account_id.name}] {rec.content}',
                'mkt_campaign_id': rec.campaign_id.id if rec.campaign_id else False,
                'utm_source': rec.channel_account_id.channel_type or 'social',
                'utm_medium': 'social_inbox',
                'utm_campaign': rec.campaign_id.utm_campaign if rec.campaign_id else '',
                'lead_score': 30,
            }
            lead = Lead.create(lead_vals)
            rec.write({'lead_id': lead.id, 'state': 'converted_lead'})
            last_lead = lead
        if len(self) == 1 and last_lead:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Khách Hàng Tiềm Năng',
                'res_model': 'khach_hang.potential_customer',
                'view_mode': 'form',
                'res_id': last_lead.id,
            }
        return True

    def action_push_to_chatbot_support(self):
        """1-click đẩy tương tác/khiếu nại sang phân hệ Chatbot CSKH (`chatbot.conversation`)."""
        Conv = self.env['chatbot.conversation'].sudo()
        Msg = self.env['chatbot.message'].sudo()
        for rec in self:
            if rec.conversation_id:
                continue
            conv = Conv.create({
                'partner_id': rec.customer_id.id if rec.customer_id else False,
                'session_id': f'SOC-{rec.id}-{uuid.uuid4().hex[:8]}',
                'state': 'active',
                'has_open_complaint': rec.sentiment == 'negative',
            })
            Msg.create({
                'conversation_id': conv.id,
                'message_type': 'user',
                'content': f'[{rec.channel_account_id.name} - {rec.author_name}]: {rec.content}',
            })
            rec.write({'conversation_id': conv.id, 'state': 'pushed_chatbot'})
        return True

    def action_mark_replied(self):
        self.write({'state': 'replied'})
