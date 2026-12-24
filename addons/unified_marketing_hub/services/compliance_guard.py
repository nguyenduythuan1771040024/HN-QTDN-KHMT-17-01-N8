# -*- coding: utf-8 -*-
"""
Bộ kiểm soát tuân thủ pháp lý Việt Nam cho Marketing:
- Luật Bảo vệ dữ liệu cá nhân (Luật số 91/2025/QH15) & Nghị định 356/2025/NĐ-CP:
  Im lặng KHÔNG phải là đồng ý; bắt buộc lưu bằng chứng consent; ngừng gửi ngay khi rút lại đồng ý.
- Nghị định 91/2020/NĐ-CP (chống tin nhắn/email rác):
  Tối đa 3 SMS và 3 Email quảng cáo / 24h; chỉ gửi khung 07:00-22:00 giờ Asia/Ho_Chi_Minh;
  loại trừ tuyệt đối danh sách DNC; bắt buộc chèn hướng dẫn từ chối ở cuối tin.
"""
from datetime import datetime, time as dt_time, timedelta, timezone
from zoneinfo import ZoneInfo

VN_TZ = ZoneInfo('Asia/Ho_Chi_Minh')
QUIET_START_HOUR = 7    # 07:00 VN
QUIET_END_HOUR = 22     # 22:00 VN
MAX_ADS_PER_24H_EMAIL = 3
MAX_ADS_PER_24H_SMS = 3


def _to_vn_datetime(dt_naive_utc):
    """Chuyển Datetime UTC (Odoo lưu naive UTC) sang timezone Asia/Ho_Chi_Minh."""
    if dt_naive_utc is None:
        dt_naive_utc = datetime.utcnow()
    if dt_naive_utc.tzinfo is None:
        aware_utc = dt_naive_utc.replace(tzinfo=timezone.utc)
    else:
        aware_utc = dt_naive_utc.astimezone(timezone.utc)
    return aware_utc.astimezone(VN_TZ)


def _to_naive_utc(dt_aware):
    return dt_aware.astimezone(timezone.utc).replace(tzinfo=None)


def is_in_quiet_hours(dt_naive_utc):
    """Trả về True nếu thời điểm (UTC) nằm ngoài khung 07:00–22:00 giờ Việt Nam."""
    vn_dt = _to_vn_datetime(dt_naive_utc)
    return vn_dt.hour < QUIET_START_HOUR or vn_dt.hour >= QUIET_END_HOUR


def adjust_for_quiet_hours(dt_naive_utc):
    """
    Nếu thời điểm lên lịch rơi vào giờ im lặng (<07:00 hoặc >=22:00 giờ Asia/Ho_Chi_Minh),
    tự động dời sang 07:00 sáng hợp lệ tiếp theo theo giờ Việt Nam và trả về (naive_utc, was_adjusted).
    """
    vn_dt = _to_vn_datetime(dt_naive_utc)
    if QUIET_START_HOUR <= vn_dt.hour < QUIET_END_HOUR:
        return _to_naive_utc(vn_dt), False

    if vn_dt.hour >= QUIET_END_HOUR:
        next_day = vn_dt.date() + timedelta(days=1)
    else:
        next_day = vn_dt.date()

    next_slot_vn = datetime.combine(next_day, dt_time(QUIET_START_HOUR, 0, 0), tzinfo=VN_TZ)
    return _to_naive_utc(next_slot_vn), True


def get_frequency_cap(channel_type):
    if channel_type == 'email':
        return MAX_ADS_PER_24H_EMAIL
    if channel_type in ('sms', 'zalo_zns'):
        return MAX_ADS_PER_24H_SMS
    return 10


def check_recipient_compliance(env, normalized_address, channel_type, require_consent=True, now_utc=None):
    """
    Kiểm tra toàn bộ điều kiện pháp lý trước khi gửi:
    1. Suppression / Opt-out theo đúng kênh & DNC (Do-Not-Call).
    2. Bằng chứng đồng ý (mkt.consent.log) theo Luật 91/2025/QH15.
    3. Frequency Cap (tối đa 3 tin/email quảng cáo trong 24h) theo NĐ 91/2020/NĐ-CP.
    Trả về tuple (allowed: bool, reason_code: str, detail: str).
    """
    if not normalized_address:
        return False, 'invalid_address', 'Địa chỉ liên hệ không hợp lệ hoặc bị trống.'

    Suppression = env['mkt.suppression'].sudo()
    # 1. DNC toàn cục hoặc bị chặn đúng kênh
    suppressed = Suppression.search([
        ('normalized_address', '=', normalized_address),
        ('active', '=', True),
        '|',
        ('is_dnc', '=', True),
        ('channel_type', 'in', [channel_type, 'all']),
    ], limit=1)
    if suppressed:
        return False, 'suppressed', f'Bị loại trừ do {suppressed.reason} ({suppressed.channel_type}).'

    # 2. Kiểm tra Consent rõ ràng (im lặng != đồng ý)
    if require_consent and channel_type in ('email', 'sms', 'zalo_zns'):
        Consent = env['mkt.consent.log'].sudo()
        latest = Consent.search([
            ('normalized_address', '=', normalized_address),
            ('channel_type', 'in', [channel_type, 'all']),
        ], order='consent_at desc, id desc', limit=1)
        if not latest or latest.action != 'granted':
            return (
                False,
                'no_consent',
                'Thiếu bằng chứng đồng ý hợp lệ (Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15).',
            )

    # 3. Kiểm tra Frequency Cap 24h (NĐ 91/2020/NĐ-CP)
    if channel_type in ('email', 'sms', 'zalo_zns'):
        now = now_utc or datetime.utcnow()
        cutoff = now - timedelta(hours=24)
        cap = get_frequency_cap(channel_type)
        channels_group = ['sms', 'zalo_zns'] if channel_type in ('sms', 'zalo_zns') else ['email']
        recent_sent = env['mkt.dispatch.queue'].sudo().search_count([
            ('normalized_address', '=', normalized_address),
            ('channel_type', 'in', channels_group),
            ('state', 'in', ('dispatching', 'sent', 'delivered', 'opened', 'clicked', 'replied')),
            ('sent_at', '>=', cutoff),
        ])
        if recent_sent >= cap:
            return (
                False,
                'frequency_cap',
                f'Vượt giới hạn NĐ 91/2020/NĐ-CP: đã gửi {recent_sent}/{cap} tin {channel_type} trong 24 giờ qua.',
            )

    return True, 'ok', ''


def ensure_opt_out_footer(channel_type, body, unsubscribe_url=''):
    """Bắt buộc chèn hướng dẫn từ chối nhận tin quảng cáo ở cuối Email/SMS theo NĐ 91/2020/NĐ-CP."""
    text = str(body or '')
    lower = text.lower()
    if channel_type == 'email':
        if 'unsubscribe' not in lower and 'hủy đăng ký' not in lower and 'từ chối' not in lower:
            link = unsubscribe_url or '/mkt/preferences/demo'
            footer = (
                f'<hr style="border:none;border-top:1px solid #e5ecf3;margin:20px 0;"/>'
                f'<p style="font-size:12px;color:#64748b;text-align:center;">'
                f'Bạn nhận được email này do đã đăng ký nhận tin từ DaiNam Tech. '
                f'<a href="{link}" style="color:#3b6790;">Hủy đăng ký / Quản lý quyền riêng tư</a>'
                f'</p>'
            )
            return text + footer
        return text
    if channel_type in ('sms', 'zalo_zns'):
        if 'tc ' not in lower and 'tu choi' not in lower and 'từ chối' not in lower and 'opt-out' not in lower:
            suffix = f' TC: {unsubscribe_url}' if unsubscribe_url else ' Soan TC gui 19001234 de tu choi.'
            return (text.rstrip() + suffix).strip()
    return text
