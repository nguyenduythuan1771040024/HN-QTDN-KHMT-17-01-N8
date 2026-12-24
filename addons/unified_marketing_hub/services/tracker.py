# -*- coding: utf-8 -*-
"""
Tracking Engine:
- Thứ tự ưu tiên trạng thái nghiêm ngặt (chống webhook đến muộn ghi đè ngược).
- Lọc Bot / Mail Security Scanner (User-Agent + click < 2 giây sau delivered).
- Quy kết doanh thu Attribution Model (Last-touch / First-touch / Linear) chống đếm trùng.
"""
from datetime import datetime

STATE_PRIORITY = {
    'queued': 0,
    'stale_pending_review': 2,
    'skipped_compliance': 3,
    'dispatching': 5,
    'failed': 8,
    'dlq': 9,
    'sent': 10,
    'delivered': 20,
    'opened': 30,
    'clicked': 40,
    'replied': 50,
    'bounced_soft': 55,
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

BOT_UA_PATTERNS = (
    'barracuda', 'mimecast', 'proofpoint', 'safelinks', 'microsoft office',
    'defender', 'symantec', 'trendmicro', 'appleimageproxy', 'googleimageproxy',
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


def compute_attributed_revenues(env, attribution_model='last_touch'):
    """
    Tính doanh thu quy kết theo từng chiến dịch mà KHÔNG BAO GIỜ đếm trùng 1 đơn hàng.
    Trả về dict {campaign_id: {'revenue': float, 'order_count': float}}.
    - last_touch: 100% doanh thu đơn hàng quy về chiến dịch tương tác gần nhất (hoặc order.mkt_campaign_id).
    - first_touch: 100% doanh thu đơn hàng quy về chiến dịch đầu tiên khách tương tác trước khi đặt đơn.
    - linear: chia đều 100% doanh thu cho N chiến dịch duy nhất khách đã chạm trước khi đặt đơn.
    """
    Order = env['khach_hang.order'].sudo()
    Event = env['mkt.tracking.event'].sudo()

    valid_orders = Order.search([('state', 'in', ('confirmed', 'shipping', 'done'))])
    result = {}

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

        # Tìm các touchpoint thực (không phải bot) của khách hàng trước/bằng thời điểm đặt đơn
        touch_campaigns = []
        if order.customer_id:
            ev_domain = [
                ('customer_id', '=', order.customer_id.id),
                ('event_type', 'in', ('open', 'click', 'reply', 'share', 'convert')),
                ('is_suspected_bot', '=', False),
                ('campaign_id', '!=', False),
            ]
            if order.date_order:
                ev_domain.append(('occurred_at', '<=', order.date_order))
            events = Event.search(ev_domain, order='occurred_at asc, id asc')
            for ev in events:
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
        else:  # last_touch (mặc định)
            _add(touch_campaigns[-1], amount, 1.0)

    return result
