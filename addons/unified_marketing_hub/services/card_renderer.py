# -*- coding: utf-8 -*-
"""
Executive Visual Asset Renderers (Pure Pillow — miễn nhiễm SSRF, 2x Supersampling anti-aliased).
Gồm 2 engine chuyên biệt:
1. render_marketing_card_png: Thẻ Mời / Thẻ Đặc Quyền VIP Cá Nhân Hóa 1200x630 (Split Executive Layout).
2. render_fb_ad_banner_png: Banner Quảng cáo & Bài đăng Facebook B2B 1200x630 (KHÔNG bao giờ in "DÀNH RIÊNG CHO <headline>").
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
SUPERSAMPLE = 2

THEMES = {
    'nordic_slate': {
        'bg_top': (11, 20, 38),
        'bg_mid': (24, 48, 92),
        'bg_bottom': (15, 118, 110),
        'glow_a': (37, 99, 235),
        'glow_b': (20, 184, 166),
        'card_bg': (255, 255, 255),
        'panel_bg': (15, 23, 42),
        'panel_card': (26, 38, 62),
        'panel_border': (51, 71, 108),
        'accent': (15, 118, 110),
        'accent_bright': (45, 212, 191),
        'accent_soft': (236, 253, 245),
        'accent_soft_ink': (15, 118, 110),
        'ink': (15, 23, 42),
        'ink_muted': (71, 85, 105),
        'cta_bg': (30, 64, 175),
        'cta_fg': (255, 255, 255),
        'ad_cta_bg': (20, 184, 166),
        'ad_cta_fg': (7, 25, 34),
    },
    'executive_navy': {
        'bg_top': (10, 18, 36),
        'bg_mid': (30, 58, 138),
        'bg_bottom': (15, 118, 110),
        'glow_a': (59, 130, 246),
        'glow_b': (13, 148, 136),
        'card_bg': (255, 255, 255),
        'panel_bg': (11, 20, 38),
        'panel_card': (23, 37, 68),
        'panel_border': (59, 89, 152),
        'accent': (30, 64, 175),
        'accent_bright': (96, 165, 250),
        'accent_soft': (239, 246, 255),
        'accent_soft_ink': (30, 64, 175),
        'ink': (15, 23, 42),
        'ink_muted': (71, 85, 105),
        'cta_bg': (30, 64, 175),
        'cta_fg': (255, 255, 255),
        'ad_cta_bg': (45, 212, 191),
        'ad_cta_fg': (8, 28, 36),
    },
    'emerald_vip': {
        'bg_top': (10, 34, 34),
        'bg_mid': (15, 86, 78),
        'bg_bottom': (20, 62, 108),
        'glow_a': (16, 185, 129),
        'glow_b': (14, 165, 233),
        'card_bg': (252, 254, 253),
        'panel_bg': (10, 36, 36),
        'panel_card': (18, 56, 54),
        'panel_border': (45, 112, 104),
        'accent': (4, 120, 87),
        'accent_bright': (52, 211, 153),
        'accent_soft': (236, 253, 245),
        'accent_soft_ink': (4, 120, 87),
        'ink': (15, 35, 32),
        'ink_muted': (64, 92, 86),
        'cta_bg': (4, 120, 87),
        'cta_fg': (255, 255, 255),
        'ad_cta_bg': (52, 211, 153),
        'ad_cta_fg': (6, 32, 26),
    },
    'emerald_growth': {
        'bg_top': (10, 34, 34),
        'bg_mid': (15, 86, 78),
        'bg_bottom': (20, 62, 108),
        'glow_a': (16, 185, 129),
        'glow_b': (14, 165, 233),
        'card_bg': (252, 254, 253),
        'panel_bg': (10, 36, 36),
        'panel_card': (18, 56, 54),
        'panel_border': (45, 112, 104),
        'accent': (4, 120, 87),
        'accent_bright': (52, 211, 153),
        'accent_soft': (236, 253, 245),
        'accent_soft_ink': (4, 120, 87),
        'ink': (15, 35, 32),
        'ink_muted': (64, 92, 86),
        'cta_bg': (4, 120, 87),
        'cta_fg': (255, 255, 255),
        'ad_cta_bg': (52, 211, 153),
        'ad_cta_fg': (6, 32, 26),
    },
    'event_spotlight': {
        'bg_top': (19, 18, 46),
        'bg_mid': (49, 46, 129),
        'bg_bottom': (30, 64, 175),
        'glow_a': (99, 102, 241),
        'glow_b': (245, 158, 11),
        'card_bg': (255, 255, 255),
        'panel_bg': (21, 20, 50),
        'panel_card': (36, 35, 82),
        'panel_border': (82, 80, 148),
        'accent': (180, 83, 9),
        'accent_bright': (251, 191, 36),
        'accent_soft': (255, 251, 235),
        'accent_soft_ink': (180, 83, 9),
        'ink': (15, 23, 42),
        'ink_muted': (71, 85, 105),
        'cta_bg': (30, 58, 138),
        'cta_fg': (255, 255, 255),
        'ad_cta_bg': (251, 191, 36),
        'ad_cta_fg': (28, 22, 10),
    },
    'product_spotlight': {
        'bg_top': (19, 18, 46),
        'bg_mid': (49, 46, 129),
        'bg_bottom': (30, 64, 175),
        'glow_a': (99, 102, 241),
        'glow_b': (45, 212, 191),
        'card_bg': (255, 255, 255),
        'panel_bg': (17, 24, 52),
        'panel_card': (31, 42, 86),
        'panel_border': (79, 98, 162),
        'accent': (67, 56, 202),
        'accent_bright': (129, 140, 248),
        'accent_soft': (238, 242, 255),
        'accent_soft_ink': (67, 56, 202),
        'ink': (15, 23, 42),
        'ink_muted': (71, 85, 105),
        'cta_bg': (67, 56, 202),
        'cta_fg': (255, 255, 255),
        'ad_cta_bg': (45, 212, 191),
        'ad_cta_fg': (8, 24, 34),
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
            return ImageFont.truetype(path, size=int(size))
        except Exception:
            pass
    return ImageFont.load_default()


def sanitize_card_text(text, max_len=140):
    """
    Làm sạch XSS/HTML và loại bỏ emoji astral (codepoint > U+FFFF) tránh ô vuông (□),
    giữ nguyên 100% tiếng Việt có dấu, mũi tên (→), dấu tick (✓) và ký hiệu tiền tệ (₫).
    """
    cleaned = sanitize_plain_text(text)
    safe_chars = []
    for ch in cleaned:
        cp = ord(ch)
        if cp <= 0x20FF or (0x2100 <= cp <= 0x21FF) or (0x2713 <= cp <= 0x2716) or cp == 0x2022:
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


def _lerp_rgb(c1, c2, t):
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _draw_diagonal_gradient(w, h, c_top, c_mid, c_bottom):
    """Dựng nền multi-stop gradient chéo mịn nhanh (tạo ở độ phân giải nhỏ rồi phóng BICUBIC)."""
    gw, gh = 160, 90
    grad = Image.new('RGB', (gw, gh))
    px = grad.load()
    denom = float(gw + gh - 2)
    for y in range(gh):
        for x in range(gw):
            t = (x * 0.65 + y * 0.85) / (gw * 0.65 + gh * 0.85)
            t = max(0.0, min(1.0, t))
            if t < 0.55:
                px[x, y] = _lerp_rgb(c_top, c_mid, t / 0.55)
            else:
                px[x, y] = _lerp_rgb(c_mid, c_bottom, (t - 0.55) / 0.45)
    return grad.resize((w, h), Image.Resampling.BICUBIC).convert('RGBA')


def _composite_glow(canvas, cx, cy, rx, ry, rgb, alpha=70):
    """Vẽ vầng sáng ambient mềm không có cạnh cứng."""
    w, h = canvas.size
    overlay = Image.new('RGBA', (w // 4, h // 4), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    scx, scy, srx, sry = cx // 4, cy // 4, rx // 4, ry // 4
    steps = 10
    for i in range(steps, 0, -1):
        frac = i / float(steps)
        a = int(alpha * (1.0 - frac * 0.88) / 2.2)
        od.ellipse(
            [scx - int(srx * frac), scy - int(sry * frac), scx + int(srx * frac), scy + int(sry * frac)],
            fill=(rgb[0], rgb[1], rgb[2], a),
        )
    soft = overlay.resize((w, h), Image.Resampling.BICUBIC)
    return Image.alpha_composite(canvas, soft)


def _draw_subtle_grid(draw, w, h, step, color_rgba):
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=color_rgba, width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=color_rgba, width=1)


def _wrap_and_fit(draw, text, max_width, start_size, min_size, max_lines, bold=True):
    """Tự động co cỡ chữ và ngắt dòng vừa khít khung."""
    if not text:
        return _load_font(start_size, bold=bold), []

    for size in range(int(start_size), int(min_size) - 1, -2):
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
                wbbox = draw.textbbox((0, 0), word, font=font)
                if (wbbox[2] - wbbox[0]) > max_width:
                    fits = False
                    break
                current = word
        if current:
            lines.append(current)

        if fits and len(lines) <= max_lines:
            return font, lines

    font = _load_font(int(min_size), bold=bold)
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


def _draw_pill_button(draw, x, y, text, font, bg, fg, pad_x=28, height=50, arrow=True):
    label = f'{text}  →' if arrow and '→' not in text else text
    bb = draw.textbbox((0, 0), label, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    bw = tw + pad_x * 2
    draw.rounded_rectangle([x, y, x + bw, y + height], radius=height // 2, fill=bg)
    tx = x + pad_x
    ty = y + (height - th) // 2 - bb[1]
    draw.text((tx, ty), label, fill=fg, font=font)
    return bw


def _composite_layer(canvas, draw_fn):
    """Vẽ các phần tử bán trong suốt lên overlay riêng rồi alpha_composite chuẩn Porter-Duff."""
    overlay = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay, 'RGBA')
    draw_fn(od)
    return Image.alpha_composite(canvas, overlay)


def _finalize_png(canvas_rgba):
    bg = Image.new('RGBA', canvas_rgba.size, (10, 18, 36, 255))
    merged = Image.alpha_composite(bg, canvas_rgba)
    final = merged.resize((CARD_WIDTH, CARD_HEIGHT), Image.Resampling.LANCZOS).convert('RGB')
    buf = io.BytesIO()
    final.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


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
    """
    Engine A: Thẻ Mời / Thẻ Đặc Quyền VIP Cá Nhân Hóa 1200x630 (2x Supersampling).
    Bố cục Split Executive:
    - Cột trái (62%): Eyebrow Pill, Tiêu đề, Khung VIP "DÀNH RIÊNG CHO", Subheader, Nút Pill CTA.
    - Cột phải (38%): Khối tối sang trọng chứa mã chiến dịch và 3 chỉ số giá trị B2B cốt lõi.
    """
    S = SUPERSAMPLE
    W, H = CARD_WIDTH * S, CARD_HEIGHT * S
    theme = THEMES.get(theme_key, THEMES['executive_navy'])

    canvas = _draw_diagonal_gradient(W, H, theme['bg_top'], theme['bg_mid'], theme['bg_bottom'])
    canvas = _composite_glow(canvas, int(W * 0.88), int(H * 0.14), 520 * S, 360 * S, theme['glow_b'], alpha=110)
    canvas = _composite_glow(canvas, int(W * 0.12), int(H * 0.90), 460 * S, 320 * S, theme['glow_a'], alpha=95)

    mx, my = 48 * S, 42 * S
    canvas = _composite_layer(canvas, lambda od: (
        _draw_subtle_grid(od, W, H, 56 * S, (255, 255, 255, 16)),
        od.rounded_rectangle(
            [mx + 6 * S, my + 12 * S, W - mx + 6 * S, H - my + 12 * S],
            radius=28 * S,
            fill=(4, 10, 24, 115),
        ),
    ))

    draw = ImageDraw.Draw(canvas, 'RGBA')
    card_x1, card_y1, card_x2, card_y2 = mx, my, W - mx, H - my
    draw.rounded_rectangle([card_x1, card_y1, card_x2, card_y2], radius=26 * S, fill=theme['card_bg'] + (255,))

    # Split panel cột phải (38%)
    split_x = card_x1 + int((card_x2 - card_x1) * 0.635)
    # Vẽ nền panel phải bo tròn góc phải
    panel_pad = 16 * S
    px1, py1, px2, py2 = split_x, card_y1 + panel_pad, card_x2 - panel_pad, card_y2 - panel_pad
    draw.rounded_rectangle([px1, py1, px2, py2], radius=20 * S, fill=theme['panel_bg'] + (255,))
    # Đường accent mảnh trên cùng của panel phải
    draw.rounded_rectangle([px1 + 26 * S, py1 + 22 * S, px1 + 78 * S, py1 + 28 * S], radius=3 * S, fill=theme['accent_bright'] + (255,))

    # === CỘT TRÁI (62%) ===
    lx = card_x1 + 48 * S
    lw = (split_x - 36 * S) - lx

    # 1. Eyebrow badge pill
    badge = sanitize_card_text(badge_text or 'DAINAM TECH • VIP PASS', max_len=44).upper()
    badge_font = _load_font(14 * S, bold=True)
    bb = draw.textbbox((0, 0), badge, font=badge_font)
    bh = 34 * S
    bw = (bb[2] - bb[0]) + 28 * S
    draw.rounded_rectangle([lx, card_y1 + 38 * S, lx + bw, card_y1 + 38 * S + bh], radius=bh // 2, fill=theme['accent_soft'] + (255,))
    draw.text((lx + 14 * S, card_y1 + 38 * S + (bh - (bb[3] - bb[1])) // 2 - bb[1]), badge, fill=theme['accent_soft_ink'], font=badge_font)

    # 2. Tiêu đề chính
    safe_header = sanitize_card_text(header or 'Đặc quyền chuyển đổi số DaiNam ERP 20', max_len=92)
    h_font, h_lines = _wrap_and_fit(draw, safe_header, lw, start_size=34 * S, min_size=24 * S, max_lines=2, bold=True)
    y_cur = card_y1 + 94 * S
    for line in h_lines:
        draw.text((lx, y_cur), line, fill=theme['ink'], font=h_font)
        y_cur += int(h_font.size * 1.24)

    # 3. Khung VIP "DÀNH RIÊNG CHO"
    safe_recipient = sanitize_card_text(recipient_name or 'Quý Đối tác Doanh nghiệp', max_len=72)
    rb_y = max(y_cur + 22 * S, card_y1 + 216 * S)
    rb_h = 112 * S
    draw.rounded_rectangle(
        [lx, rb_y, lx + lw, rb_y + rb_h],
        radius=16 * S,
        fill=(248, 250, 252, 255),
        outline=(203, 213, 225, 255),
        width=2 * S,
    )
    # Thanh nhấn dọc bên trái hộp VIP
    draw.rounded_rectangle(
        [lx, rb_y + 18 * S, lx + 6 * S, rb_y + rb_h - 18 * S],
        radius=3 * S,
        fill=theme['accent'] + (255,),
    )
    lbl_font = _load_font(12 * S, bold=True)
    draw.text((lx + 24 * S, rb_y + 18 * S), 'DÀNH RIÊNG CHO', fill=theme['accent'], font=lbl_font)
    r_font, r_lines = _wrap_and_fit(draw, safe_recipient, lw - 44 * S, start_size=27 * S, min_size=17 * S, max_lines=2, bold=True)
    ry = rb_y + 42 * S
    for line in r_lines:
        draw.text((lx + 24 * S, ry), line, fill=theme['ink'], font=r_font)
        ry += int(r_font.size * 1.18)

    # 4. Mô tả lợi ích ngắn gọn
    safe_sub = sanitize_card_text(subheader or 'Hợp nhất ERP, CRM & Trợ lý AI bảo mật DLP trên một nền tảng.', max_len=128)
    s_font, s_lines = _wrap_and_fit(draw, safe_sub, lw, start_size=16 * S, min_size=13 * S, max_lines=2, bold=False)
    sy = rb_y + rb_h + 22 * S
    for line in s_lines:
        draw.text((lx, sy), line, fill=theme['ink_muted'], font=s_font)
        sy += int(s_font.size * 1.32)

    # 5. Pill CTA Button & Dòng footer gọn
    btn_y = card_y2 - 84 * S
    cta_txt = sanitize_card_text(cta_label or 'Khám phá ngay', max_len=28)
    _draw_pill_button(
        draw, lx, btn_y, cta_txt, _load_font(16 * S, bold=True),
        bg=theme['cta_bg'] + (255,), fg=theme['cta_fg'], pad_x=28 * S, height=48 * S, arrow=True,
    )

    # === CỘT PHẢI (38% — 3 THẺ CHỈ SỐ GIÁ TRỊ B2B) ===
    rx = px1 + 26 * S
    rw = (px2 - 26 * S) - rx

    code_txt = sanitize_card_text(campaign_code or 'MKT-2026', max_len=20).upper()
    code_font = _load_font(13 * S, bold=True)
    cb = draw.textbbox((0, 0), code_txt, font=code_font)
    draw.text((px2 - 26 * S - (cb[2] - cb[0]), py1 + 16 * S), code_txt, fill=(148, 163, 184), font=code_font)

    eyebrow_r = _load_font(12 * S, bold=True)
    draw.text((rx, py1 + 52 * S), 'GIÁ TRỊ CỐT LÕI', fill=theme['accent_bright'], font=eyebrow_r)
    title_r = _load_font(20 * S, bold=True)
    draw.text((rx, py1 + 74 * S), 'DaiNam Tech Suite', fill=(255, 255, 255), font=title_r)

    stats = [
        ('11 Phân hệ', 'Hợp nhất ERP · CRM · Nhân sự · AI'),
        ('-40% Chi phí', 'Tự động hóa quy trình đa kênh'),
        ('Luật 91/2025', 'Bảo mật DLP & Đồng bộ Realtime'),
    ]
    sy_card = py1 + 124 * S
    sh_card = 94 * S
    gap_card = 16 * S
    val_font = _load_font(24 * S, bold=True)
    desc_font = _load_font(13 * S, bold=False)
    dot_r = 5 * S
    for val, desc in stats:
        draw.rounded_rectangle(
            [rx, sy_card, rx + rw, sy_card + sh_card],
            radius=14 * S,
            fill=theme['panel_card'] + (255,),
            outline=theme['panel_border'] + (255,),
            width=int(1.5 * S),
        )
        draw.ellipse(
            [rx + 18 * S, sy_card + 24 * S, rx + 18 * S + dot_r * 2, sy_card + 24 * S + dot_r * 2],
            fill=theme['accent_bright'] + (255,),
        )
        draw.text((rx + 38 * S, sy_card + 14 * S), val, fill=(255, 255, 255), font=val_font)
        draw.text((rx + 20 * S, sy_card + 54 * S), desc, fill=(203, 213, 225), font=desc_font)
        sy_card += sh_card + gap_card

    # Footer nhỏ bên trong panel phải
    foot_r = sanitize_card_text(footer_note or 'dainamtech.vn • Enterprise B2B', max_len=44)
    fr_font = _load_font(12 * S, bold=False)
    draw.text((rx, py2 - 36 * S), foot_r, fill=(148, 163, 184), font=fr_font)

    return _finalize_png(canvas)


def render_fb_ad_banner_png(
    headline,
    product_name='DaiNam Tech ERP 20',
    subtitle='Hợp nhất CRM, Bán hàng, Nhân sự & Trợ lý AI bảo mật DLP trên một nền tảng.',
    badge_text='ĐƯỢC TÀI TRỢ • DAINAM TECH',
    cta_label='Nhận báo giá',
    price_text='',
    campaign_code='MKT-2026',
    theme_key='executive_navy',
):
    """
    Engine B: Banner Quảng cáo & Bài đăng Facebook B2B 1200x630 (2x Supersampling).
    - Tuyệt đối KHÔNG in "DÀNH RIÊNG CHO <headline>".
    - Cột trái (57%): Badge pill, Headline quảng cáo lớn, Subtitle, 3 value chips, Pill CTA.
    - Cột phải (43%): Floating Dark-Glass ERP Solution & ROI Mockup Card.
    """
    S = SUPERSAMPLE
    W, H = CARD_WIDTH * S, CARD_HEIGHT * S
    theme = THEMES.get(theme_key, THEMES['executive_navy'])

    canvas = _draw_diagonal_gradient(W, H, theme['bg_top'], theme['bg_mid'], theme['bg_bottom'])
    canvas = _composite_glow(canvas, int(W * 0.78), int(H * 0.25), 500 * S, 420 * S, theme['glow_b'], alpha=130)
    canvas = _composite_glow(canvas, int(W * 0.14), int(H * 0.78), 460 * S, 360 * S, theme['glow_a'], alpha=110)

    # Lớp nền lưới & vòng trang trí (alpha composite thật để không tạo màu trắng đục)
    canvas = _composite_layer(canvas, lambda od: (
        _draw_subtle_grid(od, W, H, 60 * S, (255, 255, 255, 18)),
        od.ellipse([W - 260 * S, -160 * S, W + 220 * S, 320 * S], outline=(255, 255, 255, 34), width=2 * S),
        od.ellipse([-180 * S, H - 220 * S, 240 * S, H + 200 * S], outline=theme['accent_bright'] + (55,), width=2 * S),
    ))

    # Đo trước bố cục text để compositing mọi pill/glass card sắc nét, độ tương phản cao
    measure_draw = ImageDraw.Draw(canvas, 'RGBA')
    lx = 64 * S
    lw = 610 * S

    # 1. Sponsored / Category Pill (tính kích thước trước)
    badge = sanitize_card_text(badge_text or 'GIẢI PHÁP B2B • DAINAM TECH', max_len=44).upper()
    badge_font = _load_font(13.5 * S, bold=True)
    bb = measure_draw.textbbox((0, 0), badge, font=badge_font)
    bh = 36 * S
    bw = (bb[2] - bb[0]) + 44 * S

    # 2. Headline & Subtitle (tính tọa độ trước)
    safe_head = sanitize_card_text(headline or 'Chuyển đổi số toàn diện cùng DaiNam ERP 20', max_len=96)
    h_font, h_lines = _wrap_and_fit(measure_draw, safe_head, lw, start_size=46 * S, min_size=30 * S, max_lines=3, bold=True)
    y_after_head = 128 * S + len(h_lines) * int(h_font.size * 1.22)

    safe_sub = sanitize_card_text(
        subtitle or 'Hợp nhất CRM, Bán hàng, Nhân sự & Trợ lý AI bảo mật DLP trong một nền tảng.',
        max_len=140,
    )
    s_font, s_lines = _wrap_and_fit(measure_draw, safe_sub, lw - 16 * S, start_size=19 * S, min_size=15 * S, max_lines=2, bold=False)
    sy_start = max(y_after_head + 18 * S, 292 * S)
    sy_end = sy_start + len(s_lines) * int(s_font.size * 1.36)

    chips = ['✓ Triển khai nhanh', '✓ Bảo mật DLP', '✓ Hỗ trợ 24/7']
    chip_font = _load_font(13.5 * S, bold=True)
    cy = max(sy_end + 26 * S, 392 * S)
    chip_boxes = []
    cx = lx
    for ch_txt in chips:
        cb = measure_draw.textbbox((0, 0), ch_txt, font=chip_font)
        cw = (cb[2] - cb[0]) + 26 * S
        ch_h = 34 * S
        chip_boxes.append((cx, cy, cx + cw, cy + ch_h, ch_txt, cb))
        cx += cw + 12 * S

    mx1, my1, mx2, my2 = 720 * S, 76 * S, W - 56 * S, H - 76 * S
    inner_x = mx1 + 28 * S
    inner_w = (mx2 - 28 * S) - inner_x
    safe_prod = sanitize_card_text(product_name or 'Hệ sinh thái DaiNam Tech ERP 20', max_len=58)
    pf, p_lines = _wrap_and_fit(measure_draw, safe_prod, inner_w, start_size=22 * S, min_size=16 * S, max_lines=2, bold=True)
    py_end = my1 + 102 * S + len(p_lines) * int(pf.size * 1.24)
    by_start = max(py_end + 22 * S, my1 + 188 * S)
    oy1 = my2 - 86 * S

    # Lớp đổ bóng mềm cho Mockup Card
    canvas = _composite_layer(canvas, lambda od: od.rounded_rectangle(
        [mx1 + 8 * S, my1 + 16 * S, mx2 + 8 * S, my2 + 16 * S],
        radius=26 * S,
        fill=(2, 6, 23, 130),
    ))

    # Lớp bán trong suốt cho Pill trên trái, 3 Chip cam kết & Khung Dark-Glass Card phải
    def _draw_glass_elements(od):
        # Top-left Sponsored / Category Pill (nền dark navy kính mờ tương phản >12:1 với chữ sáng)
        od.rounded_rectangle(
            [lx, 60 * S, lx + bw, 60 * S + bh],
            radius=bh // 2,
            fill=(8, 17, 34, 185),
            outline=theme['accent_bright'] + (210,),
            width=int(1.6 * S),
        )
        # 3 Value Chips
        for x1, y1, x2, y2, _, _ in chip_boxes:
            od.rounded_rectangle(
                [x1, y1, x2, y2],
                radius=(y2 - y1) // 2,
                fill=(10, 20, 38, 165),
                outline=(255, 255, 255, 78),
                width=int(1.3 * S),
            )
        # Floating Dark-Glass Mockup Card body
        od.rounded_rectangle(
            [mx1, my1, mx2, my2],
            radius=24 * S,
            fill=(11, 20, 38, 232),
            outline=(255, 255, 255, 64),
            width=int(1.8 * S),
        )

    canvas = _composite_layer(canvas, _draw_glass_elements)

    # Lớp chi tiết bán trong suốt BÊN TRONG Mockup Card (vạch ngăn, rãnh thanh tiến độ, hộp ưu đãi kính mờ)
    def _draw_card_inner_glass(od):
        od.line([(mx1 + 24 * S, my1 + 56 * S), (mx2 - 24 * S, my1 + 56 * S)], fill=(255, 255, 255, 34), width=S)
        for i in range(3):
            track_y = by_start + i * 58 * S + 26 * S
            od.rounded_rectangle([inner_x, track_y, inner_x + inner_w, track_y + 10 * S], radius=5 * S, fill=(255, 255, 255, 32))
        od.rounded_rectangle(
            [inner_x, oy1, mx2 - 28 * S, my2 - 24 * S],
            radius=14 * S,
            fill=theme['accent_bright'] + (34,),
            outline=theme['accent_bright'] + (165,),
            width=int(1.5 * S),
        )

    canvas = _composite_layer(canvas, _draw_card_inner_glass)

    # === VẼ CHỮ & PHẦN TỬ ĐẬM SẮC NÉT (OPAQUE) ===
    draw = ImageDraw.Draw(canvas, 'RGBA')

    # 1. Nội dung Pill góc trên trái
    draw.ellipse([lx + 16 * S, 60 * S + 13 * S, lx + 26 * S, 60 * S + 23 * S], fill=theme['accent_bright'] + (255,))
    draw.text((lx + 34 * S, 60 * S + (bh - (bb[3] - bb[1])) // 2 - bb[1]), badge, fill=(248, 250, 252), font=badge_font)

    # 2. Headline quảng cáo lớn màu trắng
    y_cur = 128 * S
    for line in h_lines:
        draw.text((lx, y_cur), line, fill=(255, 255, 255), font=h_font)
        y_cur += int(h_font.size * 1.22)

    # 3. Subtitle giá trị
    sy = sy_start
    for line in s_lines:
        draw.text((lx, sy), line, fill=(203, 213, 225), font=s_font)
        sy += int(s_font.size * 1.36)

    # 4. Chữ bên trong 3 chip cam kết
    for x1, y1, x2, y2, ch_txt, cb in chip_boxes:
        ch_h = y2 - y1
        draw.text((x1 + 13 * S, y1 + (ch_h - (cb[3] - cb[1])) // 2 - cb[1]), ch_txt, fill=(241, 245, 249), font=chip_font)

    # 5. Pill CTA Button & Thương hiệu
    btn_y = H - 118 * S
    cta_txt = sanitize_card_text(cta_label or 'Nhận báo giá', max_len=24)
    bw_cta = _draw_pill_button(
        draw, lx, btn_y, cta_txt, _load_font(18 * S, bold=True),
        bg=theme['ad_cta_bg'] + (255,), fg=theme['ad_cta_fg'], pad_x=32 * S, height=56 * S, arrow=True,
    )
    brand_font = _load_font(14 * S, bold=False)
    draw.text((lx + bw_cta + 24 * S, btn_y + 18 * S), 'DaiNam Tech • B2B Suite', fill=(203, 213, 225), font=brand_font)

    # === CỘT PHẢI: NỘI DUNG MOCKUP CARD ===
    dot_y = my1 + 28 * S
    for idx, col in enumerate(((244, 63, 94), (251, 191, 36), (52, 211, 153))):
        dx = mx1 + 28 * S + idx * 20 * S
        draw.ellipse([dx, dot_y, dx + 11 * S, dot_y + 11 * S], fill=col + (255,))
    code_lbl = sanitize_card_text(campaign_code or 'ERP-2026', max_len=16).upper()
    cf = _load_font(12 * S, bold=True)
    cb = draw.textbbox((0, 0), code_lbl, font=cf)
    draw.text((mx2 - 28 * S - (cb[2] - cb[0]), my1 + 25 * S), code_lbl, fill=(148, 163, 184), font=cf)

    draw.text((inner_x, my1 + 78 * S), 'GIẢI PHÁP TRỌNG TÂM', fill=theme['accent_bright'], font=_load_font(12 * S, bold=True))
    py = my1 + 102 * S
    for line in p_lines:
        draw.text((inner_x, py), line, fill=(255, 255, 255), font=pf)
        py += int(pf.size * 1.24)

    bars = [
        ('Hiệu suất vận hành', '+40%', 0.86, theme['accent_bright']),
        ('Đồng bộ dữ liệu 6 kênh', 'Realtime', 0.94, (96, 165, 250)),
        ('Hiệu quả đầu tư (ROAS)', '3.8x', 0.78, (251, 191, 36)),
    ]
    by = by_start
    bl_font = _load_font(13 * S, bold=False)
    bv_font = _load_font(14 * S, bold=True)
    for label, val_str, pct, bar_col in bars:
        draw.text((inner_x, by), label, fill=(226, 232, 240), font=bl_font)
        vb = draw.textbbox((0, 0), val_str, font=bv_font)
        draw.text((mx2 - 28 * S - (vb[2] - vb[0]), by - 1 * S), val_str, fill=bar_col, font=bv_font)
        track_y = by + 26 * S
        draw.rounded_rectangle([inner_x, track_y, inner_x + int(inner_w * pct), track_y + 10 * S], radius=5 * S, fill=bar_col + (255,))
        by += 58 * S

    offer_txt = sanitize_card_text(price_text or 'Tư vấn & Demo 1-1 Miễn phí', max_len=38)
    draw.text((inner_x + 18 * S, oy1 + 12 * S), 'ƯU ĐÃI DOANH NGHIỆP', fill=theme['accent_bright'], font=_load_font(10.5 * S, bold=True))
    draw.text((inner_x + 18 * S, oy1 + 29 * S), offer_txt, fill=(255, 255, 255), font=_load_font(17 * S, bold=True))

    return _finalize_png(canvas)


def render_marketing_card_b64(**kwargs):
    return base64.b64encode(render_marketing_card_png(**kwargs)).decode('ascii')
