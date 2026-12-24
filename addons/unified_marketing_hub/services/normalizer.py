# -*- coding: utf-8 -*-
"""Chuẩn hóa dữ liệu liên hệ (E.164, Email), khử trùng đa nguồn và phân tích bảng mã SMS GSM-7 / UCS-2."""
import hashlib
import math
import re

INVISIBLE_CHARS_RE = re.compile(r'[\u200b\u200c\u200d\ufeff\r\t]')
EMAIL_RE = re.compile(r'^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,24}$')
E164_RE = re.compile(r'^\+[1-9]\d{8,14}$')

# GSM 03.38 7-bit basic character set + extended set (2 septets each)
GSM7_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM7_EXTENDED = set("^{}\\[~]|€\f")

SMART_CHAR_MAP = {
    '\u201c': '"',  # “
    '\u201d': '"',  # ”
    '\u2018': "'",  # ‘
    '\u2019': "'",  # ’
    '\u2013': '-',  # –
    '\u2014': '-',  # —
    '\u2026': '...',  # …
    '\u00a0': ' ',  # NBSP
    '\u200b': '',   # Zero-width space
    '\ufeff': '',   # BOM
}


def normalize_email(raw_email):
    """Chuẩn hóa Email về chữ thường, loại bỏ khoảng trắng ẩn và kiểm tra định dạng."""
    if not raw_email:
        return ''
    cleaned = INVISIBLE_CHARS_RE.sub('', str(raw_email)).strip().lower()
    if not EMAIL_RE.match(cleaned):
        return ''
    return cleaned


def normalize_phone_e164(raw_phone, default_country='84'):
    """Chuẩn hóa SĐT Việt Nam & quốc tế về chuẩn E.164 (+84901234567)."""
    if not raw_phone:
        return ''
    text = INVISIBLE_CHARS_RE.sub('', str(raw_phone)).strip()
    if not text:
        return ''
    has_plus = text.startswith('+')
    digits = re.sub(r'\D', '', text)
    if not digits:
        return ''
    if digits.startswith('00') and len(digits) > 4:
        digits = digits[2:]
        has_plus = True
    if has_plus:
        candidate = '+' + digits
    elif digits.startswith(default_country) and len(digits) >= 10:
        candidate = '+' + digits
    elif digits.startswith('0') and len(digits) >= 9:
        candidate = '+' + default_country + digits[1:]
    elif len(digits) == 9 and default_country == '84':
        candidate = '+' + default_country + digits
    else:
        candidate = '+' + digits
    return candidate if E164_RE.match(candidate) else ''


def normalize_address(channel_type, raw_value):
    """Chuẩn hóa địa chỉ đích tùy theo kênh phát hành."""
    if not raw_value:
        return ''
    if channel_type == 'email':
        return normalize_email(raw_value)
    if channel_type in ('sms', 'zalo_zns'):
        return normalize_phone_e164(raw_value)
    return INVISIBLE_CHARS_RE.sub('', str(raw_value)).strip().lower()


def build_dedup_key(scope_key, channel_type, normalized_address):
    """Tạo khóa khử trùng SHA-256 duy nhất theo (scope, channel_type, normalized_address)."""
    payload = f'{scope_key or ""}|{channel_type or ""}|{(normalized_address or "").strip().lower()}'
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def normalize_sms_smart_chars(text):
    """Chuyển đổi ký tự thông minh copy từ Word (ngoặc cong, gạch dài, NBSP) sang ASCII GSM-7."""
    if not text:
        return ''
    out = str(text)
    for src, dst in SMART_CHAR_MAP.items():
        out = out.replace(src, dst)
    return out


def analyze_sms_segments(text, unit_cost=550.0):
    """
    Phân tích bảng mã SMS (GSM-7 vs Unicode UCS-2), số segment và chi phí ước tính.
    - GSM-7: 160 ký tự cho 1 tin, 153 ký tự/tin nếu đa segment.
    - UCS-2 (có dấu tiếng Việt hoặc ngoặc cong/emoji): 70 ký tự cho 1 tin, 67 ký tự/tin nếu đa segment.
    """
    raw = str(text or '')
    if not raw:
        return {
            'encoding': 'GSM-7',
            'char_count': 0,
            'segment_count': 0,
            'chars_per_segment': 160,
            'has_smart_chars': False,
            'non_gsm_samples': [],
            'estimated_cost': 0.0,
            'warnings': [],
        }

    has_smart = any(ch in raw for ch in SMART_CHAR_MAP)
    non_gsm = []
    septets = 0
    is_ucs2 = False

    for ch in raw:
        if ch in GSM7_BASIC:
            septets += 1
        elif ch in GSM7_EXTENDED:
            septets += 2
        else:
            is_ucs2 = True
            if ch not in non_gsm and len(non_gsm) < 8:
                non_gsm.append(ch)

    if is_ucs2:
        encoding = 'UCS-2'
        length = len(raw)
        if length <= 70:
            segments = 1
            per_seg = 70
        else:
            per_seg = 67
            segments = math.ceil(length / per_seg)
    else:
        encoding = 'GSM-7'
        length = septets
        if length <= 160:
            segments = 1
            per_seg = 160
        else:
            per_seg = 153
            segments = math.ceil(length / per_seg)

    warnings = []
    if has_smart:
        warnings.append('Phát hiện ký tự đặc biệt từ Word (ngoặc cong/gạch dài) làm nhảy sang bảng mã Unicode UCS-2.')
    if is_ucs2:
        warnings.append(
            f'Tin nhắn dùng bảng mã Unicode UCS-2 (giới hạn 70 ký tự/tin thay vì 160). '
            f'Tổng {segments} segment/khách (~{segments * (unit_cost or 0):,.0f} ₫/khách).'
        )
    if segments > 3:
        warnings.append(f'Tin nhắn quá dài ({segments} segment) — chi phí cao và dễ bị cắt ghép trên máy cũ.')

    return {
        'encoding': encoding,
        'char_count': length,
        'segment_count': segments,
        'chars_per_segment': per_seg,
        'has_smart_chars': has_smart,
        'non_gsm_samples': non_gsm,
        'estimated_cost': round(segments * float(unit_cost or 0.0), 2),
        'warnings': warnings,
    }
