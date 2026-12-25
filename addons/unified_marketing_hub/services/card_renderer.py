# -*- coding: utf-8 -*-
"""
Dynamic Marketing Card Renderer (Pure Pillow — miễn nhiễm SSRF).
Hỗ trợ đầy đủ font tiếng Việt (Noto Sans / DejaVu Sans), auto-fit chống tràn khung cho tên dài 40+ ký tự,
HTML/XSS sanitization, lọc emoji không có glyph tránh ô vuông, và tạo share_slug UUID+HMAC chống IDOR.
"""
import base64
import hashlib
import hmac
import io
import os
import secrets
import uuid
from PIL import Image, ImageDraw, ImageFont
from .content_validator import sanitize_plain_text

CARD_WIDTH = 1200
CARD_HEIGHT = 630

THEMES = {
    'nordic_slate': {
        'bg_top': (28, 43, 58),
        'bg_bottom': (59, 103, 144),
        'card_bg': (246, 248, 251),
        'accent': (45, 138, 126),
        'accent_soft': (235, 243, 250),
        'ink': (30, 41, 59),
        'ink_muted': (100, 116, 139),
        'cta_bg': (59, 103, 144),
        'cta_fg': (255, 255, 255),
    },
    'executive_navy': {
        'bg_top': (15, 23, 42),
        'bg_bottom': (33, 53, 71),
        'card_bg': (255, 255, 255),
        'accent': (59, 103, 144),
        'accent_soft': (235, 243, 250),
        'ink': (15, 23, 42),
        'ink_muted': (71, 85, 105),
        'cta_bg': (33, 53, 71),
        'cta_fg': (255, 255, 255),
    },
    'emerald_vip': {
        'bg_top': (20, 62, 57),
        'bg_bottom': (45, 138, 126),
        'card_bg': (249, 252, 251),
        'accent': (31, 107, 78),
        'accent_soft': (233, 245, 239),
        'ink': (20, 45, 38),
        'ink_muted': (74, 107, 98),
        'cta_bg': (31, 107, 78),
        'cta_fg': (255, 255, 255),
    },
    'event_spotlight': {
        'bg_top': (45, 42, 74),
        'bg_bottom': (75, 96, 135),
        'card_bg': (255, 255, 255),
        'accent': (193, 127, 46),
        'accent_soft': (254, 246, 230),
        'ink': (30, 41, 59),
        'ink_muted': (100, 116, 139),
        'cta_bg': (193, 127, 46),
        'cta_fg': (255, 255, 255),
    },
}

FONT_CANDIDATES_REGULAR = [
    '/usr/share/fonts/noto/NotoSans-Regular.ttf',
    '/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf',
    '/usr/share/fonts/TTF/DejaVuSans.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    '/usr/share/fonts/liberation/LiberationSans-Regular.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
    'C:/Windows/Fonts/segoeui.ttf',
    'C:/Windows/Fonts/arial.ttf',
]

FONT_CANDIDATES_BOLD = [
    '/usr/share/fonts/noto/NotoSans-Bold.ttf',
    '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf',
    '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/liberation/LiberationSans-Bold.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
    'C:/Windows/Fonts/segoeuib.ttf',
    'C:/Windows/Fonts/arialbd.ttf',
]


def _find_font_path(bold=False):
    candidates = FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES_REGULAR
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def _load_font(size, bold=False):
    path = _find_font_path(bold=bold)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def sanitize_card_text(text, max_len=140):
    """
    Làm sạch XSS/HTML và loại bỏ emoji astral (codepoint > U+FFFF) không có glyph trong NotoSans
    để tránh ô vuông (□), đồng thời giữ nguyên 100% chữ tiếng Việt có dấu (Đ/đ, Ă, Ơ, Ư...).
    """
    cleaned = sanitize_plain_text(text)
    safe_chars = []
    for ch in cleaned:
        cp = ord(ch)
        # Giữ ASCII, Latin-1, Latin Extended-A/B, Latin Extended Additional (tiếng Việt U+1E00..U+1EFF),
        # dấu câu chung và ký hiệu tiền tệ ₫ (U+20AB)
        if cp <= 0x20FF or (0x2100 <= cp <= 0x21FF):
            safe_chars.append(ch)
    result = ' '.join(''.join(safe_chars).split())
    if len(result) > max_len:
        result = result[:max_len - 1].rstrip() + '…'
    return result


def generate_signed_slug(secret_key=None):
    """Tạo UUID + HMAC slug không thể đoán được (chống IDOR)."""
    raw_id = uuid.uuid4().hex[:16]
    key = (secret_key or secrets.token_hex(16)).encode('utf-8')
    sig = hmac.new(key, raw_id.encode('utf-8'), hashlib.sha256).hexdigest()[:10]
    return f'{raw_id}-{sig}'


def _wrap_and_fit(draw, text, max_width, start_size, min_size, max_lines, bold=True):
    """Tự động co cỡ chữ và ngắt dòng sao cho văn bản (kể cả tên 40+ ký tự) vừa khít khung."""
    if not text:
        return _load_font(start_size, bold=bold), []

    for size in range(start_size, min_size - 1, -2):
        font = _load_font(size, bold=bold)
        words = text.split()
        lines = []
        current = ''
        fits = True

        for word in words:
            trial = f'{current} {word}'.strip()
            bbox = draw.textbbox((0, 0), trial, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current = trial
            else:
                if current:
                    lines.append(current)
                # Kiểm tra từ đơn lẻ quá dài
                wbbox = draw.textbbox((0, 0), word, font=font)
                if (wbbox[2] - wbbox[0]) > max_width:
                    fits = False
                    break
                current = word
        if current:
            lines.append(current)

        if fits and len(lines) <= max_lines:
            return font, lines

    # Fallback ở cỡ nhỏ nhất: cắt gọn có dấu …
    font = _load_font(min_size, bold=bold)
    words = text.split()
    lines = []
    current = ''
    for word in words:
        trial = f'{current} {word}'.strip()
        bbox = draw.textbbox((0, 0), trial, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
        if len(lines) >= max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    elif len(lines) == max_lines and current:
        last = lines[-1]
        while last and (draw.textbbox((0, 0), last + '…', font=font)[2]) > max_width:
            last = last[:-1]
        lines[-1] = last.rstrip() + '…'
    return font, lines[:max_lines]


def render_marketing_card_png(
    header,
    recipient_name,
    subheader='',
    badge_text='DAINAM TECH ERP • VIP INVITATION',
    cta_label='Khám phá ngay',
    campaign_code='MKT-2026',
    theme_key='nordic_slate',
    footer_note='DaiNam Tech ERP — Unified Marketing Hub',
):
    """Render ảnh PNG 1200x630 chuẩn OpenGraph và trả về bytes PNG."""
    theme = THEMES.get(theme_key, THEMES['nordic_slate'])
    img = Image.new('RGB', (CARD_WIDTH, CARD_HEIGHT), theme['bg_top'])
    draw = ImageDraw.Draw(img)

    # 1. Nền gradient dọc mượt
    r1, g1, b1 = theme['bg_top']
    r2, g2, b2 = theme['bg_bottom']
    for y in range(CARD_HEIGHT):
        t = y / float(CARD_HEIGHT - 1)
        color = (
            int(r1 + (r2 - r1) * t),
            int(g1 + (g2 - g1) * t),
            int(b1 + (b2 - b1) * t),
        )
        draw.line([(0, y), (CARD_WIDTH, y)], fill=color)

    # 2. Họa tiết vòng tròn trang trí góc phải
    draw.ellipse([900, -140, 1340, 300], outline=(255, 255, 255), width=2)
    draw.ellipse([960, -80, 1280, 240], outline=theme['accent'], width=3)
    draw.ellipse([-120, 420, 220, 760], outline=theme['accent'], width=2)

    # 3. Tấm thẻ sáng trung tâm (bo góc)
    margin_x, margin_y = 56, 48
    card_box = [margin_x, margin_y, CARD_WIDTH - margin_x, CARD_HEIGHT - margin_y]
    draw.rounded_rectangle(card_box, radius=24, fill=theme['card_bg'])

    # Dải accent bên trái thẻ
    draw.rounded_rectangle(
        [margin_x, margin_y, margin_x + 14, CARD_HEIGHT - margin_y],
        radius=8,
        fill=theme['accent'],
    )

    content_x = margin_x + 56
    max_text_w = CARD_WIDTH - content_x - margin_x - 56

    # 4. Badge pill trên cùng
    badge = sanitize_card_text(badge_text or 'DAINAM TECH ERP', max_len=52).upper()
    badge_font = _load_font(18, bold=True)
    bb = draw.textbbox((0, 0), badge, font=badge_font)
    bw, bh = (bb[2] - bb[0]) + 32, (bb[3] - bb[1]) + 18
    draw.rounded_rectangle([content_x, margin_y + 36, content_x + bw, margin_y + 36 + bh], radius=16, fill=theme['accent_soft'])
    draw.text((content_x + 16, margin_y + 44), badge, fill=theme['accent'], font=badge_font)

    # Mã chiến dịch góc phải trên
    code_txt = sanitize_card_text(campaign_code or '', max_len=24)
    if code_txt:
        code_font = _load_font(17, bold=True)
        cb = draw.textbbox((0, 0), code_txt, font=code_font)
        draw.text((CARD_WIDTH - margin_x - 48 - (cb[2] - cb[0]), margin_y + 44), code_txt, fill=theme['ink_muted'], font=code_font)

    # 5. Tiêu đề chính (auto-fit)
    safe_header = sanitize_card_text(header or 'Ưu đãi đặc biệt từ DaiNam Tech ERP', max_len=110)
    h_font, h_lines = _wrap_and_fit(draw, safe_header, max_text_w, start_size=42, min_size=26, max_lines=2, bold=True)
    y_cursor = margin_y + 104
    for line in h_lines:
        draw.text((content_x, y_cursor), line, fill=theme['ink'], font=h_font)
        y_cursor += int(h_font.size * 1.28) if hasattr(h_font, 'size') else 44

    # 6. Khối cá nhân hóa Người nhận (auto-fit cho tên dài 40+ ký tự tiếng Việt)
    safe_recipient = sanitize_card_text(recipient_name or 'Quý khách hàng', max_len=80)
    rec_box_y = max(y_cursor + 18, margin_y + 225)
    rec_box_h = 112
    draw.rounded_rectangle(
        [content_x, rec_box_y, CARD_WIDTH - margin_x - 56, rec_box_y + rec_box_h],
        radius=16,
        fill=(255, 255, 255),
        outline=(211, 221, 232),
        width=2,
    )
    lbl_font = _load_font(16, bold=True)
    draw.text((content_x + 24, rec_box_y + 16), 'DÀNH RIÊNG CHO', fill=theme['accent'], font=lbl_font)
    r_font, r_lines = _wrap_and_fit(
        draw, safe_recipient, max_text_w - 48, start_size=32, min_size=19, max_lines=2, bold=True
    )
    ry = rec_box_y + 44
    for line in r_lines:
        draw.text((content_x + 24, ry), line, fill=theme['ink'], font=r_font)
        ry += int(r_font.size * 1.2) if hasattr(r_font, 'size') else 30

    # 7. Subheader mô tả
    safe_sub = sanitize_card_text(subheader or '', max_len=150)
    if safe_sub:
        s_font, s_lines = _wrap_and_fit(draw, safe_sub, max_text_w, start_size=21, min_size=16, max_lines=2, bold=False)
        sy = rec_box_y + rec_box_h + 20
        for line in s_lines:
            draw.text((content_x, sy), line, fill=theme['ink_muted'], font=s_font)
            sy += int(s_font.size * 1.32) if hasattr(s_font, 'size') else 26

    # 8. Thanh CTA + Footer phía dưới
    footer_y = CARD_HEIGHT - margin_y - 78
    cta_txt = sanitize_card_text(cta_label or 'Xem chi tiết', max_len=32)
    cta_font = _load_font(20, bold=True)
    ctb = draw.textbbox((0, 0), cta_txt, font=cta_font)
    cta_w = (ctb[2] - ctb[0]) + 48
    cta_h = 48
    draw.rounded_rectangle([content_x, footer_y, content_x + cta_w, footer_y + cta_h], radius=12, fill=theme['cta_bg'])
    draw.text((content_x + 24, footer_y + 12), cta_txt, fill=theme['cta_fg'], font=cta_font)

    foot_txt = sanitize_card_text(footer_note or '', max_len=64)
    foot_font = _load_font(16, bold=False)
    fb = draw.textbbox((0, 0), foot_txt, font=foot_font)
    draw.text((CARD_WIDTH - margin_x - 56 - (fb[2] - fb[0]), footer_y + 15), foot_txt, fill=theme['ink_muted'], font=foot_font)

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def render_marketing_card_b64(**kwargs):
    return base64.b64encode(render_marketing_card_png(**kwargs)).decode('ascii')
