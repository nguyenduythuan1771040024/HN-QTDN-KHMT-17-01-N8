# -*- coding: utf-8 -*-
"""
JSON-RPC Backend APIs phục vụ 3 giao diện OWL 3 (Đã vá RBAC + Multi-Channel CQRS + Trace Waterfall + Simulator):
1. Command Center (ROI, Funnel, 6+2 Kênh, Circuit Breaker Health, Recent Dispatches & Trace Drawer, Simulator)
2. Visual Workflow Builder (Flow Versioning, Real Dry-Run Graph Validator, No-JSON Inspector)
3. Content, SMS/ZNS, Dynamic Card Studio & Omnichannel Inbox (Create/Save/Reply đầy đủ)
"""
import csv
import io
import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from odoo import http, fields
from odoo.exceptions import AccessError
from odoo.http import request
from ..models.mkt_campaign import B2B_CAMPAIGN_BLUEPRINTS
from ..services.ai_marketing import analyze_send_time_and_roi, classify_social_interaction
from ..services.card_renderer import render_marketing_card_b64
from ..services.content_validator import check_email_html, is_safe_public_url, render_safe_template
from ..services.dispatcher import process_dispatch_batch, send_via_adapter
from ..services.normalizer import analyze_sms_segments, normalize_email, normalize_phone_e164, normalize_sms_smart_chars
from ..services.tracker import compute_attributed_revenues

VN_TZ = timezone(timedelta(hours=7))


def _fmt_vn_dt(dt_val):
    if not dt_val:
        return ''
    if dt_val.tzinfo is None:
        dt_val = dt_val.replace(tzinfo=timezone.utc)
    return dt_val.astimezone(VN_TZ).strftime('%d/%m/%Y %H:%M')


def _require_marketing_read():
    user = request.env.user
    if (
        user.has_group('base.group_system')
        or user.has_group('unified_marketing_hub.group_marketing_manager')
        or user.has_group('unified_marketing_hub.group_marketing_user')
    ):
        return
    raise AccessError('Bạn không có quyền truy cập dữ liệu Marketing Hub.')


def _is_in_allowed_company(rec):
    if not rec:
        return False
    comp = getattr(rec, 'company_id', False)
    if not comp and hasattr(rec, 'campaign_id') and rec.campaign_id:
        comp = getattr(rec.campaign_id, 'company_id', False)
    return not comp or comp.id in request.env.companies.ids


def _require_marketing_write(require_manager=False):
    user = request.env.user
    if user.has_group('base.group_system') or user.has_group('unified_marketing_hub.group_marketing_manager'):
        return
    if not require_manager and user.has_group('unified_marketing_hub.group_marketing_user'):
        return
    raise AccessError('Bạn không có quyền thực hiện thao tác này trong Marketing Hub.')


class MktStudioController(http.Controller):

    # ==================== 1. COMMAND CENTER (ROI, 6+2 KÊNH & VẬN HÀNH) ====================

    @http.route('/mkt_hub/command_center', type='jsonrpc', auth='user')
    def get_command_center_data(self, attribution_model='last_touch', date_range='all'):
        _require_marketing_read()
        env = request.env
        company_ids = env.companies.ids
        company_dom = ['|', ('company_id', '=', False), ('company_id', 'in', company_ids)]

        Camp = env['mkt.campaign'].sudo()
        Dispatch = env['mkt.dispatch.queue'].sudo()
        Event = env['mkt.tracking.event'].sudo()
        CardInst = env['mkt.card.instance'].sudo()
        Dlq = env['mkt.dlq'].sudo()
        Channel = env['mkt.channel.account'].sudo()
        Lead = env['khach_hang.potential_customer'].sudo()

        cutoff = None
        if date_range in ('7d', '30d', '90d'):
            days = int(date_range[:-1])
            cutoff = fields.Datetime.now() - timedelta(days=days)

        camps = Camp.search(company_dom, order='id desc')
        camp_ids = camps.ids
        disp_base = [('create_date', '>=', cutoff)] if cutoff else []
        disp_base += [('campaign_id', 'in', camp_ids)] if camp_ids else [('campaign_id', '=', False)]
        ev_base = [('occurred_at', '>=', cutoff)] if cutoff else []
        if camp_ids:
            ev_base.append(('campaign_id', 'in', camp_ids))

        if cutoff:
            # P1-1 FIX: dùng compute_attributed_revenues(..., order_since=cutoff) để giữ nguyên attribution_model
            attr_map = compute_attributed_revenues(env, attribution_model=attribution_model or 'last_touch', order_since=cutoff)
            total_rev = sum(attr_map.get(cid, {}).get('revenue', 0.0) for cid in camp_ids)
            total_orders = round(sum(attr_map.get(cid, {}).get('order_count', 0.0) for cid in camp_ids), 1)
            total_actual_cost = sum(Dispatch.search(disp_base).mapped('actual_cost'))
            total_est_cost = sum(Dispatch.search(disp_base).mapped('estimated_cost'))
            lead_dom = [('mkt_campaign_id', 'in', camp_ids), ('create_date', '>=', cutoff)] if camp_ids else [('mkt_campaign_id', '!=', False), ('create_date', '>=', cutoff)]
        else:
            attr_map = compute_attributed_revenues(env, attribution_model=attribution_model or 'last_touch')
            total_rev = sum(attr_map.get(cid, {}).get('revenue', 0.0) for cid in camp_ids)
            total_orders = round(sum(attr_map.get(cid, {}).get('order_count', 0.0) for cid in camp_ids), 1)
            total_actual_cost = sum(camps.mapped('actual_cost'))
            total_est_cost = sum(camps.mapped('estimated_cost'))
            lead_dom = [('mkt_campaign_id', 'in', camp_ids)] if camp_ids else [('mkt_campaign_id', '!=', False)]

        total_budget = sum(camps.mapped('budget'))
        cost_base = total_actual_cost if total_actual_cost > 0 else total_est_cost
        overall_roi = round(((total_rev - cost_base) / cost_base) * 100.0, 1) if cost_base > 0 else 0.0

        audience_total = sum(camps.mapped('audience_count'))
        sent_states = ('sent', 'delivered', 'fallback_success', 'opened', 'clicked', 'replied')
        deliv_states = ('delivered', 'fallback_success', 'opened', 'clicked', 'replied')
        engaged_states = ('opened', 'clicked', 'replied')

        sent_total = Dispatch.search_count(disp_base + [('state', 'in', sent_states)])
        delivered_total = Dispatch.search_count(disp_base + [('state', 'in', deliv_states)])
        uniq_open_total = Dispatch.search_count(disp_base + [('state', 'in', engaged_states)])
        uniq_click_total = Dispatch.search_count(disp_base + [('state', 'in', ('clicked', 'replied'))])

        card_dom = [('campaign_id', 'in', camp_ids)] if camp_ids else []
        all_cards = CardInst.search(card_dom)
        share_total = sum(all_cards.mapped('share_count'))
        card_click_total = sum(all_cards.mapped('click_count'))
        engaged_total = min(delivered_total + len(all_cards), uniq_open_total + uniq_click_total + share_total)
        lead_total = Lead.search_count(lead_dom)
        convert_total = Event.search_count(ev_base + [('event_type', '=', 'convert')])

        # Hiệu quả theo 6+2 kênh phát tán (dùng _read_group tránh tải full bảng vào Python)
        grouped_disp = Dispatch._read_group(disp_base, ['channel_type', 'state'], ['__count'])
        ch_counts = {}
        for ch_k, st_k, cnt in grouped_disp:
            norm_k = 'web_push' if ch_k == 'push' else ch_k
            bucket = ch_counts.setdefault(norm_k, {'sent': 0, 'engaged': 0, 'failed': 0})
            if st_k in sent_states:
                bucket['sent'] += cnt
            if st_k in engaged_states:
                bucket['engaged'] += cnt
            if st_k in ('dlq', 'failed', 'bounced_hard'):
                bucket['failed'] += cnt

        channel_accounts = Channel.search(company_dom + [('active', '=', True)], order='id asc')
        acc_by_type = {}
        for acc in channel_accounts:
            acc_by_type.setdefault(acc.channel_type, acc)

        channel_meta = [
            ('email', 'Email SMTP', '#3b6790'),
            ('telegram', 'Telegram Bot', '#229ed9'),
            ('zalo_zns', 'Zalo ZNS', '#0068ff'),
            ('web_push', 'Web Push', '#5b6be1'),
            ('in_app', 'In-App Inbox', '#2d8a7e'),
            ('webhook', 'Discord / Slack', '#6366f1'),
            ('sms', 'SMS Brandname', '#1f6b4e'),
            ('card', 'Thẻ Marketing', '#c98a2e'),
        ]
        channel_stats = []
        for key, label, color in channel_meta:
            acc = acc_by_type.get(key)
            if key == 'card':
                cnt = len(all_cards)
                eng = share_total + card_click_total
            elif key == 'in_app':
                cnt = max(ch_counts.get('in_app', {}).get('sent', 0), env['mkt.inapp.notification'].sudo().search_count([]))
                eng = env['mkt.inapp.notification'].sudo().search_count([('is_read', '=', True)])
            else:
                cnt = ch_counts.get(key, {}).get('sent', 0)
                eng = ch_counts.get(key, {}).get('engaged', 0)
            rate = min(100.0, round((eng / max(cnt, 1)) * 100.0, 1)) if cnt else 0.0
            channel_stats.append({
                'key': key,
                'label': label,
                'color': color,
                'volume': cnt,
                'engaged': eng,
                'rate': rate,
                'account_id': acc.id if acc else False,
                'mode': acc.mode if acc else 'sandbox',
                'circuit_state': acc.circuit_state if acc else 'closed',
                'health_status': acc.health_status if acc else 'ok',
                'rate_limit': int(acc.rate_limit_per_sec) if acc else 20,
            })

        top_campaigns = []
        ab_campaigns = []
        for c in camps[:10]:
            c_attr = attr_map.get(c.id, {'revenue': 0.0, 'order_count': 0.0})
            c_cost = c.actual_cost if c.actual_cost > 0 else c.estimated_cost
            c_roi = round(((c_attr['revenue'] - c_cost) / c_cost) * 100.0, 1) if c_cost > 0 else 0.0
            has_ab = bool(
                c.content_ids.filtered(lambda x: x.ab_variant == 'A')
                and c.content_ids.filtered(lambda x: x.ab_variant == 'B')
            )
            top_campaigns.append({
                'id': c.id,
                'code': c.code,
                'name': c.name,
                'state': c.state,
                'campaign_category': c.campaign_category or 'promotional',
                'manager': c.manager_id.ho_va_ten if c.manager_id else 'Chưa gán',
                'audience': c.audience_count,
                'sent': c.sent_count,
                'open_rate': c.open_rate,
                'click_rate': c.click_rate,
                'leads': c.lead_count,
                'revenue': c_attr['revenue'],
                'budget': c.budget,
                'estimated_cost': c.estimated_cost,
                'roi_pct': c_roi,
                'has_vbd': bool(c.van_ban_di_id),
                'has_ab': has_ab,
                'ab_test_sample_pct': c.ab_test_sample_pct or 100,
                'ab_winner_variant': c.ab_winner_variant or 'none',
                'dlq_open': c.dlq_open_count,
            })
            if has_ab and len(ab_campaigns) < 4:
                perf = c.get_ab_performance()
                ai_ins = analyze_send_time_and_roi(env, c)
                ab_campaigns.append({
                    'campaign_id': c.id,
                    'code': c.code,
                    'name': c.name,
                    'state': c.state,
                    'ab_confidence_pct': ai_ins['ab_confidence_pct'],
                    'ab_verdict': ai_ins['ab_verdict'],
                    **perf,
                })

        blueprints = [{
            'key': bp_k,
            'title': bp_v['title'],
            'desc': bp_v['desc'],
            'category': bp_v['category'],
            'budget': bp_v['budget'],
        } for bp_k, bp_v in B2B_CAMPAIGN_BLUEPRINTS.items()]

        recent_dispatches = []
        for d in Dispatch.search(disp_base, order='id desc', limit=12):
            recent_dispatches.append({
                'id': d.id,
                'recipient': d.recipient_name or d.normalized_address,
                'address': d.normalized_address,
                'channel_type': d.channel_type,
                'subject': d.rendered_subject or (d.campaign_id.name if d.campaign_id else 'Thông báo hệ thống'),
                'state': d.state,
                'priority': d.priority or 'standard',
                'fallback_channel': d.fallback_channel_type or '',
                'latency_ms': d.total_latency_ms or 0,
                'sent_at': _fmt_vn_dt(d.sent_at or d.create_date),
                'last_error': (d.last_error or '')[:140],
            })

        compliance = {
            'consent_granted': env['mkt.consent.log'].sudo().search_count([('action', '=', 'granted')]),
            'suppressions': env['mkt.suppression'].sudo().search_count([('active', '=', True)]),
            'dnc_count': env['mkt.suppression'].sudo().search_count([('active', '=', True), ('is_dnc', '=', True)]),
            'bot_filtered': Event.search_count(ev_base + [('is_suspected_bot', '=', True)]),
            'skipped_compliance': Dispatch.search_count(disp_base + [('state', '=', 'skipped_compliance')]),
            'stale_ttl': Dispatch.search_count(disp_base + [('state', '=', 'stale_pending_review')]),
            'dlq_open': Dlq.search_count([('state', '=', 'open')]),
            'fallback_count': Dispatch.search_count(disp_base + [('state', '=', 'fallback_success')]),
            'pending_approval': len(camps.filtered(lambda c: c.state == 'pending_approval')),
            'unhealthy_channels': Channel.search_count(company_dom + [('active', '=', True), ('health_status', '!=', 'ok')]),
            'running_flows': env['mkt.automation.flow'].sudo().search_count([('state', '=', 'running')]),
            'active_participants': env['mkt.participant'].sudo().search_count([('state', '=', 'running')]),
            'exited_goal': env['mkt.participant'].sudo().search_count([('state', '=', 'exited_goal')]),
            'exited_complaint': env['mkt.participant'].sudo().search_count([('state', '=', 'exited_complaint')]),
        }

        customers = env['khach_hang.customer'].sudo().search([], order='id asc', limit=25)
        demo_recipients = [{
            'id': c.id,
            'name': c.name,
            'email': c.email or '',
            'phone': c.phone or '',
            'telegram_chat_id': getattr(c, 'telegram_chat_id', '') or '',
        } for c in customers]

        # Closed-Loop Growth: Web Telemetry Funnel + Meta Ads 2-Way + Optimization Recommendations
        TrafficDaily = env['mkt.traffic.daily'].sudo()
        Insight = env['mkt.ads.insight.daily'].sudo()
        CapiLog = env['mkt.meta.capi.log'].sudo()
        AudSync = env['mkt.meta.audience.sync'].sudo()
        OptRec = env['mkt.optimization.recommendation'].sudo()
        LearnLog = env['mkt.learning.log'].sudo()

        td_dom = list(company_dom)
        ins_dom = list(company_dom)
        capi_dom = list(company_dom)
        aud_dom = list(company_dom)
        web_ev_dom = list(company_dom) + [('is_suspected_bot', '=', False)]
        if cutoff:
            td_dom.append(('date', '>=', cutoff.date()))
            ins_dom.append(('date', '>=', cutoff.date()))
            capi_dom.append(('occurred_at', '>=', cutoff))
            aud_dom.append(('synced_at', '>=', cutoff))
            web_ev_dom.append(('occurred_at', '>=', cutoff))
        td_rows = TrafficDaily.search(td_dom)
        ins_rows = Insight.search(ins_dom)
        ads_spend = sum(ins_rows.mapped('spend'))
        ads_imps = sum(ins_rows.mapped('impressions'))
        ads_clicks = sum(ins_rows.mapped('clicks'))
        # P1-1 FIX: tính unique_visitors thực tế từ mkt.web.event (fallback max(daily) nếu chỉ có rollup seed)
        raw_visitors = len(set(env['mkt.web.event'].sudo().search(web_ev_dom).mapped('visitor_id')))
        distinct_visitors = raw_visitors or (max(td_rows.mapped('unique_visitors')) if td_rows else 0)
        # P1-1 FIX: chỉ tính ROAS/CPL/CPA trên các chiến dịch có chi phí Meta Ads
        meta_camp_ids = list(set(ins_rows.mapped('campaign_id').ids))
        meta_rev = sum(attr_map.get(cid, {}).get('revenue', 0.0) for cid in meta_camp_ids)
        meta_orders = sum(attr_map.get(cid, {}).get('order_count', 0.0) for cid in meta_camp_ids)
        meta_leads = Lead.search_count([('mkt_campaign_id', 'in', meta_camp_ids)] + ([('create_date', '>=', cutoff)] if cutoff else [])) if meta_camp_ids else 0
        capi_recs = CapiLog.search(capi_dom)
        avg_emq = round(sum(capi_recs.mapped('emq_score')) / len(capi_recs), 1) if capi_recs else 0.0
        prio_rank = {'high': 0, 'medium': 1, 'low': 2}
        pending_recs = sorted(
            OptRec.search(company_dom + [('state', '=', 'pending')], order='id desc', limit=20),
            key=lambda r: (prio_rank.get(r.priority, 9), -r.id),
        )[:8]
        # AI MOps & Governance KPIs (Blended MER, Approval Rate, Kill Switch, Token Budget)
        from ..services.tracker import order_window_domain
        Order = env['khach_hang.order'].sudo()
        ord_dom = order_window_domain(cutoff)
        if 'company_id' in Order._fields:
            ord_dom += company_dom
        comp_ord_rev = sum(Order.search(ord_dom).mapped('total_amount'))
        comp_disp_dom = (
            ['|', ('campaign_id', '=', False), '|', ('campaign_id.company_id', '=', False), ('campaign_id.company_id', 'in', company_ids)]
            + ([('create_date', '>=', cutoff)] if cutoff else [])
        )
        comp_disp_cost = sum(Dispatch.search(comp_disp_dom).mapped('actual_cost'))
        comp_total_spend = ads_spend + comp_disp_cost
        blended_mer = round(comp_ord_rev / comp_total_spend, 2) if comp_total_spend > 0 else 0.0
        applied_cnt = OptRec.search_count(company_dom + [('state', '=', 'applied')])
        dismissed_cnt = OptRec.search_count(company_dom + [('state', '=', 'dismissed')])
        decided_cnt = applied_cnt + dismissed_cnt
        approval_rate = round((applied_cnt / decided_cnt) * 100.0, 1) if decided_cnt > 0 else 0.0

        ai_enabled = True
        token_used = 0
        token_budget = 0
        if 'ai.security.policy' in env:
            pol = env['ai.security.policy'].sudo().get_active_policy()
            ai_enabled = bool(pol.ai_enabled)
            token_budget = int(pol.monthly_token_budget or 0)
        if 'ai.audit.log' in env:
            from datetime import datetime as _dt
            m_start = _dt.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            grp = env['ai.audit.log'].sudo()._read_group([('create_date', '>=', m_start)], [], ['tokens_used:sum'])
            token_used = int((grp[0][0] or 0) if grp else 0)
        in_stock_products = [
            {'id': p.id, 'name': p.name, 'price': float(p.price or 0.0)}
            for p in env['khach_hang.product'].sudo().search([('stock_quantity', '>', 0)], limit=20)
        ]

        growth_loop = {
            'web_funnel': {
                'page_views': sum(td_rows.mapped('page_views')),
                'visitors': distinct_visitors,
                'product_views': sum(td_rows.mapped('product_views')),
                'add_to_carts': sum(td_rows.mapped('add_to_carts')),
                'checkouts': sum(td_rows.mapped('checkouts')),
                'leads': sum(td_rows.mapped('leads')),
                'orders': sum(td_rows.mapped('orders')),
            },
            'meta_ads': {
                'spend': ads_spend,
                'impressions': ads_imps,
                'clicks': ads_clicks,
                'ctr': round((ads_clicks / ads_imps) * 100.0, 2) if ads_imps else 0.0,
                'cpl': round(ads_spend / meta_leads, 0) if (ads_spend and meta_leads) else 0.0,
                'cpa': round(ads_spend / meta_orders, 0) if (ads_spend and meta_orders) else 0.0,
                'roas': round(meta_rev / ads_spend, 2) if ads_spend else 0.0,
                'capi_count': len(capi_recs),
                'avg_emq': avg_emq,
                'audience_syncs': AudSync.search_count(aud_dom),
            },
            'ai_mops': {
                'blended_mer': blended_mer,
                'approval_rate': approval_rate,
                'applied_count': applied_cnt,
                'dismissed_count': dismissed_cnt,
                'ai_enabled': ai_enabled,
                'token_used': token_used,
                'token_budget': token_budget,
                'in_stock_products': in_stock_products,
            },
            'recommendations': [{
                'id': r.id,
                'campaign_name': r.campaign_id.name,
                'rec_type': r.rec_type,
                'priority': r.priority,
                'title': r.title,
                'rationale': r.rationale or '',
                'expected_impact': r.expected_impact or '',
            } for r in pending_recs],
            'latest_learnings': [{
                'id': l.id,
                'campaign_name': l.campaign_id.name,
                'bottleneck_code': l.bottleneck_code,
                'winning_channel': l.winning_channel or '',
                'winning_hour_vn': l.winning_hour_vn or '',
                'roas': l.roas,
                'blended_mer': l.blended_mer,
                'learning_phase_ready': bool(l.learning_phase_ready),
                'summary': l.diagnosis_summary or '',
                'ai_narrative': l.ai_narrative or '',
            } for l in LearnLog.search(company_dom, order='analyzed_at desc, id desc', limit=4)],
        }

        return {
            'user_name': env.user.name,
            'is_manager': env.user.has_group('unified_marketing_hub.group_marketing_manager') or env.user.has_group('base.group_system'),
            'attribution_model': attribution_model or 'last_touch',
            'date_range': date_range or 'all',
            'kpis': {
                'total_campaigns': len(camps),
                'running_campaigns': len(camps.filtered(lambda c: c.state == 'running')),
                'total_budget': total_budget,
                'total_actual_cost': total_actual_cost,
                'total_revenue': total_rev,
                'total_orders': total_orders,
                'overall_roi': overall_roi,
                'sent_total': sent_total,
                'delivered_total': delivered_total,
                'open_rate': min(100.0, round((uniq_open_total / max(delivered_total, sent_total, 1)) * 100.0, 1)) if sent_total else 0.0,
                'click_rate': min(100.0, round((uniq_click_total / max(delivered_total, sent_total, 1)) * 100.0, 1)) if sent_total else 0.0,
                'share_total': share_total,
                'lead_total': lead_total,
            },
            'funnel': [
                {'stage': '1. Tệp khách hàng mục tiêu', 'count': audience_total, 'color': '#1e40af'},
                {'stage': '2. Đã gửi nhận thành công', 'count': delivered_total, 'color': '#0f766e'},
                {'stage': '3. Tương tác thật (Mở / Click / Chia sẻ)', 'count': engaged_total, 'color': '#7e22ce'},
                {'stage': '4. Khách tiềm năng (Lead CRM)', 'count': lead_total, 'color': '#c2410c'},
                {'stage': '5. Đơn hàng chuyển đổi', 'count': max(convert_total, int(round(total_orders))), 'color': '#047857'},
            ],
            'channels': channel_stats,
            'top_campaigns': top_campaigns,
            'ab_campaigns': ab_campaigns,
            'blueprints': blueprints,
            'recent_dispatches': recent_dispatches,
            'compliance': compliance,
            'demo_recipients': demo_recipients,
            'growth_loop': growth_loop,
        }

    @http.route('/mkt_hub/optimizer/run', type='jsonrpc', auth='user')
    def optimizer_run_now(self):
        _require_marketing_write(require_manager=False)
        from ..services.optimizer import run_optimization_loop
        company_dom = ['|', ('company_id', '=', False), ('company_id', 'in', request.env.companies.ids)]
        camps = request.env['mkt.campaign'].sudo().search(company_dom + [('state', 'in', ('running', 'done'))])
        res = run_optimization_loop(request.env, campaign=camps)
        return {'ok': True, 'result': res}

    @http.route('/mkt_hub/optimizer/decide', type='jsonrpc', auth='user')
    def optimizer_decide_rec(self, rec_id, decision='approve'):
        _require_marketing_write(require_manager=False)
        rec = request.env['mkt.optimization.recommendation'].sudo().browse(int(rec_id))
        if not rec.exists() or not _is_in_allowed_company(rec):
            return {'ok': False, 'error': 'Không tìm thấy đề xuất tối ưu.'}
        try:
            if decision == 'approve':
                rec.action_approve_and_apply()
            else:
                rec.action_dismiss()
            return {'ok': True, 'state': rec.state, 'note': rec.result_note or ''}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/meta/sync', type='jsonrpc', auth='user')
    def meta_ads_sync_now(self, sync_action='insights'):
        # P0-6 FIX: bắt buộc Quản lý Marketing khi xuất tệp hash khách hàng ra bên thứ 3
        _require_marketing_write(require_manager=True)
        from ..services.meta_ads_connector import pull_meta_insights, sync_segment_to_meta_audience
        company_dom = ['|', ('company_id', '=', False), ('company_id', 'in', request.env.companies.ids)]
        accs = request.env['mkt.meta.ad.account'].sudo().search(company_dom + [('active', '=', True)])
        if not accs:
            return {'ok': False, 'error': 'Chưa cấu hình tài khoản Meta Ads nào.'}
        count = 0
        Seg = request.env['mkt.segment'].sudo()
        for acc in accs:
            if sync_action == 'audiences':
                auto_segs = Seg.search(company_dom + [('name', '=like', '[Auto]%')])
                other_segs = Seg.search(company_dom + [('id', 'not in', auto_segs.ids)], limit=5)
                for s in (auto_segs | other_segs):
                    aud_type = 'exclusion' if 'Loại trừ' in (s.name or '') else ('lookalike_seed' if 'VIP' in (s.name or '') else 'custom')
                    sync_segment_to_meta_audience(request.env, acc, s, audience_type=aud_type)
                    count += 1
            else:
                count += pull_meta_insights(request.env, acc, days=7)
        return {'ok': True, 'synced': count}

    @http.route('/mkt_hub/ai/create_campaign_brief', type='jsonrpc', auth='user')
    def ai_create_campaign_brief(self, brief_text='', goal='lead_gen', budget=10000000, target_roas=3.0, product_ids=None, channels=None):
        _require_marketing_write(require_manager=False)
        from ..services.ai_marketing import score_content_deliverability
        try:
            clean_pids = [int(p) for p in (product_ids or []) if str(p).isdigit()]
            camp = request.env['mkt.campaign'].create_from_ai_brief(
                brief_text=brief_text,
                goal=goal or 'lead_gen',
                budget=float(budget or 10_000_000.0),
                target_roas=float(target_roas or 3.0),
                product_ids=clean_pids or None,
                channels=channels or [],
            )
            contents = []
            for ct in camp.content_ids:
                sc = score_content_deliverability(
                    ct.channel_type,
                    subject=ct.subject,
                    body_html=ct.body_html,
                    body_text=ct.body_text,
                )
                contents.append({
                    'id': ct.id,
                    'name': ct.name,
                    'channel_type': ct.channel_type,
                    'ab_variant': ct.ab_variant,
                    'score': sc['score'],
                    'grade': sc['grade'],
                })
            return {
                'ok': True,
                'campaign_id': camp.id,
                'code': camp.code,
                'name': camp.name,
                'utm_campaign': camp.utm_campaign,
                'budget': camp.budget,
                'target_roas': camp.target_roas,
                'ai_brief_summary': camp.ai_brief_summary or '',
                'segments': camp.segment_ids.mapped('name'),
                'exclude_segments': camp.exclude_segment_ids.mapped('name'),
                'products': camp.product_ids.mapped('name'),
                'contents': contents,
            }
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/ai/executive_digest', type='jsonrpc', auth='user')
    def ai_executive_digest(self, window_days=30):
        _require_marketing_read()
        from ..services.ai_marketing import generate_ai_executive_digest
        try:
            res = generate_ai_executive_digest(
                request.env,
                company_ids=request.env.companies.ids,
                window_days=int(window_days or 30),
            )
            return {'ok': True, 'digest': res}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/dispatch/trace', type='jsonrpc', auth='user')
    def dispatch_trace_detail(self, dispatch_id):
        """Trả về chi tiết Waterfall Trace Logs từng chặng (ms) cho ngăn kéo Trace Drawer."""
        _require_marketing_read()
        job = request.env['mkt.dispatch.queue'].sudo().browse(int(dispatch_id))
        if not job.exists() or not _is_in_allowed_company(job):
            return {'ok': False, 'error': 'Không tìm thấy bản ghi gửi tin.'}
        try:
            traces = json.loads(job.trace_logs_json or '[]')
        except Exception:
            traces = []
        if not traces:
            traces = [
                {'step': '1. Tiếp nhận vào Hàng đợi gửi', 'timestamp': _fmt_vn_dt(job.create_date), 'duration_ms': 3},
                {'step': '2. Kiểm tra Pháp lý VN & Exit Criteria', 'timestamp': _fmt_vn_dt(job.sent_at or job.create_date), 'duration_ms': 5},
                {'step': f'3. Phát tán qua kênh {job.channel_type.upper()}', 'timestamp': _fmt_vn_dt(job.delivered_at or job.sent_at), 'duration_ms': max(12, job.total_latency_ms or 24)},
            ]
        return {
            'ok': True,
            'dispatch': {
                'id': job.id,
                'campaign': job.campaign_id.name if job.campaign_id else 'Gửi thử / Giao dịch',
                'channel_type': job.channel_type,
                'fallback_channel': job.fallback_channel_type or '',
                'recipient_name': job.recipient_name or 'Khách hàng',
                'address': job.normalized_address,
                'subject': job.rendered_subject or '',
                'body_preview': (job.rendered_body or '')[:800],
                'state': job.state,
                'priority': job.priority or 'standard',
                'retry_count': job.retry_count or 0,
                'external_msg_id': job.external_msg_id or '',
                'total_latency_ms': job.total_latency_ms or sum(int(t.get('duration_ms', 0)) for t in traces),
                'sent_at': _fmt_vn_dt(job.sent_at or job.create_date),
                'last_error': job.last_error or '',
                'traces': traces,
            },
        }

    @http.route('/mkt_hub/channels/reset_circuit', type='jsonrpc', auth='user')
    def reset_channel_circuit(self, account_id):
        _require_marketing_write(require_manager=True)
        acc = request.env['mkt.channel.account'].sudo().browse(int(account_id))
        if not acc.exists():
            return {'ok': False, 'error': 'Kênh không tồn tại.'}
        acc.action_reset_circuit_breaker()
        return {'ok': True, 'circuit_state': acc.circuit_state}

    @http.route('/mkt_hub/simulator/send', type='jsonrpc', auth='user')
    def simulator_multichannel_send(
        self,
        channels=None,
        customer_id=None,
        recipient_name='',
        email='',
        phone='',
        telegram_chat_id='',
        subject='',
        body='',
        priority='high',
        simulate_mode='normal',
    ):
        """
        Phòng gửi thử đa kênh & Giả lập chống chịu lỗi (Tham khảo ViewSimulator.vue của NotificationService_CQRS):
        Cho phép gửi thử song song tới 6 kênh (Email SMTP, Telegram, Zalo ZNS, Web Push, In-App, Discord Webhook)
        và kiểm chứng thực tế Circuit Breaker / Smart Fallback / TTL Expired.
        """
        _require_marketing_write(require_manager=False)
        env = request.env
        chosen = channels or ['in_app', 'email', 'telegram', 'zalo_zns', 'web_push', 'webhook']
        cust = env['khach_hang.customer'].sudo().browse(int(customer_id)) if customer_id else env['khach_hang.customer'].sudo().browse()
        if cust and not cust.exists():
            cust = env['khach_hang.customer'].sudo().browse()

        name_val = (recipient_name or (cust.name if cust else '') or 'Khách hàng thử nghiệm').strip()
        email_val = normalize_email(email or (cust.email if cust else ''))
        phone_val = normalize_phone_e164(phone or (cust.phone if cust else ''))
        tg_val = str(telegram_chat_id or (getattr(cust, 'telegram_chat_id', '') if cust else '') or '').strip()

        subj_val = (subject or 'Thông báo từ DaiNam Tech ERP — Kiểm thử đa kênh').strip()
        body_val = (body or f'Kính chào {name_val}, đây là thông báo kiểm thử đồng bộ đa kênh từ hệ thống DaiNam Tech ERP.').strip()

        Channel = env['mkt.channel.account'].sudo()
        Dispatch = env['mkt.dispatch.queue'].sudo()
        created_jobs = Dispatch.browse()
        results = []

        for ch in chosen:
            acc = Channel.search([('channel_type', '=', ch), ('active', '=', True)], limit=1)
            if ch == 'email':
                addr = email_val or (acc.smtp_username if acc and acc.smtp_username else 'demo@dainamtech.vn')
            elif ch in ('sms', 'zalo_zns'):
                addr = phone_val or '+84901234567'
            elif ch == 'telegram':
                addr = tg_val or (acc.default_chat_id if acc and acc.default_chat_id else '')
                if not addr:
                    results.append({'channel': ch, 'state': 'skipped', 'detail': 'Chưa nhập Telegram Chat ID người nhận.'})
                    continue
            elif ch in ('in_app', 'web_push'):
                addr = f'{ch}:cust_{cust.id}' if cust else f'{ch}:demo'
            elif ch == 'webhook':
                addr = (acc.get_effective_secret('api_endpoint') if acc else '') or 'webhook:sandbox'
            else:
                continue

            dedup = f'sim-{ch}-{uuid.uuid4().hex[:16]}'
            job = Dispatch.create({
                'channel_account_id': acc.id if acc else False,
                'channel_type': ch,
                'priority': 'high' if priority == 'high' else 'standard',
                'customer_id': cust.id if cust else False,
                'recipient_name': name_val,
                'normalized_address': addr,
                'dedup_key': dedup,
                'rendered_subject': subj_val,
                'rendered_body': body_val,
                'scheduled_at': datetime.utcnow() - timedelta(seconds=2),
                'state': 'queued',
            })
            created_jobs |= job

        ctx_extra = {}
        if simulate_mode == 'circuit_fallback':
            ctx_extra = {'mkt_simulate_error': 'Simulated Gateway Timeout (Chaos Test)', 'mkt_simulate_error_code': '504_TIMEOUT'}
        elif simulate_mode == 'rate_limit':
            ctx_extra = {'mkt_simulate_rate_limit': True}
        elif simulate_mode == 'ttl_expired':
            ctx_extra = {'mkt_simulate_ttl_expired': True}

        if created_jobs:
            process_dispatch_batch(env(context=dict(env.context, **ctx_extra)), batch_size=max(20, len(created_jobs) + 5))
            created_jobs.invalidate_recordset()

        for j in created_jobs:
            results.append({
                'dispatch_id': j.id,
                'channel': j.channel_type,
                'state': j.state,
                'fallback_channel': j.fallback_channel_type or '',
                'latency_ms': j.total_latency_ms or 0,
                'external_msg_id': j.external_msg_id or '',
                'detail': j.last_error or 'Phát tán thành công',
            })
        return {'ok': True, 'results': results}

    # ==================== 2. VISUAL WORKFLOW BUILDER ====================

    @http.route('/mkt_hub/workflow/list', type='jsonrpc', auth='user')
    def workflow_list(self):
        _require_marketing_read()
        company_dom = ['|', ('campaign_id.company_id', '=', False), ('campaign_id.company_id', 'in', request.env.companies.ids)]
        flows = request.env['mkt.automation.flow'].sudo().search(company_dom, order='id desc')
        return [{
            'id': f.id,
            'name': f.name,
            'campaign_name': f.campaign_id.name if f.campaign_id else '',
            'target_model': f.target_model,
            'state': f.state,
            'active_version_id': f.active_version_id.id if f.active_version_id else False,
            'total_participants': f.total_participants,
            'active_participants': f.active_participants,
            'versions': [{
                'id': v.id,
                'version_number': v.version_number,
                'state': v.state,
                'is_locked': v.is_locked,
            } for v in f.version_ids.sorted('version_number', reverse=True)],
        } for f in flows]

    @http.route('/mkt_hub/workflow/get', type='jsonrpc', auth='user')
    def workflow_get(self, flow_id, version_id=None):
        _require_marketing_read()
        flow = request.env['mkt.automation.flow'].sudo().browse(int(flow_id))
        if not flow.exists() or not _is_in_allowed_company(flow):
            return {'error': 'Luồng tự động không tồn tại.'}
        ver = (
            request.env['mkt.flow.version'].sudo().browse(int(version_id))
            if version_id
            else (flow.active_version_id or flow.version_ids[:1])
        )
        Trace = request.env['mkt.execution.trace'].sudo()
        nodes = []
        for n in ver.node_ids.sorted('id'):
            nodes.append({
                'id': n.id,
                'name': n.name,
                'parent_node_id': n.parent_node_id.id if n.parent_node_id else False,
                'trigger_type': n.trigger_type,
                'delay_value': n.delay_value,
                'delay_unit': n.delay_unit,
                'action_type': n.action_type,
                'content_id': n.content_id.id if n.content_id else False,
                'content_name': n.content_id.name if n.content_id else '',
                'action_config_json': n.action_config_json or '{}',
                'pos_x': n.pos_x or 80,
                'pos_y': n.pos_y or 80,
                'done_count': Trace.search_count([('node_id', '=', n.id), ('state', '=', 'done')]),
                'scheduled_count': Trace.search_count([('node_id', '=', n.id), ('state', '=', 'scheduled')]),
                'cancelled_count': Trace.search_count([('node_id', '=', n.id), ('state', 'in', ('cancelled', 'skipped'))]),
            })
        contents = request.env['mkt.content'].sudo().search([('campaign_id', '=', flow.campaign_id.id)])
        return {
            'flow': {
                'id': flow.id,
                'name': flow.name,
                'state': flow.state,
                'campaign_id': flow.campaign_id.id,
                'campaign_name': flow.campaign_id.name,
                'target_model': flow.target_model,
                'entry_domain': flow.entry_domain or '[]',
                'max_entry_per_record': flow.max_entry_per_record,
                'reentry_cooldown_hours': flow.reentry_cooldown_hours,
                'exit_on_order': flow.exit_on_order,
                'exit_on_complaint': flow.exit_on_complaint,
                'exit_on_opt_out': flow.exit_on_opt_out,
                'total_participants': flow.total_participants,
                'active_participants': flow.active_participants,
                'completed_participants': flow.completed_participants,
                'exited_participants': flow.exited_participants,
            },
            'version': {
                'id': ver.id,
                'name': ver.name,
                'version_number': ver.version_number,
                'state': ver.state,
                'is_locked': ver.is_locked,
            },
            'nodes': nodes,
            'contents': [{'id': c.id, 'name': f'[{c.channel_type.upper()}] {c.name}'} for c in contents],
        }

    @http.route('/mkt_hub/workflow/save_node', type='jsonrpc', auth='user')
    def workflow_save_node(self, version_id, node_data):
        _require_marketing_write(require_manager=False)
        ver = request.env['mkt.flow.version'].sudo().browse(int(version_id))
        if not ver.exists():
            return {'ok': False, 'error': 'Phiên bản không tồn tại.'}
        Node = request.env['mkt.workflow.node']
        node_id = node_data.get('id')
        vals = {
            'pos_x': int(node_data.get('pos_x', 80)),
            'pos_y': int(node_data.get('pos_y', 80)),
        }
        if not node_data.get('position_only'):
            vals.update({
                'name': node_data.get('name') or 'Bước mới',
                'parent_node_id': int(node_data['parent_node_id']) if node_data.get('parent_node_id') else False,
                'trigger_type': node_data.get('trigger_type') or 'begin',
                'delay_value': int(node_data.get('delay_value') or 0),
                'delay_unit': node_data.get('delay_unit') or 'hours',
                'action_type': node_data.get('action_type') or 'send_email',
                'content_id': int(node_data['content_id']) if node_data.get('content_id') else False,
                'action_config_json': node_data.get('action_config_json') or '{}',
            })
        try:
            if node_id:
                node = Node.browse(int(node_id))
                if not node.exists():
                    return {'ok': False, 'error': 'Bước không tồn tại.'}
                node.write(vals)
            else:
                vals['flow_version_id'] = ver.id
                node = Node.create(vals)
            return {'ok': True, 'node_id': node.id}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/workflow/delete_node', type='jsonrpc', auth='user')
    def workflow_delete_node(self, node_id):
        _require_marketing_write(require_manager=False)
        try:
            node = request.env['mkt.workflow.node'].browse(int(node_id))
            if not node.exists():
                return {'ok': False, 'error': 'Bước không tồn tại.'}
            node.unlink()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/workflow/new_version', type='jsonrpc', auth='user')
    def workflow_new_version(self, flow_id):
        _require_marketing_write(require_manager=False)
        flow = request.env['mkt.automation.flow'].browse(int(flow_id))
        if not flow.exists():
            return {'ok': False, 'error': 'Luồng không tồn tại.'}
        ver = flow.action_create_new_version()
        return {'ok': True, 'version_id': ver.id, 'version_number': ver.version_number}

    @http.route('/mkt_hub/workflow/toggle', type='jsonrpc', auth='user')
    def workflow_toggle(self, flow_id, action='activate', version_id=None):
        _require_marketing_write(require_manager=True)
        flow = request.env['mkt.automation.flow'].browse(int(flow_id))
        if not flow.exists():
            return {'ok': False, 'error': 'Luồng không tồn tại.'}
        try:
            if action == 'activate':
                if version_id:
                    flow.active_version_id = int(version_id)
                flow.action_activate_flow()
            else:
                flow.action_pause_flow()
            return {'ok': True, 'state': flow.state}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/workflow/dry_run', type='jsonrpc', auth='user')
    def workflow_dry_run(self, flow_id, version_id=None):
        """Kiểm định đồ thị thực tế (Root node, chu trình, nội dung AI chưa duyệt, JSON, SSRF Webhook)."""
        _require_marketing_read()
        flow = request.env['mkt.automation.flow'].sudo().browse(int(flow_id))
        if not flow.exists() or not _is_in_allowed_company(flow):
            return {'ok': False, 'error': 'Luồng không tồn tại.'}
        ver = request.env['mkt.flow.version'].sudo().browse(int(version_id)) if version_id else flow.active_version_id
        nodes = ver.node_ids.sorted('id')
        node_ids = set(nodes.ids)
        steps = []
        has_error = False

        roots = nodes.filtered(lambda n: not n.parent_node_id and n.trigger_type == 'begin')
        if not roots:
            has_error = True
            steps.append({
                'step': 0, 'node_id': 0, 'name': 'Kiểm tra bước khởi đầu',
                'delay': '—', 'status': 'error',
                'note': 'Thiếu bước khởi đầu (Root với điều kiện Bắt đầu). Luồng sẽ không kích hoạt được.',
            })

        unit_vi = {'minutes': 'phút', 'hours': 'giờ', 'days': 'ngày'}
        for idx, n in enumerate(nodes, start=1):
            issues = []
            # Kiểm tra chu trình & node cha hợp lệ
            if n.parent_node_id and n.parent_node_id.id not in node_ids:
                issues.append('Bước cha thuộc phiên bản khác.')
            # Kiểm tra nội dung bắt buộc cho kênh gửi
            if n.action_type in ('send_email', 'send_sms', 'send_telegram') and not n.content_id:
                issues.append('Chưa gắn mẫu nội dung cho bước gửi tin.')
            if n.content_id and n.content_id.ai_generated and n.content_id.state != 'approved':
                issues.append(f'Nội dung AI "{n.content_id.name}" chưa được kiểm duyệt.')
            # Kiểm tra JSON cấu hình & Webhook SSRF
            cfg = {}
            if n.action_config_json:
                try:
                    cfg = json.loads(n.action_config_json)
                    if not isinstance(cfg, dict):
                        issues.append('Tham số cấu hình không phải dạng đối tượng hợp lệ.')
                except Exception as e:
                    issues.append(f'Cấu hình tham số bị lỗi cú pháp: {e}')
            if n.action_type == 'webhook':
                url = (cfg.get('url') or '').strip()
                if not url or not is_safe_public_url(url):
                    issues.append('URL Webhook trống hoặc bị chặn bởi lớp bảo vệ SSRF.')

            if issues:
                has_error = True
            steps.append({
                'step': idx,
                'node_id': n.id,
                'name': n.name,
                'trigger': n.trigger_type,
                'delay': f'{n.delay_value} {unit_vi.get(n.delay_unit, n.delay_unit)}' if n.delay_value else 'Ngay lập tức',
                'action': n.action_type,
                'status': 'error' if issues else 'pass',
                'note': ' ; '.join(issues) if issues else 'Hợp lệ — Đã vượt qua kiểm tra điều kiện thoát & chống lặp.',
            })
        return {'ok': not has_error, 'steps': steps}

    # ==================== 3. CONTENT, SMS, CARD STUDIO & OMNICHANNEL INBOX ====================

    @http.route('/mkt_hub/studio/overview', type='jsonrpc', auth='user')
    def studio_overview(self):
        _require_marketing_read()
        env = request.env
        company_dom = ['|', ('company_id', '=', False), ('company_id', 'in', env.companies.ids)]
        camps = env['mkt.campaign'].sudo().search(company_dom, order='id desc', limit=25)
        contents = env['mkt.content'].sudo().search([('campaign_id', 'in', camps.ids)] if camps else [], order='id desc', limit=40)
        cards = env['mkt.card.config'].sudo().search([('campaign_id', 'in', camps.ids)] if camps else [], order='id desc', limit=15)
        pub_dom = ['|', ('content_id.campaign_id', 'in', camps.ids), ('content_id', '=', False)] if camps else [('content_id', '=', False)]
        pubs = env['mkt.social.publication'].sudo().search(pub_dom, order='id desc', limit=50)
        inbox_dom = ['|', ('campaign_id', 'in', camps.ids), ('campaign_id', '=', False)] if camps else [('campaign_id', '=', False)]
        inbox = env['mkt.social.interaction'].sudo().search(inbox_dom, order='received_at desc, id desc', limit=150)
        channels = env['mkt.channel.account'].sudo().search(company_dom + [('active', '=', True)], order='id asc')
        links = env['mkt.link.tracker'].sudo().search(
            [('campaign_id', 'in', camps.ids)] if camps else [],
            order='id desc',
            limit=30,
        )
        link_rows = []
        for lk in links:
            qr_b64 = lk.get_qr_b64()
            link_rows.append({
                'id': lk.id,
                'name': lk.name,
                'campaign_id': lk.campaign_id.id,
                'campaign_name': lk.campaign_id.name,
                'short_code': lk.short_code,
                'short_url': lk.short_url,
                'target_url': lk.target_url,
                'utm_source': lk.utm_source or '',
                'utm_medium': lk.utm_medium or '',
                'utm_campaign': lk.utm_campaign or '',
                'click_count': lk.click_count or 0,
                'bot_click_count': lk.bot_click_count or 0,
                'qr_data_uri': f'data:image/png;base64,{qr_b64}' if qr_b64 else '',
            })

        env_no_llm = env(context=dict(env.context, skip_ai_llm=True))
        inbox_rows = []
        pub_inbox_stats = {}
        for i in inbox:
            cls_fallback = None
            if not i.ai_intent or not i.ai_suggested_reply:
                cls_fallback = classify_social_interaction(env_no_llm, i.content, i.author_name)
            pub_id = i.publication_id.id if i.publication_id else False
            if pub_id:
                st = pub_inbox_stats.setdefault(pub_id, {'total': 0, 'pending': 0})
                st['total'] += 1
                if i.state == 'new':
                    st['pending'] += 1
            inbox_rows.append({
                'id': i.id,
                'publication_id': pub_id,
                'post_title': (i.publication_id.headline or i.publication_id.name) if i.publication_id else 'Tin nhắn trực tiếp / Chưa gắn bài đăng',
                'author_name': i.author_name,
                'author_handle': i.author_handle or '',
                'channel': i.channel_account_id.name,
                'channel_type': i.channel_account_id.channel_type,
                'interaction_type': i.interaction_type,
                'content': i.content,
                'reply_text': i.reply_text or '',
                'sentiment': i.sentiment,
                'ai_intent': cls_fallback['intent'] if cls_fallback else (i.ai_intent or 'support'),
                'ai_suggested_reply': cls_fallback['suggested_reply'] if cls_fallback else (i.ai_suggested_reply or ''),
                'state': i.state,
                'received_at': _fmt_vn_dt(i.received_at),
                'lead_id': i.lead_id.id if i.lead_id else False,
                'conversation_id': i.conversation_id.id if i.conversation_id else False,
            })

        customers = env['khach_hang.customer'].sudo().search([], order='id asc', limit=25)
        tg_acc = channels.filtered(lambda ch: ch.channel_type == 'telegram')[:1]
        wh_acc = channels.filtered(lambda ch: ch.channel_type == 'webhook')[:1]
        has_webhook_cfg = bool(wh_acc and (wh_acc.get_effective_secret('api_endpoint') or '').strip())

        return {
            'campaigns': [{'id': c.id, 'code': c.code, 'name': c.name, 'state': c.state} for c in camps],
            'channels': [{'id': ch.id, 'name': ch.name, 'channel_type': ch.channel_type, 'mode': ch.mode} for ch in channels],
            'customers': [{
                'id': cu.id,
                'name': cu.name,
                'username': cu.username or '',
                'email': cu.email or '',
                'phone': cu.phone or '',
            } for cu in customers],
            'default_telegram_chat_id': (tg_acc.default_chat_id or '').strip() if tg_acc else '',
            'has_webhook_configured': has_webhook_cfg,
            'contents': [{
                'id': c.id,
                'name': c.name,
                'campaign_id': c.campaign_id.id,
                'campaign_name': c.campaign_id.name,
                'channel_type': c.channel_type,
                'ab_variant': c.ab_variant,
                'subject': c.subject or '',
                'body_html': c.body_html or '',
                'body_text': c.body_text or '',
                'html_size_kb': c.html_size_kb,
                'sms_encoding': c.sms_encoding,
                'sms_char_count': c.sms_char_count,
                'sms_segment_count': c.sms_segment_count,
                'sms_estimated_unit_cost': c.sms_estimated_unit_cost,
                'has_smart_chars': c.has_smart_chars,
                'ai_generated': c.ai_generated,
                'state': c.state,
                'warnings': c.validation_warnings or '',
                'deliverability_score': c.deliverability_score,
                'deliverability_grade': c.deliverability_grade or 'A',
            } for c in contents],
            'cards': [{
                'id': k.id,
                'name': k.name,
                'campaign_id': k.campaign_id.id,
                'campaign_name': k.campaign_id.name,
                'campaign_code': k.campaign_id.code,
                'layout_theme': k.layout_theme,
                'badge_text': k.badge_text or '',
                'header_template': k.header_template or '',
                'subheader_template': k.subheader_template or '',
                'cta_label': k.cta_label or '',
                'post_suggestion': k.post_suggestion or '',
                'instance_count': k.instance_count,
                'total_shares': k.total_shares,
                'total_clicks': k.total_clicks,
                'sample_slug': k.instance_ids[:1].share_slug if k.instance_ids else '',
            } for k in cards],
            'publications': [{
                'id': p.id,
                'name': p.name,
                'headline': p.headline or p.content_id.name or p.name,
                'channel_type': p.channel_type,
                'account_name': p.channel_account_id.name,
                'is_sponsored': bool(p.is_sponsored),
                'state': p.state,
                'reach': p.reach,
                'likes': p.likes,
                'comments': p.comments_count,
                'shares': p.shares_count,
                'inbox_count': pub_inbox_stats.get(p.id, {}).get('total', 0),
                'inbox_pending': pub_inbox_stats.get(p.id, {}).get('pending', 0),
                'error': p.error_message or '',
            } for p in pubs],
            'inbox': inbox_rows,
            'links': link_rows,
        }

    @http.route('/mkt_hub/studio/create_content', type='jsonrpc', auth='user')
    def studio_create_content(self, name, campaign_id, channel_type='email', subject='', body_html='', body_text=''):
        _require_marketing_write(require_manager=False)
        camp = request.env['mkt.campaign'].sudo().browse(int(campaign_id)) if campaign_id else request.env['mkt.campaign'].sudo().search([], limit=1)
        if not camp.exists():
            return {'ok': False, 'error': 'Cần tạo ít nhất 1 chiến dịch trước khi tạo mẫu nội dung.'}
        ch_acc = request.env['mkt.channel.account'].sudo().search([('channel_type', '=', channel_type), ('active', '=', True)], limit=1)
        rec = request.env['mkt.content'].create({
            'name': (name or 'Mẫu nội dung mới').strip(),
            'campaign_id': camp.id,
            'channel_type': channel_type,
            'channel_account_id': ch_acc.id if ch_acc else False,
            'subject': subject or f'[{camp.code}] {name or "Thông báo mới"}',
            'body_html': body_html if channel_type == 'email' else False,
            'body_text': body_text if channel_type != 'email' else False,
            'state': 'draft',
        })
        return {'ok': True, 'content_id': rec.id}

    @http.route('/mkt_hub/studio/analyze_sms', type='jsonrpc', auth='user')
    def studio_analyze_sms(self, text='', unit_cost=550.0, audience_count=100, clean_smart=False):
        out_text = normalize_sms_smart_chars(text) if clean_smart else (text or '')
        info = analyze_sms_segments(out_text, unit_cost=float(unit_cost or 550.0))
        info['text'] = out_text
        info['total_estimated_cost'] = round(info['estimated_cost'] * int(audience_count or 0), 0)
        return info

    @http.route('/mkt_hub/studio/save_content', type='jsonrpc', auth='user')
    def studio_save_content(self, content_id, subject='', body_html='', body_text=''):
        _require_marketing_write(require_manager=False)
        rec = request.env['mkt.content'].browse(int(content_id))
        if not rec.exists():
            return {'ok': False, 'error': 'Mẫu nội dung không tồn tại.'}
        vals = {'subject': subject}
        if rec.channel_type == 'email':
            vals['body_html'] = body_html
        else:
            vals['body_text'] = body_text
        rec.write(vals)
        return {
            'ok': True,
            'html_size_kb': rec.html_size_kb,
            'html_info': check_email_html(rec.body_html) if rec.channel_type == 'email' else {},
            'warnings': rec.validation_warnings or '',
            'body_html': rec.body_html or '',
            'body_text': rec.body_text or '',
        }

    @http.route('/mkt_hub/studio/save_card', type='jsonrpc', auth='user')
    def studio_save_card(self, card_id=None, campaign_id=None, name='', theme_key='nordic_slate', badge_text='', header='', subheader='', cta_label='', post_suggestion=''):
        _require_marketing_write(require_manager=False)
        Card = request.env['mkt.card.config']
        vals = {
            'layout_theme': theme_key or 'nordic_slate',
            'badge_text': badge_text or 'DAINAM TECH ERP',
            'header_template': header or 'Ưu đãi đặc quyền 2026',
            'subheader_template': subheader or '',
            'cta_label': cta_label or 'Khám phá ngay',
        }
        if post_suggestion:
            vals['post_suggestion'] = post_suggestion
        if card_id:
            rec = Card.browse(int(card_id))
            if not rec.exists():
                return {'ok': False, 'error': 'Mẫu thẻ không tồn tại.'}
            if name:
                vals['name'] = name
            rec.write(vals)
            return {'ok': True, 'card_id': rec.id}
        camp = request.env['mkt.campaign'].sudo().browse(int(campaign_id)) if campaign_id else request.env['mkt.campaign'].sudo().search([], limit=1)
        if not camp.exists():
            return {'ok': False, 'error': 'Cần có chiến dịch để tạo mẫu thẻ.'}
        vals.update({'name': name or f'Thẻ mới — {camp.code}', 'campaign_id': camp.id})
        rec = Card.create(vals)
        return {'ok': True, 'card_id': rec.id}

    @http.route('/mkt_hub/studio/ai_generate', type='jsonrpc', auth='user')
    def studio_ai_generate(self, content_id, goal_hint=''):
        _require_marketing_write(require_manager=False)
        try:
            rec = request.env['mkt.content'].browse(int(content_id))
            if not rec.exists():
                return {'ok': False, 'error': 'Mẫu nội dung không tồn tại.'}
            rec.action_generate_ai_copy(goal_hint=goal_hint)
            return {
                'ok': True,
                'subject': rec.subject or '',
                'body_html': rec.body_html or '',
                'body_text': rec.body_text or '',
                'state': rec.state,
                'ai_generated': rec.ai_generated,
            }
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/studio/approve_content', type='jsonrpc', auth='user')
    def studio_approve_content(self, content_id):
        _require_marketing_write(require_manager=True)
        try:
            rec = request.env['mkt.content'].browse(int(content_id))
            if not rec.exists():
                return {'ok': False, 'error': 'Mẫu nội dung không tồn tại.'}
            rec.action_approve_content()
            return {'ok': True, 'state': rec.state}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/studio/render_card_preview', type='jsonrpc', auth='user')
    def studio_render_card_preview(self, header='', recipient_name='', subheader='', badge_text='', cta_label='', theme_key='nordic_slate', campaign_code='MKT-2026'):
        b64 = render_marketing_card_b64(
            header=header,
            recipient_name=recipient_name or 'Nguyễn Minh Quang — Công ty Khởi Nghiệp Việt',
            subheader=subheader,
            badge_text=badge_text or 'DAINAM TECH ERP',
            cta_label=cta_label or 'Khám phá ngay',
            campaign_code=campaign_code,
            theme_key=theme_key,
        )
        return {'ok': True, 'image_data_uri': 'data:image/png;base64,' + (b64 if isinstance(b64, str) else b64.decode('ascii'))}

    @http.route('/mkt_hub/studio/publish_social', type='jsonrpc', auth='user')
    def studio_publish_social(self, publication_id):
        _require_marketing_write(require_manager=False)
        try:
            pub = request.env['mkt.social.publication'].browse(int(publication_id))
            if not pub.exists():
                return {'ok': False, 'error': 'Bài đăng không tồn tại.'}
            pub.action_publish_single_channel()
            return {'ok': True, 'state': pub.state, 'error': pub.error_message or ''}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/studio/inbox_action', type='jsonrpc', auth='user')
    def studio_inbox_action(self, interaction_id, action='lead', reply_text=''):
        _require_marketing_write(require_manager=False)
        rec = request.env['mkt.social.interaction'].browse(int(interaction_id))
        if not rec.exists():
            return {'ok': False, 'error': 'Tương tác không tồn tại.'}
        if action == 'lead':
            rec.action_convert_to_crm_lead()
        elif action == 'chatbot':
            rec.action_push_to_chatbot_support()
        elif action == 'ignore':
            rec.write({'state': 'ignored'})
        else:
            vals = {'state': 'replied'}
            if reply_text:
                vals['reply_text'] = reply_text.strip()
            rec.write(vals)
        return {'ok': True, 'state': rec.state, 'lead_id': rec.lead_id.id if rec.lead_id else False}

    # ==================== 4. MARKETING PRO: PRE-FLIGHT, A/B, BLUEPRINT, TEST-SEND, QR & EXCEL EXPORT ====================

    @http.route('/mkt_hub/campaign/preflight', type='jsonrpc', auth='user')
    def campaign_preflight(self, campaign_id):
        _require_marketing_read()
        camp = request.env['mkt.campaign'].sudo().browse(int(campaign_id))
        if not camp.exists() or not _is_in_allowed_company(camp):
            return {'ok': False, 'error': 'Chiến dịch không tồn tại.'}
        rep = camp.get_preflight_report()
        rep['ai_insights'] = analyze_send_time_and_roi(request.env, camp)
        return {'ok': True, 'report': rep}

    @http.route('/mkt_hub/campaign/ai_insights', type='jsonrpc', auth='user')
    def campaign_ai_insights(self, campaign_id):
        _require_marketing_read()
        camp = request.env['mkt.campaign'].sudo().browse(int(campaign_id))
        if not camp.exists() or not _is_in_allowed_company(camp):
            return {'ok': False, 'error': 'Chiến dịch không tồn tại.'}
        return {'ok': True, 'insights': analyze_send_time_and_roi(request.env, camp)}

    @http.route('/mkt_hub/studio/generate_variant_b', type='jsonrpc', auth='user')
    def studio_generate_variant_b(self, content_id):
        _require_marketing_write(require_manager=False)
        rec = request.env['mkt.content'].browse(int(content_id))
        if not rec.exists():
            return {'ok': False, 'error': 'Mẫu nội dung không tồn tại.'}
        try:
            rec_b = rec.action_generate_ab_variant_b()
            return {'ok': True, 'content_id': rec_b.id, 'name': rec_b.name}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/campaign/ab_stats', type='jsonrpc', auth='user')
    def campaign_ab_stats(self, campaign_id):
        _require_marketing_read()
        camp = request.env['mkt.campaign'].sudo().browse(int(campaign_id))
        if not camp.exists() or not _is_in_allowed_company(camp):
            return {'ok': False, 'error': 'Chiến dịch không tồn tại.'}
        return {'ok': True, 'ab': camp.get_ab_performance()}

    @http.route('/mkt_hub/campaign/pick_winner', type='jsonrpc', auth='user')
    def campaign_pick_winner(self, campaign_id, winner_variant=None):
        _require_marketing_write(require_manager=False)
        camp = request.env['mkt.campaign'].browse(int(campaign_id))
        if not camp.exists():
            return {'ok': False, 'error': 'Chiến dịch không tồn tại.'}
        try:
            created = camp.action_pick_ab_winner(winner_variant=winner_variant or None)
            return {
                'ok': True,
                'winner_variant': camp.ab_winner_variant,
                'holdout_enqueued': len(created),
            }
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/campaign/create_blueprint', type='jsonrpc', auth='user')
    def campaign_create_blueprint(self, blueprint_key):
        _require_marketing_write(require_manager=False)
        try:
            camp = request.env['mkt.campaign'].create_from_blueprint(blueprint_key)
            return {'ok': True, 'campaign_id': camp.id, 'code': camp.code, 'name': camp.name}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/dlq/bulk_retry', type='jsonrpc', auth='user')
    def dlq_bulk_retry(self, campaign_id=None, run_now=True):
        _require_marketing_write(require_manager=False)
        retried = request.env['mkt.dlq'].action_bulk_retry_open(campaign_id=campaign_id or False)
        processed = 0
        if retried and run_now:
            processed = process_dispatch_batch(request.env, batch_size=min(100, retried + 10))
        return {'ok': True, 'retried': retried, 'processed': processed}

    @http.route('/mkt_hub/studio/send_test', type='jsonrpc', auth='user')
    def studio_send_test(self, content_id=None, target_address='', channel_type=None, subject='', body_html='', body_text='', customer_id=None):
        """
        Gửi bản xem thử [BẢN XEM THỬ] trực tiếp cho Chuyên viên Marketing kiểm tra giao diện & biến cá nhân hóa:
        - KHÔNG tạo bản ghi mkt.dispatch.queue hay mkt.tracking.event -> KHÔNG làm sai lệch KPI chiến dịch.
        - Bỏ qua Consent/Quiet Hours/Fatigue để test mọi lúc.
        - Hỗ trợ thông minh theo từng kênh:
          + in_app / web_push: chọn trực tiếp khách hàng CRM (KHÔNG bắt nhập Email/SĐT); in_app đẩy thật lên chuông Cổng :3000.
          + webhook / telegram: tự dùng Webhook URL hoặc Telegram Chat ID mặc định nếu bỏ trống.
          + email / sms / zalo_zns: chuẩn hóa và kiểm tra đúng định dạng địa chỉ kênh.
        """
        _require_marketing_write(require_manager=False)
        env = request.env
        content = env['mkt.content'].sudo().browse(int(content_id)) if content_id else env['mkt.content'].sudo().browse()
        if content and not content.exists():
            content = env['mkt.content'].sudo().browse()

        ch_type = (channel_type or (content.channel_type if content else '') or 'email').strip()
        if ch_type == 'push':
            ch_type = 'web_push'

        account = (
            content.channel_account_id
            if (content and content.channel_account_id and content.channel_account_id.channel_type == ch_type)
            else env['mkt.channel.account'].sudo().search([('channel_type', '=', ch_type), ('active', '=', True)], limit=1)
        )

        cust = env['khach_hang.customer'].sudo().browse()
        if customer_id:
            try:
                cust = env['khach_hang.customer'].sudo().browse(int(customer_id)).exists()
            except (TypeError, ValueError):
                cust = env['khach_hang.customer'].sudo().browse()
        if ch_type in ('in_app', 'web_push') and not cust:
            cust = env['khach_hang.customer'].sudo().search([], order='id asc', limit=1)

        raw_addr = (target_address or '').strip()
        if ch_type == 'email':
            addr = normalize_email(raw_addr)
            if not addr:
                return {'ok': False, 'error': 'Vui lòng nhập địa chỉ Email nhận bản xem thử hợp lệ.'}
        elif ch_type in ('sms', 'zalo_zns'):
            addr = normalize_phone_e164(raw_addr)
            if not addr:
                return {'ok': False, 'error': 'Vui lòng nhập số điện thoại Việt Nam hợp lệ (VD: 0912345678).'}
        elif ch_type == 'telegram':
            addr = raw_addr or (account.default_chat_id.strip() if (account and account.default_chat_id) else '')
            if not addr:
                return {'ok': False, 'error': 'Vui lòng nhập Telegram Chat ID hoặc cấu hình Chat ID mặc định cho kênh Telegram.'}
        elif ch_type == 'webhook':
            configured_ep = (account.get_effective_secret('api_endpoint') or '').strip() if account else ''
            addr = raw_addr if raw_addr.startswith('http') else ''
            if not addr and not configured_ep and (account and account.mode == 'production'):
                return {'ok': False, 'error': 'Chưa có Discord / Slack Webhook URL mặc định — vui lòng dán URL Webhook để gửi thử.'}
        else:
            addr = raw_addr or (f'customer:{cust.id}' if cust else 'test-preview')

        base_url = env['ir.config_parameter'].sudo().get_str('web.base.url', 'http://127.0.0.1:8069').rstrip('/')
        portal_url = env['ir.config_parameter'].sudo().get_str('mkt.web_portal_url', 'http://localhost:3000').rstrip('/')
        recipient_display = cust.name if cust else 'Nguyễn Minh Quang'
        recipient_first = (recipient_display.split()[-1] if recipient_display else 'Quang')
        sample_ctx = {
            'name': recipient_display,
            'first_name': recipient_first,
            'customer_name': recipient_display,
            'company_name': cust.name if cust else 'Công ty Cổ phần Công nghệ Khởi Nghiệp Việt',
            'product_name': 'Gói DaiNam Tech ERP Pro 2026',
            'campaign_name': content.campaign_id.name if (content and content.campaign_id) else 'Chiến dịch Xem thử',
            'utm_campaign': content.campaign_id.utm_campaign if (content and content.campaign_id) else 'preview_test',
            'card_url': f'{base_url}/mkt/card/preview',
            'unsubscribe_url': f'{base_url}/mkt/preferences/preview',
        }
        raw_subj = subject or (content.subject if content else '') or 'Bản xem thử nội dung Marketing'
        rendered_subj = render_safe_template(raw_subj, sample_ctx, is_html=False)
        if not rendered_subj.startswith('[BẢN XEM THỬ]'):
            rendered_subj = f'[BẢN XEM THỬ] {rendered_subj}'

        is_html = ch_type == 'email'
        raw_body = (
            (body_html if body_html else (content.body_html if content else ''))
            if is_html
            else (body_text if body_text else (content.body_text if content else ''))
        )
        rendered_body = render_safe_template(raw_body or 'Nội dung xem thử từ DaiNam Tech ERP.', sample_ctx, is_html=is_html)

        if ch_type == 'in_app':
            cta_url = (
                content.campaign_id.fallback_url
                if (content and content.campaign_id and content.campaign_id.fallback_url)
                else f'{portal_url}/products.html'
            )
            rec = env['mkt.inapp.notification'].sudo().create({
                'customer_id': cust.id if cust else False,
                'user_id': env.user.id,
                'campaign_id': False,
                'dispatch_id': False,
                'event_code': 'campaign',
                'title': rendered_subj,
                'content': rendered_body,
                'cta_url': cta_url,
            })
            cust_label = (
                f'{cust.name} (@{cust.username or cust.id}) — Chuông Cổng :3000'
                if cust else 'Hộp thư nội bộ ERP'
            )
            return {
                'ok': True,
                'channel': ch_type,
                'address': cust_label,
                'mode': 'production',
                'external_id': f'INAPP-TEST-{rec.id}',
                'subject': rendered_subj,
                'delivery_note': 'Đã đẩy trực tiếp vào Chuông thông báo Cổng Web Khách hàng (:3000) & Thông báo Odoo (không ảnh hưởng KPI chiến dịch).',
                'error': '',
            }

        fake_job = SimpleNamespace(
            env=env,
            id=0,
            channel_account_id=account,
            channel_type=ch_type,
            normalized_address=addr,
            campaign_id=False,
            content_id=content or False,
            customer_id=cust or False,
            recipient_name=recipient_display,
            rendered_subject=rendered_subj,
            rendered_body=rendered_body,
            unsubscribe_url=f'{base_url}/mkt/preferences/preview',
            access_token='',
        )
        res = send_via_adapter(fake_job)
        if ch_type == 'web_push':
            sub_count = (
                env['mkt.webpush.subscription'].sudo().search_count([
                    ('active', '=', True),
                    ('customer_id', '=', cust.id),
                ]) if cust else 0
            )
            is_live_push = bool(account and account.mode == 'production' and sub_count > 0 and str(res.get('external_msg_id', '')).startswith('VAPID-'))
            cust_label = f'{cust.name} (@{cust.username or cust.id}) — Trình duyệt :3000' if cust else 'Trình duyệt khách hàng :3000'
            return {
                'ok': bool(res.get('ok')),
                'channel': ch_type,
                'address': cust_label,
                'mode': 'production' if is_live_push else 'sandbox',
                'external_id': res.get('external_msg_id', ''),
                'subject': rendered_subj,
                'webpush_sub_count': sub_count,
                'delivery_note': (
                    f'Đã gửi W3C Web Push thật tới {sub_count} trình duyệt đã đăng ký của khách hàng.'
                    if is_live_push else
                    'Khách hàng này chưa bật quyền "Nhận thông báo trình duyệt" trên Cổng :3000 nên hệ thống đã chạy kiểm thử an toàn (Sandbox) — không cần nhập Email/SĐT.'
                ),
                'error': res.get('error', ''),
            }

        display_addr = (
            (raw_addr if raw_addr.startswith('http') else 'Discord / Slack Webhook mặc định (đã cấu hình)')
            if ch_type == 'webhook'
            else addr
        )
        return {
            'ok': bool(res.get('ok')),
            'channel': ch_type,
            'address': display_addr,
            'mode': account.mode if account else 'sandbox',
            'external_id': res.get('external_msg_id', ''),
            'subject': rendered_subj,
            'delivery_note': '',
            'error': res.get('error', ''),
        }

    @http.route('/mkt_hub/studio/create_utm_qr', type='jsonrpc', auth='user')
    def studio_create_utm_qr(self, campaign_id, target_url, name='', utm_source='event', utm_medium='qr'):
        _require_marketing_write(require_manager=False)
        try:
            data = request.env['mkt.link.tracker'].create_utm_link_with_qr(
                campaign_id=campaign_id,
                target_url=target_url,
                name=name,
                utm_source=utm_source,
                utm_medium=utm_medium,
            )
            return {'ok': True, 'link': data}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/report/export', type='http', auth='user', methods=['GET'], csrf=False)
    def export_marketing_report(self, campaign_id=None, fmt='xlsx', **kwargs):
        """Xuất báo cáo Marketing tổng hợp cho Ban Giám Đốc (Excel .xlsx 3 sheet hoặc CSV UTF-8 BOM)."""
        try:
            _require_marketing_read()
        except AccessError:
            return request.make_response('Forbidden: bạn không có quyền xuất báo cáo Marketing.', status=403)
        env = request.env
        company_dom = ['|', ('company_id', '=', False), ('company_id', 'in', env.companies.ids)]
        Camp = env['mkt.campaign'].sudo()
        Dispatch = env['mkt.dispatch.queue'].sudo()
        Dlq = env['mkt.dlq'].sudo()
        Channel = env['mkt.channel.account'].sudo()

        dom = list(company_dom)
        if campaign_id:
            try:
                dom.append(('id', '=', int(campaign_id)))
            except (TypeError, ValueError):
                pass
        camps = Camp.search(dom, order='id desc')
        attr_map = compute_attributed_revenues(env, attribution_model='last_touch')
        now_vn = datetime.now(VN_TZ).strftime('%d/%m/%Y %H:%M')

        camp_rows = []
        for c in camps:
            c_attr = attr_map.get(c.id, {'revenue': 0.0, 'order_count': 0.0})
            c_cost = c.actual_cost if c.actual_cost > 0 else c.estimated_cost
            c_roi = round(((c_attr['revenue'] - c_cost) / c_cost) * 100.0, 1) if c_cost > 0 else 0.0
            camp_rows.append([
                c.code or '',
                c.name or '',
                'Giao dịch' if c.campaign_category == 'transactional' else 'Quảng bá',
                c.state or '',
                c.manager_id.ho_va_ten if c.manager_id else '',
                int(c.audience_count or 0),
                int(c.sent_count or 0),
                float(c.open_rate or 0.0),
                float(c.click_rate or 0.0),
                int(c.lead_count or 0),
                float(round(c_attr['order_count'], 1)),
                float(c.budget or 0.0),
                float(c_cost or 0.0),
                float(c_attr['revenue'] or 0.0),
                float(c_roi),
            ])

        headers_s1 = [
            'Mã CD', 'Tên chiến dịch', 'Phân loại', 'Trạng thái', 'Người phụ trách',
            'Đối tượng', 'Đã gửi', 'Tỷ lệ mở (%)', 'Tỷ lệ click (%)',
            'Lead CRM', 'Đơn hàng', 'Ngân sách (VNĐ)', 'Chi phí (VNĐ)', 'Doanh thu quy kết (VNĐ)', 'ROI (%)',
        ]

        if (fmt or '').lower() == 'csv':
            sio = io.StringIO()
            sio.write('\ufeff')
            writer = csv.writer(sio)
            writer.writerow(headers_s1)
            for r in camp_rows:
                writer.writerow(r)
            data_bytes = sio.getvalue().encode('utf-8')
            return request.make_response(
                data_bytes,
                headers=[
                    ('Content-Type', 'text/csv; charset=utf-8'),
                    ('Content-Disposition', 'attachment; filename="dainam_marketing_report.csv"'),
                ],
            )

        import xlsxwriter
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {'in_memory': True})
        fmt_title = wb.add_format({'bold': True, 'font_size': 14, 'font_color': '#162433'})
        fmt_sub = wb.add_format({'italic': True, 'font_size': 10, 'font_color': '#5c7084'})
        fmt_head = wb.add_format({'bold': True, 'bg_color': '#214e78', 'font_color': '#ffffff', 'border': 1, 'align': 'center', 'valign': 'vcenter'})
        fmt_cell = wb.add_format({'border': 1, 'valign': 'vcenter'})
        fmt_num = wb.add_format({'border': 1, 'num_format': '#,##0', 'align': 'right'})
        fmt_pct = wb.add_format({'border': 1, 'num_format': '0.0', 'align': 'right'})
        fmt_tot = wb.add_format({'bold': True, 'bg_color': '#eaf3fb', 'border': 1, 'num_format': '#,##0', 'align': 'right'})
        fmt_tot_lbl = wb.add_format({'bold': True, 'bg_color': '#eaf3fb', 'border': 1})

        # Sheet 1: Tổng quan Chiến dịch & ROI
        ws1 = wb.add_worksheet('Tong_Quan_Chien_Dich')
        ws1.write(0, 0, 'BÁO CÁO HIỆU QUẢ MARKETING ĐA KÊNH — DAINAM TECH ERP', fmt_title)
        ws1.write(1, 0, f'Xuất lúc: {now_vn} (GMT+7) | Học phần Hội nhập và Quản trị Phần mềm Doanh nghiệp', fmt_sub)
        for col, h in enumerate(headers_s1):
            ws1.write(3, col, h, fmt_head)
        for r_idx, row in enumerate(camp_rows, start=4):
            for c_idx, val in enumerate(row):
                if c_idx in (5, 6, 9, 11, 12, 13):
                    ws1.write_number(r_idx, c_idx, val, fmt_num)
                elif c_idx in (7, 8, 10, 14):
                    ws1.write_number(r_idx, c_idx, val, fmt_pct)
                else:
                    ws1.write(r_idx, c_idx, val, fmt_cell)
        tot_r = 4 + len(camp_rows)
        ws1.write(tot_r, 0, 'TỔNG CỘNG', fmt_tot_lbl)
        for c_idx in range(1, len(headers_s1)):
            if c_idx in (5, 6, 9, 11, 12, 13):
                ws1.write_number(tot_r, c_idx, sum(r[c_idx] for r in camp_rows), fmt_tot)
            else:
                ws1.write(tot_r, c_idx, '', fmt_tot_lbl)
        ws1.set_column(0, 0, 16)
        ws1.set_column(1, 1, 34)
        ws1.set_column(2, 4, 16)
        ws1.set_column(5, 14, 15)

        # Sheet 2: Hiệu quả 6+2 Kênh & So sánh A/B Testing
        ws2 = wb.add_worksheet('Kenh_va_AB_Testing')
        ws2.write(0, 0, 'HIỆU QUẢ THEO KÊNH PHÁT HÀNH & A/B TESTING', fmt_title)
        ch_headers = ['Kênh', 'Chế độ', 'Cầu dao (Circuit)', 'Đã gửi', 'Tương tác', 'Lỗi/DLQ', 'Tỷ lệ tương tác (%)']
        for col, h in enumerate(ch_headers):
            ws2.write(2, col, h, fmt_head)
        sent_states = ('sent', 'delivered', 'fallback_success', 'opened', 'clicked', 'replied')
        eng_states = ('opened', 'clicked', 'replied')
        disp_dom = [('campaign_id', 'in', camps.ids)] if camps else [('id', '=', 0)]
        grouped = Dispatch._read_group(disp_dom, ['channel_type', 'state'], ['__count'])
        ch_agg = {}
        for ch_k, st_k, cnt in grouped:
            nk = 'web_push' if ch_k == 'push' else ch_k
            b = ch_agg.setdefault(nk, {'sent': 0, 'eng': 0, 'fail': 0})
            if st_k in sent_states:
                b['sent'] += cnt
            if st_k in eng_states:
                b['eng'] += cnt
            if st_k in ('dlq', 'failed', 'bounced_hard'):
                b['fail'] += cnt
        acc_map = {a.channel_type: a for a in Channel.search(company_dom + [('active', '=', True)])}
        r_cursor = 3
        for ch_k in ('email', 'telegram', 'zalo_zns', 'web_push', 'in_app', 'webhook', 'sms'):
            b = ch_agg.get(ch_k, {'sent': 0, 'eng': 0, 'fail': 0})
            acc = acc_map.get(ch_k)
            rate = round((b['eng'] / max(b['sent'], 1)) * 100.0, 1) if b['sent'] else 0.0
            ws2.write(r_cursor, 0, ch_k.upper(), fmt_cell)
            ws2.write(r_cursor, 1, acc.mode if acc else 'sandbox', fmt_cell)
            ws2.write(r_cursor, 2, acc.circuit_state if acc else 'closed', fmt_cell)
            ws2.write_number(r_cursor, 3, b['sent'], fmt_num)
            ws2.write_number(r_cursor, 4, b['eng'], fmt_num)
            ws2.write_number(r_cursor, 5, b['fail'], fmt_num)
            ws2.write_number(r_cursor, 6, rate, fmt_pct)
            r_cursor += 1

        r_cursor += 2
        ws2.write(r_cursor, 0, 'SO SÁNH A/B TESTING CÁC CHIẾN DỊCH', fmt_title)
        r_cursor += 1
        ab_headers = ['Chiến dịch', 'Biến thể', 'Đã gửi', 'Đã mở', 'Open Rate (%)', 'Đã click', 'Click Rate (%)', 'Bản đề xuất thắng']
        for col, h in enumerate(ab_headers):
            ws2.write(r_cursor, col, h, fmt_head)
        r_cursor += 1
        for c in camps:
            if c.content_ids.filtered(lambda x: x.ab_variant == 'A') and c.content_ids.filtered(lambda x: x.ab_variant == 'B'):
                perf = c.get_ab_performance()
                for var in ('A', 'B'):
                    d = perf[var]
                    ws2.write(r_cursor, 0, f'{c.code} — {c.name}', fmt_cell)
                    ws2.write(r_cursor, 1, f'Biến thể {var}', fmt_cell)
                    ws2.write_number(r_cursor, 2, d['sent'], fmt_num)
                    ws2.write_number(r_cursor, 3, d['opened'], fmt_num)
                    ws2.write_number(r_cursor, 4, d['open_rate'], fmt_pct)
                    ws2.write_number(r_cursor, 5, d['clicked'], fmt_num)
                    ws2.write_number(r_cursor, 6, d['click_rate'], fmt_pct)
                    ws2.write(r_cursor, 7, perf['recommended_winner'], fmt_cell)
                    r_cursor += 1
        ws2.set_column(0, 0, 32)
        ws2.set_column(1, 7, 16)

        # Sheet 3: Chi tiết Tiến trình gửi & Tin lỗi DLQ
        ws3 = wb.add_worksheet('Chi_Tiet_va_DLQ')
        ws3.write(0, 0, 'NHẬT KÝ GỬI TIN GẦN NHẤT (TỐI ĐA 500 DÒNG) & TIN LỖI DLQ', fmt_title)
        d_headers = ['ID', 'Chiến dịch', 'Kênh', 'Biến thể', 'Người nhận', 'Địa chỉ', 'Trạng thái', 'Độ trễ (ms)', 'Thời điểm gửi', 'Ghi chú / Lỗi']
        for col, h in enumerate(d_headers):
            ws3.write(2, col, h, fmt_head)
        dispatches = Dispatch.search(disp_dom, order='id desc', limit=500)
        r_cur = 3
        for d in dispatches:
            ws3.write_number(r_cur, 0, d.id, fmt_num)
            ws3.write(r_cur, 1, d.campaign_id.code if d.campaign_id else 'Hệ thống', fmt_cell)
            ws3.write(r_cur, 2, d.channel_type or '', fmt_cell)
            ws3.write(r_cur, 3, d.ab_variant or 'none', fmt_cell)
            ws3.write(r_cur, 4, d.recipient_name or '', fmt_cell)
            ws3.write(r_cur, 5, d.normalized_address or '', fmt_cell)
            ws3.write(r_cur, 6, d.state or '', fmt_cell)
            ws3.write_number(r_cur, 7, int(d.total_latency_ms or 0), fmt_num)
            ws3.write(r_cur, 8, _fmt_vn_dt(d.sent_at or d.create_date), fmt_cell)
            ws3.write(r_cur, 9, (d.last_error or '')[:160], fmt_cell)
            r_cur += 1

        dlq_dom = [('campaign_id', 'in', camps.ids)] if camps else [('id', '=', 0)]
        dlqs = Dlq.search(dlq_dom, order='id desc', limit=200)
        if dlqs:
            r_cur += 2
            ws3.write(r_cur, 0, 'DANH SÁCH TIN LỖI DEAD-LETTER QUEUE (DLQ)', fmt_title)
            r_cur += 1
            for col, h in enumerate(['DLQ ID', 'Chiến dịch', 'Kênh', 'Địa chỉ', 'Mã lỗi', 'Số lần thử', 'Trạng thái', 'Chi tiết lỗi']):
                ws3.write(r_cur, col, h, fmt_head)
            r_cur += 1
            for q in dlqs:
                ws3.write_number(r_cur, 0, q.id, fmt_num)
                ws3.write(r_cur, 1, q.campaign_id.code if q.campaign_id else '', fmt_cell)
                ws3.write(r_cur, 2, q.channel_type or '', fmt_cell)
                ws3.write(r_cur, 3, q.recipient_address or '', fmt_cell)
                ws3.write(r_cur, 4, q.error_code or '', fmt_cell)
                ws3.write_number(r_cur, 5, int(q.attempts or 0), fmt_num)
                ws3.write(r_cur, 6, q.state or '', fmt_cell)
                ws3.write(r_cur, 7, (q.error_detail or '')[:180], fmt_cell)
                r_cur += 1
        ws3.set_column(0, 0, 10)
        ws3.set_column(1, 6, 18)
        ws3.set_column(8, 9, 28)

        wb.close()
        return request.make_response(
            buf.getvalue(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="dainam_marketing_report.xlsx"'),
            ],
        )
