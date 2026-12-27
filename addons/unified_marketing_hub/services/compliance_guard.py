# -*- coding: utf-8 -*-
"""
Bộ kiểm soát tuân thủ pháp lý Việt Nam & chống mỏi tin cho Marketing:
- Luật Bảo vệ dữ liệu cá nhân (Luật số 91/2025/QH15) & Nghị định 356/2025/NĐ-CP:
  Im lặng KHÔNG phải là đồng ý; lưu bằng chứng consent bất biến; tôn trọng tắt từng kênh (5 kênh) & giờ yên lặng cá nhân.
- Nghị định 91/2020/NĐ-CP (chống tin nhắn/email rác):
  Tối đa 3 SMS và 3 Email quảng cáo / 24h; chỉ gửi khung 07:00-22:00 giờ Asia/Ho_Chi_Minh (hoặc khung yên lặng riêng của khách);
  loại trừ tuyệt đối danh sách DNC; bắt buộc chèn hướng dẫn từ chối ở cuối tin quảng cáo;
  miễn trừ rõ ràng cho Tin Giao dịch / Bảo trì hệ thống (`transactional`).
- Weekly Marketing Fatigue Cap: Tối đa 4 tin quảng cáo / 7 ngày / khách trên toàn bộ các chiến dịch (cấu hình được).
"""
import re
from datetime import datetime, time as dt_time, timedelta, timezone
try:
    from zoneinfo import ZoneInfo
    VN_TZ = ZoneInfo('Asia/Ho_Chi_Minh')
except Exception:
    VN_TZ = timezone(timedelta(hours=7))

QUIET_START_HOUR = 7    # 07:00 VN (hết giờ yên lặng)
QUIET_END_HOUR = 22     # 22:00 VN (bắt đầu giờ yên lặng)
MAX_ADS_PER_24H_EMAIL = 3
MAX_ADS_PER_24H_SMS = 3
DEFAULT_WEEKLY_FATIGUE_LIMIT = 4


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


def _parse_hhmm(val, default_h, default_m=0):
    s = str(val or '').strip()
    m = re.match(r'^(\d{1,2}):(\d{2})$', s)
    if not m:
        return default_h, default_m
    hh, mm = int(m.group(1)), int(m.group(2))
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return hh, mm
    return default_h, default_m


def is_in_quiet_hours(dt_naive_utc, start_hhmm='22:00', end_hhmm='07:00'):
    """
    Trả về True nếu thời điểm (UTC) rơi vào giờ yên lặng theo giờ Việt Nam.
    Mặc định: 22:00 → 07:00 (NĐ 91/2020). Hỗ trợ giờ yên lặng cá nhân khách đặt trên Web Portal (VD: 20:00 → 08:00).
    """
    vn_dt = _to_vn_datetime(dt_naive_utc)
    sh, sm = _parse_hhmm(start_hhmm, QUIET_END_HOUR, 0)
    eh, em = _parse_hhmm(end_hhmm, QUIET_START_HOUR, 0)
    cur_mins = vn_dt.hour * 60 + vn_dt.minute
    start_mins = sh * 60 + sm
    end_mins = eh * 60 + em
    if start_mins == end_mins:
        return False
    if start_mins > end_mins:
        # Khung qua đêm (VD 22:00 -> 07:00 hoặc 20:30 -> 08:00)
        return cur_mins >= start_mins or cur_mins < end_mins
    # Khung trong ngày (VD 12:00 -> 13:30)
    return start_mins <= cur_mins < end_mins


def adjust_for_quiet_hours(dt_naive_utc, start_hhmm='22:00', end_hhmm='07:00'):
    """
    Nếu thời điểm lên lịch rơi vào giờ yên lặng (mặc định 22:00–07:00 hoặc khung riêng của khách),
    tự động dời sang thời điểm kết thúc giờ yên lặng kế tiếp theo giờ Việt Nam.
    Trả về (naive_utc, was_adjusted).
    """
    vn_dt = _to_vn_datetime(dt_naive_utc)
    if not is_in_quiet_hours(dt_naive_utc, start_hhmm=start_hhmm, end_hhmm=end_hhmm):
        return _to_naive_utc(vn_dt), False

    sh, sm = _parse_hhmm(start_hhmm, QUIET_END_HOUR, 0)
    eh, em = _parse_hhmm(end_hhmm, QUIET_START_HOUR, 0)
    cur_mins = vn_dt.hour * 60 + vn_dt.minute
    start_mins = sh * 60 + sm
    end_mins = eh * 60 + em

    if start_mins > end_mins and cur_mins >= start_mins:
        next_day = vn_dt.date() + timedelta(days=1)
    else:
        next_day = vn_dt.date()

    next_slot_vn = datetime.combine(next_day, dt_time(eh, em, 0), tzinfo=VN_TZ)
    return _to_naive_utc(next_slot_vn), True


def get_frequency_cap(channel_type):
    if channel_type == 'email':
        return MAX_ADS_PER_24H_EMAIL
    if channel_type in ('sms', 'zalo_zns'):
        return MAX_ADS_PER_24H_SMS
    return 10


def get_weekly_fatigue_limit(env):
    try:
        raw = env['ir.config_parameter'].sudo().get_str('mkt.weekly_fatigue_limit', str(DEFAULT_WEEKLY_FATIGUE_LIMIT))
        val = int(raw)
        return val if val > 0 else DEFAULT_WEEKLY_FATIGUE_LIMIT
    except Exception:
        return DEFAULT_WEEKLY_FATIGUE_LIMIT


def check_recipient_compliance(
    env,
    normalized_address,
    channel_type,
    require_consent=True,
    now_utc=None,
    customer=None,
    campaign_category='promotional',
    check_fatigue=True,
):
    """
    Kiểm tra toàn bộ điều kiện pháp lý & trải nghiệm khách hàng trước khi gửi:
    1. Tin Giao dịch / Bảo trì (`transactional`): chỉ chặn `hard_bounce` & `anonymized`; miễn trừ DNC/Opt-out quảng cáo/Mỏi tin.
    2. Tin Quảng cáo (`promotional`):
       - Suppression / Opt-out theo đúng kênh & DNC.
       - Tùy chọn 5 kênh khách tự bật/tắt trên Web Portal (Telegram / Web Push / In-App).
       - Bằng chứng đồng ý (mkt.consent.log) theo Luật 91/2025/QH15.
       - Frequency Cap 24h (3 tin/24h theo NĐ 91/2020/NĐ-CP).
       - Weekly Marketing Fatigue Cap (mặc định tối đa 4 tin quảng cáo / 7 ngày toàn hệ thống).
    Trả về tuple (allowed: bool, reason_code: str, detail: str).
    """
    if not normalized_address:
        return False, 'invalid_address', 'Địa chỉ liên hệ không hợp lệ hoặc bị trống.'

    is_transactional = (campaign_category == 'transactional')
    Suppression = env['mkt.suppression'].sudo()

    # 1. Kiểm tra danh sách chặn / địa chỉ chết
    if is_transactional:
        dead_sup = Suppression.search([
            ('normalized_address', '=', normalized_address),
            ('active', '=', True),
            ('reason', 'in', ('hard_bounce', 'anonymized')),
            ('channel_type', 'in', [channel_type, 'all']),
        ], limit=1)
        if dead_sup:
            return False, 'suppressed', f'Địa chỉ không thể nhận tin ({dead_sup.reason}).'
        return True, 'ok', ''

    suppressed = Suppression.search([
        ('normalized_address', '=', normalized_address),
        ('active', '=', True),
        '|',
        ('is_dnc', '=', True),
        ('channel_type', 'in', [channel_type, 'all']),
    ], limit=1)
    if suppressed:
        return False, 'suppressed', f'Bị loại trừ do {suppressed.reason} ({suppressed.channel_type}).'

    # 2. Tôn trọng tùy chọn 5 kênh khách đã cấu hình tại Web Portal (account.html#privacy)
    cust_rec = customer
    if cust_rec is None and channel_type in ('telegram', 'web_push', 'in_app') and normalized_address:
        if normalized_address.startswith(('in_app:cust_', 'web_push:cust_')):
            try:
                cid = int(normalized_address.split('cust_', 1)[1])
                cust_rec = env['khach_hang.customer'].sudo().browse(cid)
            except Exception:
                cust_rec = None
        elif channel_type == 'telegram':
            cust_rec = env['khach_hang.customer'].sudo().search([('telegram_chat_id', '=', normalized_address)], limit=1)

    if cust_rec and cust_rec.exists():
        if getattr(cust_rec, 'mkt_dnc', False):
            return False, 'suppressed', 'Khách hàng đã bật chế độ Không nhận quảng cáo (DNC).'
        if channel_type == 'telegram' and not getattr(cust_rec, 'mkt_enable_telegram', False):
            return False, 'channel_disabled', 'Khách hàng đã tắt nhận tin qua Telegram trong Cài đặt quyền riêng tư.'
        if channel_type == 'web_push' and not getattr(cust_rec, 'mkt_enable_web_push', True):
            return False, 'channel_disabled', 'Khách hàng đã tắt thông báo trình duyệt (Web Push).'
        if channel_type == 'in_app' and not getattr(cust_rec, 'mkt_enable_in_app', True):
            return False, 'channel_disabled', 'Khách hàng đã tắt hộp thư thông báo In-App.'

    # 3. Kiểm tra Consent rõ ràng (im lặng != đồng ý — Luật 91/2025/QH15)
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

    now = now_utc or datetime.utcnow()

    # 4. Kiểm tra Frequency Cap 24h (NĐ 91/2020/NĐ-CP) — chỉ tính tin quảng cáo (promotional), không chặn oan bởi tin giao dịch
    if channel_type in ('email', 'sms', 'zalo_zns'):
        cutoff_24h = now - timedelta(hours=24)
        cap = get_frequency_cap(channel_type)
        channels_group = ['sms', 'zalo_zns'] if channel_type in ('sms', 'zalo_zns') else ['email']
        recent_sent = env['mkt.dispatch.queue'].sudo().search_count([
            ('normalized_address', '=', normalized_address),
            ('channel_type', 'in', channels_group),
            '|',
            ('campaign_id', '=', False),
            ('campaign_id.campaign_category', '=', 'promotional'),
            '|',
            ('state', '=', 'dispatching'),
            '&',
            ('state', 'in', ('sent', 'delivered', 'opened', 'clicked', 'replied', 'fallback_success')),
            ('sent_at', '>=', cutoff_24h),
        ])
        if recent_sent >= cap:
            return (
                False,
                'frequency_cap',
                f'Vượt giới hạn NĐ 91/2020/NĐ-CP: đã gửi {recent_sent}/{cap} tin {channel_type} trong 24 giờ qua.',
            )

    # 5. Weekly Marketing Fatigue Cap (Chống mỏi tin 7 ngày xuyên suốt mọi chiến dịch quảng cáo)
    if check_fatigue and channel_type in ('email', 'sms', 'zalo_zns', 'telegram', 'web_push'):
        weekly_limit = get_weekly_fatigue_limit(env)
        cutoff_7d = now - timedelta(days=7)
        fatigue_dom = [
            ('state', 'in', ('sent', 'delivered', 'opened', 'clicked', 'replied', 'fallback_success')),
            ('sent_at', '>=', cutoff_7d),
            '|',
            ('campaign_id', '=', False),
            ('campaign_id.campaign_category', '=', 'promotional'),
        ]
        if cust_rec and cust_rec.exists():
            fatigue_dom.append(('customer_id', '=', cust_rec.id))
        else:
            fatigue_dom.append(('normalized_address', '=', normalized_address))
        recent_7d = env['mkt.dispatch.queue'].sudo().search_count(fatigue_dom)
        if recent_7d >= weekly_limit:
            return (
                False,
                'weekly_fatigue',
                f'Chống mỏi tin: khách đã nhận {recent_7d}/{weekly_limit} tin quảng cáo trong 7 ngày qua trên các chiến dịch.',
            )

    return True, 'ok', ''


def ensure_opt_out_footer(channel_type, body, unsubscribe_url='', campaign_category='promotional'):
    """Bắt buộc chèn hướng dẫn từ chối nhận tin quảng cáo ở cuối Email/SMS theo NĐ 91/2020/NĐ-CP."""
    text = str(body or '')
    if campaign_category == 'transactional':
        return text
    lower = text.lower()
    if channel_type == 'email':
        if not re.search(r'(unsubscribe|hủy đăng ký|huy dang ky|từ chối nhận tin|tu choi nhan tin|quản lý quyền riêng tư|/mkt/preferences/)', lower):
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
        if not re.search(r'(\btc\s+(?:gui|gửi|[:/])|\btu\s*choi\b|\btừ\s*chối\b|\bopt-out\b|/mkt/preferences/)', lower):
            suffix = f' TC: {unsubscribe_url}' if unsubscribe_url else ' Soan TC gui 19001234 de tu choi.'
            return (text.rstrip() + suffix).strip()
    return text
