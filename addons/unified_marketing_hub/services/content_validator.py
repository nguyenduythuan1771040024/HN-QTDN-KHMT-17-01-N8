# -*- coding: utf-8 -*-
"""Kiểm tra biên nội dung Email/SMS/ZNS/Social, fallback biến cá nhân hóa và chống XSS/SSRF."""
import html
import ipaddress
import json
import re
import socket
from urllib.parse import urlparse

PLACEHOLDER_RE = re.compile(
    r'\{\{\s*([a-zA-Z0-9_]+)(?:\s*\|\s*default\s*:\s*["\']([^"\']*)["\'])?\s*\}\}'
)
SCRIPT_TAG_RE = re.compile(r'<\s*script[^>]*>.*?<\s*/\s*script\s*>', re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r'<[^>]+>')

DEFAULT_FALLBACKS = {
    'name': 'Anh/Chị',
    'first_name': 'Anh/Chị',
    'customer_name': 'Quý khách',
    'company_name': 'Quý Doanh nghiệp',
    'product_name': 'Giải pháp DaiNam ERP',
    'unsubscribe_url': '#',
    'card_url': '#',
}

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

    rendered = PLACEHOLDER_RE.sub(_replace, str(template_str))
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
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast)
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    return False
        except Exception:
            # Khi chạy offline/DNS không phân giải được, vẫn chấp nhận domain hợp lệ miễn không phải IP nội bộ
            return '.' in host
    return True
