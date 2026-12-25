# -*- coding: utf-8 -*-
"""
Mẫu hiển thị chuẩn thương hiệu DaiNam Tech ERP cho 6 kênh phát tán đa kênh
(Tham khảo bố cục trực quan từ NotificationService_CQRS — 100% không chứa bí mật cứng).
"""
import html
import json
from datetime import datetime, timedelta, timezone

VN_OFFSET = timezone(timedelta(hours=7))


def _vn_now_str(dt_utc=None):
    base = dt_utc or datetime.utcnow()
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(VN_OFFSET).strftime('%H:%M • %d/%m/%Y')


def build_branded_email_html(
    subject,
    body_html,
    recipient_name='Quý khách hàng',
    campaign_code='',
    event_badge='THÔNG BÁO MARKETING',
    highlight=None,
    cta_label='',
    cta_url='',
    unsubscribe_url='',
    ref_code='',
    now_utc=None,
):
    """
    Bọc nội dung Email trong khung HTML Card chuẩn Calm Nordic Slate của DaiNam Tech ERP
    (tương thích Gmail/Outlook/Mobile). Nếu body_html đã là tài liệu HTML đầy đủ (<!DOCTYPE) thì giữ nguyên.
    """
    raw_body = str(body_html or '').strip()
    if '<!doctype html' in raw_body.lower() or '<html' in raw_body.lower():
        return raw_body

    safe_title = html.escape(str(subject or 'Thông báo từ DaiNam Tech ERP'))
    safe_name = html.escape(str(recipient_name or 'Quý khách hàng'))
    safe_badge = html.escape(str(event_badge or 'THÔNG BÁO DAINAM TECH'))
    safe_ref = html.escape(str(ref_code or campaign_code or 'DN-ERP'))
    now_str = _vn_now_str(now_utc)

    highlight_html = ''
    if isinstance(highlight, dict) and highlight.get('value'):
        hl_label = html.escape(str(highlight.get('label') or 'Thông tin nổi bật'))
        hl_val = html.escape(str(highlight.get('value') or ''))
        hl_sub = html.escape(str(highlight.get('sub') or ''))
        highlight_html = (
            '<div style="background:#f6f8fb;border:1px solid #dce6f0;border-radius:12px;'
            'padding:18px 20px;text-align:center;margin:20px 0;">'
            f'<div style="font-size:11px;color:#5c6f82;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;">{hl_label}</div>'
            f'<div style="font-size:24px;font-weight:800;color:#1e3a5f;margin:6px 0;">{hl_val}</div>'
            + (f'<div style="font-size:12.5px;color:#2d8a7e;font-weight:600;">{hl_sub}</div>' if hl_sub else '')
            + '</div>'
        )

    cta_html = ''
    if cta_url and cta_label:
        safe_cta_url = html.escape(str(cta_url), quote=True)
        safe_cta_lbl = html.escape(str(cta_label))
        cta_html = (
            '<div style="text-align:center;margin:24px 0 8px;">'
            f'<a href="{safe_cta_url}" style="display:inline-block;background:#3b6790;color:#ffffff;'
            'text-decoration:none;font-weight:600;font-size:13.5px;padding:11px 26px;border-radius:9px;">'
            f'{safe_cta_lbl} &rarr;</a></div>'
        )

    unsub_link = html.escape(str(unsubscribe_url or '#'), quote=True)

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>{safe_title}</title>
</head>
<body style="margin:0;padding:0;background-color:#f6f8fb;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1e293b;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f6f8fb;padding:28px 14px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:580px;background-color:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #dce6f0;">
          <tr>
            <td style="background:linear-gradient(135deg,#1e3a5f 0%,#3b6790 65%,#2d8a7e 100%);padding:24px 32px;text-align:center;">
              <div style="font-size:11px;font-weight:700;letter-spacing:0.12em;color:rgba(255,255,255,0.82);text-transform:uppercase;margin-bottom:6px;">
                DAINAM TECH ERP &bull; NỀN TẢNG QUẢN TRỊ DOANH NGHIỆP
              </div>
              <div style="font-size:18px;font-weight:700;color:#ffffff;line-height:1.35;">
                {safe_title}
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px 32px;">
              <div style="margin-bottom:14px;">
                <span style="display:inline-block;background:#ebf3fa;color:#285077;padding:4px 12px;border-radius:999px;font-size:11px;font-weight:700;letter-spacing:0.04em;">
                  {safe_badge}
                </span>
              </div>
              <div style="font-size:14px;line-height:1.65;color:#334155;">
                {raw_body}
              </div>
              {highlight_html}
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;font-size:12.5px;border:1px solid #e5ecf3;border-radius:8px;margin-top:18px;">
                <tr>
                  <td style="padding:9px 14px;color:#64748b;font-weight:600;border-bottom:1px solid #f1f5f9;width:38%;">Người nhận</td>
                  <td style="padding:9px 14px;color:#1e293b;font-weight:600;border-bottom:1px solid #f1f5f9;">{safe_name}</td>
                </tr>
                <tr>
                  <td style="padding:9px 14px;color:#64748b;font-weight:600;border-bottom:1px solid #f1f5f9;">Thời gian gửi</td>
                  <td style="padding:9px 14px;color:#1e293b;border-bottom:1px solid #f1f5f9;">{now_str}</td>
                </tr>
                <tr>
                  <td style="padding:9px 14px;color:#64748b;font-weight:600;">Mã tham chiếu</td>
                  <td style="padding:9px 14px;color:#3b6790;font-family:monospace;font-weight:700;">{safe_ref}</td>
                </tr>
              </table>
              {cta_html}
            </td>
          </tr>
          <tr>
            <td style="background-color:#f8fafc;border-top:1px solid #e5ecf3;padding:18px 32px;text-align:center;">
              <p style="margin:0 0 6px;color:#64748b;font-size:11.5px;line-height:1.5;">
                DaiNam Tech ERP &bull; Tầng 6, Tòa nhà Sông Đà, Nam Từ Liêm, Hà Nội &bull; Hotline 1900 636 828
              </p>
              <p style="margin:0;color:#94a3b8;font-size:11px;">
                Tuân thủ Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 &amp; NĐ 91/2020/NĐ-CP &bull;
                <a href="{unsub_link}" style="color:#3b6790;text-decoration:underline;">Quản lý quyền riêng tư / Hủy đăng ký</a>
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
    highlight=None,
    ref_code='',
    now_utc=None,
):
    """Định dạng tin nhắn Telegram Bot API (parse_mode=HTML) sắc nét chuẩn DaiNam Tech ERP."""
    safe_title = html.escape(str(subject or 'Thông báo từ DaiNam Tech ERP'))
    safe_body = html.escape(str(body_text or '').replace('\\n', '\n').strip())
    safe_name = html.escape(str(recipient_name or 'Quý khách'))
    safe_ref = html.escape(str(ref_code or campaign_code or 'DN-ERP'))
    now_str = _vn_now_str(now_utc)

    meta_lines = [
        f'• Khách hàng: <b>{safe_name}</b>',
        f'• Thời gian: <code>{now_str}</code>',
        f'• Mã tham chiếu: <code>{safe_ref}</code>',
    ]
    if isinstance(highlight, dict) and highlight.get('value'):
        hl_label = html.escape(str(highlight.get('label') or 'Giá trị'))
        hl_val = html.escape(str(highlight.get('value') or ''))
        meta_lines.insert(1, f'• {hl_label}: <code>{hl_val}</code>')

    quote_block = '\n'.join(meta_lines)
    return (
        f'<b>{safe_title}</b>\n\n'
        f'{safe_body}\n\n'
        f'<blockquote>{quote_block}</blockquote>\n'
        f'<i>DaiNam Tech ERP • Trung tâm Marketing &amp; CSKH Đa kênh</i>'
    )


def build_discord_embed(
    subject,
    body_text,
    recipient_name='Quý khách',
    campaign_code='',
    event_kind='campaign',
    highlight=None,
    ref_code='',
    now_utc=None,
):
    """Định dạng Discord Rich Embed (hoặc Slack Block Kit) chuẩn DaiNam Tech ERP."""
    color_map = {
        'campaign': 0x3B6790,   # Calm Nordic Steel Blue
        'order': 0x2D8A7E,      # Calm Teal
        'alert': 0xC98A2E,      # Warm Amber
        'critical': 0xC04848,   # Muted Crimson
    }
    author_map = {
        'campaign': 'DAINAM TECH ERP • CHIẾN DỊCH MARKETING',
        'order': 'DAINAM TECH ERP • XÁC NHẬN ĐƠN HÀNG',
        'alert': 'DAINAM TECH ERP • CẢNH BÁO VẬN HÀNH',
        'critical': 'DAINAM TECH ERP • CẢNH BÁO KHẨN CẤP',
    }
    clean_desc = str(body_text or '').replace('\\n', '\n').strip()[:3500]
    now_str = _vn_now_str(now_utc)
    iso_ts = (now_utc or datetime.utcnow()).strftime('%Y-%m-%dT%H:%M:%SZ')

    fields = [
        {'name': 'Đối tượng nhận', 'value': str(recipient_name or 'Khách hàng'), 'inline': True},
        {'name': 'Mã tham chiếu', 'value': f'`{ref_code or campaign_code or "DN-ERP"}`', 'inline': True},
        {'name': 'Thời gian (VN)', 'value': f'`{now_str}`', 'inline': True},
    ]
    if isinstance(highlight, dict) and highlight.get('value'):
        fields.insert(1, {
            'name': str(highlight.get('label') or 'Thông tin nổi bật'),
            'value': f'**{highlight.get("value")}**',
            'inline': True,
        })

    return {
        'username': 'DaiNam Tech ERP Gateway',
        'embeds': [{
            'author': {'name': author_map.get(event_kind, author_map['campaign'])},
            'title': str(subject or 'Thông báo từ DaiNam Tech ERP')[:250],
            'description': clean_desc,
            'color': color_map.get(event_kind, 0x3B6790),
            'fields': fields,
            'footer': {'text': 'DaiNam Tech ERP • Học phần Hội nhập & Quản trị Phần mềm Doanh nghiệp'},
            'timestamp': iso_ts,
        }],
    }


def build_slack_payload(subject, body_text, recipient_name='Quý khách', ref_code='', now_utc=None):
    """Định dạng Slack Incoming Webhook Block Kit gọn sạch."""
    now_str = _vn_now_str(now_utc)
    return {
        'text': f'{subject} — {body_text[:180]}',
        'blocks': [
            {'type': 'header', 'text': {'type': 'plain_text', 'text': str(subject or 'DaiNam Tech ERP')[:150]}},
            {'type': 'section', 'text': {'type': 'mrkdwn', 'text': str(body_text or '')[:2500]}},
            {
                'type': 'context',
                'elements': [
                    {'type': 'mrkdwn', 'text': f'*Người nhận:* {recipient_name} | *Mã:* `{ref_code or "DN-ERP"}` | *Giờ VN:* {now_str}'},
                ],
            },
        ],
    }


def build_webpush_payload(subject, body_text, notification_id='', url='http://localhost:3000/account.html', event_code='MARKETING'):
    """Định dạng Web Push chuẩn W3C Push API (giới hạn ký tự chuẩn OS Action Center)."""
    title = str(subject or 'DaiNam Tech ERP').strip()
    if len(title) > 45:
        title = title[:42] + '...'
    body = ' '.join(str(body_text or '').replace('\\n', ' ').split())
    if len(body) > 110:
        body = body[:107] + '...'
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
    """Chuẩn hóa SĐT VN (84xxx) và dựng payload Zalo Business OpenAPI v2."""
    digits = ''.join(ch for ch in str(phone_e164 or '') if ch.isdigit())
    if digits.startswith('0'):
        digits = '84' + digits[1:]
    elif digits and not digits.startswith('84'):
        digits = '84' + digits

    if len(digits) < 11 or len(digits) > 12:
        return None, '[-230]: Số điện thoại không đúng chuẩn Việt Nam (84xxxxxxxxx) hoặc chưa kích hoạt Zalo.'

    ctx = context_vars or {}
    template_data = {}
    if schema_json:
        try:
            schema = json.loads(schema_json) if isinstance(schema_json, str) else dict(schema_json)
            if isinstance(schema, dict):
                for key in schema.keys():
                    template_data[key] = str(ctx.get(key) or ctx.get('name') or 'Quý khách')[:100]
        except Exception:
            pass
    if not template_data:
        template_data = {'customer_name': str(ctx.get('name') or 'Quý khách')[:100]}

    return {
        'phone': digits,
        'template_id': str(template_id or 'ZNS_DAINAM_001'),
        'template_data': template_data,
        'tracking_id': str(tracking_id or '')[:48],
    }, ''
