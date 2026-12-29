# -*- coding: utf-8 -*-
"""
Public HTTP endpoints cho Unified Marketing Hub (Đã vá bảo mật P0):
- /mkt/r/<short_code>: Link Tracker redirect (UTM + Bot Filter + chống Open Redirect + Fallback chống 404)
- /mkt/px/<token>.gif: Tracking pixel 1x1 GIF (khớp chính xác access_token — chống SQL LIKE wildcard!)
- /mkt/card/<share_slug>: Trang chia sẻ Dynamic Marketing Card có OpenGraph + ?v=<ts>
- /mkt/card/<share_slug>/image.png: Phục vụ ảnh PNG đã pre-render
- /mkt/preferences/<token>: Trang Quản lý Quyền riêng tư đa kênh (khớp chính xác access_token + che PII + CSRF token)
- /mkt/webhook/<provider>: Webhook HMAC-SHA256 fail-closed chống giả mạo & Retry Storm
"""
import base64
import hashlib
import hmac
import html
import json
import re
import time
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl
from odoo import http
from odoo.http import request
from ..services.content_validator import sanitize_redirect_url

TRANSPARENT_GIF = base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
VALID_TOKEN_RE = re.compile(r'^[a-fA-F0-9]{16,64}$')
_SHARE_RATE_BUCKET = {}


def _get_client_ip():
    xff = (request.httprequest.headers.get('X-Forwarded-For') or '').strip()
    if xff:
        return xff.split(',')[0].strip()[:64]
    return (request.httprequest.remote_addr or '')[:64]


def _mask_public_address(addr):
    s = str(addr or '').strip()
    if '@' in s:
        loc, dom = s.split('@', 1)
        return (loc[:2] + '***' if len(loc) > 2 else '***') + '@' + dom
    if len(s) > 6:
        return s[:4] + '****' + s[-3:]
    return '***'


def _find_dispatch_by_token(token):
    """Chỉ chấp nhận access_token chính xác (hoặc dedup_key đủ 64 ký tự hex), tuyệt đối KHÔNG dùng LIKE wildcard."""
    tok = (token or '').strip()
    if not tok or not VALID_TOKEN_RE.match(tok):
        return request.env['mkt.dispatch.queue'].sudo().browse()
    Dispatch = request.env['mkt.dispatch.queue'].sudo()
    rec = Dispatch.search([('access_token', '=', tok)], limit=1)
    if not rec and len(tok) == 64:
        rec = Dispatch.search([('dedup_key', '=', tok)], limit=1)
    return rec


def _make_pref_csrf(token):
    secret = request.env['ir.config_parameter'].sudo().get_str('database.secret', 'dainam_mkt_secret')
    return hmac.new(secret.encode('utf-8'), f'pref-csrf:{token}'.encode('utf-8'), hashlib.sha256).hexdigest()[:32]


class MktPublicRoutes(http.Controller):

    @http.route('/mkt/r/<string:short_code>', type='http', auth='public', methods=['GET'], csrf=False)
    def redirect_tracked_link(self, short_code, tk='', **kwargs):
        portal_url = request.env['ir.config_parameter'].sudo().get_str('mkt.web_portal_url', 'http://localhost:3000').rstrip('/')
        default_dest = f'{portal_url}/products.html'
        Link = request.env['mkt.link.tracker'].sudo()
        link = Link.search([('short_code', '=', short_code)], limit=1)
        if not link:
            return request.redirect(default_dest, code=302, local=False)

        dispatch = _find_dispatch_by_token(tk) if tk else None
        ua = request.httprequest.headers.get('User-Agent', '')
        ip = _get_client_ip()
        request.env['mkt.tracking.event'].sudo().record_interaction(
            'click',
            dispatch=dispatch if (dispatch and dispatch.exists()) else None,
            link=link,
            campaign=link.campaign_id,
            user_agent=ua,
            ip_address=ip,
        )
        dest = sanitize_redirect_url(link.get_resolved_redirect_url(dispatch_token=tk if (dispatch and dispatch.exists()) else ''), default_url=default_dest)
        return request.redirect(dest, code=302, local=False)

    @http.route('/mkt/px/<string:token>.gif', type='http', auth='public', methods=['GET'], csrf=False)
    def tracking_pixel(self, token, **kwargs):
        dispatch = _find_dispatch_by_token(token)
        if dispatch and dispatch.exists():
            request.env['mkt.tracking.event'].sudo().record_interaction(
                'open',
                dispatch=dispatch,
                user_agent=request.httprequest.headers.get('User-Agent', ''),
                ip_address=_get_client_ip(),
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
  :root {{ --bg:#f8fafc; --card:#ffffff; --border:#e2e8f0; --text:#0f172a; --muted:#475569; --soft:#f1f5f9; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#0b1120; --card:#111827; --border:rgba(255,255,255,.12); --text:#f8fafc; --muted:#cbd5e1; --soft:#0f172a; }}
  }}
  body {{ margin:0; font-family:Inter,system-ui,sans-serif; background:var(--bg); color:var(--text); display:flex; justify-content:center; padding:32px 16px; }}
  .wrap {{ max-width:860px; width:100%; background:var(--card); border:1px solid var(--border); border-radius:18px; overflow:hidden; box-shadow:0 20px 50px -20px rgba(15,23,42,.24); }}
  .hero {{ background:linear-gradient(135deg,#0b1426 0%,#172e6b 55%,#0f5250 100%); color:#fff; padding:26px 28px; }}
  .pill {{ display:inline-block; background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.24); color:#e0f2fe; font-weight:700; font-size:11px; padding:4px 12px; border-radius:999px; letter-spacing:.05em; }}
  h1 {{ margin:12px 0 6px; font-size:24px; color:#fff; letter-spacing:-.02em; }}
  .sub {{ color:#dbeafe; margin:0; line-height:1.5; font-size:14px; }}
  .content {{ padding:24px 28px 28px; }}
  .card-img {{ width:100%; border-radius:14px; border:1px solid var(--border); display:block; }}
  .actions {{ display:flex; flex-wrap:wrap; gap:12px; margin-top:20px; }}
  .btn {{ padding:11px 22px; border-radius:999px; font-weight:700; text-decoration:none; border:none; cursor:pointer; font-size:13.5px; transition:transform .16s ease, box-shadow .16s ease; }}
  .btn:hover {{ transform:translateY(-1px); }}
  .btn-primary {{ background:linear-gradient(135deg,#1e40af,#1e3a8a); color:#fff; box-shadow:0 8px 20px -8px rgba(30,64,175,.55); }}
  .btn-teal {{ background:linear-gradient(135deg,#0f766e,#115e59); color:#fff; box-shadow:0 8px 20px -8px rgba(15,118,110,.55); }}
  .suggest {{ margin-top:20px; padding:14px 16px; background:var(--soft); border:1px solid var(--border); border-radius:12px; font-size:13.5px; color:var(--muted); line-height:1.55; }}
</style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <span class="pill">DAINAM TECH ERP • THẺ ƯU ĐÃI CÁ NHÂN HÓA</span>
      <h1>{safe_title}</h1>
      <p class="sub">Dành riêng cho <strong>{safe_recipient}</strong> — {safe_desc}</p>
    </div>
    <div class="content">
      <img class="card-img" src="/mkt/card/{safe_slug}/image.png?v={inst.og_version or 1}" alt="{safe_title}"/>
      <div class="actions">
        <a class="btn btn-primary" href="/mkt/card/{safe_slug}/go">{safe_cta}</a>
        <button class="btn btn-teal" id="shareBtn" type="button">Chia sẻ thẻ &amp; Sao chép bài mẫu</button>
      </div>
      <div class="suggest">
        <strong style="color:var(--text);">Gợi ý nội dung chia sẻ:</strong><br/>
        <span id="postText">{safe_post}</span>
      </div>
    </div>
  </div>
  <script>
    document.getElementById('shareBtn').addEventListener('click', async function() {{
      try {{
        if (navigator.clipboard) await navigator.clipboard.writeText(document.getElementById('postText').innerText);
        await fetch('/mkt/card/{safe_slug}/share', {{ method: 'POST' }});
        this.innerText = 'Đã ghi nhận chia sẻ & sao chép nội dung!';
        this.disabled = true;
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
        # Chống spam cộng điểm Lead Score lặp vô hạn: giới hạn 1 lượt/IP/slug trong 60 giây
        ip = _get_client_ip()
        rl_key = (share_slug, ip)
        now_ts = time.time()
        last_ts = _SHARE_RATE_BUCKET.get(rl_key, 0.0)
        if now_ts - last_ts < 60.0:
            return request.make_response(
                json.dumps({'success': True, 'share_count': inst.share_count, 'throttled': True}),
                headers=[('Content-Type', 'application/json')],
            )
        _SHARE_RATE_BUCKET[rl_key] = now_ts
        inst.record_share()
        return request.make_response(
            json.dumps({'success': True, 'share_count': inst.share_count}),
            headers=[('Content-Type', 'application/json')],
        )

    @http.route('/mkt/card/<string:share_slug>/go', type='http', auth='public', methods=['GET'], csrf=False)
    def card_cta_redirect(self, share_slug, **kwargs):
        portal_url = request.env['ir.config_parameter'].sudo().get_str('mkt.web_portal_url', 'http://localhost:3000').rstrip('/')
        default_dest = f'{portal_url}/products.html'
        inst = request.env['mkt.card.instance'].sudo().search([('share_slug', '=', share_slug)], limit=1)
        if not inst:
            return request.redirect(default_dest, code=302, local=False)
        inst.sudo().write({'click_count': (inst.click_count or 0) + 1})
        request.env['mkt.tracking.event'].sudo().record_interaction(
            'click',
            campaign=inst.campaign_id,
            customer=inst.customer_id,
            lead=inst.lead_id,
            user_agent=request.httprequest.headers.get('User-Agent', ''),
            ip_address=_get_client_ip(),
            metadata={'card_slug': share_slug},
        )
        camp = inst.campaign_id
        is_expired = camp and (camp.state in ('done', 'cancelled') or (camp.end_date and camp.end_date < http.request.env['mkt.campaign']._fields['end_date'].now()))
        raw_target = (camp.fallback_url if (is_expired and camp and camp.fallback_url) else (inst.card_config_id.target_url or (camp.fallback_url if camp else '') or default_dest))
        safe_target = sanitize_redirect_url(raw_target, default_url=default_dest)
        parsed = urlparse(safe_target)
        q = dict(parse_qsl(parsed.query))
        q.setdefault('utm_source', 'marketing_card')
        q.setdefault('utm_medium', 'share_card')
        q.setdefault('utm_campaign', camp.utm_campaign if camp else 'card')
        final_dest = urlunparse(parsed._replace(query=urlencode(q)))
        return request.redirect(final_dest, code=302, local=False)

    @http.route('/mkt/preferences/<string:token>', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def preference_center(self, token, **kwargs):
        dispatch = _find_dispatch_by_token(token)
        if not dispatch or not dispatch.exists():
            return request.make_response(
                '<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>'
                '<title>Liên kết không hợp lệ</title>'
                '<style>:root{--bg:#f8fafc;--card:#fff;--border:#e2e8f0;--text:#0f172a;--muted:#475569;}'
                '@media(prefers-color-scheme:dark){:root{--bg:#0b1120;--card:#111827;--border:rgba(255,255,255,.12);--text:#f8fafc;--muted:#cbd5e1;}}'
                'body{font-family:Inter,system-ui,sans-serif;background:var(--bg);display:flex;justify-content:center;padding:56px 16px;color:var(--text);margin:0;}'
                '.box{max-width:480px;width:100%;background:var(--card);border:1px solid var(--border);border-radius:18px;overflow:hidden;text-align:center;box-shadow:0 20px 44px -18px rgba(15,23,42,.25);}'
                '.hd{background:linear-gradient(135deg,#0b1426,#172e6b 55%,#0f5250);color:#fff;padding:18px 24px;font-size:12px;font-weight:700;letter-spacing:.05em;}'
                '.bd{padding:26px 24px;}</style></head>'
                '<body><div class="box"><div class="hd">DAINAM TECH ERP • QUYỀN RIÊNG TƯ</div>'
                '<div class="bd"><h2 style="margin:0 0 8px;">Liên kết quản lý quyền riêng tư không hợp lệ hoặc đã hết hạn</h2>'
                '<p style="color:var(--muted);font-size:14px;line-height:1.5;margin:0;">Vui lòng đăng nhập Cổng Khách hàng DaiNam Tech để quản lý tùy chọn nhận thông báo.</p>'
                '</div></div></body></html>',
                status=404,
                headers=[('Content-Type', 'text/html; charset=utf-8')],
            )

        expected_csrf = _make_pref_csrf(token)
        status_msg = ''
        err_msg = ''
        if request.httprequest.method == 'POST':
            form_csrf = (request.params.get('pref_csrf') or '').strip()
            if not hmac.compare_digest(form_csrf, expected_csrf):
                err_msg = 'Phiên xác thực không hợp lệ. Vui lòng tải lại trang và thử lại.'
            else:
                ch = (request.params.get('channel') or dispatch.channel_type).strip()
                if ch not in ('email', 'sms', 'zalo_zns', 'telegram', 'web_push', 'in_app', 'all'):
                    ch = dispatch.channel_type
                request.env['mkt.consent.log'].sudo().create({
                    'customer_id': dispatch.customer_id.id if dispatch.customer_id else False,
                    'lead_id': dispatch.lead_id.id if dispatch.lead_id else False,
                    'raw_address': dispatch.normalized_address,
                    'normalized_address': dispatch.normalized_address,
                    'channel_type': ch,
                    'action': 'withdrawn',
                    'consent_source': 'unsubscribe_link',
                    'ip_address': _get_client_ip(),
                    'evidence_note': f'Khách chủ động hủy đăng ký qua trang quyền riêng tư (Kênh: {ch}).',
                })
                # Đồng bộ cờ kênh trên khach_hang.customer để account.html#privacy không mâu thuẫn với trạng thái chặn
                if dispatch.customer_id:
                    sync_vals = {}
                    if ch in ('all', 'telegram'):
                        sync_vals['mkt_enable_telegram'] = False
                    if ch in ('all', 'web_push'):
                        sync_vals['mkt_enable_web_push'] = False
                    if ch in ('all', 'in_app'):
                        sync_vals['mkt_enable_in_app'] = False
                    if sync_vals:
                        dispatch.customer_id.sudo().write(sync_vals)
                request.env['mkt.tracking.event'].sudo().record_interaction('opt_out', dispatch=dispatch, ip_address=_get_client_ip())
                status_msg = 'Đã ghi nhận rút lại đồng ý và dừng ngay toàn bộ tin quảng cáo trên phạm vi đã chọn (tuân thủ Luật 91/2025/QH15).'

        addr_display = html.escape(_mask_public_address(dispatch.normalized_address))
        ch_display = html.escape(dispatch.channel_type or 'email')
        msg_block = f'<div style="padding:12px 14px;background:#e9f5ef;border:1px solid #b9e0cd;color:#1f6b4e;border-radius:10px;font-size:13.5px;margin:14px 0;">{html.escape(status_msg)}</div>' if status_msg else ''
        err_block = f'<div style="padding:12px 14px;background:#fceeee;border:1px solid #f5c2c2;color:#a83232;border-radius:10px;font-size:13.5px;margin:14px 0;">{html.escape(err_msg)}</div>' if err_msg else ''
        page = f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Quản lý quyền riêng tư — DaiNam Tech</title>
<style>
  :root{{--bg:#f8fafc;--card:#ffffff;--border:#e2e8f0;--text:#0f172a;--muted:#475569;--soft:#f1f5f9;}}
  @media(prefers-color-scheme:dark){{:root{{--bg:#0b1120;--card:#111827;--border:rgba(255,255,255,.12);--text:#f8fafc;--muted:#cbd5e1;--soft:#0f172a;}}}}
  body{{font-family:Inter,system-ui,sans-serif;background:var(--bg);display:flex;justify-content:center;padding:48px 16px;color:var(--text);margin:0;}}
  .box{{max-width:520px;width:100%;background:var(--card);border:1px solid var(--border);border-radius:18px;overflow:hidden;box-shadow:0 20px 50px -20px rgba(15,23,42,.24);}}
  .hero{{background:linear-gradient(135deg,#0b1426 0%,#172e6b 55%,#0f5250 100%);padding:22px 26px;color:#fff;}}
  .pill{{display:inline-block;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.24);color:#e0f2fe;font-size:11px;font-weight:700;padding:4px 10px;border-radius:999px;letter-spacing:.05em;}}
  .body{{padding:22px 26px 26px;}}
  .meta{{font-size:13.5px;background:var(--soft);border:1px solid var(--border);border-radius:10px;padding:11px 14px;color:var(--text);line-height:1.55;}}
  .btn{{background:linear-gradient(135deg,#be123c,#9f1239);color:#fff;border:none;padding:11px 18px;border-radius:999px;cursor:pointer;font-weight:700;font-size:13.5px;width:100%;}}
  .btn-sub{{background:var(--soft);color:var(--text);border:1px solid var(--border);padding:10px 18px;border-radius:999px;cursor:pointer;font-weight:600;font-size:13px;width:100%;margin-top:8px;}}
</style>
</head><body><div class="box">
<div class="hero">
  <span class="pill">DAINAM TECH ERP • QUYỀN RIÊNG TƯ</span>
  <h2 style="margin:10px 0 4px;font-size:21px;color:#fff;">Quản lý nhận tin quảng cáo</h2>
  <p style="color:#dbeafe;font-size:13px;line-height:1.5;margin:0;">Tuân thủ Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 &amp; Nghị định 91/2020/NĐ-CP.</p>
</div>
<div class="body">
<p class="meta">
  Địa chỉ liên hệ: <strong>{addr_display}</strong><br/>
  Kênh gửi hiện tại: <strong>{ch_display}</strong>
</p>
{msg_block}{err_block}
<form method="post" style="margin-top:16px;">
  <input type="hidden" name="pref_csrf" value="{expected_csrf}"/>
  <input type="hidden" name="channel" value="{ch_display}"/>
  <button type="submit" class="btn">Hủy nhận tin trên kênh này ({ch_display})</button>
</form>
<form method="post">
  <input type="hidden" name="pref_csrf" value="{expected_csrf}"/>
  <input type="hidden" name="channel" value="all"/>
  <button type="submit" class="btn-sub">Hủy nhận tin quảng cáo trên tất cả các kênh</button>
</form>
</div></div></body></html>"""
        return request.make_response(page, headers=[('Content-Type', 'text/html; charset=utf-8')])

    @http.route('/mkt/webhook/<string:provider>', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def incoming_webhook(self, provider, **kwargs):
        """
        Tiếp nhận Webhook từ Email/SMS/Social/Telegram Gateway (Fail-Closed HMAC-SHA256):
        - Bắt buộc provider khớp tài khoản kênh đang hoạt động VÀ kênh phải có `webhook_secret`.
        - Khử trùng theo `external_event_id` chống Retry Storm.
        """
        raw_body = request.httprequest.get_data() or b'{}'
        try:
            payload = json.loads(raw_body.decode('utf-8'))
        except Exception:
            return request.make_response('{"ok":false,"error":"Invalid JSON"}', status=400, headers=[('Content-Type', 'application/json')])

        account = request.env['mkt.channel.account'].sudo().search([
            ('channel_type', '=', provider),
            ('active', '=', True),
        ], limit=1)
        if not account:
            return request.make_response('{"ok":false,"error":"Unknown channel provider"}', status=404, headers=[('Content-Type', 'application/json')])

        secret = (account.webhook_secret or '').strip()
        if not secret:
            return request.make_response(
                '{"ok":false,"error":"Webhook secret is not configured on this channel"}',
                status=403,
                headers=[('Content-Type', 'application/json')],
            )

        sig_hdr = (request.httprequest.headers.get('X-Mkt-Signature') or '').strip()
        expected = hmac.new(secret.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()
        if not sig_hdr or not hmac.compare_digest(sig_hdr, expected):
            return request.make_response('{"ok":false,"error":"Invalid HMAC signature"}', status=403, headers=[('Content-Type', 'application/json')])

        # Kịch bản 1: Webhook tương tác Social (Comment / Inbox)
        if payload.get('interaction_type'):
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

        # Kịch bản 2: Webhook trạng thái gửi (delivered, open, click, bounce_hard, bounce_soft, opt_out)
        ext_msg_id = payload.get('external_msg_id')
        ev_type = payload.get('event_type')
        if ext_msg_id and ev_type:
            dispatch = request.env['mkt.dispatch.queue'].sudo().search([('external_msg_id', '=', ext_msg_id)], limit=1)
            if dispatch:
                request.env['mkt.tracking.event'].sudo().record_interaction(
                    ev_type,
                    dispatch=dispatch,
                    user_agent=payload.get('user_agent', ''),
                    ip_address=payload.get('ip_address') or _get_client_ip(),
                    metadata=payload,
                )
        return request.make_response('{"ok":true}', headers=[('Content-Type', 'application/json')])

    @http.route('/mkt/t/event', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def collect_web_telemetry(self, **kwargs):
        """1st-Party Web Telemetry endpoint (supports navigator.sendBeacon text/plain & JSON)."""
        if request.httprequest.method == 'OPTIONS':
            return request.make_response('', status=204)
        # P0-5 FIX: dùng remote_addr thực tế + dọn bucket cũ & giới hạn tối đa 2.000 key chống OOM/spoof
        ip = (request.httprequest.remote_addr or 'unknown')[:64]
        now_ts = time.monotonic()
        if len(_SHARE_RATE_BUCKET) > 2000:
            stale_keys = [k for k, vals in _SHARE_RATE_BUCKET.items() if not vals or (now_ts - vals[-1] >= 120.0)]
            for k in stale_keys:
                _SHARE_RATE_BUCKET.pop(k, None)
            if len(_SHARE_RATE_BUCKET) > 2000:
                _SHARE_RATE_BUCKET.clear()
        bucket_key = f't:{ip}'
        hist = [t for t in _SHARE_RATE_BUCKET.get(bucket_key, []) if now_ts - t < 60.0]
        if len(hist) >= 60:
            return request.make_response('{"ok":false,"error":"rate_limited"}', status=429, headers=[('Content-Type', 'application/json')])
        hist.append(now_ts)
        _SHARE_RATE_BUCKET[bucket_key] = hist

        raw = request.httprequest.get_data() or b'{}'
        if len(raw) > 16384:
            return request.make_response('{"ok":false,"error":"payload_too_large"}', status=413, headers=[('Content-Type', 'application/json')])
        try:
            payload = json.loads(raw.decode('utf-8'))
        except Exception:
            return request.make_response('{"ok":false,"error":"invalid_json"}', status=400, headers=[('Content-Type', 'application/json')])

        ua = request.httprequest.headers.get('User-Agent', '')
        rec, status = request.env['mkt.web.event'].sudo().record_web_event(payload, user_agent=ua, ip_address=ip)
        if not rec:
            return request.make_response(json.dumps({'ok': False, 'error': status}), status=400, headers=[('Content-Type', 'application/json')])
        return request.make_response(json.dumps({'ok': True, 'status': status}), headers=[('Content-Type', 'application/json')])

    @http.route('/mkt/webhook/meta_leads', type='http', auth='public', methods=['GET', 'POST'], csrf=False, cors='*')
    def meta_lead_ads_webhook(self, **kwargs):
        """
        2-Way Meta Lead Ads Webhook (hỗ trợ đa tài khoản Meta & đa công ty):
        - GET: xác thực hub.challenge bằng hub.verify_token khớp bất kỳ tài khoản active nào.
        - POST: xác thực X-Hub-Signature-256 HMAC-SHA256 fail-closed theo entry.id/page_id hoặc secret khớp, khử trùng leadgen_id.
        """
        all_accs = request.env['mkt.meta.ad.account'].sudo().search([('active', '=', True)], order='id asc')

        if request.httprequest.method == 'GET':
            mode = (request.params.get('hub.mode') or '').strip()
            verify_token = (request.params.get('hub.verify_token') or '').strip()
            challenge = (request.params.get('hub.challenge') or '').strip()
            if mode == 'subscribe' and verify_token:
                for acc in all_accs:
                    sec = (acc.sudo().app_secret or '').strip()
                    if sec and hmac.compare_digest(verify_token, sec):
                        return request.make_response(challenge, status=200, headers=[('Content-Type', 'text/plain')])
            return request.make_response('Forbidden', status=403)

        raw_body = request.httprequest.get_data() or b'{}'
        sig_hdr = (request.httprequest.headers.get('X-Hub-Signature-256') or '').strip()
        if not sig_hdr or not all_accs:
            return request.make_response('{"ok":false,"error":"Invalid Meta HMAC signature"}', status=403, headers=[('Content-Type', 'application/json')])

        matched_acc = None
        for acc in all_accs:
            sec = (acc.sudo().app_secret or '').strip()
            if not sec:
                continue
            expected = 'sha256=' + hmac.new(sec.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()
            if hmac.compare_digest(sig_hdr, expected):
                matched_acc = acc
                break
        if not matched_acc:
            return request.make_response('{"ok":false,"error":"Invalid Meta HMAC signature"}', status=403, headers=[('Content-Type', 'application/json')])

        try:
            payload = json.loads(raw_body.decode('utf-8'))
        except Exception:
            return request.make_response('{"ok":false,"error":"Invalid JSON"}', status=400, headers=[('Content-Type', 'application/json')])

        Lead = request.env['khach_hang.potential_customer'].sudo()
        created_ids = []
        deduped = 0

        entries = payload.get('entry') or []
        for entry in entries:
            entry_page_id = str(entry.get('id') or '').strip()
            entry_acc = matched_acc
            if entry_page_id:
                matched_sec = (matched_acc.sudo().app_secret or '').strip()
                page_acc = all_accs.filtered(
                    lambda a: a.page_id == entry_page_id
                    and a.company_id == matched_acc.company_id
                    and (a.sudo().app_secret or '').strip() == matched_sec
                )[:1]
                if page_acc:
                    entry_acc = page_acc
            for change in entry.get('changes') or []:
                val = change.get('value') or {}
                leadgen_id = str(val.get('leadgen_id') or '').strip()
                if not leadgen_id:
                    continue
                marker = f'[META_LEADGEN:{leadgen_id}]'
                if Lead.search([('notes', 'ilike', marker)], limit=1):
                    deduped += 1
                    continue
                fields_map = {}
                for fd in val.get('field_data') or []:
                    fname = str(fd.get('name') or '').strip().lower()
                    fvals = fd.get('values') or []
                    fields_map[fname] = str(fvals[0]).strip() if fvals else ''
                full_name = fields_map.get('full_name') or fields_map.get('name') or f'Meta Lead {leadgen_id[-6:]}'
                email = fields_map.get('email') or ''
                phone = fields_map.get('phone_number') or fields_map.get('phone') or ''
                utm_camp = fields_map.get('utm_campaign') or str(val.get('campaign_name') or '').strip()
                notes_parts = [marker, 'Nguồn: Facebook Lead Ads']
                if phone and email:
                    notes_parts.append(f'SĐT: {phone}')
                lead_vals = {
                    'name': full_name[:120],
                    'product_type': 'software',
                    'contact_info': (email or phone or f'fb-{leadgen_id}')[:120],
                    'source': 'advertising',
                    'interest_level': 'medium',
                    'utm_source': 'facebook',
                    'utm_medium': 'paid_social',
                    'utm_campaign': utm_camp[:120] if utm_camp else False,
                    'notes': ' | '.join(notes_parts),
                }
                if 'company_id' in Lead._fields and entry_acc.company_id:
                    lead_vals['company_id'] = entry_acc.company_id.id
                if 'fbclid' in Lead._fields and val.get('fbclid'):
                    lead_vals['fbclid'] = str(val['fbclid'])[:255]
                new_lead = Lead.create(lead_vals)
                created_ids.append(new_lead.id)

        return request.make_response(
            json.dumps({'ok': True, 'created_ids': created_ids, 'deduped': deduped}),
            headers=[('Content-Type', 'application/json')],
        )
