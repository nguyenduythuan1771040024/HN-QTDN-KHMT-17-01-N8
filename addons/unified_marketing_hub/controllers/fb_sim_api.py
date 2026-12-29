# -*- coding: utf-8 -*-
"""
2-Way API & Simulator Engine for Mock Facebook Platform (:3002) and Odoo Facebook Ads Manager (:8069).
Endpoints:
  Public / CORS (used by http://localhost:3002 Mock Facebook):
    - GET  /mkt/fb_sim/feed                : Fanpage profile, all FB posts, metrics, comments & replies
    - POST /mkt/fb_sim/interact            : reaction / share / comment / lead_submit / cta_click
    - POST /mkt/fb_sim/simulate_traffic    : pump_delivery / b2b_engagement / ad_fatigue / high_cpa / policy_reject / approve_review
  Authenticated Odoo OWL 3 JSON-RPC (used by Facebook Ads Manager inside Odoo :8069):
    - /mkt_hub/fb_ads/overview
    - /mkt_hub/fb_ads/create_post
    - /mkt_hub/fb_ads/post_action
    - /mkt_hub/fb_ads/adset_toggle
    - /mkt_hub/fb_ads/ai_generate_series
    - /mkt_hub/fb_ads/run_rules
    - /mkt_hub/fb_ads/reply_comment
    - /mkt_hub/fb_ads/simulate
"""
import base64
import hashlib
import hmac
import json
import logging
import random
import time
from datetime import datetime, timedelta
from odoo import fields, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

_logger = logging.getLogger(__name__)
_SIM_RATE_BUCKET = {}

CTA_LABEL_MAP = {
    'get_quote': 'Nhận báo giá',
    'sign_up': 'Đăng ký ngay',
    'learn_more': 'Tìm hiểu thêm',
    'send_message': 'Gửi tin nhắn',
    'shop_now': 'Mua ngay',
}

DELIVERY_STATE_LABELS = {
    'organic': 'Bài tự nhiên',
    'draft': 'Nháp',
    'in_review': 'Đang xét duyệt',
    'learning': 'Đang máy học',
    'active': 'Đang phân phối',
    'ad_fatigue': 'Mỏi quảng cáo',
    'learning_limited': 'Hạn chế máy học',
    'rejected_policy': 'Từ chối vi phạm CS',
    'budget_exhausted': 'Hết ngân sách',
    'paused': 'Tạm dừng',
    'completed': 'Hoàn tất',
}


def _json_resp(payload, status=200):
    return request.make_response(
        json.dumps(payload, ensure_ascii=False, default=str),
        status=status,
        headers=[
            ('Content-Type', 'application/json; charset=utf-8'),
            ('Access-Control-Allow-Origin', '*'),
            ('Access-Control-Allow-Methods', 'GET, POST, OPTIONS'),
            ('Access-Control-Allow-Headers', 'Content-Type, X-Hub-Signature-256'),
        ],
    )


def _check_rate_limit(limit=120):
    ip = (request.httprequest.remote_addr or 'local')[:64]
    now = time.monotonic()
    hist = [t for t in _SIM_RATE_BUCKET.get(ip, []) if now - t < 60.0]
    if len(hist) >= limit:
        return False
    hist.append(now)
    _SIM_RATE_BUCKET[ip] = hist
    return True


def _require_mkt_user():
    u = request.env.user
    if (
        u.has_group('base.group_system')
        or u.has_group('unified_marketing_hub.group_marketing_manager')
        or u.has_group('unified_marketing_hub.group_marketing_user')
    ):
        return
    raise AccessError('Bạn không có quyền thao tác trên Facebook Ads Manager.')


def _build_cta_url(pub):
    base_url = (pub.target_url or 'http://localhost:3000/products.html').strip()
    if 'localhost:8069' in base_url and '/products' in base_url:
        base_url = 'http://localhost:3000/products.html'
    sep = '&' if '?' in base_url else '?'
    utm_camp = (pub.campaign_id.utm_campaign if pub.campaign_id else 'fb_ads') or 'fb_ads'
    utm_med = 'paid_social' if pub.is_sponsored else 'organic_social'
    fbclid = f'IwAR_sim_{pub.id}_{int(time.time())}'
    return f'{base_url}{sep}utm_source=facebook&utm_medium={utm_med}&utm_campaign={utm_camp}&fbclid={fbclid}', fbclid


def _serialize_card_img_url(env, pub):
    if pub.image_url:
        return pub.image_url
    ts = pub.write_date or pub.create_date
    ver = int(ts.timestamp()) if ts else 1
    return f'/mkt/fb_sim/card_image/{pub.id}?v={ver}'


def _serialize_pub(env, pub):
    cta_url, fbclid = _build_cta_url(pub)
    comments = env['mkt.social.interaction'].sudo().search([
        ('publication_id', '=', pub.id),
    ], order='received_at asc, id asc')
    return {
        'id': pub.id,
        'name': pub.headline or pub.content_id.name or f'Bài đăng #{pub.id}',
        'headline': pub.headline or pub.content_id.name or 'Giải pháp Phần mềm Doanh nghiệp DaiNam Tech',
        'body': pub._get_effective_body(),
        'campaign_id': pub.campaign_id.id if pub.campaign_id else False,
        'campaign_name': pub.campaign_id.name if pub.campaign_id else '',
        'campaign_code': pub.campaign_id.code if pub.campaign_id else '',
        'utm_campaign': pub.campaign_id.utm_campaign if pub.campaign_id else '',
        'adset_id': pub.adset_id.id if pub.adset_id else False,
        'adset_name': pub.adset_id.name if pub.adset_id else '',
        'adset_budget': pub.adset_id.lifetime_budget if pub.adset_id else 0.0,
        'adset_daily_budget': pub.adset_id.daily_budget if pub.adset_id else 0.0,
        'product_id': pub.product_id.id if pub.product_id else False,
        'product_name': pub.product_id.name if pub.product_id else '',
        'product_price': pub.product_id.price if pub.product_id else 0.0,
        'product_stock': pub.product_id.stock_quantity if pub.product_id else None,
        'state': pub.state,
        'is_sponsored': bool(pub.is_sponsored),
        'ad_delivery_state': pub.ad_delivery_state or ('active' if pub.is_sponsored else 'organic'),
        'ad_delivery_label': DELIVERY_STATE_LABELS.get(pub.ad_delivery_state or 'organic', pub.ad_delivery_state or ''),
        'cta_type': pub.cta_type or 'get_quote',
        'cta_label': CTA_LABEL_MAP.get(pub.cta_type or 'get_quote', 'Nhận báo giá'),
        'target_url': cta_url,
        'fbclid_sample': fbclid,
        'image_url': _serialize_card_img_url(env, pub),
        'enable_lead_form': bool(pub.enable_lead_form),
        'auto_boost_enabled': bool(pub.auto_boost_enabled),
        'auto_boost_threshold': pub.auto_boost_threshold or 15,
        'policy_reject_reason': pub.policy_reject_reason or '',
        'ai_fix_suggestion': pub.ai_fix_suggestion or '',
        'scheduled_at': fields.Datetime.to_string(pub.scheduled_at) if pub.scheduled_at else '',
        'published_at': fields.Datetime.to_string(pub.published_at) if pub.published_at else '',
        'external_post_id': pub.external_post_id or '',
        'metrics': {
            'ad_spend': round(pub.ad_spend or 0.0, 0),
            'impressions': pub.impressions or 0,
            'reach': pub.reach or 0,
            'frequency': pub.frequency or 0.0,
            'cpm': round(pub.cpm or 0.0, 0),
            'all_clicks': pub.all_clicks or 0,
            'link_clicks': pub.clicks_count or 0,
            'ctr': pub.ctr or 0.0,
            'cpc': round(pub.cpc or 0.0, 0),
            'likes': pub.likes or 0,
            'love_count': pub.love_count or 0,
            'care_count': pub.care_count or 0,
            'comments_count': pub.comments_count or len(comments),
            'shares_count': pub.shares_count or 0,
            'leads_count': pub.leads_count or 0,
            'cpl': round(pub.cpl or 0.0, 0),
            'orders_count': pub.orders_count or 0,
            'cpa': round(pub.cpa or 0.0, 0),
            'attributed_revenue': round(pub.attributed_revenue or 0.0, 0),
            'roas': pub.roas or 0.0,
        },
        'comments': [{
            'id': c.id,
            'author_name': c.author_name,
            'content': c.content,
            'reply_text': c.reply_text or '',
            'sentiment': c.sentiment,
            'ai_intent': c.ai_intent,
            'ai_suggested_reply': c.ai_suggested_reply or '',
            'state': c.state,
            'lead_id': c.lead_id.id if c.lead_id else False,
            'received_at': fields.Datetime.to_string(c.received_at) if c.received_at else '',
        } for c in comments],
    }


def _upsert_daily_insight(env, pub, spend_delta, imps_delta, clicks_delta, leads_delta=0):
    if not pub.campaign_id:
        return
    ad_acc = (pub.adset_id.ad_account_id if pub.adset_id else False) or env['mkt.meta.ad.account'].sudo().search([('active', '=', True)], limit=1)
    if not ad_acc:
        return
    today = fields.Date.context_today(pub)
    Insight = env['mkt.ads.insight.daily'].sudo()
    row = Insight.search([
        ('date', '=', today),
        ('ad_account_id', '=', ad_acc.id),
        ('campaign_id', '=', pub.campaign_id.id),
    ], limit=1)
    if row:
        row.write({
            'spend': (row.spend or 0.0) + spend_delta,
            'impressions': (row.impressions or 0) + imps_delta,
            'clicks': (row.clicks or 0) + clicks_delta,
            'leads_reported': (row.leads_reported or 0) + leads_delta,
        })
    else:
        Insight.create({
            'date': today,
            'ad_account_id': ad_acc.id,
            'campaign_id': pub.campaign_id.id,
            'external_campaign_id': f'fb_sim_{pub.campaign_id.code or pub.campaign_id.id}',
            'spend': spend_delta,
            'impressions': imps_delta,
            'clicks': clicks_delta,
            'leads_reported': leads_delta,
            'company_id': pub.campaign_id.company_id.id or env.company.id,
        })
    all_rows = Insight.search([('campaign_id', '=', pub.campaign_id.id)])
    if all_rows:
        pub.campaign_id.sudo().write({'media_spend': round(sum(all_rows.mapped('spend')), 0)})


def _execute_simulation(env, pub, action_type, params=None):
    """Shared simulation core invoked from both :3002 Simulator Dock and :8069 Odoo Manager."""
    params = params or {}
    now = fields.Datetime.now()
    Rule = env['mkt.fb.automated.rule'].sudo()
    log_msg = ''

    if action_type == 'pump_delivery':
        imps = max(100, min(50000, int(params.get('impressions') or 2000)))
        reach_gain = int(imps * random.uniform(0.68, 0.85))
        ctr_rate = random.uniform(0.015, 0.028) if pub.ad_delivery_state != 'ad_fatigue' else random.uniform(0.003, 0.0055)
        link_clicks = max(1, int(imps * ctr_rate))
        all_clicks = int(link_clicks * 1.45)
        cpm = random.uniform(42_000, 68_000)
        spend_delta = round((imps / 1000.0) * cpm, 0)
        react_gain = max(2, int(imps * random.uniform(0.006, 0.012)))
        pub.write({
            'impressions': (pub.impressions or 0) + imps,
            'reach': (pub.reach or 0) + reach_gain,
            'clicks_count': (pub.clicks_count or 0) + link_clicks,
            'all_clicks': (pub.all_clicks or 0) + all_clicks,
            'ad_spend': (pub.ad_spend or 0.0) + spend_delta,
            'likes': (pub.likes or 0) + react_gain,
            'landing_page_views': (pub.landing_page_views or 0) + int(link_clicks * 0.78),
            'sim_synced_at': now,
        })
        if pub.is_sponsored:
            _upsert_daily_insight(env, pub, spend_delta, imps, link_clicks)
        log_msg = f'Đã phân phối +{imps:,} hiển thị, +{link_clicks} click, chi phí +{spend_delta:,.0f} VNĐ.'

    elif action_type == 'b2b_engagement':
        b2b_samples = [
            ('Nguyễn Quốc Khánh (Công ty Cơ khí Hà Thành)', 'Bên mình đang cần báo giá gói ERP quản lý kho và kế toán cho 3 chi nhánh, tư vấn giúp nhé!', 'khanh.nq@hathanh.vn'),
            ('Lê Thu Trang (Tập đoàn Giáo dục Horizon)', 'Cho mình xin lịch Demo trực tiếp Unified Marketing Hub tuần này được không?', 'trang.lt@horizon.edu.vn'),
            ('Trần Đức Mạnh (Logistics Á Châu)', 'Giải pháp có tích hợp sẵn hóa đơn điện tử VAT và kết nối Zalo ZNS không ạ?', 'manh.td@achau.vn'),
        ]
        author, content, email = random.choice(b2b_samples)
        pub.write({
            'likes': (pub.likes or 0) + random.randint(8, 18),
            'love_count': (pub.love_count or 0) + random.randint(2, 6),
            'shares_count': (pub.shares_count or 0) + random.randint(1, 3),
            'comments_count': (pub.comments_count or 0) + 1,
            'reach': (pub.reach or 0) + random.randint(120, 350),
            'sim_synced_at': now,
        })
        env['mkt.social.interaction'].sudo().create({
            'publication_id': pub.id,
            'channel_account_id': pub.channel_account_id.id,
            'external_event_id': f'FBSIM-CMT-{pub.id}-{int(time.time() * 1000)}',
            'interaction_type': 'comment',
            'author_name': author,
            'author_handle': email,
            'content': content,
        })
        log_msg = f'Đã mô phỏng tương tác + bình luận hỏi mua từ {author}.'

    elif action_type == 'ad_fatigue':
        new_reach = max(pub.reach or 0, 1200)
        new_imps = int(new_reach * 4.25)
        pub.write({
            'reach': new_reach,
            'impressions': new_imps,
            'ad_spend': (pub.ad_spend or 0.0) + 450_000.0,
            'sim_synced_at': now,
        })
        log_msg = f'Đã đẩy Frequency lên {new_imps / new_reach:.2f}x để kiểm tra cảnh báo Mỏi quảng cáo (Ad Fatigue).'

    elif action_type == 'high_cpa':
        spend_bump = max(3_500_000.0, (pub.adset_id.max_cpa_threshold * 2.1 if pub.adset_id else 3_500_000.0))
        pub.write({
            'is_sponsored': True,
            'ad_delivery_state': 'active',
            'ad_spend': (pub.ad_spend or 0.0) + spend_bump,
            'impressions': (pub.impressions or 0) + 5000,
            'reach': (pub.reach or 0) + 2800,
            'sim_synced_at': now,
        })
        _upsert_daily_insight(env, pub, spend_bump, 5000, 12)
        log_msg = f'Đã bơm chi phí +{spend_bump:,.0f} VNĐ không thêm chuyển đổi để kiểm tra Rule tự động ngắt Ads.'

    elif action_type == 'policy_reject':
        pub.write({
            'is_sponsored': True,
            'ad_delivery_state': 'rejected_policy',
            'policy_reject_reason': 'Meta Policy Check: Phát hiện nội dung có tuyên bố kết quả tuyệt đối chưa kiểm chứng (Misleading Claims).',
            'ai_fix_suggestion': 'Thay thế cụm từ tuyệt đối bằng số liệu thực tế hoặc lời mời "Đăng ký Demo & Dùng thử 14 ngày miễn phí".',
            'sim_synced_at': now,
        })
        if pub.adset_id:
            pub.adset_id.write({
                'state': 'rejected_policy',
                'policy_reject_reason': pub.policy_reject_reason,
                'ai_fix_suggestion': pub.ai_fix_suggestion,
            })
        log_msg = 'Đã mô phỏng Meta từ chối bài quảng cáo do vi phạm chính sách.'

    elif action_type == 'approve_review':
        pub.write({
            'state': 'published',
            'published_at': pub.published_at or now,
            'ad_delivery_state': 'active' if pub.is_sponsored else 'organic',
            'policy_reject_reason': False,
            'ai_fix_suggestion': False,
            'sim_synced_at': now,
        })
        if pub.adset_id:
            pub.adset_id.write({'state': 'active', 'policy_reject_reason': False, 'ai_fix_suggestion': False})
        log_msg = 'Đã duyệt lại bài quảng cáo — trạng thái chuyển về Đang phân phối (Active).'

    rule_res = Rule.evaluate_all_rules(target_pub=pub)
    return {'log': log_msg, 'rules_triggered': rule_res.get('triggered', 0), 'rule_logs': rule_res.get('logs', [])}


class MktFbSimController(http.Controller):

    # ==================== PUBLIC MOCK FACEBOOK API (:3002) ====================

    @http.route('/mkt/fb_sim/card_image/<int:pub_id>', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def fb_sim_card_image(self, pub_id, **kwargs):
        pub = request.env['mkt.social.publication'].sudo().browse(pub_id).exists()
        if not pub:
            return request.make_response('Not found', status=404)
        from ..services.card_renderer import render_fb_ad_banner_png
        headline = pub.headline or pub.content_id.name or 'DaiNam Tech ERP 2026'
        product_name = (
            pub.product_id.name if pub.product_id
            else (pub.campaign_id.name if pub.campaign_id else 'Hệ sinh thái DaiNam Tech ERP 20')
        )
        raw_desc = (pub.product_id.description if pub.product_id and hasattr(pub.product_id, 'description') else '') or ''
        if not raw_desc:
            body_lines = [ln.strip() for ln in (pub._get_effective_body() or '').splitlines() if ln.strip() and not ln.strip().startswith('#') and 'http' not in ln]
            raw_desc = body_lines[1] if len(body_lines) > 1 else (body_lines[0] if body_lines else 'Hợp nhất CRM, Bán hàng, Nhân sự & Trợ lý AI bảo mật DLP trên một nền tảng.')
        raw_desc = raw_desc.lstrip('✓•▸-* ').strip()
        badge = 'GIẢI PHÁP B2B • DAINAM TECH' if pub.is_sponsored else 'CHUYÊN ĐỀ B2B • DAINAM TECH'
        themes_cycle = ('executive_navy', 'emerald_growth', 'product_spotlight')
        theme = (
            pub.card_config_id.layout_theme
            if (pub.card_config_id and pub.card_config_id.layout_theme in ('executive_navy', 'emerald_vip', 'event_spotlight'))
            else themes_cycle[pub.id % len(themes_cycle)]
        )
        price_val = getattr(pub.product_id, 'price', 0.0) if pub.product_id else 0.0
        price_text = f'Từ {int(price_val):,} đ'.replace(',', '.') if price_val else 'Tư vấn & Demo 1-1 Miễn phí'
        camp_code = (pub.campaign_id.code if pub.campaign_id and pub.campaign_id.code else f'FB-{pub.id:03d}')
        png_bytes = render_fb_ad_banner_png(
            headline=headline[:90],
            product_name=product_name[:56],
            subtitle=raw_desc[:128],
            badge_text=badge,
            cta_label=CTA_LABEL_MAP.get(pub.cta_type or 'get_quote', 'Nhận báo giá'),
            price_text=price_text,
            campaign_code=camp_code,
            theme_key=theme,
        )
        return request.make_response(png_bytes, headers=[
            ('Content-Type', 'image/png'),
            ('Cache-Control', 'no-cache'),
            ('Access-Control-Allow-Origin', '*'),
        ])

    @http.route('/mkt/fb_sim/feed', type='http', auth='public', methods=['GET', 'OPTIONS'], csrf=False, cors='*')
    def fb_sim_feed(self, **kwargs):
        if request.httprequest.method == 'OPTIONS':
            return _json_resp({'ok': True})
        env = request.env
        pubs = env['mkt.social.publication'].sudo().search([
            ('channel_type', '=', 'facebook'),
            ('state', '=', 'published'),
        ], order='published_at desc, id desc', limit=50)
        rules = env['mkt.fb.automated.rule'].sudo().search([('active', '=', True)])
        return _json_resp({
            'ok': True,
            'page': {
                'name': 'DaiNam Tech — Giải pháp Phần mềm & ERP Doanh nghiệp',
                'handle': '@dainamtecherp',
                'followers': '18,4K người theo dõi',
                'category': 'Công ty phần mềm B2B · ERP & AI',
                'address': 'Tầng 6, Tòa nhà Sông Đà, Phạm Hùng, Nam Từ Liêm, Hà Nội',
                'website': 'http://localhost:3000',
                'hotline': '1900 636 828',
                'odoo_url': 'http://127.0.0.1:8069',
                'verified': True,
            },
            'posts': [_serialize_pub(env, p) for p in pubs],
            'active_rules_count': len(rules),
            'synced_at': fields.Datetime.to_string(fields.Datetime.now()),
        })

    @http.route('/mkt/fb_sim/interact', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def fb_sim_interact(self, **kwargs):
        if request.httprequest.method == 'OPTIONS':
            return _json_resp({'ok': True})
        if not _check_rate_limit():
            return _json_resp({'ok': False, 'error': 'rate_limited'}, 429)
        try:
            payload = json.loads((request.httprequest.get_data() or b'{}').decode('utf-8'))
        except Exception:
            return _json_resp({'ok': False, 'error': 'invalid_json'}, 400)

        env = request.env
        pub_id = int(payload.get('publication_id') or 0)
        pub = env['mkt.social.publication'].sudo().browse(pub_id).exists()
        if not pub:
            return _json_resp({'ok': False, 'error': 'post_not_found'}, 404)

        action = str(payload.get('action') or '').strip()
        now = fields.Datetime.now()
        result_msg = ''
        extra = {}

        if action == 'reaction':
            rtype = str(payload.get('reaction') or 'like').lower()
            vals = {'likes': (pub.likes or 0) + 1, 'sim_synced_at': now}
            if rtype == 'love':
                vals['love_count'] = (pub.love_count or 0) + 1
            elif rtype == 'care':
                vals['care_count'] = (pub.care_count or 0) + 1
            pub.write(vals)
            result_msg = f'Đã ghi nhận cảm xúc ({rtype}) về Odoo.'

        elif action == 'share':
            pub.write({
                'shares_count': (pub.shares_count or 0) + 1,
                'reach': (pub.reach or 0) + 45,
                'impressions': (pub.impressions or 0) + 60,
                'sim_synced_at': now,
            })
            result_msg = 'Đã ghi nhận lượt chia sẻ & tăng Reach tự nhiên (+45).'

        elif action == 'comment':
            author = str(payload.get('author_name') or 'Khách hàng Facebook').strip()[:100]
            content = str(payload.get('content') or '').strip()[:1000]
            handle = str(payload.get('author_handle') or '').strip()[:120]
            if not content:
                return _json_resp({'ok': False, 'error': 'Vui lòng nhập nội dung bình luận.'}, 400)
            inter = env['mkt.social.interaction'].sudo().create({
                'publication_id': pub.id,
                'channel_account_id': pub.channel_account_id.id,
                'external_event_id': f'FBSIM-LIVE-{pub.id}-{int(time.time() * 1000)}-{random.randint(100, 999)}',
                'interaction_type': 'comment',
                'author_name': author,
                'author_handle': handle,
                'content': content,
            })
            pub.write({'comments_count': (pub.comments_count or 0) + 1, 'sim_synced_at': now})
            result_msg = f'Đã đồng bộ bình luận sang Hộp thư Odoo (AI phân loại: {inter.ai_intent}).'
            extra['comment_id'] = inter.id
            extra['ai_intent'] = inter.ai_intent

        elif action == 'lead_submit':
            name = str(payload.get('name') or '').strip()[:120]
            email = str(payload.get('email') or '').strip()[:120]
            phone = str(payload.get('phone') or '').strip()[:40]
            company = str(payload.get('company') or '').strip()[:120]
            consent = bool(payload.get('consent_marketing', True))
            if not name or (not email and not phone):
                return _json_resp({'ok': False, 'error': 'Vui lòng nhập họ tên và Email hoặc SĐT.'}, 400)

            ptype = 'erp'
            if pub.product_id and pub.product_id.category_id:
                cn = (pub.product_id.category_id.name or '').lower()
                if 'crm' in cn:
                    ptype = 'crm'
                elif 'marketing' in cn or 'ai' in cn:
                    ptype = 'marketing_ai'
                elif 'hrm' in cn or 'văn bản' in cn:
                    ptype = 'hrm_office'
                elif 'commerce' in cn or 'pos' in cn:
                    ptype = 'ecommerce'
                elif 'mobile' in cn or 'cloud' in cn:
                    ptype = 'mobile_cloud'

            cta_url, fbclid = _build_cta_url(pub)
            lead_name = f'{name} ({company})' if company else name
            lead = env['khach_hang.potential_customer'].sudo().create({
                'name': lead_name[:120],
                'product_type': ptype,
                'contact_info': email or phone,
                'source': 'advertising',
                'interest_level': 'high',
                'potential_value': pub.product_id.price if pub.product_id else 25_000_000.0,
                'notes': f'[Facebook Instant Lead Form - Bài #{pub.id}] {pub.headline or pub.name}' + (f' | SĐT: {phone}' if phone and email else ''),
                'mkt_campaign_id': pub.campaign_id.id if pub.campaign_id else False,
                'utm_source': 'facebook',
                'utm_medium': 'paid_social' if pub.is_sponsored else 'organic_social',
                'utm_campaign': pub.campaign_id.utm_campaign if pub.campaign_id else 'fb_lead_ads',
                'fbclid': fbclid,
                'lead_score': 45,
            })
            if consent and email:
                env['mkt.consent.log'].sudo().create({
                    'lead_id': lead.id,
                    'raw_address': email,
                    'channel_type': 'email',
                    'action': 'granted',
                    'consent_source': 'web_contact',
                    'evidence_note': f'Khách điền Facebook Lead Form trên bài #{pub.id} (:3002).',
                })
            pub.write({
                'leads_count': (pub.leads_count or 0) + 1,
                'all_clicks': (pub.all_clicks or 0) + 1,
                'sim_synced_at': now,
            })
            if pub.is_sponsored:
                _upsert_daily_insight(env, pub, 0.0, 0, 0, leads_delta=1)
            result_msg = f'Đã tạo Lead CRM #{lead.id} & bắn sự kiện Meta CAPI Lead.'
            extra['lead_id'] = lead.id

        elif action == 'cta_click':
            cta_url, fbclid = _build_cta_url(pub)
            pub.write({
                'clicks_count': (pub.clicks_count or 0) + 1,
                'all_clicks': (pub.all_clicks or 0) + 1,
                'landing_page_views': (pub.landing_page_views or 0) + 1,
                'impressions': max(pub.impressions or 0, (pub.clicks_count or 0) + 1),
                'reach': max(pub.reach or 0, 1),
                'sim_synced_at': now,
            })
            env['mkt.tracking.event'].sudo().create({
                'campaign_id': pub.campaign_id.id if pub.campaign_id else False,
                'event_type': 'click',
                'occurred_at': now,
                'metadata_json': json.dumps({'source': 'facebook_sim', 'pub_id': pub.id, 'fbclid': fbclid}),
            })
            result_msg = 'Đã ghi nhận Link Click & chuyển hướng kèm fbclid sang Web :3000.'
            extra['redirect_url'] = cta_url
        else:
            return _json_resp({'ok': False, 'error': f'unknown_action: {action}'}, 400)

        rule_res = env['mkt.fb.automated.rule'].sudo().evaluate_all_rules(target_pub=pub)
        return _json_resp({
            'ok': True,
            'message': result_msg,
            'rules_triggered': rule_res.get('triggered', 0),
            'rule_logs': rule_res.get('logs', []),
            'post': _serialize_pub(env, pub),
            **extra,
        })

    @http.route('/mkt/fb_sim/simulate_traffic', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def fb_sim_simulate_traffic(self, **kwargs):
        if request.httprequest.method == 'OPTIONS':
            return _json_resp({'ok': True})
        if not _check_rate_limit():
            return _json_resp({'ok': False, 'error': 'rate_limited'}, 429)
        try:
            payload = json.loads((request.httprequest.get_data() or b'{}').decode('utf-8'))
        except Exception:
            return _json_resp({'ok': False, 'error': 'invalid_json'}, 400)

        env = request.env
        pub_id = int(payload.get('publication_id') or 0)
        pub = env['mkt.social.publication'].sudo().browse(pub_id).exists()
        if not pub:
            return _json_resp({'ok': False, 'error': 'post_not_found'}, 404)
        sim_action = str(payload.get('action') or 'pump_delivery')
        res = _execute_simulation(env, pub, sim_action, payload)
        return _json_resp({'ok': True, **res, 'post': _serialize_pub(env, pub)})

    # ==================== ODOO OWL 3 JSON-RPC API (:8069) ====================

    @http.route('/mkt_hub/fb_ads/overview', type='jsonrpc', auth='user')
    def fb_ads_overview(self):
        _require_mkt_user()
        env = request.env
        pubs = env['mkt.social.publication'].sudo().search([
            ('channel_type', '=', 'facebook'),
        ], order='id desc', limit=50)
        adsets = env['mkt.fb.adset'].sudo().search([], order='id desc')
        rules = env['mkt.fb.automated.rule'].sudo().search([], order='id asc')
        campaigns = env['mkt.campaign'].sudo().search([('state', 'in', ('draft', 'approved', 'running', 'paused'))], order='id desc')
        products = env['khach_hang.product'].sudo().search([], order='id asc')
        cards = env['mkt.card.config'].sudo().search([], order='id desc')
        ch_fb = env['mkt.channel.account'].sudo().search([('channel_type', '=', 'facebook'), ('active', '=', True)], limit=1)
        inbox = env['mkt.social.interaction'].sudo().search([
            ('channel_account_id.channel_type', '=', 'facebook'),
        ], order='received_at desc, id desc', limit=150)

        sp = sum(p.ad_spend or 0.0 for p in pubs)
        imps = sum(p.impressions or 0 for p in pubs)
        rch = sum(p.reach or 0 for p in pubs)
        lc = sum(p.clicks_count or 0 for p in pubs)
        react = sum(p.likes or 0 for p in pubs)
        cmts = sum(p.comments_count or 0 for p in pubs)
        shrs = sum(p.shares_count or 0 for p in pubs)
        lds = sum(p.leads_count or 0 for p in pubs)
        ords = sum(p.orders_count or 0 for p in pubs)
        rev = sum(p.attributed_revenue or 0.0 for p in pubs)
        total_budget = sum(a.lifetime_budget or 0.0 for a in adsets) or 30_000_000.0

        return {
            'kpis': {
                'spend': round(sp, 0),
                'budget': round(total_budget, 0),
                'budget_pct': round(min(100.0, (sp / total_budget) * 100.0), 1) if total_budget > 0 else 0.0,
                'impressions': imps,
                'reach': rch,
                'frequency': round(imps / rch, 2) if rch > 0 else 0.0,
                'link_clicks': lc,
                'ctr': round((lc / imps) * 100.0, 2) if imps > 0 else 0.0,
                'cpc': round(sp / lc, 0) if lc > 0 else 0.0,
                'reactions': react,
                'comments': cmts,
                'shares': shrs,
                'leads': lds,
                'cpl': round(sp / lds, 0) if lds > 0 else 0.0,
                'orders': ords,
                'revenue': round(rev, 0),
                'roas': round(rev / sp, 2) if sp > 0 else 0.0,
            },
            'posts': [_serialize_pub(env, p) for p in pubs],
            'adsets': [{
                'id': a.id,
                'code': a.code or '',
                'name': a.name,
                'campaign_name': a.campaign_id.name if a.campaign_id else '',
                'product_name': a.product_id.name if a.product_id else '',
                'daily_budget': a.daily_budget,
                'lifetime_budget': a.lifetime_budget,
                'spend': a.spend,
                'budget_utilization_pct': a.budget_utilization_pct,
                'impressions': a.impressions,
                'reach': a.reach,
                'frequency': a.frequency,
                'ctr': a.ctr,
                'cpc': a.cpc,
                'leads_count': a.leads_count,
                'orders_count': a.orders_count,
                'roas': a.roas,
                'state': a.state,
                'state_label': DELIVERY_STATE_LABELS.get(a.state, a.state),
                'target_locations': a.target_locations or '',
                'target_job_titles': a.target_job_titles or '',
                'ad_count': a.ad_count,
                'policy_reject_reason': a.policy_reject_reason or '',
            } for a in adsets],
            'rules': [{
                'id': r.id,
                'name': r.name,
                'rule_type': r.rule_type,
                'active': r.active,
                'min_spend': r.min_spend,
                'threshold_value': r.threshold_value,
                'action_mode': r.action_mode,
                'trigger_count': r.trigger_count,
                'last_triggered_at': fields.Datetime.to_string(r.last_triggered_at) if r.last_triggered_at else '',
                'execution_log': r.execution_log or '',
            } for r in rules],
            'inbox': [{
                'id': i.id,
                'publication_id': i.publication_id.id if i.publication_id else False,
                'post_title': (i.publication_id.headline or i.publication_id.name) if i.publication_id else 'Tin nhắn Fanpage / Chưa gắn bài đăng',
                'post_is_sponsored': bool(i.publication_id.is_sponsored) if i.publication_id else False,
                'post_delivery_label': DELIVERY_STATE_LABELS.get(i.publication_id.ad_delivery_state, '') if i.publication_id else '',
                'interaction_type': i.interaction_type or 'comment',
                'author_name': i.author_name,
                'author_handle': i.author_handle or '',
                'content': i.content,
                'reply_text': i.reply_text or '',
                'sentiment': i.sentiment,
                'ai_intent': i.ai_intent,
                'ai_suggested_reply': i.ai_suggested_reply or '',
                'state': i.state,
                'lead_id': i.lead_id.id if i.lead_id else False,
                'conversation_id': i.conversation_id.id if i.conversation_id else False,
                'received_at': (i.received_at + timedelta(hours=7)).strftime('%d/%m/%Y %H:%M') if i.received_at else '',
            } for i in inbox],
            'options': {
                'campaigns': [{'id': c.id, 'code': c.code or '', 'name': c.name} for c in campaigns],
                'products': [{'id': p.id, 'name': p.name, 'price': p.price, 'stock': p.stock_quantity} for p in products],
                'cards': [{'id': k.id, 'name': k.name} for k in cards],
                'fb_channel_id': ch_fb.id if ch_fb else False,
                'fb_sim_url': 'http://localhost:3002',
            },
        }

    @http.route('/mkt_hub/fb_ads/create_post', type='jsonrpc', auth='user')
    def fb_ads_create_post(self, headline, body_text, campaign_id=False, product_id=False, card_config_id=False,
                           cta_type='get_quote', is_sponsored=False, daily_budget=1500000,
                           enable_lead_form=True, auto_boost_enabled=False, publish_now=True, scheduled_at=False):
        _require_mkt_user()
        env = request.env
        ch_fb = env['mkt.channel.account'].sudo().search([('channel_type', '=', 'facebook'), ('active', '=', True)], limit=1)
        if not ch_fb:
            return {'ok': False, 'error': 'Chưa có tài khoản Facebook Fanpage trong hệ thống.'}
        camp = env['mkt.campaign'].sudo().browse(int(campaign_id)).exists() if campaign_id else env['mkt.campaign'].sudo().search([('state', 'in', ('running', 'approved', 'draft'))], limit=1)
        if not camp:
            return {'ok': False, 'error': 'Vui lòng chọn chiến dịch.'}

        ct = env['mkt.content'].sudo().create({
            'name': f'[FB] {(headline or "Bài đăng mới")[:100]}',
            'campaign_id': camp.id,
            'channel_type': 'social',
            'channel_account_id': ch_fb.id,
            'subject': (headline or '')[:120],
            'body_text': body_text or '',
            'state': 'approved',
        })
        sched_dt = fields.Datetime.now()
        if not publish_now and scheduled_at:
            try:
                sched_dt = fields.Datetime.to_datetime(str(scheduled_at).replace('T', ' ')[:19])
            except Exception:
                sched_dt = fields.Datetime.now() + timedelta(hours=2)

        adset_id = False
        if is_sponsored:
            ad_acc = env['mkt.meta.ad.account'].sudo().search([('active', '=', True)], limit=1)
            adset = env['mkt.fb.adset'].sudo().create({
                'name': f'AdSet — {(headline or "Facebook Ad")[:48]}',
                'code': f'ADS-{int(time.time()) % 100000}',
                'campaign_id': camp.id,
                'ad_account_id': ad_acc.id if ad_acc else False,
                'product_id': int(product_id) if product_id else False,
                'daily_budget': float(daily_budget or 1_500_000.0),
                'lifetime_budget': float(daily_budget or 1_500_000.0) * 7.0,
                'state': 'active' if publish_now else 'in_review',
            })
            adset_id = adset.id
            camp.sudo().write({'is_fb_ads': True})

        pub = env['mkt.social.publication'].sudo().create({
            'content_id': ct.id,
            'channel_account_id': ch_fb.id,
            'adset_id': adset_id,
            'product_id': int(product_id) if product_id else False,
            'card_config_id': int(card_config_id) if card_config_id else False,
            'headline': (headline or '')[:120],
            'post_body': body_text or '',
            'cta_type': cta_type or 'get_quote',
            'target_url': f'http://localhost:3000/products.html?utm_source=facebook&utm_campaign={camp.utm_campaign or "fb_ads"}',
            'is_sponsored': bool(is_sponsored),
            'enable_lead_form': bool(enable_lead_form),
            'auto_boost_enabled': bool(auto_boost_enabled),
            'scheduled_at': sched_dt,
            'state': 'draft' if publish_now else 'scheduled',
            'ad_delivery_state': 'draft' if is_sponsored else 'organic',
        })
        if publish_now:
            pub.action_publish_single_channel()
        return {'ok': True, 'publication': _serialize_pub(env, pub)}

    @http.route('/mkt_hub/fb_ads/post_action', type='jsonrpc', auth='user')
    def fb_ads_post_action(self, pub_id, action):
        _require_mkt_user()
        pub = request.env['mkt.social.publication'].sudo().browse(int(pub_id)).exists()
        if not pub:
            return {'ok': False, 'error': 'Không tìm thấy bài đăng.'}
        if action == 'publish':
            if pub.content_id.ai_generated and pub.content_id.state != 'approved':
                pub.content_id.sudo().write({'state': 'approved'})
            pub.action_publish_single_channel()
        elif action == 'boost':
            pub.action_boost_post_to_ad()
        elif action == 'pause':
            pub.write({'ad_delivery_state': 'paused'})
            if pub.adset_id:
                pub.adset_id.write({'state': 'paused'})
        elif action == 'resume':
            pub.write({'ad_delivery_state': 'active' if pub.is_sponsored else 'organic', 'policy_reject_reason': False})
            if pub.adset_id:
                pub.adset_id.write({'state': 'active', 'policy_reject_reason': False})
        return {'ok': True, 'post': _serialize_pub(request.env, pub)}

    @http.route('/mkt_hub/fb_ads/adset_toggle', type='jsonrpc', auth='user')
    def fb_ads_adset_toggle(self, adset_id, action):
        _require_mkt_user()
        adset = request.env['mkt.fb.adset'].sudo().browse(int(adset_id)).exists()
        if not adset:
            return {'ok': False, 'error': 'Không tìm thấy Ad Set.'}
        if action == 'pause':
            adset.action_pause_adset()
        else:
            adset.action_activate_adset()
        return {'ok': True}

    @http.route('/mkt_hub/fb_ads/ai_generate_series', type='jsonrpc', auth='user')
    def fb_ads_ai_generate_series(self, product_id=False, campaign_id=False):
        _require_mkt_user()
        try:
            created = request.env['mkt.social.publication'].action_ai_generate_post_series(
                product_id=product_id, campaign_id=campaign_id, count=3,
            )
            return {'ok': True, 'count': len(created)}
        except UserError as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/fb_ads/run_rules', type='jsonrpc', auth='user')
    def fb_ads_run_rules(self):
        _require_mkt_user()
        res = request.env['mkt.fb.automated.rule'].sudo().evaluate_all_rules()
        return {'ok': True, **res}

    @http.route('/mkt_hub/fb_ads/reply_comment', type='jsonrpc', auth='user')
    def fb_ads_reply_comment(self, interaction_id, reply_text):
        _require_mkt_user()
        inter = request.env['mkt.social.interaction'].sudo().browse(int(interaction_id)).exists()
        if not inter:
            return {'ok': False, 'error': 'Không tìm thấy bình luận.'}
        inter.write({'reply_text': (reply_text or '').strip(), 'state': 'replied'})
        return {'ok': True}

    @http.route('/mkt_hub/fb_ads/simulate', type='jsonrpc', auth='user')
    def fb_ads_simulate(self, pub_id, action):
        _require_mkt_user()
        pub = request.env['mkt.social.publication'].sudo().browse(int(pub_id)).exists()
        if not pub:
            return {'ok': False, 'error': 'Không tìm thấy bài đăng.'}
        res = _execute_simulation(request.env, pub, action)
        return {'ok': True, **res}
