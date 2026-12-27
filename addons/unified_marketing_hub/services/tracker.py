# -*- coding: utf-8 -*-
"""
Tracking Engine:
- Thứ tự ưu tiên trạng thái nghiêm ngặt (chống webhook đến muộn ghi đè ngược).
- Lọc Bot / Mail Security Scanner (User-Agent + click < 2 giây sau delivered).
- Quy kết doanh thu Attribution Model (Last-touch / First-touch / Linear) chống đếm trùng.
"""
from datetime import datetime, timedelta

STATE_PRIORITY = {
    'queued': 0,
    'stale_pending_review': 2,
    'skipped_compliance': 3,
    'expired': 4,
    'dispatching': 5,
    'failed': 8,
    'dlq': 9,
    'sent': 10,
    'bounced_soft': 15,
    'fallback_success': 18,
    'delivered': 20,
    'opened': 30,
    'clicked': 40,
    'replied': 50,
    'bounced_hard': 65,
    'opt_out': 70,
}

EVENT_TO_STATE = {
    'sent': 'sent',
    'delivered': 'delivered',
    'open': 'opened',
    'click': 'clicked',
    'reply': 'replied',
    'bounce_soft': 'bounced_soft',
    'bounce_hard': 'bounced_hard',
    'opt_out': 'opt_out',
}

# Gỡ googleimageproxy khỏi BOT_UA_PATTERNS để lượt mở Gmail thật không bị lọc nhầm thành bot
BOT_UA_PATTERNS = (
    'barracuda', 'mimecast', 'proofpoint', 'safelinks', 'microsoft office',
    'defender', 'symantec', 'trendmicro', 'appleimageproxy',
    'bot', 'crawler', 'spider', 'python-requests', 'curl/', 'wget/', 'headless',
)

BOT_CLICK_THRESHOLD_SECONDS = 2.0


def can_transition_state(current_state, new_state):
    """Chỉ cho phép chuyển lên trạng thái có độ ưu tiên cao hơn (không ghi đè ngược)."""
    cur_p = STATE_PRIORITY.get(current_state, 0)
    new_p = STATE_PRIORITY.get(new_state, 0)
    return new_p >= cur_p


def detect_suspected_bot(event_type, user_agent='', delivered_at=None, occurred_at=None):
    """
    Phát hiện tương tác giả từ bộ lọc bảo mật email (Microsoft Defender/Mimecast/Apple MPP):
    - User-Agent khớp mẫu scanner/bot.
    - Hoặc lượt click xảy ra quá nhanh (< 2 giây) ngay sau khi delivered_at.
    """
    ua = (user_agent or '').lower()
    if any(pat in ua for pat in BOT_UA_PATTERNS):
        return True, f'User-Agent khớp bộ lọc quét tự động ({user_agent[:60]})'

    if event_type == 'click' and delivered_at:
        occ = occurred_at or datetime.utcnow()
        delta = (occ - delivered_at).total_seconds()
        if delta < BOT_CLICK_THRESHOLD_SECONDS:
            return True, f'Click quá nhanh ({delta:.2f}s < {BOT_CLICK_THRESHOLD_SECONDS}s sau khi nhận) — nghi ngờ mail scanner'

    return False, ''


def order_window_domain(order_since=None):
    """Domain chuẩn hóa cửa sổ đơn hàng (dùng chung cho Attribution, Blended MER & Executive Digest)."""
    dom = [('state', 'in', ('confirmed', 'shipping', 'done'))]
    if order_since:
        dom += [
            '|',
            ('date_order', '>=', order_since),
            '&', ('date_order', '=', False), ('create_date', '>=', order_since),
        ]
    return dom


def compute_attributed_revenues(env, attribution_model='last_touch', lookback_days=30, order_since=None):
    """
    Tính doanh thu quy kết theo từng chiến dịch mà KHÔNG BAO GIỜ đếm trùng 1 đơn hàng.
    - Loại trừ sự kiện 'convert' cũ khỏi tập touchpoint để đơn cũ không nhiễm sang đơn mới.
    - Áp dụng cửa sổ lookback (mặc định 30 ngày) và truy vấn gom nhóm 1 lần (chống N+1).
    - Hỗ trợ `order_since` để Command Center và Optimizer lọc cùng 1 cửa sổ thời gian.
    """
    Order = env['khach_hang.order'].sudo()
    Event = env['mkt.tracking.event'].sudo()

    valid_orders = Order.search(order_window_domain(order_since))
    result = {}
    if not valid_orders:
        return result

    cust_ids = list({o.customer_id.id for o in valid_orders if o.customer_id})
    events_by_cust = {}
    if cust_ids:
        all_evs = Event.search([
            ('customer_id', 'in', cust_ids),
            ('event_type', 'in', ('open', 'click', 'reply', 'share')),
            ('is_suspected_bot', '=', False),
            ('campaign_id', '!=', False),
        ], order='occurred_at asc, id asc')
        for ev in all_evs:
            events_by_cust.setdefault(ev.customer_id.id, []).append(ev)

    def _add(camp_id, rev, ord_share):
        if not camp_id:
            return
        bucket = result.setdefault(camp_id, {'revenue': 0.0, 'order_count': 0.0})
        bucket['revenue'] += rev
        bucket['order_count'] += ord_share

    for order in valid_orders:
        amount = float(order.total_amount or 0.0)
        if amount <= 0:
            continue

        touch_campaigns = []
        if order.customer_id:
            ord_dt = order.date_order
            min_dt = (ord_dt - timedelta(days=lookback_days)) if (ord_dt and lookback_days) else None
            for ev in events_by_cust.get(order.customer_id.id, ()):
                if ord_dt and ev.occurred_at and ev.occurred_at > ord_dt:
                    continue
                if min_dt and ev.occurred_at and ev.occurred_at < min_dt:
                    continue
                if ev.campaign_id.id not in touch_campaigns:
                    touch_campaigns.append(ev.campaign_id.id)

        # Đảm bảo chiến dịch gắn trực tiếp trên đơn (UTM) luôn nằm ở cuối danh sách (last touch)
        direct_camp_id = order.mkt_campaign_id.id if 'mkt_campaign_id' in order._fields and order.mkt_campaign_id else False
        if direct_camp_id:
            if direct_camp_id in touch_campaigns:
                touch_campaigns.remove(direct_camp_id)
            touch_campaigns.append(direct_camp_id)

        if not touch_campaigns:
            continue

        if attribution_model == 'first_touch':
            _add(touch_campaigns[0], amount, 1.0)
        elif attribution_model == 'linear':
            share = 1.0 / len(touch_campaigns)
            for cid in touch_campaigns:
                _add(cid, amount * share, share)
        else:
            _add(touch_campaigns[-1], amount, 1.0)

    return result
