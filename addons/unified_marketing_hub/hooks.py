# -*- coding: utf-8 -*-
"""Post-init hook: liên kết dữ liệu mẫu Marketing Hub với dữ liệu thực tế của toàn bộ 10 phân hệ ERP."""
import logging
from datetime import datetime, timedelta
from odoo import fields
from .services.normalizer import build_dedup_key, normalize_email, normalize_phone_e164

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Nạp dữ liệu liên thông sống động ngay sau khi cài unified_marketing_hub."""
    if env['mkt.content'].sudo().search_count([]) > 0:
        return

    _logger.info('[Unified Marketing Hub] Bắt đầu khởi tạo dữ liệu mẫu liên thông toàn hệ thống ERP...')
    now = datetime.utcnow()

    camp_erp = env.ref('unified_marketing_hub.mkt_campaign_erp_q4', raise_if_not_found=False)
    camp_wb = env.ref('unified_marketing_hub.mkt_campaign_winback', raise_if_not_found=False)
    camp_summit = env.ref('unified_marketing_hub.mkt_campaign_summit', raise_if_not_found=False)
    ch_email = env.ref('unified_marketing_hub.mkt_channel_email_main', raise_if_not_found=False)
    ch_sms = env.ref('unified_marketing_hub.mkt_channel_sms_main', raise_if_not_found=False)
    ch_zns = env.ref('unified_marketing_hub.mkt_channel_zns_main', raise_if_not_found=False)
    ch_fb = env.ref('unified_marketing_hub.mkt_channel_fb_main', raise_if_not_found=False)
    ch_li = env.ref('unified_marketing_hub.mkt_channel_li_main', raise_if_not_found=False)
    seg_leads = env.ref('unified_marketing_hub.mkt_segment_hot_leads', raise_if_not_found=False)
    seg_churn = env.ref('unified_marketing_hub.mkt_segment_churn_winback', raise_if_not_found=False)

    if not camp_erp:
        return

    # 1. Liên kết Nhân sự (nhan_vien), Phòng ban (don_vi), Sản phẩm (khach_hang.product) & Văn bản đi
    nvs = env['nhan_vien'].sudo().search([('trang_thai_lam_viec', '=', 'dang_lam')], limit=3)
    don_vi = env['don_vi'].sudo().search([], limit=1)
    prods = env['khach_hang.product'].sudo().search([('stock_quantity', '>', 0)], limit=4)

    if ch_fb:
        ch_fb.write({'token_expires_at': now + timedelta(days=5)})  # Cố tình đặt <7 ngày để hiện cảnh báo OAuth health!
    if ch_li:
        ch_li.write({'token_expires_at': now + timedelta(days=45)})

    media_spends = (14_500_000.0, 5_200_000.0, 8_800_000.0)
    for idx, camp in enumerate((camp_erp, camp_wb, camp_summit)):
        if not camp:
            continue
        vals = {'media_spend': media_spends[idx]}
        if nvs:
            vals['manager_id'] = nvs[idx % len(nvs)].id
            vals['approver_id'] = nvs[0].id
        if don_vi:
            vals['don_vi_id'] = don_vi.id
        if prods:
            vals['product_ids'] = [(6, 0, prods.ids[:2])]
        camp.write(vals)
        camp._create_approval_van_ban_di()

    # 2. Tạo Nội dung đa kênh (Email A/B, SMS GSM-7, Zalo ZNS, Social Post)
    Content = env['mkt.content'].sudo()
    ct_email_a = Content.create({
        'name': 'Email A — Ra mắt DaiNam ERP 20 & Thẻ Mời VIP',
        'campaign_id': camp_erp.id,
        'channel_type': 'email',
        'channel_account_id': ch_email.id if ch_email else False,
        'ab_variant': 'A',
        'subject': 'DaiNam ERP 20: Hợp nhất 11 phân hệ & Trợ lý AI bảo mật DLP',
        'body_html': (
            '<p style="margin:0 0 12px;">Kính gửi <strong>{{ name | default:"Quý Đối tác" }}</strong>,</p>'
            '<p style="margin:0 0 18px;color:#334155;">Thay vì vận hành rời rạc giữa bảng tính, phần mềm bán hàng và chat nội bộ, '
            '<strong>DaiNam Tech ERP 20</strong> gom toàn bộ CRM, Kho vận, Nhân sự, Văn bản và Marketing 6 kênh vào một nền tảng duy nhất.</p>'
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 20px;border-collapse:separate;border-spacing:8px 0;">'
            '<tr>'
            '<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 10px;text-align:center;">'
            '<div style="font-size:18px;font-weight:800;color:#1e40af;">-40%</div>'
            '<div style="font-size:11.5px;color:#475569;margin-top:2px;">Chi phí vận hành</div></td>'
            '<td width="33%" style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:10px;padding:12px 10px;text-align:center;">'
            '<div style="font-size:18px;font-weight:800;color:#0f766e;">11</div>'
            '<div style="font-size:11.5px;color:#475569;margin-top:2px;">Phân hệ hợp nhất</div></td>'
            '<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 10px;text-align:center;">'
            '<div style="font-size:18px;font-weight:800;color:#0f172a;">91/2025</div>'
            '<div style="font-size:11.5px;color:#475569;margin-top:2px;">Chuẩn bảo mật DLP</div></td>'
            '</tr></table>'
            '<p style="margin:0 0 6px;color:#1e293b;">&#10003;&nbsp; <strong>Tự động hóa khép kín:</strong> Lead từ Web &amp; Facebook đổ thẳng vào CRM và báo giá.</p>'
            '<p style="margin:0 0 6px;color:#1e293b;">&#10003;&nbsp; <strong>Báo cáo CEO Realtime:</strong> Đo rõ CPM, CTR, CPL, ROAS trên từng chiến dịch.</p>'
            '<p style="margin:0 0 22px;color:#1e293b;">&#10003;&nbsp; <strong>Triển khai tinh gọn:</strong> Hỗ trợ tư vấn &amp; Demo 1-1 cùng kỹ sư CNTT.</p>'
            '<div style="text-align:center;margin:20px 0 18px;">'
            '<a href="{{ card_url }}" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);background-color:#1e40af;color:#ffffff;padding:13px 28px;border-radius:999px;text-decoration:none;font-weight:700;font-size:14px;">Mở Thẻ Đặc Quyền &amp; Đặt lịch Demo &rarr;</a>'
            '</div>'
            '<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{ unsubscribe_url }}" style="color:#475569;text-decoration:underline;">tùy chỉnh kênh nhận tin hoặc hủy đăng ký</a> bất kỳ lúc nào.</p>'
        ),
        'state': 'approved',
    })
    Content.create({
        'name': 'Email B — Case Study Tăng 3.2x ROI & Tiết kiệm 40% Chi phí',
        'campaign_id': camp_erp.id,
        'channel_type': 'email',
        'channel_account_id': ch_email.id if ch_email else False,
        'ab_variant': 'B',
        'subject': 'Cách doanh nghiệp B2B tăng 3.2x ROI nhờ tự động hóa trên DaiNam ERP',
        'body_html': (
            '<p style="margin:0 0 12px;">Kính gửi <strong>{{ name | default:"Quý Đối tác" }}</strong>,</p>'
            '<p style="margin:0 0 16px;color:#334155;">Mỗi tuần, đội ngũ kinh doanh mất bao nhiêu giờ để gom báo cáo từ Excel, Zalo và Facebook? '
            'Đây là kết quả thực tế sau 30 ngày đồng bộ toàn bộ quy trình trên <strong>DaiNam Tech ERP 20</strong>:</p>'
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 20px;border-collapse:separate;border-spacing:8px 0;">'
            '<tr>'
            '<td width="33%" style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:10px;padding:12px 10px;text-align:center;">'
            '<div style="font-size:18px;font-weight:800;color:#0f766e;">3.2x</div>'
            '<div style="font-size:11.5px;color:#475569;margin-top:2px;">Hiệu quả ROI</div></td>'
            '<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 10px;text-align:center;">'
            '<div style="font-size:18px;font-weight:800;color:#1e40af;">-40%</div>'
            '<div style="font-size:11.5px;color:#475569;margin-top:2px;">Thời gian nhập liệu</div></td>'
            '<td width="33%" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 10px;text-align:center;">'
            '<div style="font-size:18px;font-weight:800;color:#0f172a;">6 kênh</div>'
            '<div style="font-size:11.5px;color:#475569;margin-top:2px;">Chăm sóc tự động</div></td>'
            '</tr></table>'
            '<div style="background:#f8fafc;border-left:4px solid #1e40af;border-radius:8px;padding:12px 16px;margin:0 0 20px;font-size:13.5px;color:#1e293b;">'
            '<strong>Đặc quyền tháng này:</strong> Tặng phiên tư vấn kiến trúc &amp; Demo 1-1 theo đúng quy trình doanh nghiệp của Quý khách.'
            '</div>'
            '<div style="text-align:center;margin:20px 0 18px;">'
            '<a href="{{ card_url }}" data-dn-cta="1" style="display:inline-block;background:linear-gradient(135deg,#0f766e 0%,#1e40af 100%);background-color:#0f766e;color:#ffffff;padding:13px 28px;border-radius:999px;text-decoration:none;font-weight:700;font-size:14px;">Xem Case Study &amp; Nhận Demo 1-1 &rarr;</a>'
            '</div>'
            '<p style="margin:0;font-size:11.5px;color:#64748b;text-align:center;">Quý khách có thể <a href="{{ unsubscribe_url }}" style="color:#475569;text-decoration:underline;">tùy chỉnh kênh nhận tin hoặc hủy đăng ký</a> bất kỳ lúc nào.</p>'
        ),
        'state': 'approved',
    })
    ct_sms = Content.create({
        'name': 'SMS Brandname — Ưu đãi Demo ERP 20 (GSM-7 1 tin)',
        'campaign_id': camp_erp.id,
        'channel_type': 'sms',
        'channel_account_id': ch_sms.id if ch_sms else False,
        'subject': 'SMS DaiNam Tech',
        'body_text': '[DAINAM TECH] Tang {{ name | default:"Quy khach" }} uu dai 20% goi ERP 20 & AI. Demo: {{ card_url }}. Soan TC gui 19006868 de tu choi.',
        'state': 'approved',
    })
    Content.create({
        'name': 'Zalo ZNS — Đặc quyền Gia hạn & Nâng cấp ERP 20',
        'campaign_id': camp_wb.id if camp_wb else camp_erp.id,
        'channel_type': 'zalo_zns',
        'channel_account_id': ch_zns.id if ch_zns else False,
        'subject': 'Ưu đãi nâng cấp DaiNam ERP 20 & Trợ lý AI',
        'body_text': 'DaiNam Tech gửi tặng Quý Đối tác gói rà soát hiệu năng hệ thống miễn phí & ưu đãi 20% nâng cấp phân hệ Marketing Hub 6 kênh. Nhấn xem chi tiết để kích hoạt.',
        'zns_template_id': 'ZNS-DN-WINBACK-01',
        'zns_template_approved': True,
        'state': 'approved',
    })
    ct_social = Content.create({
        'name': 'Bài đăng Ra mắt Unified Marketing Hub 6 Kênh',
        'campaign_id': camp_erp.id,
        'channel_type': 'social',
        'channel_account_id': ch_fb.id if ch_fb else False,
        'subject': 'Ra mắt Unified Marketing Hub trên DaiNam ERP 20',
        'body_text': (
            'Quản lý Facebook Ads, Email, Zalo ZNS và CRM trên 5 công cụ rời rạc khiến bạn mất dấu doanh thu thực?\n\n'
            'DaiNam Tech ERP 20 hợp nhất trọn bộ Marketing 6 kênh vào một màn hình duy nhất:\n'
            '✓ Tự động đăng bài & đo chuẩn CPM, CTR, CPL, ROAS thời gian thực\n'
            '✓ Bắn lead trực tiếp về CRM kèm phân loại ý định hỏi mua bằng AI\n'
            '✓ Bảo vệ dữ liệu khách hàng tuyệt đối theo Luật 91/2025/QH15\n\n'
            'Để lại bình luận "DEMO" để nhận tài khoản trải nghiệm 1-1 ngay hôm nay.\n'
            '#DaiNamTech #ERP20 #MarketingAutomation'
        ),
        'media_count': 2,
        'media_size_mb': 3.4,
        'state': 'approved',
    })

    # 3. Tạo Dynamic Marketing Cards & Pre-render thật cho khách hàng CRM
    CardCfg = env['mkt.card.config'].sudo()
    CardInst = env['mkt.card.instance'].sudo()
    card_summit = CardCfg.create({
        'name': 'Thẻ Mời VIP — DaiNam Tech Summit 2026',
        'campaign_id': camp_summit.id if camp_summit else camp_erp.id,
        'layout_theme': 'nordic_slate',
        'badge_text': 'DAINAM TECH SUMMIT 2026 • VIP PASS',
        'header_template': 'Thư Mời Hội Nghị Chuyển Đổi Số Doanh Nghiệp',
        'subheader_template': 'Trải nghiệm trực tiếp Unified Marketing Hub & Trợ lý AI ERP chuẩn bảo mật Việt Nam.',
        'cta_label': 'Nhận vé & Trải nghiệm ngay',
        'target_url': 'http://localhost:3000/products.html',
    })
    card_vip = CardCfg.create({
        'name': 'Thẻ Tri Ân Khách Hàng VIP — Win-back 2026',
        'campaign_id': camp_wb.id if camp_wb else camp_erp.id,
        'layout_theme': 'emerald_vip',
        'badge_text': 'DAINAM TECH • ĐẶC QUYỀN KHÁCH HÀNG VIP',
        'header_template': 'Ưu Đãi Nâng Cấp Hệ Sinh Thái ERP Toàn Diện',
        'subheader_template': 'Tặng gói tư vấn tối ưu quy trình & đào tạo đội ngũ trị giá 15.000.000 VNĐ.',
        'cta_label': 'Kích hoạt đặc quyền',
        'target_url': 'http://localhost:3000/contact.html',
    })

    # 4. Cấp bằng chứng Consent (Luật 91/2025) & Render thẻ thật cho khách hàng sẵn có trong CRM
    customers = env['khach_hang.customer'].sudo().search([], limit=8)
    leads = env['khach_hang.potential_customer'].sudo().search([], limit=6)
    Consent = env['mkt.consent.log'].sudo()
    Dispatch = env['mkt.dispatch.queue'].sudo()
    Event = env['mkt.tracking.event'].sudo()

    for idx, c in enumerate(customers):
        em = normalize_email(c.email)
        ph = normalize_phone_e164(c.phone)
        if em:
            Consent.create({
                'customer_id': c.id, 'raw_address': c.email, 'normalized_address': em,
                'channel_type': 'email', 'action': 'granted', 'consent_source': 'contract',
                'evidence_note': 'Khách ký điều khoản đồng ý nhận bản tin kỹ thuật & ưu đãi trên hợp đồng dịch vụ.',
            })
        if ph:
            Consent.create({
                'customer_id': c.id, 'raw_address': c.phone, 'normalized_address': ph,
                'channel_type': 'sms', 'action': 'granted', 'consent_source': 'contract',
                'evidence_note': 'Khách đồng ý nhận SMS/ZNS chăm sóc định kỳ.',
            })
        if idx < 4:
            inst = CardInst.get_or_create_for_recipient(card_summit, customer_id=c.id, recipient_name=c.name)
            inst.write({'share_count': 2 + idx, 'click_count': 5 + idx * 2})
        if idx == 0:
            CardInst.get_or_create_for_recipient(card_vip, customer_id=c.id, recipient_name=c.name)

        # Gắn UTM & lịch sử gửi/mở/click mẫu sống động
        c.with_context(skip_mkt_automation=True).write({
            'mkt_campaign_id': camp_erp.id if idx % 2 == 0 else (camp_summit.id if camp_summit else camp_erp.id),
            'utm_campaign': camp_erp.utm_campaign if idx % 2 == 0 else (camp_summit.utm_campaign if camp_summit else camp_erp.utm_campaign),
            'lead_score': 25 + idx * 10,
        })
        if em:
            camp_use = camp_erp if idx % 2 == 0 else (camp_summit or camp_erp)
            d_key = build_dedup_key(f'seed:{camp_use.id}:email', 'email', em)
            st = 'clicked' if idx < 4 else ('opened' if idx < 6 else 'delivered')
            job = Dispatch.create({
                'campaign_id': camp_use.id,
                'content_id': ct_email_a.id,
                'channel_account_id': ch_email.id if ch_email else False,
                'channel_type': 'email',
                'customer_id': c.id,
                'recipient_name': c.name,
                'normalized_address': em,
                'dedup_key': d_key,
                'rendered_subject': f'[DaiNam ERP] Kính mời {c.name} trải nghiệm ERP 2026',
                'rendered_body': ct_email_a.body_html,
                'state': st,
                'sent_at': now - timedelta(hours=36 - idx * 2),
                'delivered_at': now - timedelta(hours=36 - idx * 2) + timedelta(seconds=15),
                'external_msg_id': f'SBX-SEED-EM-{c.id}',
                'estimated_cost': 15.0,
                'actual_cost': 15.0,
            })
            Event.create({'dispatch_id': job.id, 'campaign_id': camp_use.id, 'customer_id': c.id, 'event_type': 'delivered', 'occurred_at': job.delivered_at})
            if st in ('opened', 'clicked'):
                Event.create({'dispatch_id': job.id, 'campaign_id': camp_use.id, 'customer_id': c.id, 'event_type': 'open', 'occurred_at': job.delivered_at + timedelta(minutes=12)})
            if st == 'clicked':
                Event.create({'dispatch_id': job.id, 'campaign_id': camp_use.id, 'customer_id': c.id, 'event_type': 'click', 'occurred_at': job.delivered_at + timedelta(minutes=18)})

    # Ghi nhận 2 lượt Bot Click (<2s / Mimecast) để hiện rõ trên bộ lọc Bot của Command Center
    first_job = Dispatch.search([], limit=1)
    if first_job:
        Event.create({
            'dispatch_id': first_job.id, 'campaign_id': first_job.campaign_id.id,
            'customer_id': first_job.customer_id.id if first_job.customer_id else False,
            'event_type': 'click', 'occurred_at': (first_job.delivered_at or now) + timedelta(milliseconds=400),
            'user_agent': 'Mimecast-Email-Scanner/2.1', 'is_suspected_bot': True,
            'bot_reason': 'User-Agent khớp bộ lọc quét tự động (Mimecast) & click < 2 giây',
        })

    # Gắn Lead CRM & Đơn hàng hiện có vào chiến dịch để Dashboard ROI có số liệu thật ngay lập tức!
    level_base_scores = {'high': 42, 'medium': 20, 'low': 8}
    for idx, l in enumerate(leads):
        camp_use = camp_erp if idx % 2 == 0 else (camp_summit or camp_erp)
        base_sc = level_base_scores.get(l.interest_level or 'medium', 20)
        synced_score = base_sc + (idx % 3) * 4 if (l.interest_level or 'medium') != 'low' else 8
        l.with_context(skip_mkt_automation=True).write({
            'mkt_campaign_id': camp_use.id,
            'utm_source': camp_use.utm_source,
            'utm_medium': camp_use.utm_medium,
            'utm_campaign': camp_use.utm_campaign,
            'lead_score': synced_score,
        })

    orders = env['khach_hang.order'].sudo().search([('state', 'in', ('confirmed', 'shipping', 'done'))], limit=6)
    for idx, o in enumerate(orders):
        camp_use = camp_erp if idx % 3 == 0 else (camp_summit if (idx % 3 == 1 and camp_summit) else (camp_wb or camp_erp))
        o.write({
            'mkt_campaign_id': camp_use.id,
            'utm_source': camp_use.utm_source,
            'utm_medium': camp_use.utm_medium,
            'utm_campaign': camp_use.utm_campaign,
        })
        Event.create({
            'campaign_id': camp_use.id,
            'customer_id': o.customer_id.id if o.customer_id else False,
            'order_id': o.id,
            'event_type': 'convert',
            'occurred_at': o.date_order or now,
        })

    # 5. Link Tracker UTM chuẩn
    env['mkt.link.tracker'].sudo().create([
        {
            'name': 'Landing Page Giải pháp DaiNam ERP 2026',
            'campaign_id': camp_erp.id,
            'content_id': ct_email_a.id,
            'short_code': 'erp2026',
            'target_url': 'http://localhost:3000/products.html',
            'fallback_url': 'http://localhost:3000/index.html',
            'utm_source': 'email_marketing',
            'utm_medium': 'newsletter',
            'click_count': 42,
            'bot_click_count': 7,
        },
        {
            'name': 'Form Đăng ký Hội nghị DaiNam Summit 2026',
            'campaign_id': camp_summit.id if camp_summit else camp_erp.id,
            'short_code': 'summit26',
            'target_url': 'http://localhost:3000/contact.html',
            'fallback_url': 'http://localhost:3000/products.html',
            'utm_source': 'marketing_card',
            'utm_medium': 'social_share',
            'click_count': 28,
            'bot_click_count': 3,
        },
    ])

    # 6. Social Publications & Omnichannel Inbox
    Pub = env['mkt.social.publication'].sudo()
    pub_fb = Pub.create({
        'content_id': ct_social.id,
        'channel_account_id': ch_fb.id if ch_fb else False,
        'state': 'published',
        'published_at': now - timedelta(hours=14),
        'external_post_id': 'FB-POST-2026001',
        'reach': 4250, 'likes': 186, 'comments_count': 24, 'shares_count': 39, 'clicks_count': 112,
    })
    Pub.create({
        'content_id': ct_social.id,
        'channel_account_id': ch_li.id if ch_li else False,
        'state': 'published',
        'published_at': now - timedelta(hours=13),
        'external_post_id': 'LI-POST-2026002',
        'reach': 1980, 'likes': 94, 'comments_count': 11, 'shares_count': 19, 'clicks_count': 67,
    })

    Inter = env['mkt.social.interaction'].sudo()
    Inter.create([
        {
            'publication_id': pub_fb.id,
            'channel_account_id': ch_fb.id if ch_fb else False,
            'external_event_id': 'FB-CMT-DEMO-001',
            'interaction_type': 'comment',
            'author_name': 'Công ty TNHH Phần mềm Sao Mai',
            'author_handle': 'lienhe@saomaitech.vn',
            'content': 'ERP bên mình đang cần tích hợp cả Marketing Automation và Quản lý 500 nhân sự, cho mình xin báo giá chi tiết nhé!',
            'sentiment': 'positive',
            'state': 'new',
        },
        {
            'publication_id': pub_fb.id,
            'channel_account_id': ch_fb.id if ch_fb else False,
            'external_event_id': 'FB-MSG-DEMO-002',
            'interaction_type': 'message',
            'author_name': 'Phạm Quốc Bảo — Tập đoàn Minh Phát',
            'author_handle': '0912888999',
            'content': 'Bên mình muốn đăng ký 3 suất tham dự DaiNam Tech Summit 2026 và nhận demo tính năng Zalo ZNS.',
            'sentiment': 'positive',
            'state': 'new',
        },
        {
            'publication_id': pub_fb.id,
            'channel_account_id': ch_fb.id if ch_fb else False,
            'external_event_id': 'FB-CMT-DEMO-003',
            'interaction_type': 'comment',
            'author_name': 'Lê Thị Hồng Nhung',
            'author_handle': 'nhung.le@hanoiholding.vn',
            'content': 'Mình đặt đơn hàng hôm qua nhưng chưa thấy nhân viên gọi xác nhận, hỗ trợ kiểm tra giúp mình với!',
            'sentiment': 'negative',
            'state': 'new',
        },
    ])

    # 7. Luồng Visual Workflow Automation chuẩn 5 Node rẽ nhánh (tọa độ sẵn đẹp mắt trên Canvas!)
    Flow = env['mkt.automation.flow'].sudo()
    Node = env['mkt.workflow.node'].sudo()

    flow_nurture = Flow.create({
        'name': 'Luồng Nuôi Dưỡng Lead Đa Kênh (Email + Card → SMS / Task KPI)',
        'campaign_id': camp_erp.id,
        'segment_id': seg_leads.id if seg_leads else False,
        'target_model': 'khach_hang.potential_customer',
        'max_entry_per_record': 1,
        'reentry_cooldown_hours': 72,
        'exit_on_order': True,
        'exit_on_complaint': True,
        'exit_on_opt_out': True,
    })
    v1 = flow_nurture.active_version_id
    n1 = Node.create({
        'name': '1. Render Card & Gửi Email Chào Mừng',
        'flow_version_id': v1.id, 'trigger_type': 'begin', 'delay_value': 0, 'delay_unit': 'minutes',
        'action_type': 'send_card', 'content_id': ct_email_a.id, 'card_config_id': card_summit.id,
        'pos_x': 50, 'pos_y': 220,
    })
    n2 = Node.create({
        'name': '2A. Cộng +20 Lead Score (Quan Tâm Cao)',
        'flow_version_id': v1.id, 'parent_node_id': n1.id, 'trigger_type': 'clicked', 'delay_value': 0, 'delay_unit': 'minutes',
        'action_type': 'update_lead_score', 'action_config_json': '{"score_delta": 20, "interest_level": "high"}',
        'pos_x': 400, 'pos_y': 80,
    })
    Node.create({
        'name': '3A. Giao Task KPI Sale Gọi Chốt Đơn',
        'flow_version_id': v1.id, 'parent_node_id': n2.id, 'trigger_type': 'timeout', 'delay_value': 1, 'delay_unit': 'hours',
        'action_type': 'create_task', 'action_config_json': '{"task_title": "Gọi tư vấn chốt đơn Lead nóng từ Marketing", "priority": "3", "deadline_days": 1}',
        'pos_x': 760, 'pos_y': 80,
    })
    Node.create({
        'name': '2B. Nhắc Qua SMS Brandname (Sau 48h Chưa Mở)',
        'flow_version_id': v1.id, 'parent_node_id': n1.id, 'trigger_type': 'not_opened', 'delay_value': 48, 'delay_unit': 'hours',
        'action_type': 'send_sms', 'content_id': ct_sms.id,
        'pos_x': 400, 'pos_y': 360,
    })
    Node.create({
        'name': '2C. Tri Ân Chia Sẻ Card (Ghi Chăm Sóc VIP)',
        'flow_version_id': v1.id, 'parent_node_id': n1.id, 'trigger_type': 'shared_card', 'delay_value': 0, 'delay_unit': 'minutes',
        'action_type': 'create_care_activity', 'action_config_json': '{"note": "Khách chia sẻ Marketing Card trên mạng xã hội — tặng ưu đãi Đại sứ thương hiệu."}',
        'pos_x': 760, 'pos_y': 360,
    })
    flow_nurture.action_activate_flow()

    # Luồng 2: Win-back khách Churn Risk cao
    flow_wb = Flow.create({
        'name': 'Luồng Tự Động Giữ Chân Khách Rủi Ro Rời Bỏ (Churn Win-back)',
        'campaign_id': camp_wb.id if camp_wb else camp_erp.id,
        'segment_id': seg_churn.id if seg_churn else False,
        'target_model': 'khach_hang.customer',
        'entry_domain': "[('churn_risk_label', '=', 'high')]",
        'max_entry_per_record': 1,
        'reentry_cooldown_hours': 168,
        'exit_on_order': True,
        'exit_on_complaint': True,
        'exit_on_opt_out': True,
    })
    vw1 = flow_wb.active_version_id
    wn1 = Node.create({
        'name': '1. Gửi Thẻ Đặc Quyền Win-back VIP',
        'flow_version_id': vw1.id, 'trigger_type': 'begin', 'delay_value': 0, 'delay_unit': 'minutes',
        'action_type': 'send_card', 'content_id': ct_email_a.id, 'card_config_id': card_vip.id,
        'pos_x': 80, 'pos_y': 190,
    })
    Node.create({
        'name': '2. Tạo Task CSKH Chuyên Sâu (Ưu tiên Rất cao)',
        'flow_version_id': vw1.id, 'parent_node_id': wn1.id, 'trigger_type': 'timeout', 'delay_value': 24, 'delay_unit': 'hours',
        'action_type': 'create_task', 'action_config_json': '{"task_title": "Chăm sóc giữ chân KH Churn Risk cao", "priority": "3", "deadline_days": 2}',
        'pos_x': 460, 'pos_y': 190,
    })
    flow_wb.action_activate_flow()

    # 8. Sinh công việc KPI cho chiến dịch chủ lực & đồng bộ doanh thu lưu trữ cho biểu đồ
    camp_erp.action_generate_campaign_tasks()
    env['mkt.campaign'].sudo().sync_stored_attributed_revenues()

    # 9. Khởi tạo thông báo In-App mẫu cho khách hàng Web Portal (hiện ngay trên Chuông thông báo :3000)
    InApp = env['mkt.inapp.notification'].sudo()
    if InApp.search_count([]) == 0:
        for cust in env['khach_hang.customer'].sudo().search([], limit=4):
            InApp.create({
                'customer_id': cust.id,
                'campaign_id': camp_erp.id,
                'event_code': 'campaign',
                'title': 'Chào mừng tới DaiNam Tech ERP 2026',
                'content': f'Kính chào {cust.name}, bạn đã được tặng Thẻ Ưu Đãi Doanh nghiệp và quyền truy cập trọn bộ 11 phân hệ quản trị hiện đại.',
                'cta_url': 'products.html',
            })

    # 10. Khởi tạo Sandbox Meta Ad Account, Traffic 7 ngày & chạy Vòng lặp Tối ưu ban đầu (idempotent)
    _seed_closed_loop_growth(env, camp_erp, camp_wb)

    _logger.info('[Unified Marketing Hub] Khởi tạo xong dữ liệu mẫu liên thông ERP!')


def _seed_closed_loop_growth(env, camp_erp=None, camp_wb=None):
    """Seed an toàn (idempotent) tài khoản Meta Sandbox, traffic mẫu 7 ngày và chạy Optimizer lần đầu."""
    from .services.meta_ads_connector import pull_meta_insights, send_capi_event, sync_segment_to_meta_audience
    from .services.optimizer import run_optimization_loop

    if 'mkt.meta.ad.account' not in env:
        return
    MetaAcc = env['mkt.meta.ad.account'].sudo()
    acc = MetaAcc.search([('ad_account_id', '=', 'act_dainam_sandbox_01')], limit=1)
    if not acc:
        acc = MetaAcc.create({
            'name': 'DaiNam Tech — Meta Ads (Sandbox)',
            'ad_account_id': 'act_dainam_sandbox_01',
            'pixel_id': 'px_dainam_2026',
            'page_id': 'pg_dainam_tech',
            'app_secret': 'sandbox_verify_secret_2026',
            'mode': 'sandbox',
        })

    if not camp_erp:
        camp_erp = env['mkt.campaign'].sudo().search([('state', '=', 'running')], limit=1)
    if not camp_wb:
        camp_wb = env['mkt.campaign'].sudo().search([('state', 'in', ('running', 'done'))], order='id desc', limit=1)

    TrafficDaily = env['mkt.traffic.daily'].sudo()
    if TrafficDaily.search_count([]) == 0 and camp_erp:
        today = fields.Date.context_today(acc)
        for d_off in range(7):
            dt = today - timedelta(days=d_off)
            TrafficDaily.create({
                'date': dt,
                'source': 'facebook' if d_off % 2 == 0 else 'direct',
                'campaign_id': camp_erp.id,
                'device_type': 'mobile' if d_off % 3 == 0 else 'desktop',
                'page_views': 140 + d_off * 18,
                'unique_visitors': 85 + d_off * 11,
                'product_views': 42 + d_off * 5,
                'add_to_carts': 8 + (d_off % 4),
                'checkouts': 3 + (d_off % 3),
                'leads': 2 + (d_off % 2),
                'orders': 1 if d_off in (0, 2, 5) else 0,
                'revenue': 25_000_000.0 if d_off in (0, 2, 5) else 0.0,
            })

    WebEv = env['mkt.web.event'].sudo()
    cust = env['khach_hang.customer'].sudo().search([], limit=1)
    if WebEv.search_count([]) == 0 and camp_erp and cust:
        for idx in range(3):
            WebEv.record_web_event({
                'event_id': f'seed_atc_{idx}',
                'visitor_id': f'v_seed_{idx}',
                'session_id': f's_seed_{idx}',
                'event_type': 'add_to_cart',
                'page_path': '/products.html',
                'utm_source': 'facebook',
                'utm_campaign': camp_erp.utm_campaign or '',
                'value': 15_000_000.0,
            }, user_agent='Mozilla/5.0 Chrome/120', ip_address=f'113.160.1.{idx + 1}')
            WebEv.bind_visitor_identity(f'v_seed_{idx}', customer_id=cust.id)

    pull_meta_insights(env, acc, days=7)
    if camp_erp and cust:
        send_capi_event(env, 'Lead', event_id='seed_capi_lead_1', customer=cust, campaign=camp_erp, fbp='fb.1.1700000000.12345')
    seg = env['mkt.segment'].sudo().search([], limit=1)
    if seg and env['mkt.meta.audience.sync'].sudo().search_count([]) == 0:
        sync_segment_to_meta_audience(env, acc, seg, audience_type='custom')
    if env['mkt.learning.log'].sudo().search_count([]) == 0:
        run_optimization_loop(env)
    _seed_facebook_ads_3tier(env)


def _seed_facebook_ads_3tier(env):
    """Seed an toàn (idempotent) 3 tầng Facebook Ads, Auto-Post & 4 Quy tắc Bảo vệ Ngân sách."""
    if 'mkt.fb.adset' not in env:
        return
    Rule = env['mkt.fb.automated.rule'].sudo()
    if Rule.search_count([]) == 0:
        Rule.create([
            {
                'name': 'Tự động dừng Ads khi CPA/CPL vượt 1.500.000 VNĐ',
                'rule_type': 'pause_high_cpa',
                'min_spend': 1_500_000.0,
                'threshold_value': 1_500_000.0,
                'action_mode': 'pause',
            },
            {
                'name': 'Cảnh báo Mỏi Quảng cáo khi Frequency >= 3.5x',
                'rule_type': 'alert_ad_fatigue',
                'min_spend': 500_000.0,
                'threshold_value': 3.5,
                'action_mode': 'pause',
            },
            {
                'name': 'Auto-Boost bài tự nhiên tương tác cao (>= 15 điểm)',
                'rule_type': 'auto_boost_organic',
                'min_spend': 0.0,
                'threshold_value': 15.0,
                'action_mode': 'boost',
                'auto_boost_daily_budget': 1_200_000.0,
            },
            {
                'name': 'Tự động dừng Ads ngay khi Giải pháp hết tồn kho (= 0)',
                'rule_type': 'pause_out_of_stock',
                'min_spend': 0.0,
                'threshold_value': 0.0,
                'action_mode': 'pause',
            },
        ])

    AdSet = env['mkt.fb.adset'].sudo()
    if AdSet.search_count([]) > 0:
        return

    ch_fb = env['mkt.channel.account'].sudo().search([('channel_type', '=', 'facebook'), ('active', '=', True)], limit=1)
    ad_acc = env['mkt.meta.ad.account'].sudo().search([('active', '=', True)], limit=1)
    camp_erp = env.ref('unified_marketing_hub.mkt_campaign_erp_q4', raise_if_not_found=False) or env['mkt.campaign'].sudo().search([('state', '=', 'running')], limit=1)
    camp_wb = env.ref('unified_marketing_hub.mkt_campaign_winback', raise_if_not_found=False) or camp_erp
    if not ch_fb or not camp_erp:
        return

    ch_fb.write({'health_status': 'ok', 'token_expires_at': datetime.utcnow() + timedelta(days=60)})
    camp_erp.write({'is_fb_ads': True, 'fb_objective': 'lead_generation', 'fb_bid_strategy': 'cost_cap'})

    prod_erp = env.ref('customer_management.product_real_estate_portal', raise_if_not_found=False) or env['khach_hang.product'].sudo().search([], limit=1)
    prod_mkt = env.ref('customer_management.product_learning_platform', raise_if_not_found=False) or prod_erp
    seg_vip = env['mkt.segment'].sudo().search([('preset_rule', '=', 'vip_customers')], limit=1)
    seg_ex = env['mkt.segment'].sudo().search([('name', '=like', '%Loại trừ%')], limit=1)
    card_cfg = env['mkt.card.config'].sudo().search([], limit=1)

    adset1 = AdSet.create({
        'name': 'B2B CEO/CTO — Hà Nội & TP.HCM (Enterprise ERP 2026)',
        'code': 'ADSET-ERP-01',
        'campaign_id': camp_erp.id,
        'ad_account_id': ad_acc.id if ad_acc else False,
        'product_id': prod_erp.id if prod_erp else False,
        'daily_budget': 2_000_000.0,
        'lifetime_budget': 20_000_000.0,
        'bid_cap_amount': 15_000.0,
        'max_cpa_threshold': 1_800_000.0,
        'custom_audience_segment_id': seg_vip.id if seg_vip else False,
        'exclusion_segment_id': seg_ex.id if seg_ex else False,
        'state': 'active',
    })
    adset2 = AdSet.create({
        'name': 'Trưởng phòng Marketing — Retargeting & Lookalike',
        'code': 'ADSET-MKT-02',
        'campaign_id': camp_wb.id if camp_wb else camp_erp.id,
        'ad_account_id': ad_acc.id if ad_acc else False,
        'product_id': prod_mkt.id if prod_mkt else False,
        'daily_budget': 1_500_000.0,
        'lifetime_budget': 15_000_000.0,
        'bid_cap_amount': 12_000.0,
        'max_cpa_threshold': 1_500_000.0,
        'state': 'active',
    })

    Content = env['mkt.content'].sudo()
    Pub = env['mkt.social.publication'].sudo()
    Inter = env['mkt.social.interaction'].sudo()
    now = fields.Datetime.now()

    ct1 = Content.create({
        'name': '[FB Ads] Ra mắt DaiNam Enterprise ERP Suite 2026',
        'campaign_id': camp_erp.id, 'channel_type': 'social', 'channel_account_id': ch_fb.id,
        'subject': 'DaiNam Enterprise ERP Suite 2026',
        'body_text': (
            'Dữ liệu kinh doanh nằm rải rác trên Excel, Zalo và 5 công cụ rời rạc khiến lãnh đạo chậm ra quyết định?\n\n'
            'DaiNam Enterprise ERP 20 hợp nhất trọn bộ vận hành doanh nghiệp trên một nền tảng duy nhất:\n'
            '✓ Giảm tới 40% chi phí nhập liệu & tổng hợp báo cáo thủ công\n'
            '✓ Đồng bộ tức thời CRM 360°, Kho vận, Kế toán, Nhân sự & Marketing 6 kênh\n'
            '✓ Tích hợp Trợ lý AI chuẩn bảo mật dữ liệu DLP (Luật 91/2025)\n\n'
            'Đăng ký Demo 1-1 miễn phí cùng kiến trúc sư giải pháp ngay bên dưới.\n'
            '#DaiNamTech #EnterpriseERP #ChuyenDoiSoB2B'
        ),
        'state': 'approved',
    })
    pub1 = Pub.create({
        'content_id': ct1.id, 'channel_account_id': ch_fb.id, 'adset_id': adset1.id,
        'product_id': prod_erp.id if prod_erp else False,
        'card_config_id': False,
        'headline': 'DaiNam ERP 20 — Hợp Nhất 11 Phân Hệ & AI Bảo Mật DLP',
        'post_body': ct1.body_text,
        'cta_type': 'get_quote', 'is_sponsored': True, 'ad_delivery_state': 'active',
        'enable_lead_form': True, 'state': 'published',
        'published_at': now - timedelta(days=2), 'external_post_id': 'FB-ADS-SEED-001',
        'ad_spend': 4_850_000.0, 'impressions': 82400, 'reach': 38200,
        'all_clicks': 2410, 'clicks_count': 1580, 'landing_page_views': 1210,
        'likes': 412, 'love_count': 96, 'care_count': 34, 'comments_count': 2, 'shares_count': 48,
        'leads_count': 6, 'orders_count': 1, 'attributed_revenue': 45_000_000.0,
        'sim_synced_at': now,
    })

    ct2 = Content.create({
        'name': '[FB Ads] Unified Marketing Hub & Facebook Ads Automation',
        'campaign_id': camp_wb.id if camp_wb else camp_erp.id, 'channel_type': 'social', 'channel_account_id': ch_fb.id,
        'subject': 'Tự động hóa Facebook Ads & 6 kênh CSKH',
        'body_text': (
            'Chi ngân sách Facebook Ads lớn nhưng không đo được bao nhiêu đơn hàng thực sự về CRM?\n\n'
            'Unified Marketing Hub trên DaiNam ERP 20 giải quyết triệt để bài toán ROI:\n'
            '✓ Đo chính xác CPM, CTR, CPL, CPA & ROAS theo từng nhóm quảng cáo\n'
            '✓ Tự động ngắt bài Ads khi chi phí vượt ngưỡng hoặc hết tồn kho\n'
            '✓ Chăm sóc lại Lead tự động qua Email, SMS Brandname & Zalo ZNS\n\n'
            'Nhấn "Tìm hiểu thêm" để nhận bảng tính ROI mẫu cho doanh nghiệp của bạn.\n'
            '#FacebookAds #MarketingHub #DaiNamTech'
        ),
        'state': 'approved',
    })
    Pub.create({
        'content_id': ct2.id, 'channel_account_id': ch_fb.id, 'adset_id': adset2.id,
        'product_id': prod_mkt.id if prod_mkt else False,
        'headline': 'Tăng 3.2x ROAS Nhờ Facebook Ads & Marketing Hub AI',
        'post_body': ct2.body_text,
        'cta_type': 'learn_more', 'is_sponsored': True, 'ad_delivery_state': 'active',
        'enable_lead_form': True, 'state': 'published',
        'published_at': now - timedelta(days=1), 'external_post_id': 'FB-ADS-SEED-002',
        'ad_spend': 2_640_000.0, 'impressions': 46200, 'reach': 23800,
        'all_clicks': 1290, 'clicks_count': 860, 'landing_page_views': 680,
        'likes': 218, 'love_count': 54, 'care_count': 19, 'comments_count': 1, 'shares_count': 27,
        'leads_count': 4, 'orders_count': 1, 'attributed_revenue': 26_000_000.0,
        'sim_synced_at': now,
    })

    ct3 = Content.create({
        'name': '[FB Organic] Checklist 5 Bước Số hóa Văn bản QLVB & Nhân sự',
        'campaign_id': camp_erp.id, 'channel_type': 'social', 'channel_account_id': ch_fb.id,
        'subject': 'Checklist Số hóa QLVB & HRM 2026',
        'body_text': (
            '5 bước chuẩn hóa hơn 1.000 hồ sơ nhân sự và văn bản hành chính không còn thất lạc:\n\n'
            '✓ Số hóa hồ sơ chuẩn CCCD 12 số, ngày sinh & phân quyền theo phòng ban\n'
            '✓ Tự động trích xuất PDF văn bản đến/đi bằng Vision OCR chỉ trong 1 chạm\n'
            '✓ Liên thông luồng phê duyệt tờ trình chiến dịch sang Ban Giám đốc\n\n'
            'Bình luận "CHECKLIST" để đội ngũ DaiNam Tech gửi tặng bản PDF chi tiết.\n'
            '#SoHoaDoanhNghiep #HRM #DaiNamTech'
        ),
        'state': 'approved',
    })
    Pub.create({
        'content_id': ct3.id, 'channel_account_id': ch_fb.id,
        'product_id': env.ref('customer_management.product_appointment_booking', raise_if_not_found=False).id if env.ref('customer_management.product_appointment_booking', raise_if_not_found=False) else False,
        'headline': 'Tải Miễn Phí Checklist Số Hóa Nhân Sự & QLVB',
        'post_body': ct3.body_text,
        'cta_type': 'learn_more', 'is_sponsored': False, 'ad_delivery_state': 'organic',
        'auto_boost_enabled': True, 'auto_boost_threshold': 15,
        'state': 'published', 'published_at': now - timedelta(hours=8),
        'external_post_id': 'FB-ORG-SEED-003',
        'reach': 1420, 'impressions': 1950, 'likes': 9, 'love_count': 2, 'comments_count': 1, 'shares_count': 1,
        'sim_synced_at': now,
    })

    ct4 = Content.create({
        'name': '[FB Scheduled] Mời Webinar Trợ lý AI & DLP An toàn Doanh nghiệp',
        'campaign_id': camp_erp.id, 'channel_type': 'social', 'channel_account_id': ch_fb.id,
        'subject': 'Webinar AI Doanh nghiệp & Bảo mật DLP',
        'body_text': (
            'Ứng dụng AI tra cứu số liệu ERP nhưng vẫn lo ngại rò rỉ dữ liệu khách hàng?\n\n'
            'Tham gia Webinar trực tuyến tuần này cùng chuyên gia DaiNam Tech để nắm trọn:\n'
            '✓ Cơ chế che mờ PII & chặn lộ lọt dữ liệu tự động chuẩn DLP\n'
            '✓ Demo AI soạn chiến dịch, chấm điểm chống Spam & phân loại bình luận\n'
            '✓ Giải đáp 1-1 bài toán triển khai cho doanh nghiệp vừa và lớn\n\n'
            'Nhấn "Đăng ký" để giữ chỗ miễn phí (giới hạn 50 doanh nghiệp).\n'
            '#WebinarAI #BaoMatDLP #DaiNamTech'
        ),
        'state': 'approved',
    })
    Pub.create({
        'content_id': ct4.id, 'channel_account_id': ch_fb.id,
        'product_id': env.ref('customer_management.product_social_network', raise_if_not_found=False).id if env.ref('customer_management.product_social_network', raise_if_not_found=False) else False,
        'headline': 'Webinar: Ứng Dụng AI Vào ERP Chuẩn Bảo Mật DLP',
        'post_body': ct4.body_text,
        'cta_type': 'sign_up', 'is_sponsored': False, 'ad_delivery_state': 'draft',
        'state': 'scheduled', 'scheduled_at': now + timedelta(days=1),
    })

    if not Inter.search([('external_event_id', '=', 'FB-SEED-CMT-01')], limit=1):
        Inter.create([
            {
                'publication_id': pub1.id, 'channel_account_id': ch_fb.id,
                'external_event_id': 'FB-SEED-CMT-01', 'interaction_type': 'comment',
                'author_name': 'Đỗ Văn Minh (Logistics An Phát)', 'author_handle': 'minh.dv@anphat.vn',
                'content': 'Bên mình có 4 kho tại miền Bắc, cho xin báo giá chi tiết gói Enterprise ERP Suite 2026 nhé!',
            },
            {
                'publication_id': pub1.id, 'channel_account_id': ch_fb.id,
                'external_event_id': 'FB-SEED-CMT-02', 'interaction_type': 'comment',
                'author_name': 'Nguyễn Thị Hồng Nhung (Sao Việt Group)', 'author_handle': 'nhung.nth@saoviet.vn',
                'content': 'Giao diện hiện đại và có cả kiểm soát AI rất hay. Triển khai trung bình mất bao lâu vậy shop?',
                'reply_text': 'Chào chị Nhung! Gói ERP tiêu chuẩn triển khai từ 14–45 ngày kèm đào tạo vận hành đầy đủ. Đội ngũ sẽ nhắn chi tiết cho chị ngay ạ!',
                'state': 'replied',
            },
        ])
