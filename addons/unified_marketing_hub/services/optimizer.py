# -*- coding: utf-8 -*-
"""
Closed-Loop Optimization Engine (6 bước chuẩn ERP Marketing):
1. Measure: Gom đủ KPI thật (Ads Insights, Web Telemetry, Dispatch Cost, Leads, Attributed Revenue).
2. Diagnose: Bộ luật chẩn đoán tìm điểm nghẽn gốc rễ (low_ctr, high_bounce, cart_abandon, low_lead_quality, high_roas_scale).
3. Learn: Ghi bộ nhớ vào mkt.learning.log (kênh thắng, khung giờ vàng VN, biến thể A/B thắng).
4. Re-segment: Tự động làm mới 3 phân khúc hệ thống (Cart Abandoners, Exclusion Đã mua/CX âm/DNC, VIP Lookalike Seed).
5. Recommend: Sinh mkt.optimization.recommendation (Human-in-the-loop duyệt áp dụng, chống trùng trong ngày).
6. Feed Back: Sẵn sàng bắn tín hiệu ngược qua Meta Ads Connector (Exclusion / CAPI QualifiedLead / Purchase).
"""
import json
import logging
from datetime import datetime, timedelta, timezone
from odoo import fields
from .tracker import compute_attributed_revenues, order_window_domain

_logger = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))


def _refresh_auto_segments(env, company_id):
    """Tạo/làm mới 3 phân khúc tự động phục vụ Retargeting, Exclusion & Lookalike Seed."""
    Seg = env['mkt.segment'].sudo()
    WebEv = env['mkt.web.event'].sudo()
    Order = env['khach_hang.order'].sudo()
    Feedback = env['khach_hang.feedback'].sudo()
    Customer = env['khach_hang.customer'].sudo()

    now = datetime.utcnow()
    cutoff_72h = now - timedelta(hours=72)
    cutoff_30d = now - timedelta(days=30)

    # P0-3 FIX: cô lập theo company_id trên mọi query
    comp_ev_dom = ['|', ('company_id', '=', False), ('company_id', '=', company_id)]
    cust_comp_dom = (['|', ('company_id', '=', False), ('company_id', '=', company_id)]
                     if 'company_id' in Customer._fields else [])
    ord_comp_dom = (['|', ('company_id', '=', False), ('company_id', '=', company_id)]
                    if 'company_id' in Order._fields else [])
    fb_comp_dom = (['|', ('company_id', '=', False), ('company_id', '=', company_id)]
                   if 'company_id' in Feedback._fields else [])

    # 1. [Auto] Khách bỏ giỏ hàng 2h-72h (có add_to_cart nhưng chưa purchase sau đó)
    atc_evs = WebEv.search(comp_ev_dom + [
        ('event_type', '=', 'add_to_cart'),
        ('customer_id', '!=', False),
        ('is_suspected_bot', '=', False),
        ('occurred_at', '>=', cutoff_72h),
    ])
    purchased_cust_ids = set(WebEv.search(comp_ev_dom + [
        ('event_type', '=', 'purchase'),
        ('customer_id', '!=', False),
        ('occurred_at', '>=', cutoff_72h),
    ]).mapped('customer_id').ids)
    recent_ord_cust_ids = set(Order.search(ord_comp_dom + [
        ('state', 'in', ('confirmed', 'shipping', 'done')),
        ('create_date', '>=', cutoff_72h),
    ]).mapped('customer_id').ids)
    abandon_ids = list({e.customer_id.id for e in atc_evs} - purchased_cust_ids - recent_ord_cust_ids)

    seg_abandon = Seg.search([('name', '=', '[Auto] Khách bỏ giỏ hàng 2h-72h'), ('company_id', '=', company_id)], limit=1)
    if seg_abandon:
        seg_abandon.write({'static_customer_ids': [(6, 0, abandon_ids)]})
    else:
        seg_abandon = Seg.create({
            'name': '[Auto] Khách bỏ giỏ hàng 2h-72h',
            'target_model': 'khach_hang.customer',
            'preset_rule': 'custom',
            'is_dynamic': False,
            'static_customer_ids': [(6, 0, abandon_ids)],
            'company_id': company_id,
        })

    # 2. [Auto] Loại trừ Đã mua / CX âm / DNC (chống cháy tiền quảng cáo)
    recent_buyers = set(Order.search(ord_comp_dom + [
        ('state', 'in', ('confirmed', 'shipping', 'done')),
        ('create_date', '>=', cutoff_30d),
    ]).mapped('customer_id').ids)
    neg_cx = set(Feedback.search(fb_comp_dom + [
        ('sentiment', '=', 'negative'),
        ('answer', '=', False),
    ]).mapped('customer_id').ids)
    dnc_custs = set(Customer.search(cust_comp_dom + [('mkt_dnc', '=', True)]).ids)
    exclude_ids = list(recent_buyers | neg_cx | dnc_custs)

    seg_exclude = Seg.search([('name', '=', '[Auto] Loại trừ Đã mua / CX âm / DNC'), ('company_id', '=', company_id)], limit=1)
    if seg_exclude:
        seg_exclude.write({'static_customer_ids': [(6, 0, exclude_ids)]})
    else:
        seg_exclude = Seg.create({
            'name': '[Auto] Loại trừ Đã mua / CX âm / DNC',
            'target_model': 'khach_hang.customer',
            'preset_rule': 'custom',
            'is_dynamic': False,
            'static_customer_ids': [(6, 0, exclude_ids)],
            'company_id': company_id,
        })

    # 3. [Auto] Seed VIP Lookalike (khách có đơn confirmed/done >= 20M và không DNC/CX âm)
    vip_cust_ids = []
    cust_totals = {}
    for o in Order.search(ord_comp_dom + [('state', 'in', ('confirmed', 'shipping', 'done'))]):
        if o.customer_id:
            cust_totals[o.customer_id.id] = cust_totals.get(o.customer_id.id, 0.0) + float(o.total_amount or 0.0)
    for cid, tot in cust_totals.items():
        if tot >= 20_000_000.0 and cid not in neg_cx and cid not in dnc_custs:
            vip_cust_ids.append(cid)

    seg_vip = Seg.search([('name', '=', '[Auto] Seed VIP Lookalike'), ('company_id', '=', company_id)], limit=1)
    if seg_vip:
        seg_vip.write({'static_customer_ids': [(6, 0, vip_cust_ids)]})
    else:
        seg_vip = Seg.create({
            'name': '[Auto] Seed VIP Lookalike',
            'target_model': 'khach_hang.customer',
            'preset_rule': 'custom',
            'is_dynamic': False,
            'static_customer_ids': [(6, 0, vip_cust_ids)],
            'company_id': company_id,
        })

    return {
        'abandon_count': len(abandon_ids),
        'exclude_count': len(exclude_ids),
        'vip_count': len(vip_cust_ids),
        'segments': (seg_abandon, seg_exclude, seg_vip),
    }


def _find_winning_channel_and_hour(env, campaign_id, cutoff):
    evs = env['mkt.tracking.event'].sudo().search([
        ('campaign_id', '=', campaign_id),
        ('event_type', 'in', ('open', 'click', 'reply')),
        ('is_suspected_bot', '=', False),
        ('occurred_at', '>=', cutoff),
    ])
    ch_counts = {}
    hr_counts = {}
    for ev in evs:
        if ev.dispatch_id and ev.dispatch_id.channel_type:
            ch = ev.dispatch_id.channel_type
            ch_counts[ch] = ch_counts.get(ch, 0) + 1
        if ev.occurred_at:
            dt = ev.occurred_at.replace(tzinfo=timezone.utc).astimezone(VN_TZ)
            hr_label = f'{dt.hour:02d}:00–{(dt.hour + 1) % 24:02d}:00'
            hr_counts[hr_label] = hr_counts.get(hr_label, 0) + 1
    win_ch = max(ch_counts, key=ch_counts.get) if ch_counts else 'email'
    win_hr = max(hr_counts, key=hr_counts.get) if hr_counts else '09:00–10:00'
    return win_ch, win_hr


def _create_rec_if_new(env, camp, learning, rec_type, priority, title, rationale, expected_impact, payload=None):
    Rec = env['mkt.optimization.recommendation'].sudo()
    today_start = datetime.combine(fields.Date.context_today(camp), datetime.min.time())
    existing = Rec.search([
        ('campaign_id', '=', camp.id),
        ('rec_type', '=', rec_type),
        ('state', '=', 'pending'),
        ('create_date', '>=', today_start),
    ], limit=1)
    if existing:
        return existing
    return Rec.create({
        'campaign_id': camp.id,
        'learning_id': learning.id,
        'rec_type': rec_type,
        'priority': priority,
        'title': title,
        'rationale': rationale,
        'expected_impact': expected_impact,
        'action_payload_json': json.dumps(payload or {}, ensure_ascii=False),
        'state': 'pending',
        'company_id': camp.company_id.id if camp.company_id else env.company.id,
    })


def run_optimization_loop(env, campaign=None, window_days=30):
    """Chạy đầy đủ 6 bước vòng lặp tối ưu sau mỗi đợt chiến dịch."""
    Camp = env['mkt.campaign'].sudo()
    Insight = env['mkt.ads.insight.daily'].sudo()
    WebEv = env['mkt.web.event'].sudo()
    Dispatch = env['mkt.dispatch.queue'].sudo()
    Lead = env['khach_hang.potential_customer'].sudo()
    Learning = env['mkt.learning.log'].sudo()

    camps = campaign if campaign else Camp.search([('state', 'in', ('running', 'done'))])
    if not camps:
        return {'analyzed': 0, 'recommendations': 0}

    now = datetime.utcnow()
    cutoff = now - timedelta(days=int(window_days))
    cutoff_date = cutoff.date()
    # P1-2 FIX: tử số (doanh thu/đơn) và mẫu số (chi phí) dùng CÙNG cửa sổ `window_days`
    attr_map = compute_attributed_revenues(env, attribution_model='last_touch', order_since=cutoff)

    # Re-segment & tính Blended MER toàn công ty trong cùng cửa sổ `window_days`
    Order = env['khach_hang.order'].sudo()
    auto_seg_by_company = {}
    mer_by_company = {}
    for c in camps:
        cid = c.company_id.id if c.company_id else env.company.id
        if cid not in auto_seg_by_company:
            auto_seg_by_company[cid] = _refresh_auto_segments(env, cid)
            c_dom = ['|', ('company_id', '=', False), ('company_id', '=', cid)]
            ord_dom = order_window_domain(cutoff)
            if 'company_id' in Order._fields:
                ord_dom += c_dom
            comp_rev = sum(Order.search(ord_dom).mapped('total_amount'))
            comp_ins_spend = sum(Insight.search(c_dom + [('date', '>=', cutoff_date)]).mapped('spend'))
            disp_c_dom = ['|', ('campaign_id', '=', False), '|', ('campaign_id.company_id', '=', False), ('campaign_id.company_id', '=', cid)]
            comp_disp_spend = sum(Dispatch.search(disp_c_dom + [('create_date', '>=', cutoff)]).mapped('actual_cost'))
            comp_total_spend = comp_ins_spend + comp_disp_spend
            mer_by_company[cid] = round(comp_rev / comp_total_spend, 2) if comp_total_spend > 0 else 0.0

    analyzed = 0
    recs_created = 0

    for camp in camps:
        cid = camp.company_id.id if camp.company_id else env.company.id
        seg_info = auto_seg_by_company[cid]

        # 1. MEASURE
        ins_rows = Insight.search([('campaign_id', '=', camp.id), ('date', '>=', cutoff_date)])
        impressions = sum(ins_rows.mapped('impressions'))
        clicks = sum(ins_rows.mapped('clicks'))
        ins_spend = sum(ins_rows.mapped('spend'))
        media_spend = ins_spend if ins_spend > 0 else float(camp.media_spend or 0.0)

        web_evs = WebEv.search([
            ('campaign_id', '=', camp.id),
            ('is_suspected_bot', '=', False),
            ('occurred_at', '>=', cutoff),
        ])
        sessions = len({e.session_id or e.visitor_id for e in web_evs})
        product_views = len(web_evs.filtered(lambda e: e.event_type == 'view_product'))
        add_to_carts = len(web_evs.filtered(lambda e: e.event_type == 'add_to_cart'))
        pv_visitors = {e.visitor_id for e in web_evs if e.event_type == 'page_view'}
        engaged_visitors = {e.visitor_id for e in web_evs if e.event_type in ('view_product', 'add_to_cart', 'begin_checkout', 'contact_submit', 'purchase')}
        bounce_rate = round(((len(pv_visitors - engaged_visitors)) / len(pv_visitors)) * 100.0, 1) if pv_visitors else 0.0

        disps = Dispatch.search([('campaign_id', '=', camp.id), ('create_date', '>=', cutoff)])
        dispatch_cost = sum(disps.mapped('actual_cost'))
        leads = Lead.search_count([('mkt_campaign_id', '=', camp.id), ('create_date', '>=', cutoff)])

        attr = attr_map.get(camp.id, {'revenue': 0.0, 'order_count': 0.0})
        orders = float(attr.get('order_count', 0.0))
        revenue = float(attr.get('revenue', 0.0))
        total_cost = media_spend + dispatch_cost

        ctr = round((clicks / impressions) * 100.0, 2) if impressions > 0 else 0.0
        atc_rate = round((add_to_carts / max(product_views, sessions, 1)) * 100.0, 1) if (product_views or sessions) else 0.0
        cpl = round(total_cost / leads, 0) if leads > 0 else 0.0
        cpa = round(total_cost / orders, 0) if orders > 0 else 0.0
        roas = round(revenue / media_spend, 2) if media_spend > 0 else 0.0
        roi_pct = round(((revenue - total_cost) / total_cost) * 100.0, 1) if total_cost > 0 else 0.0

        win_ch, win_hr = _find_winning_channel_and_hour(env, camp.id, cutoff)
        win_ab = camp.ab_winner_variant or ''

        # 2. DIAGNOSE
        bottleneck = 'healthy'
        notes = []
        pending_recs = []

        if impressions >= 200 and ctr < 0.8:
            bottleneck = 'low_ctr'
            notes.append(f'CTR thấp ({ctr:.2f}% < 0.8%) trên {impressions:,} lượt hiển thị — nội dung/tệp target chưa đủ thu hút.')
            pending_recs.append((
                'creative_refresh', 'high',
                f'Làm mới Creative A/B cho {camp.code}',
                f'CTR chỉ đạt {ctr:.2f}% (< 0.8%). Đề xuất sinh biến thể nội dung B (khóa Draft chờ duyệt) để thử nghiệm thông điệp mới.',
                'Kỳ vọng tăng CTR thêm +25% đến +45%.',
                {},
            ))

        if bounce_rate >= 70.0 and sessions >= 5:
            if bottleneck == 'healthy':
                bottleneck = 'high_bounce'
            notes.append(f'Tỷ lệ thoát trang cao ({bounce_rate:.1f}% ≥ 70%) — có dấu hiệu lệch thông điệp quảng cáo và trang đích.')
            pending_recs.append((
                'landing_fix', 'medium',
                f'Tối ưu trang đích (Bounce {bounce_rate:.1f}%)',
                f'Có {sessions} phiên nhưng {bounce_rate:.1f}% rời trang mà không xem sản phẩm/gửi form.',
                'Kỳ vọng giảm Bounce 15–20%, tăng Lead cùng ngân sách.',
                {'bounce_rate': bounce_rate},
            ))

        if add_to_carts >= 2 and orders < add_to_carts * 0.3:
            if bottleneck == 'healthy':
                bottleneck = 'cart_abandon'
            notes.append(f'Phát hiện bỏ giỏ hàng: {add_to_carts} lượt thêm giỏ nhưng chỉ {orders:.0f} đơn quy kết.')
            pending_recs.append((
                'cart_recovery', 'high',
                f'Kích hoạt Retargeting Bỏ giỏ hàng ({seg_info["abandon_count"]} KH)',
                f'Có {add_to_carts} lượt add_to_cart nhưng tỷ lệ chốt thấp ({orders:.0f} đơn). Tự gắn tệp "[Auto] Khách bỏ giỏ hàng 2h-72h" để nhắc mua.',
                'Kỳ vọng thu hồi 8–15% doanh thu giỏ bỏ quên.',
                {'abandon_count': seg_info['abandon_count']},
            ))

        if leads >= 5 and (orders / leads) < 0.05:
            if bottleneck == 'healthy':
                bottleneck = 'low_lead_quality'
            notes.append(f'Tỷ lệ chốt Lead thấp ({orders:.0f}/{leads} = {(orders / leads) * 100:.1f}% < 5%) — nghi ngờ Lead rác từ Ads.')
            pending_recs.append((
                'capi_qualified_only', 'high',
                'Lọc Lead rác: Chỉ bắn CAPI QualifiedLead/Purchase',
                f'Đã thu {leads} Lead nhưng chỉ chốt {orders:.0f} đơn. Nên bật chế độ capi_qualified_only để ép thuật toán Meta tìm đúng khách có khả năng mua.',
                'Kỳ vọng giảm 20–35% chi phí trên mỗi đơn hàng thật (CPA).',
                {},
            ))

        blended_mer = mer_by_company.get(cid, 0.0)
        days_running = (now - camp.start_date).days if camp.start_date else 0
        min_days = int(getattr(camp, 'min_learning_days', 3) or 0)
        target_roas = float(getattr(camp, 'target_roas', 3.0) or 3.0)
        learning_phase_ready = bool((days_running >= min_days) and (orders >= 2 or clicks >= 50 or leads >= 5))

        if media_spend > 0 and roas >= target_roas:
            if not learning_phase_ready:
                notes.append(
                    f'ROAS đạt {roas:.2f}x (≥ mục tiêu {target_roas:.1f}x) nhưng chiến dịch đang trong Learning Phase '
                    f'({days_running}/{min_days} ngày, {orders:.0f} đơn, {clicks} click) — tạm giữ ngân sách tránh reset thuật toán Ads.'
                )
            elif blended_mer > 0 and blended_mer < 1.5:
                notes.append(
                    f'ROAS nền tảng cao ({roas:.2f}x) nhưng Blended MER toàn hệ thống thấp ({blended_mer:.2f}x < 1.5x) '
                    f'— cảnh báo nguy cơ ăn thịt kênh tự nhiên (cannibalization), chưa nên mở rộng ngân sách.'
                )
            else:
                if bottleneck == 'healthy':
                    bottleneck = 'high_roas_scale'
                notes.append(f'ROAS rất tốt ({roas:.2f}x ≥ mục tiêu {target_roas:.1f}x, MER {blended_mer:.2f}x) với doanh thu {revenue:,.0f} ₫ trên {media_spend:,.0f} ₫ chi phí Ads.')
                pending_recs.append((
                    'budget_shift', 'medium',
                    f'Mở rộng ngân sách an toàn +15% (ROAS {roas:.2f}x)',
                    f'Chiến dịch đã qua Learning Phase ({days_running} ngày) và sinh lời vượt mục tiêu (ROAS {roas:.2f}x / {target_roas:.1f}x, MER {blended_mer:.2f}x, ROI {roi_pct:.1f}%). Tăng nhẹ +15% tránh làm sốc đấu giá.',
                    f'Dự kiến tăng thêm khoảng {round(revenue * 0.12):,.0f} ₫ doanh thu.',
                    {'scale_pct': 0.15},
                ))

        if seg_info['exclude_count'] > 0:
            pending_recs.append((
                'exclude_audience', 'low',
                f'Đồng bộ Exclusion Audience ({seg_info["exclude_count"]} KH)',
                'Loại khách đã mua 30 ngày / đang khiếu nại CX âm / DNC khỏi quảng cáo tìm khách mới để tránh đốt ngân sách.',
                'Tiết kiệm ~10–15% chi phí hiển thị lặp không cần thiết.',
                {'exclude_count': seg_info['exclude_count']},
            ))

        summary = ' | '.join(notes) if notes else (
            f'Chiến dịch đang vận hành ổn định. Kênh hiệu quả nhất: {win_ch.upper()}, giờ vàng: {win_hr} (VN).'
        )
        lp_label = 'ĐÃ QUA' if learning_phase_ready else f'ĐANG HỌC ({days_running}/{min_days} ngày)'
        top_action = pending_recs[0][2] if pending_recs else 'Tiếp tục theo dõi ổn định'
        ai_narrative = (
            f'Chẩn đoán {camp.code}: {bottleneck.upper()} | Learning Phase: {lp_label}.\n'
            f'Hiệu suất: ROAS {roas:.2f}x (Mục tiêu {target_roas:.1f}x) • Blended MER {blended_mer:.2f}x • Kênh thắng: {win_ch.upper()} ({win_hr} VN).\n'
            f'Hành động ưu tiên tiếp theo: {top_action}.'
        )

        # 3. LEARN
        learning = Learning.create({
            'campaign_id': camp.id,
            'analyzed_at': fields.Datetime.now(),
            'window_days': int(window_days),
            'impressions': impressions,
            'clicks': clicks,
            'sessions': sessions,
            'product_views': product_views,
            'add_to_carts': add_to_carts,
            'leads': leads,
            'orders': orders,
            'media_spend': media_spend,
            'dispatch_cost': dispatch_cost,
            'revenue': revenue,
            'ctr': ctr,
            'bounce_rate': bounce_rate,
            'atc_rate': atc_rate,
            'cpl': cpl,
            'cpa': cpa,
            'roas': roas,
            'roi_pct': roi_pct,
            'blended_mer': blended_mer,
            'learning_phase_ready': learning_phase_ready,
            'winning_channel': win_ch,
            'winning_hour_vn': win_hr,
            'winning_ab_variant': win_ab,
            'bottleneck_code': bottleneck,
            'diagnosis_summary': summary,
            'ai_narrative': ai_narrative,
            'company_id': cid,
        })
        analyzed += 1

        # 5. RECOMMEND (Human-in-the-loop)
        for rec_type, prio, title, rationale, impact, payload in pending_recs:
            _create_rec_if_new(env, camp, learning, rec_type, prio, title, rationale, impact, payload)
            recs_created += 1

    _logger.info('[MKT Optimizer] Analyzed %s campaigns, ensured %s recommendations.', analyzed, recs_created)
    return {'analyzed': analyzed, 'recommendations': recs_created}
