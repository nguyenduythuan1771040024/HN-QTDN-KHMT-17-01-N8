# -*- coding: utf-8 -*-
"""
Public HTTP endpoints cho Unified Marketing Hub:
- /mkt/r/<short_code>: Link Tracker redirect (UTM + Bot Filter + Fallback chống 404)
- /mkt/px/<token>.gif: Tracking pixel 1x1 GIF
- /mkt/card/<share_slug>: Trang chia sẻ Dynamic Marketing Card có OpenGraph + ?v=<ts>
- /mkt/card/<share_slug>/image.png: Phục vụ ảnh PNG đã pre-render
- /mkt/preferences/<token>: Trang Quản lý Quyền riêng tư & Hủy đăng ký (Luật 91/2025 & NĐ 91/2020)
- /mkt/webhook/<provider>: Webhook HMAC-SHA256 chống Retry Storm
"""
import base64
import hashlib
import hmac
import html
import json
from odoo import http
from odoo.http import request

TRANSPARENT_GIF = base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')


class MktPublicRoutes(http.Controller):

    @http.route('/mkt/r/<string:short_code>', type='http', auth='public', methods=['GET'], csrf=False)
    def redirect_tracked_link(self, short_code, tk='', **kwargs):
        Link = request.env['mkt.link.tracker'].sudo()
        link = Link.search([('short_code', '=', short_code)], limit=1)
        if not link:
            return request.redirect('http://localhost:3000/products.html', code=302)

        dispatch = None
        if tk:
            dispatch = request.env['mkt.dispatch.queue'].sudo().search([('dedup_key', '=like', f'{tk}%')], limit=1)

        ua = request.httprequest.headers.get('User-Agent', '')
        ip = request.httprequest.remote_addr or ''
        request.env['mkt.tracking.event'].sudo().record_interaction(
            'click',
            dispatch=dispatch,
            link=link,
            campaign=link.campaign_id,
            user_agent=ua,
            ip_address=ip,
        )
        dest = link.get_resolved_redirect_url(dispatch_token=tk)
        return request.redirect(dest, code=302, local=False)

    @http.route('/mkt/px/<string:token>.gif', type='http', auth='public', methods=['GET'], csrf=False)
    def tracking_pixel(self, token, **kwargs):
        dispatch = request.env['mkt.dispatch.queue'].sudo().search([('dedup_key', '=like', f'{token}%')], limit=1)
        if dispatch:
            ua = request.httprequest.headers.get('User-Agent', '')
            ip = request.httprequest.remote_addr or ''
            request.env['mkt.tracking.event'].sudo().record_interaction(
                'open',
                dispatch=dispatch,
                user_agent=ua,
                ip_address=ip,
            )
        return request.make_response(
            TRANSPARENT_GIF,
            headers=[
                ('Content-Type', 'image/gif'),
                ('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0'),
            ],
        )

    @http.route('/mkt/card/<string:share_slug>/image.png', type='http', auth='public', methods=['GET'], csrf=False)
    def card_image_png(self, share_slug, **kwargs):
        inst = request.env['mkt.card.instance'].sudo().search([('share_slug', '=', share_slug)], limit=1)
        if not inst:
            return request.not_found()
        if not inst.rendered_image:
            inst.action_rerender()
        img_val = inst.rendered_image
        png_bytes = img_val.content if hasattr(img_val, 'content') else base64.b64decode(img_val)
        return request.make_response(
            png_bytes,
            headers=[
                ('Content-Type', 'image/png'),
                ('Cache-Control', 'public, max-age=86400'),
                ('X-Content-Type-Options', 'nosniff'),
            ],
        )

    @http.route('/mkt/card/<string:share_slug>', type='http', auth='public', methods=['GET'], csrf=False)
    def card_landing_page(self, share_slug, **kwargs):
        inst = request.env['mkt.card.instance'].sudo().search([('share_slug', '=', share_slug)], limit=1)
        if not inst:
            return request.make_response(
                '<h2>Thẻ Marketing không tồn tại hoặc đã hết hạn.</h2>',
                status=404,
                headers=[('Content-Type', 'text/html; charset=utf-8')],
            )
        cfg = inst.card_config_id
        base = request.env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
        img_url = f'{base}/mkt/card/{share_slug}/image.png?v={inst.og_version or 1}'
        page_url = f'{base}/mkt/card/{share_slug}'

        safe_title = html.escape(cfg.header_template or cfg.name or 'DaiNam Tech ERP')
        safe_desc = html.escape(cfg.subheader_template or '')
        safe_recipient = html.escape(inst.recipient_name or 'Quý khách hàng')
        safe_cta = html.escape(cfg.cta_label or 'Khám phá ngay')
        safe_post = html.escape(cfg.post_suggestion or '')
        safe_slug = html.escape(share_slug)

        body = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{safe_title} — {safe_recipient}</title>
<meta property="og:type" content="website"/>
<meta property="og:title" content="{safe_title} — Dành riêng cho {safe_recipient}"/>
<meta property="og:description" content="{safe_desc}"/>
<meta property="og:image" content="{html.escape(img_url)}"/>
<meta property="og:image:width" content="1200"/>
<meta property="og:image:height" content="630"/>
<meta property="og:url" content="{html.escape(page_url)}"/>
<style>
  body {{ margin:0; font-family:Inter,system-ui,sans-serif; background:#f6f8fb; color:#1e293b; display:flex; justify-content:center; padding:32px 16px; }}
  .wrap {{ max-width:860px; width:100%; background:#fff; border:1px solid #e5ecf3; border-radius:18px; padding:28px; box-shadow:0 12px 36px rgba(15,23,42,.08); }}
  .pill {{ display:inline-block; background:#ebf3fa; color:#3b6790; font-weight:600; font-size:12px; padding:5px 12px; border-radius:999px; letter-spacing:.04em; }}
  h1 {{ margin:12px 0 8px; font-size:26px; }}
  .sub {{ color:#64748b; margin-bottom:20px; }}
  .card-img {{ width:100%; border-radius:14px; border:1px solid #e5ecf3; display:block; }}
  .actions {{ display:flex; flex-wrap:wrap; gap:12px; margin-top:20px; }}
  .btn {{ padding:11px 20px; border-radius:10px; font-weight:600; text-decoration:none; border:none; cursor:pointer; font-size:14px; }}
  .btn-primary {{ background:#3b6790; color:#fff; }}
  .btn-teal {{ background:#2d8a7e; color:#fff; }}
  .suggest {{ margin-top:20px; padding:14px 16px; background:#f8fafc; border:1px solid #e5ecf3; border-radius:12px; font-size:14px; color:#334155; }}
</style>
</head>
<body>
  <div class="wrap">
    <span class="pill">DAINAM TECH ERP • DYNAMIC MARKETING CARD</span>
    <h1>{safe_title}</h1>
    <p class="sub">Thẻ cá nhân hóa dành riêng cho <strong>{safe_recipient}</strong> — {safe_desc}</p>
    <img class="card-img" src="/mkt/card/{safe_slug}/image.png?v={inst.og_version or 1}" alt="{safe_title}"/>
    <div class="actions">
      <a class="btn btn-primary" href="/mkt/card/{safe_slug}/go">{safe_cta}</a>
      <button class="btn btn-teal" id="shareBtn" type="button">Chia sẻ thẻ lên Mạng xã hội (+1 Share)</button>
    </div>
    <div class="suggest">
      <strong>Gợi ý nội dung chia sẻ:</strong><br/>
      <span id="postText">{safe_post}</span>
    </div>
  </div>
  <script>
    document.getElementById('shareBtn').addEventListener('click', async function() {{
      try {{
        if (navigator.clipboard) await navigator.clipboard.writeText(document.getElementById('postText').innerText);
        await fetch('/mkt/card/{safe_slug}/share', {{ method: 'POST' }});
        this.innerText = 'Đã ghi nhận chia sẻ & sao chép nội dung!';
      }} catch (e) {{}}
    }});
  </script>
</body>
</html>"""
        return request.make_response(body, headers=[('Content-Type', 'text/html; charset=utf-8')])

    @http.route('/mkt/card/<string:share_slug>/share', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def card_record_share(self, share_slug, **kwargs):
        inst = request.env['mkt.card.instance'].sudo().search([('share_slug', '=', share_slug)], limit=1)
        if not inst:
            return request.make_response('{"success":false}', status=404, headers=[('Content-Type', 'application/json')])
        inst.record_share()
        return request.make_response(
            json.dumps({'success': True, 'share_count': inst.share_count}),
            headers=[('Content-Type', 'application/json')],
        )

    @http.route('/mkt/card/<string:share_slug>/go', type='http', auth='public', methods=['GET'], csrf=False)
    def card_cta_redirect(self, share_slug, **kwargs):
        inst = request.env['mkt.card.instance'].sudo().search([('share_slug', '=', share_slug)], limit=1)
        if not inst:
            return request.redirect('http://localhost:3000/products.html', code=302)
        inst.sudo().write({'click_count': (inst.click_count or 0) + 1})
        request.env['mkt.tracking.event'].sudo().record_interaction(
            'click',
            campaign=inst.campaign_id,
            customer=inst.customer_id,
            lead=inst.lead_id,
            user_agent=request.httprequest.headers.get('User-Agent', ''),
            ip_address=request.httprequest.remote_addr or '',
            metadata={'card_slug': share_slug},
        )
        camp = inst.campaign_id
        target = inst.card_config_id.target_url or (camp.fallback_url if camp else '') or 'http://localhost:3000/products.html'
        sep = '&' if '?' in target else '?'
        utm_q = f'utm_source=marketing_card&utm_medium=share_card&utm_campaign={camp.utm_campaign if camp else "card"}'
        return request.redirect(f'{target}{sep}{utm_q}', code=302, local=False)

    @http.route('/mkt/preferences/<string:token>', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def preference_center(self, token, **kwargs):
        dispatch = request.env['mkt.dispatch.queue'].sudo().search([('dedup_key', '=like', f'{token}%')], limit=1)
        status_msg = ''
        if request.httprequest.method == 'POST' and dispatch:
            ch = request.params.get('channel') or dispatch.channel_type
            request.env['mkt.consent.log'].sudo().create({
                'customer_id': dispatch.customer_id.id if dispatch.customer_id else False,
                'lead_id': dispatch.lead_id.id if dispatch.lead_id else False,
                'raw_address': dispatch.normalized_address,
                'normalized_address': dispatch.normalized_address,
                'channel_type': ch,
                'action': 'withdrawn',
                'consent_source': 'unsubscribe_link',
                'ip_address': request.httprequest.remote_addr or '',
                'evidence_note': f'Khách chủ động hủy đăng ký qua trang /mkt/preferences/{token}',
            })
            request.env['mkt.tracking.event'].sudo().record_interaction('opt_out', dispatch=dispatch)
            status_msg = '✅ Đã ghi nhận rút lại đồng ý & dừng ngay toàn bộ tin quảng cáo trên kênh này (tuân thủ Luật 91/2025/QH15).'

        addr_display = html.escape(dispatch.normalized_address if dispatch else 'Tài khoản nhận tin')
        ch_display = html.escape(dispatch.channel_type if dispatch else 'email')
        msg_block = f'<p style="padding:12px;background:#e9f5ef;color:#1f6b4e;border-radius:10px;">{status_msg}</p>' if status_msg else ''
        page = f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"/><title>Quản lý quyền riêng tư — DaiNam Tech</title>
<style>body{{font-family:Inter,sans-serif;background:#f6f8fb;display:flex;justify-content:center;padding:48px 16px;color:#1e293b;}}
.box{{max-width:520px;width:100%;background:#fff;border:1px solid #e5ecf3;border-radius:16px;padding:28px;}}
.btn{{background:#a83232;color:#fff;border:none;padding:11px 18px;border-radius:10px;cursor:pointer;font-weight:600;}}</style>
</head><body><div class="box">
<h2>Quản lý nhận tin &amp; Quyền riêng tư</h2>
<p style="color:#64748b;font-size:14px;">Tuân thủ Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 &amp; Nghị định 91/2020/NĐ-CP.</p>
<p>Địa chỉ: <strong>{addr_display}</strong> | Kênh: <strong>{ch_display}</strong></p>
{msg_block}
<form method="post">
  <input type="hidden" name="channel" value="{ch_display}"/>
  <button type="submit" class="btn">Xác nhận hủy đăng ký nhận tin quảng cáo</button>
</form>
</div></body></html>"""
        return request.make_response(page, headers=[('Content-Type', 'text/html; charset=utf-8')])

    @http.route('/mkt/webhook/<string:provider>', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def incoming_webhook(self, provider, **kwargs):
        """
        Tiếp nhận Webhook từ Email/SMS/Social Gateway:
        - Xác thực chữ ký HMAC-SHA256 (nếu channel account có webhook_secret).
        - Khử trùng theo `external_event_id` chống Retry Storm.
        - Trả về 200 OK ngay lập tức.
        """
        raw_body = request.httprequest.get_data() or b'{}'
        try:
            payload = json.loads(raw_body.decode('utf-8'))
        except Exception:
            return request.make_response('{"ok":false,"error":"Invalid JSON"}', status=400, headers=[('Content-Type', 'application/json')])

        account = request.env['mkt.channel.account'].sudo().search([('channel_type', '=', provider), ('active', '=', True)], limit=1)
        if account and account.webhook_secret:
            sig_hdr = request.httprequest.headers.get('X-Mkt-Signature', '')
            expected = hmac.new(account.webhook_secret.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig_hdr, expected):
                return request.make_response('{"ok":false,"error":"Invalid HMAC"}', status=403, headers=[('Content-Type', 'application/json')])

        # Kịch bản 1: Webhook tương tác Social (Comment / Inbox)
        if payload.get('interaction_type') and account:
            ext_id = str(payload.get('external_event_id') or '').strip()
            if not ext_id:
                return request.make_response('{"ok":false,"error":"Missing external_event_id"}', status=400, headers=[('Content-Type', 'application/json')])
            Inter = request.env['mkt.social.interaction'].sudo()
            if not Inter.search([('external_event_id', '=', ext_id)], limit=1):
                Inter.create({
                    'channel_account_id': account.id,
                    'external_event_id': ext_id,
                    'interaction_type': payload.get('interaction_type', 'comment'),
                    'author_name': payload.get('author_name', 'Khách Social'),
                    'author_handle': payload.get('author_handle', ''),
                    'content': payload.get('content', ''),
                    'sentiment': payload.get('sentiment', 'neutral'),
                })
            return request.make_response('{"ok":true,"deduped":true}', headers=[('Content-Type', 'application/json')])

        # Kịch bản 2: Webhook trạng thái gửi Email/SMS (delivered, open, click, bounce_hard, bounce_soft, opt_out)
        ext_msg_id = payload.get('external_msg_id')
        ev_type = payload.get('event_type')
        if ext_msg_id and ev_type:
            dispatch = request.env['mkt.dispatch.queue'].sudo().search([('external_msg_id', '=', ext_msg_id)], limit=1)
            if dispatch:
                request.env['mkt.tracking.event'].sudo().record_interaction(
                    ev_type,
                    dispatch=dispatch,
                    user_agent=payload.get('user_agent', ''),
                    ip_address=payload.get('ip_address', ''),
                    metadata=payload,
                )
        return request.make_response('{"ok":true}', headers=[('Content-Type', 'application/json')])
