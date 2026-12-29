# -*- coding: utf-8 -*-
"""
Mẫu hiển thị Executive Royal Fintech chuẩn thương hiệu DaiNam Tech ERP cho toàn bộ 6 kênh phát tán đa kênh
(tinh gọn, dễ quét trong 3 giây, không trùng lặp CTA/chân trang, 100% không chứa bí mật cứng).
"""
import html
import json
import re
from datetime import datetime, timedelta, timezone

VN_OFFSET = timezone(timedelta(hours=7))

_SCRIPT_TAG_RE = re.compile(r'<\s*script[^>]*>.*?<\s*/\s*script\s*>', re.IGNORECASE | re.DOTALL)
_BR_TAG_RE = re.compile(r'<\s*br\s*/?\s*>', re.IGNORECASE)
_BLOCK_CLOSE_RE = re.compile(r'</\s*(?:p|div|li|tr|h[1-6])\s*>', re.IGNORECASE)
_HTML_TAG_RE = re.compile(r'<[^>]+>')
_INLINE_CTA_RE = re.compile(
    r'data-dn-cta\s*=\s*["\']1["\']|<a\b[^>]*style\s*=\s*["\'][^"\']*background(?:-color)?\s*:',
    re.IGNORECASE,
)
_INLINE_UNSUB_RE = re.compile(
    r'unsubscribe|hủy\s+đăng\s+ký|/mkt/preferences/',
    re.IGNORECASE,
)


def _vn_now_str(dt_utc=None):
    base = dt_utc or datetime.utcnow()
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(VN_OFFSET).strftime('%H:%M • %d/%m/%Y')


def _format_multiline_safe_text(text):
    """Loại bỏ script và thẻ HTML nhưng giữ nguyên xuống dòng để tin Telegram/Discord/Slack dễ đọc."""
    if text is None or text is False:
        return ''
    s = str(text).replace('\\n', '\n')
    s = _SCRIPT_TAG_RE.sub('', s)
    s = _BR_TAG_RE.sub('\n', s)
    s = _BLOCK_CLOSE_RE.sub('\n', s)
    s = _HTML_TAG_RE.sub('', s)
    s = html.unescape(s)
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', s)
    lines = [' '.join(line.split()) for line in s.splitlines()]
    # Thu gọn các dòng trống liên tiếp (tối đa 1 dòng trống)
    compact = []
    prev_blank = False
    for line in lines:
        if not line:
            if not prev_blank and compact:
                compact.append('')
            prev_blank = True
        else:
            compact.append(line)
            prev_blank = False
    return '\n'.join(compact).strip()


def build_branded_email_html(
    subject,
    body_html,
    recipient_name='Quý khách hàng',
    campaign_code='',
    event_badge='DAINAM TECH • B2B INSIGHT',
    highlight=None,
    highlight_label='',
    highlight_value='',
    highlight_sub='',
    cta_label='',
    cta_url='',
    unsubscribe_url='',
    ref_code='',
    now_utc=None,
):
    """
    Bọc nội dung Email trong khung Executive Royal Fintech Card của DaiNam Tech ERP
    (tương thích Gmail/Outlook/Mobile).
    - Tự động chống trùng lặp nút CTA khi body_html đã chứa nút bấm style sẵn.
    - Gộp thông tin định danh vào 1 dòng footer gọn gàng thay vì bảng 3 dòng rườm rà.
    - Nếu body_html đã là tài liệu HTML đầy đủ (<!DOCTYPE / <html) thì giữ nguyên.
    """
    raw_body = str(body_html or '').strip()
    if '<!doctype html' in raw_body.lower() or '<html' in raw_body.lower():
        return raw_body

    # Escape mọi thẻ <script> nếu có trong raw_body để đảm bảo an toàn XSS
    raw_body = _SCRIPT_TAG_RE.sub('', raw_body)

    safe_title = html.escape(str(subject or 'Thông báo từ DaiNam Tech ERP'))
    safe_name = html.escape(str(recipient_name or 'Quý khách hàng'))
    safe_badge = html.escape(str(event_badge or 'DAINAM TECH • B2B INSIGHT'))
    safe_ref = html.escape(str(ref_code or campaign_code or 'DN-ERP'))
    now_str = _vn_now_str(now_utc)

    # Highlight KPI strip tùy chọn (hỗ trợ cả dict highlight hoặc cặp highlight_label/highlight_value)
    hl_dict = highlight if isinstance(highlight, dict) else None
    if not hl_dict and highlight_value:
        hl_dict = {
            'label': highlight_label or 'Điểm nổi bật',
            'value': highlight_value,
            'sub': highlight_sub or '',
        }

    highlight_html = ''
    if hl_dict and hl_dict.get('value'):
        hl_label = html.escape(str(hl_dict.get('label') or 'Điểm nổi bật'))
        hl_val = html.escape(str(hl_dict.get('value') or ''))
        hl_sub = html.escape(str(hl_dict.get('sub') or ''))
        highlight_html = (
            '<div style="background:#f0fdfa;border:1px solid #ccfbf1;border-left:4px solid #0f766e;'
            'border-radius:10px;padding:14px 18px;margin:18px 0;">'
            f'<div style="font-size:10.5px;color:#0f766e;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;">{hl_label}</div>'
            f'<div style="font-size:20px;font-weight:800;color:#0f172a;margin:4px 0 2px;">{hl_val}</div>'
            + (f'<div style="font-size:12.5px;color:#334155;">{hl_sub}</div>' if hl_sub else '')
            + '</div>'
        )

    # Chống trùng lặp nút CTA thông minh
    has_inline_cta = bool(_INLINE_CTA_RE.search(raw_body))
    cta_html = ''
    if cta_url and cta_label and not has_inline_cta:
        safe_cta_url = html.escape(str(cta_url), quote=True)
        safe_cta_lbl = html.escape(str(cta_label))
        cta_html = (
            '<div style="text-align:center;margin:24px 0 6px;">'
            f'<a href="{safe_cta_url}" data-dn-cta="1" '
            'style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);'
            'background-color:#1e40af;color:#ffffff;text-decoration:none;font-weight:700;'
            'font-size:14px;padding:12px 28px;border-radius:999px;letter-spacing:0.01em;">'
            f'{safe_cta_lbl} &rarr;</a></div>'
        )

    # Chống lặp dòng hủy đăng ký nếu body đã chứa sẵn
    has_inline_unsub = bool(_INLINE_UNSUB_RE.search(raw_body))
    unsub_link = html.escape(str(unsubscribe_url or '#'), quote=True)
    if has_inline_unsub:
        compliance_line = (
            'Tuân thủ Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 &amp; NĐ 91/2020/NĐ-CP'
        )
    else:
        compliance_line = (
            'Tuân thủ Luật BVDLCN 91/2025/QH15 &amp; NĐ 91/2020/NĐ-CP &bull; '
            f'<a href="{unsub_link}" style="color:#1e40af;text-decoration:underline;font-weight:600;">'
            'Tùy chỉnh kênh / Hủy đăng ký</a>'
        )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>{safe_title}</title>
</head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;color:#1e293b;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f1f5f9;padding:28px 14px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background-color:#ffffff;border-radius:16px;overflow:hidden;border:1px solid #e2e8f0;box-shadow:0 12px 32px -12px rgba(15,23,42,0.14);">
          <tr>
            <td style="background:linear-gradient(135deg,#0b1426 0%,#1e3a8a 58%,#0f766e 100%);background-color:#0f172a;padding:24px 30px 22px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:12px;">
                <tr>
                  <td style="font-size:11px;font-weight:800;letter-spacing:0.14em;color:#93c5fd;text-transform:uppercase;">
                    DAINAM TECH ERP
                  </td>
                  <td align="right">
                    <span style="display:inline-block;background:rgba(255,255,255,0.16);border:1px solid rgba(255,255,255,0.24);color:#f0fdfa;padding:3px 11px;border-radius:999px;font-size:10px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;">
                      {safe_badge}
                    </span>
                  </td>
                </tr>
              </table>
              <div style="font-size:20px;font-weight:800;color:#ffffff;line-height:1.35;letter-spacing:-0.015em;">
                {safe_title}
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:26px 30px 22px;">
              <div style="font-size:14.5px;line-height:1.65;color:#1e293b;">
                {raw_body}
              </div>
              {highlight_html}
              {cta_html}
            </td>
          </tr>
          <tr>
            <td style="background-color:#f8fafc;border-top:1px solid #e2e8f0;padding:16px 30px 18px;">
              <div style="font-size:11.5px;color:#475569;padding-bottom:10px;margin-bottom:10px;border-bottom:1px solid #e2e8f0;text-align:center;">
                Dành cho: <strong style="color:#0f172a;">{safe_name}</strong>
                &nbsp;&bull;&nbsp; Mã: <span style="font-family:monospace;color:#1e40af;font-weight:700;">{safe_ref}</span>
                &nbsp;&bull;&nbsp; {now_str}
              </div>
              <p style="margin:0 0 4px;color:#64748b;font-size:11px;line-height:1.5;text-align:center;">
                <strong style="color:#334155;">Công ty Cổ phần Công nghệ DaiNam Tech</strong> &bull; Tầng 6, Tòa nhà Sông Đà, Nam Từ Liêm, Hà Nội &bull; Hotline 1900 636 828
              </p>
              <p style="margin:0;color:#64748b;font-size:10.5px;line-height:1.5;text-align:center;">
                {compliance_line}
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def build_telegram_html(
    subject,
    body_text,
    recipient_name='Quý khách',
    campaign_code='',
    event_badge='B2B INSIGHT',
    highlight=None,
    cta_url='',
    cta_label='Xem chi tiết & Nhận ưu đãi',
    ref_code='',
    now_utc=None,
):
    """Định dạng tin nhắn Telegram Bot API (parse_mode=HTML) sắc nét, giữ nguyên xuống dòng & bullet."""
    safe_title = html.escape(str(subject or 'Thông báo từ DaiNam Tech ERP'))
    safe_badge = html.escape(str(event_badge or 'B2B INSIGHT').upper())
    clean_body = _format_multiline_safe_text(body_text)
    safe_body = html.escape(clean_body)
    safe_name = html.escape(str(recipient_name or 'Quý khách'))
    safe_ref = html.escape(str(ref_code or campaign_code or 'DN-ERP'))
    now_str = _vn_now_str(now_utc)

    parts = [
        f'<b>[{safe_badge}] &bull; DaiNam Tech ERP</b>',
        f'<b>{safe_title}</b>',
        '',
        safe_body,
    ]
    if isinstance(highlight, dict) and highlight.get('value'):
        hl_label = html.escape(str(highlight.get('label') or 'Chỉ số nổi bật'))
        hl_val = html.escape(str(highlight.get('value') or ''))
        parts.extend(['', f'<b>{hl_label}:</b> <code>{hl_val}</code>'])
    if cta_url and str(cta_url).startswith(('http://', 'https://')):
        safe_cta = html.escape(str(cta_url), quote=True)
        safe_lbl = html.escape(str(cta_label or 'Xem chi tiết & Nhận ưu đãi'))
        parts.extend(['', f'<a href="{safe_cta}">{safe_lbl} &rarr;</a>'])

    parts.extend([
        '',
        f'<blockquote>Khách hàng: {safe_name} &bull; Mã: <code>{safe_ref}</code> &bull; {now_str}</blockquote>',
    ])
    return '\n'.join(parts)


def build_discord_embed(
    subject,
    body_text,
    recipient_name='Quý khách',
    campaign_code='',
    event_kind='campaign',
    highlight=None,
    cta_url='',
    ref_code='',
    now_utc=None,
):
    """Định dạng Discord Rich Embed chuẩn bảng màu Royal Fintech của DaiNam Tech ERP."""
    color_map = {
        'campaign': 0x1E40AF,   # Royal Cobalt
        'info': 0x1E40AF,
        'order': 0x0F766E,      # Deep Teal
        'success': 0x0F766E,
        'alert': 0xD97706,      # Warm Amber
        'warning': 0xD97706,
        'critical': 0xE11D48,   # Crisp Rose
    }
    author_map = {
        'campaign': 'DAINAM TECH ERP • CHIẾN DỊCH MARKETING B2B',
        'info': 'DAINAM TECH ERP • THÔNG BÁO DOANH NGHIỆP',
        'order': 'DAINAM TECH ERP • XÁC NHẬN ĐƠN HÀNG',
        'success': 'DAINAM TECH ERP • HOÀN TẤT',
        'alert': 'DAINAM TECH ERP • CẢNH BÁO VẬN HÀNH',
        'warning': 'DAINAM TECH ERP • CẢNH BÁO VẬN HÀNH',
        'critical': 'DAINAM TECH ERP • CẢNH BÁO KHẨN CẤP',
    }
    clean_desc = _format_multiline_safe_text(body_text)[:3300]
    if cta_url and str(cta_url).startswith(('http://', 'https://')):
        clean_desc += f'\n\n[Xem chi tiết giải pháp →]({cta_url})'
    now_str = _vn_now_str(now_utc)
    iso_ts = (now_utc or datetime.utcnow()).strftime('%Y-%m-%dT%H:%M:%SZ')

    fields = [
        {'name': 'Khách hàng', 'value': str(recipient_name or 'Quý khách'), 'inline': True},
        {'name': 'Mã tham chiếu', 'value': f'`{ref_code or campaign_code or "DN-ERP"}`', 'inline': True},
        {'name': 'Nền tảng', 'value': 'DaiNam Tech ERP 20', 'inline': True},
    ]
    if isinstance(highlight, dict) and highlight.get('value'):
        fields.insert(1, {
            'name': str(highlight.get('label') or 'Điểm nổi bật'),
            'value': f'**{highlight.get("value")}**',
            'inline': True,
        })

    return {
        'username': 'DaiNam Tech ERP Gateway',
        'embeds': [{
            'author': {'name': author_map.get(event_kind, author_map['campaign'])},
            'title': str(subject or 'Thông báo từ DaiNam Tech ERP')[:250],
            'description': clean_desc,
            'color': color_map.get(event_kind, 0x1E40AF),
            'fields': fields,
            'footer': {'text': f'DaiNam Tech ERP • {now_str}'},
            'timestamp': iso_ts,
        }],
    }


def build_slack_payload(subject, body_text, recipient_name='Quý khách', ref_code='', cta_url='', cta_label='Xem chi tiết', now_utc=None):
    """Định dạng Slack Incoming Webhook Block Kit gọn sạch kèm nút CTA."""
    now_str = _vn_now_str(now_utc)
    clean_body = _format_multiline_safe_text(body_text)
    blocks = [
        {'type': 'header', 'text': {'type': 'plain_text', 'text': str(subject or 'DaiNam Tech ERP')[:150]}},
        {'type': 'section', 'text': {'type': 'mrkdwn', 'text': clean_body[:2500]}},
    ]
    if cta_url and str(cta_url).startswith(('http://', 'https://')):
        blocks.append({
            'type': 'actions',
            'elements': [{
                'type': 'button',
                'text': {'type': 'plain_text', 'text': str(cta_label or 'Xem chi tiết')[:75]},
                'url': str(cta_url),
                'style': 'primary',
            }],
        })
    blocks.append({
        'type': 'context',
        'elements': [
            {'type': 'mrkdwn', 'text': f'*Khách hàng:* {recipient_name} • *Mã:* `{ref_code or "DN-ERP"}` • {now_str}'},
        ],
    })
    return {
        'text': f'{subject} — {clean_body[:160]}',
        'blocks': blocks,
    }


def build_webpush_payload(subject, body_text, notification_id='', url='http://localhost:3000/account.html', event_code='MARKETING'):
    """Định dạng Web Push chuẩn W3C Push API (súc tích, vừa khít Action Center/Mobile)."""
    raw_title = _format_multiline_safe_text(subject or 'DaiNam Tech ERP').replace('\n', ' ')
    title = raw_title if raw_title.lower().startswith('[dainam') or raw_title.lower().startswith('dainam') else f'[DaiNam Tech] {raw_title}'
    if len(title) > 58:
        title = title[:55].rstrip() + '...'
    body = ' '.join(_format_multiline_safe_text(body_text or '').split())
    if len(body) > 115:
        body = body[:112].rstrip() + '...'
    return {
        'title': title,
        'body': body,
        'tag': str(notification_id or f'dn-{event_code}'),
        'data': {
            'notificationId': str(notification_id or ''),
            'eventCode': str(event_code or 'MARKETING'),
            'url': url,
        },
        'actions': [{'action': 'open', 'title': 'Xem chi tiết'}],
    }


def build_zalo_zns_payload(phone_e164, template_id, schema_json='', context_vars=None, tracking_id=''):
    """Chuẩn hóa SĐT VN (84xxx) và dựng payload Zalo Business OpenAPI v2 chuẩn OA doanh nghiệp."""
    digits = ''.join(ch for ch in str(phone_e164 or '') if ch.isdigit())
    if digits.startswith('0'):
        digits = '84' + digits[1:]
    elif digits and not digits.startswith('84'):
        digits = '84' + digits

    if len(digits) < 11 or len(digits) > 12:
        return None, '[-230]: Số điện thoại không đúng chuẩn Việt Nam (84xxxxxxxxx) hoặc chưa kích hoạt Zalo.'

    ctx = context_vars or {}
    now_date = _vn_now_str().split('•')[-1].strip()
    rich_defaults = {
        'customer_name': str(ctx.get('customer_name') or ctx.get('name') or 'Quý Đối tác')[:100],
        'campaign_title': str(ctx.get('campaign_name') or 'DaiNam Tech ERP 2026')[:100],
        'solution_name': str(ctx.get('product_name') or 'Giải pháp Quản trị Doanh nghiệp ERP Suite')[:100],
        'offer_detail': str(ctx.get('offer_detail') or 'Ưu đãi 20% triển khai & Demo 1-1 miễn phí')[:100],
        'summary': str(ctx.get('summary') or 'Ưu đãi đặc quyền B2B từ DaiNam Tech ERP')[:120],
        'reference_code': str(tracking_id or 'DN-ZNS-2026')[:48],
        'sent_date': now_date,
        'brand_name': 'DaiNam Tech ERP',
    }
    template_data = {}
    if schema_json:
        try:
            schema = json.loads(schema_json) if isinstance(schema_json, str) else dict(schema_json)
            if isinstance(schema, dict):
                for key in schema.keys():
                    template_data[key] = str(ctx.get(key) or rich_defaults.get(key) or ctx.get('name') or 'Quý Đối tác')[:100]
        except Exception:
            pass
    if not template_data:
        template_data = {
            'customer_name': rich_defaults['customer_name'],
            'solution_name': rich_defaults['solution_name'],
            'offer_detail': rich_defaults['offer_detail'],
            'reference_code': rich_defaults['reference_code'],
            'sent_date': rich_defaults['sent_date'],
            'brand_name': rich_defaults['brand_name'],
        }

    return {
        'phone': digits,
        'template_id': str(template_id or 'ZNS_DAINAM_001'),
        'template_data': template_data,
        'tracking_id': str(tracking_id or '')[:48],
    }, ''
