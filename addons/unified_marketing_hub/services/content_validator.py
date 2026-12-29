# -*- coding: utf-8 -*-
"""Kiểm tra biên nội dung Email/SMS/ZNS/Social, fallback biến cá nhân hóa và chống XSS/SSRF."""
import html
import ipaddress
import json
import re
import socket
import urllib.request
from urllib.parse import urlparse

SAFE_URL_SCHEMES = ('http', 'https')


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_SAFE_OPENER = urllib.request.build_opener(_NoRedirectHandler)


def safe_urlopen(req, timeout=15, allow_local_dev=False):
    """Mở HTTP request có chặn SSRF trên URL đích và không tự động follow 3xx redirect tới IP nội bộ."""
    url = req.full_url if hasattr(req, 'full_url') else str(req)
    if not is_safe_public_url(url, allow_local_dev=allow_local_dev):
        raise ValueError('URL bị chặn bởi lớp bảo vệ SSRF.')
    return _SAFE_OPENER.open(req, timeout=timeout)


def sanitize_redirect_url(url, default_url='http://localhost:3000/products.html'):
    """Kiểm tra an toàn Open Redirect: chỉ cho phép http/https hợp lệ, cấm javascript:/data:/protocol-relative."""
    raw = str(url or '').strip()
    if not raw or raw.startswith('//'):
        return default_url
    try:
        parsed = urlparse(raw)
    except Exception:
        return default_url
    if parsed.scheme.lower() not in SAFE_URL_SCHEMES or not parsed.netloc:
        return default_url
    return raw

PLACEHOLDER_RE = re.compile(
    r'\{\{\s*([a-zA-Z0-9_]+)(?:\s*\|\s*default\s*:\s*["\']([^"\']*)["\'])?\s*\}\}'
)
ENCODED_PLACEHOLDER_RE = re.compile(
    r'(?:\{\{|%7B%7B)(?:%20|\s)*([a-zA-Z0-9_]+)'
    r'(?:(?:%20|\s)*(?:\||%7C)(?:%20|\s)*default(?:%20|\s)*:(?:%20|\s)*(?:"|%22|\'|%27)([^"\'%]*)(?:"|%22|\'|%27))?'
    r'(?:%20|\s)*(?:\}\}|%7D%7D)',
    re.IGNORECASE,
)
SCRIPT_TAG_RE = re.compile(r'<\s*script[^>]*>.*?<\s*/\s*script\s*>', re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r'<[^>]+>')
ANCHOR_HREF_RE = re.compile(r'(<a\b[^>]*?\bhref\s*=\s*)(["\'])([^"\']*)\2', re.IGNORECASE)


def normalize_encoded_placeholders(text):
    """Giải mã an toàn các thẻ {{ ... }} bị Odoo html_sanitize mã hóa thành {{%20var%20}} hoặc %7B%7B...%7D%7D."""
    if not text:
        return ''

    def _decode(match):
        key = match.group(1)
        default_val = match.group(2)
        if default_val is not None:
            return f'{{{{ {key} | default:"{default_val}" }}}}'
        return f'{{{{ {key} }}}}'

    return ENCODED_PLACEHOLDER_RE.sub(_decode, str(text))

KNOWN_TEMPLATE_VARS = {
    'name',
    'first_name',
    'customer_name',
    'company_name',
    'product_name',
    'campaign_name',
    'utm_campaign',
    'card_url',
    'unsubscribe_url',
}

DEFAULT_FALLBACKS = {
    'name': 'Anh/Chị',
    'first_name': 'Anh/Chị',
    'customer_name': 'Quý khách',
    'company_name': 'Quý Doanh nghiệp',
    'product_name': 'Giải pháp DaiNam ERP',
    'campaign_name': 'DaiNam Tech ERP',
    'utm_campaign': 'dainam_campaign',
    'unsubscribe_url': '#',
    'card_url': '#',
}


def find_invalid_template_vars(template_str):
    """Phát hiện các biến {{ ... }} bị gõ sai tên (không thuộc danh sách biến hệ thống hỗ trợ)."""
    if not template_str:
        return []
    normalized = normalize_encoded_placeholders(template_str)
    found = set()
    for match in PLACEHOLDER_RE.finditer(normalized):
        key = match.group(1)
        if key not in KNOWN_TEMPLATE_VARS:
            found.add(key)
    return sorted(found)


def find_broken_links_in_html(html_body):
    """Phát hiện liên kết rỗng (#), javascript:, hoặc thiếu http/https trong Email HTML."""
    issues = []
    normalized = normalize_encoded_placeholders(html_body or '')
    for match in ANCHOR_HREF_RE.finditer(normalized):
        href = (match.group(3) or '').strip()
        if not href or href == '#':
            issues.append('Phát hiện liên kết rỗng (href="#") — khách hàng bấm vào sẽ không mở được trang đích.')
        elif href.lower().startswith('javascript:'):
            issues.append('Phát hiện liên kết javascript: không an toàn trong Email.')
        elif '{{' not in href and not href.startswith(('http://', 'https://', '/', 'mailto:', 'tel:')):
            issues.append(f'Liên kết "{href[:40]}" thiếu giao thức https:// hoặc http://.')
    return list(dict.fromkeys(issues))


def rewrite_html_links_for_tracking(env, campaign, html_body, access_token=''):
    """
    Tự động bọc mọi liên kết http(s) trong Email HTML qua `mkt.link.tracker` (/mkt/r/<short_code>?tk=<token>)
    để đo CTR thật, lọc Bot, gắn UTM doanh thu và bật Fallback chống 404 khi chiến dịch kết thúc.
    Bỏ qua link Hủy đăng ký (/mkt/preferences/), pixel (/mkt/px/), thẻ (/mkt/card/) và link đã bọc (/mkt/r/).
    """
    if not html_body or not campaign:
        return html_body
    base_url = env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
    Link = env['mkt.link.tracker'].sudo()

    def _replace_href(match):
        prefix, quote, href = match.group(1), match.group(2), (match.group(3) or '').strip()
        low = href.lower()
        if not low.startswith(('http://', 'https://')):
            return match.group(0)
        if any(skip in low for skip in ('/mkt/preferences/', '/mkt/px/', '/mkt/r/', '/mkt/card/')):
            return match.group(0)
        link = Link.search([('campaign_id', '=', campaign.id), ('target_url', '=', href)], limit=1)
        if not link:
            link = Link.create({
                'name': f'Auto-Track: {href[:60]}',
                'campaign_id': campaign.id,
                'target_url': href,
                'fallback_url': campaign.fallback_url or '',
                'utm_source': campaign.utm_source or 'dainam_mkt_hub',
                'utm_medium': 'email',
                'utm_campaign': campaign.utm_campaign,
            })
        tk_q = f'?tk={access_token}' if access_token else ''
        tracked = f'{base_url}/mkt/r/{link.short_code}{tk_q}'
        return f'{prefix}{quote}{tracked}{quote}'

    return ANCHOR_HREF_RE.sub(_replace_href, str(html_body))

SOCIAL_LIMITS = {
    'facebook': {'max_chars': 63206, 'require_media': False},
    'instagram': {'max_chars': 2200, 'require_media': True},
    'linkedin': {'max_chars': 3000, 'require_media': False},
    'x': {'max_chars': 280, 'require_media': False},
    'youtube': {'max_chars': 5000, 'require_media': True},
    'zalo_oa': {'max_chars': 2000, 'require_media': False},
}


def sanitize_plain_text(text):
    """Loại bỏ script và thẻ HTML để đảm bảo an toàn cho SMS, tiêu đề và Marketing Card."""
    if text is None or text is False:
        return ''
    s = SCRIPT_TAG_RE.sub('', str(text))
    s = HTML_TAG_RE.sub('', s)
    s = html.unescape(s)
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', s)
    return ' '.join(s.split())


def render_safe_template(template_str, context_dict=None, is_html=False):
    """
    Thay thế biến cá nhân hóa {{ var }} hoặc {{ var | default:"Anh/Chị" }}.
    - Không bao giờ in ra 'None', 'False' hay 'null'.
    - Khi is_html=True: tự động escape toàn bộ giá trị người dùng để chặn XSS.
    """
    if not template_str:
        return ''
    ctx = context_dict or {}

    def _replace(match):
        key = match.group(1)
        inline_default = match.group(2)
        raw_val = ctx.get(key)
        if raw_val is None or raw_val is False or str(raw_val).strip() == '' or str(raw_val).strip().lower() == 'none':
            val = inline_default if inline_default is not None else DEFAULT_FALLBACKS.get(key, '')
        else:
            val = str(raw_val).strip()
        if is_html:
            # URL keys được escape attribute-safe, còn nội dung văn bản escape đầy đủ
            return html.escape(val, quote=True)
        return sanitize_plain_text(val)

    normalized = normalize_encoded_placeholders(template_str)
    rendered = PLACEHOLDER_RE.sub(_replace, normalized)
    return rendered


def check_email_html(html_body):
    """Kiểm tra dung lượng HTML (ngưỡng 102KB chống Gmail clipping), liên kết hủy đăng ký và lỗi biến."""
    body = str(html_body or '')
    size_kb = round(len(body.encode('utf-8')) / 1024.0, 2)
    warnings = []
    if size_kb > 102.0:
        warnings.append(
            f'Email nặng {size_kb:.1f} KB (>102 KB) — Gmail sẽ cắt ngang nội dung và có thể làm mất liên kết Hủy đăng ký.'
        )
    if 'unsubscribe' not in body.lower() and 'hủy đăng ký' not in body.lower() and 'từ chối' not in body.lower():
        warnings.append('Chưa có liên kết Hủy đăng ký (Unsubscribe) — hệ thống sẽ tự động bổ sung chân trang tuân thủ NĐ 91/2020.')
    if 'None' in body or 'False' in body:
        warnings.append('Phát hiện chuỗi "None"/"False" trong mẫu Email — hãy kiểm tra biến cá nhân hóa có giá trị fallback.')
    if '<script' in body.lower():
        warnings.append('Phát hiện thẻ <script> trong Email HTML — sẽ bị chặn bởi bộ lọc bảo mật email.')
    bad_vars = find_invalid_template_vars(body)
    if bad_vars:
        warnings.append(f'Phát hiện biến cá nhân hóa không tồn tại: {", ".join("{{ " + v + " }}" for v in bad_vars)}.')
    warnings.extend(find_broken_links_in_html(body))
    return {
        'size_kb': size_kb,
        'clipping_risk': size_kb > 102.0,
        'warnings': warnings,
    }


def validate_zns_template(template_id, is_approved, schema_json, params=None):
    """Kiểm tra trạng thái duyệt Template Zalo ZNS và khớp schema tham số trước khi enqueue."""
    errors = []
    if not template_id:
        errors.append('Thiếu mã Template Zalo ZNS.')
    if not is_approved:
        errors.append(f'Template Zalo ZNS "{template_id or "N/A"}" chưa ở trạng thái Đã duyệt.')
    schema = {}
    if schema_json:
        try:
            schema = json.loads(schema_json) if isinstance(schema_json, str) else dict(schema_json)
        except Exception:
            errors.append('Schema tham số ZNS không phải JSON hợp lệ.')
            return errors
    if isinstance(schema, dict) and params is not None:
        for req_key, expected_type in schema.items():
            val = params.get(req_key)
            if val is None or val == '':
                errors.append(f'Thiếu tham số bắt buộc ZNS: "{req_key}".')
            elif expected_type == 'number' and not str(val).replace('.', '', 1).isdigit():
                errors.append(f'Tham số ZNS "{req_key}" phải là dạng số.')
    return errors


def preflight_social_post(channel_type, text, media_count=0, media_size_mb=0.0):
    """Pre-flight check thông số bài đăng theo từng mạng xã hội để giảm Partial Failure."""
    warnings = []
    errors = []
    spec = SOCIAL_LIMITS.get(channel_type, {'max_chars': 5000, 'require_media': False})
    content = str(text or '').strip()
    if not content:
        errors.append('Nội dung bài đăng không được để trống.')
    if len(content) > spec['max_chars']:
        errors.append(f'Kênh {channel_type} giới hạn tối đa {spec["max_chars"]} ký tự (hiện có {len(content)}).')
    if spec['require_media'] and int(media_count or 0) < 1:
        errors.append(f'Kênh {channel_type} bắt buộc phải có ít nhất 1 ảnh hoặc video đính kèm.')
    if float(media_size_mb or 0.0) > 50.0:
        warnings.append(f'Dung lượng media ({media_size_mb:.1f} MB) lớn — có thể gây timeout khi tải lên {channel_type}.')
    return {'ok': not errors, 'errors': errors, 'warnings': warnings}


def is_safe_public_url(url, allow_local_dev=False):
    """Chặn SSRF đối với webhook / URL ngoài (cấm 127.0.0.1, metadata IP 169.254.169.254, mạng nội bộ)."""
    if not url:
        return False
    try:
        parsed = urlparse(str(url).strip())
    except Exception:
        return False
    if parsed.scheme not in ('http', 'https'):
        return False
    host = (parsed.hostname or '').strip().lower()
    if not host:
        return False
    if allow_local_dev and host in ('localhost', '127.0.0.1'):
        return True
    if host in ('localhost', 'metadata.google.internal') or host.endswith('.local'):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified)
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
            if not infos:
                return False
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
                    return False
        except Exception:
            # Fail-closed mặc định; chỉ nới lỏng nếu đang dev local có cờ allow_local_dev
            return bool(allow_local_dev and '.' in host)
    return True
