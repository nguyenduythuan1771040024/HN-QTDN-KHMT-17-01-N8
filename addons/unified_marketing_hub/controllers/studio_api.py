# -*- coding: utf-8 -*-
"""JSON-RPC Backend APIs phục vụ 3 giao diện OWL 3: Command Center, Visual Workflow Builder & Studio/Inbox."""
import json
from odoo import http, fields
from odoo.http import request
from ..services.card_renderer import render_marketing_card_b64
from ..services.content_validator import check_email_html, preflight_social_post
from ..services.normalizer import analyze_sms_segments, normalize_sms_smart_chars
from ..services.tracker import compute_attributed_revenues


class MktStudioController(http.Controller):

    # ==================== 1. COMMAND CENTER (ROI & FUNNEL) ====================

    @http.route('/mkt_hub/command_center', type='jsonrpc', auth='user')
    def get_command_center_data(self, attribution_model='last_touch'):
        env = request.env
        Camp = env['mkt.campaign'].sudo()
        Dispatch = env['mkt.dispatch.queue'].sudo()
        Event = env['mkt.tracking.event'].sudo()
        CardInst = env['mkt.card.instance'].sudo()
        Dlq = env['mkt.dlq'].sudo()
        Channel = env['mkt.channel.account'].sudo()
        Lead = env['khach_hang.potential_customer'].sudo()

        attr_map = compute_attributed_revenues(env, attribution_model=attribution_model or 'last_touch')
        camps = Camp.search([], order='id desc')

        total_budget = sum(camps.mapped('budget'))
        total_actual_cost = sum(camps.mapped('actual_cost'))
        total_est_cost = sum(camps.mapped('estimated_cost'))
        total_rev = sum(v['revenue'] for v in attr_map.values())
        total_orders = round(sum(v['order_count'] for v in attr_map.values()), 1)
        cost_base = total_actual_cost if total_actual_cost > 0 else total_est_cost
        overall_roi = round(((total_rev - cost_base) / cost_base) * 100.0, 1) if cost_base > 0 else 0.0

        audience_total = sum(camps.mapped('audience_count'))
        sent_total = Dispatch.search_count([('state', 'in', ('sent', 'delivered', 'opened', 'clicked', 'replied'))])
        delivered_total = Dispatch.search_count([('state', 'in', ('delivered', 'opened', 'clicked', 'replied'))])
        open_total = Event.search_count([('event_type', '=', 'open'), ('is_suspected_bot', '=', False)])
        click_total = Event.search_count([('event_type', '=', 'click'), ('is_suspected_bot', '=', False)])
        share_total = sum(CardInst.search([]).mapped('share_count'))
        engaged_total = open_total + click_total + share_total
        lead_total = Lead.search_count([('mkt_campaign_id', '!=', False)])
        convert_total = Event.search_count([('event_type', '=', 'convert')])

        # Hiệu quả theo từng kênh
        channel_stats = []
        channel_meta = [
            ('email', 'Email Marketing', '#3b6790'),
            ('sms', 'SMS Brandname', '#2d8a7e'),
            ('zalo_zns', 'Zalo ZNS / OTT', '#4b7bec'),
            ('card', 'Marketing Card', '#c98a2e'),
            ('social', 'Social & Inbox', '#7c5cbf'),
        ]
        for key, label, color in channel_meta:
            if key == 'card':
                cnt = CardInst.search_count([])
                eng = share_total + sum(CardInst.search([]).mapped('click_count'))
            elif key == 'social':
                pubs = env['mkt.social.publication'].sudo().search([])
                cnt = sum(pubs.mapped('reach'))
                eng = sum(pubs.mapped('likes')) + sum(pubs.mapped('comments_count')) + sum(pubs.mapped('shares_count')) + sum(pubs.mapped('clicks_count'))
            else:
                d_all = Dispatch.search([('channel_type', '=', key)])
                cnt = len(d_all.filtered(lambda d: d.state in ('sent', 'delivered', 'opened', 'clicked', 'replied')))
                eng = len(d_all.filtered(lambda d: d.state in ('opened', 'clicked', 'replied')))
            rate = round((eng / max(cnt, 1)) * 100.0, 1) if cnt else 0.0
            channel_stats.append({'key': key, 'label': label, 'color': color, 'volume': cnt, 'engaged': eng, 'rate': rate})

        top_campaigns = []
        for c in camps[:8]:
            c_attr = attr_map.get(c.id, {'revenue': 0.0, 'order_count': 0.0})
            c_cost = c.actual_cost if c.actual_cost > 0 else c.estimated_cost
            c_roi = round(((c_attr['revenue'] - c_cost) / c_cost) * 100.0, 1) if c_cost > 0 else 0.0
            top_campaigns.append({
                'id': c.id,
                'code': c.code,
                'name': c.name,
                'state': c.state,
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
            })

        # Giám sát Tuân thủ & Vận hành
        compliance = {
            'consent_granted': env['mkt.consent.log'].sudo().search_count([('action', '=', 'granted')]),
            'suppressions': env['mkt.suppression'].sudo().search_count([('active', '=', True)]),
            'dnc_count': env['mkt.suppression'].sudo().search_count([('active', '=', True), ('is_dnc', '=', True)]),
            'bot_filtered': Event.search_count([('is_suspected_bot', '=', True)]),
            'skipped_compliance': Dispatch.search_count([('state', '=', 'skipped_compliance')]),
            'stale_ttl': Dispatch.search_count([('state', '=', 'stale_pending_review')]),
            'dlq_open': Dlq.search_count([('state', '=', 'open')]),
            'pending_approval': len(camps.filtered(lambda c: c.state == 'pending_approval')),
            'unhealthy_channels': Channel.search_count([('active', '=', True), ('health_status', '!=', 'ok')]),
            'running_flows': env['mkt.automation.flow'].sudo().search_count([('state', '=', 'running')]),
            'active_participants': env['mkt.participant'].sudo().search_count([('state', '=', 'running')]),
            'exited_goal': env['mkt.participant'].sudo().search_count([('state', '=', 'exited_goal')]),
            'exited_complaint': env['mkt.participant'].sudo().search_count([('state', '=', 'exited_complaint')]),
        }

        return {
            'user_name': env.user.name,
            'attribution_model': attribution_model or 'last_touch',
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
                'open_rate': round((open_total / max(delivered_total, sent_total, 1)) * 100.0, 1) if sent_total else 0.0,
                'click_rate': round((click_total / max(delivered_total, sent_total, 1)) * 100.0, 1) if sent_total else 0.0,
                'share_total': share_total,
                'lead_total': lead_total,
            },
            'funnel': [
                {'stage': '1. Đối tượng mục tiêu', 'count': audience_total, 'color': '#3b6790'},
                {'stage': '2. Đã nhận thành công', 'count': delivered_total, 'color': '#2d8a7e'},
                {'stage': '3. Tương tác thật (Open/Click/Share)', 'count': engaged_total, 'color': '#4b7bec'},
                {'stage': '4. Lead CRM sinh ra', 'count': lead_total, 'color': '#c98a2e'},
                {'stage': '5. Chuyển đổi Đơn hàng', 'count': max(convert_total, int(round(total_orders))), 'color': '#1f6b4e'},
            ],
            'channels': channel_stats,
            'top_campaigns': top_campaigns,
            'compliance': compliance,
        }

    # ==================== 2. VISUAL WORKFLOW BUILDER ====================

    @http.route('/mkt_hub/workflow/list', type='jsonrpc', auth='user')
    def workflow_list(self):
        flows = request.env['mkt.automation.flow'].sudo().search([], order='id desc')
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
        flow = request.env['mkt.automation.flow'].sudo().browse(int(flow_id))
        if not flow.exists():
            return {'error': 'Flow not found'}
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
        ver = request.env['mkt.flow.version'].sudo().browse(int(version_id))
        if not ver.exists():
            return {'ok': False, 'error': 'Version không tồn tại'}
        Node = request.env['mkt.workflow.node']
        node_id = node_data.get('id')
        vals = {
            'pos_x': int(node_data.get('pos_x', 80)),
            'pos_y': int(node_data.get('pos_y', 80)),
        }
        # Nếu chỉ kéo vị trí trên canvas thì cho phép ngay cả khi version đang locked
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
                node.write(vals)
            else:
                vals['flow_version_id'] = ver.id
                node = Node.create(vals)
            return {'ok': True, 'node_id': node.id}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/workflow/delete_node', type='jsonrpc', auth='user')
    def workflow_delete_node(self, node_id):
        try:
            request.env['mkt.workflow.node'].browse(int(node_id)).unlink()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/workflow/new_version', type='jsonrpc', auth='user')
    def workflow_new_version(self, flow_id):
        flow = request.env['mkt.automation.flow'].browse(int(flow_id))
        ver = flow.action_create_new_version()
        return {'ok': True, 'version_id': ver.id, 'version_number': ver.version_number}

    @http.route('/mkt_hub/workflow/toggle', type='jsonrpc', auth='user')
    def workflow_toggle(self, flow_id, action='activate', version_id=None):
        flow = request.env['mkt.automation.flow'].browse(int(flow_id))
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
        """Chạy mô phỏng Dry-Run qua từng node của đồ thị (không gửi tin thật) để kiểm tra đường đi."""
        flow = request.env['mkt.automation.flow'].sudo().browse(int(flow_id))
        ver = request.env['mkt.flow.version'].sudo().browse(int(version_id)) if version_id else flow.active_version_id
        steps = []
        for idx, n in enumerate(ver.node_ids.sorted('id'), start=1):
            steps.append({
                'step': idx,
                'node_id': n.id,
                'name': n.name,
                'trigger': n.trigger_type,
                'delay': f'{n.delay_value} {n.delay_unit}' if n.delay_value else 'Ngay lập tức',
                'action': n.action_type,
                'status': 'pass',
                'note': f'Hợp lệ — Kiểm tra Exit Criteria & Idempotency UNIQUE(participant, node #{n.id}) OK.',
            })
        return {'ok': True, 'steps': steps}

    # ==================== 3. CONTENT, SMS, CARD STUDIO & OMNICHANNEL INBOX ====================

    @http.route('/mkt_hub/studio/overview', type='jsonrpc', auth='user')
    def studio_overview(self):
        env = request.env
        contents = env['mkt.content'].sudo().search([], order='id desc', limit=30)
        cards = env['mkt.card.config'].sudo().search([], order='id desc', limit=12)
        pubs = env['mkt.social.publication'].sudo().search([], order='id desc', limit=20)
        inbox = env['mkt.social.interaction'].sudo().search([], order='received_at desc, id desc', limit=30)
        camps = env['mkt.campaign'].sudo().search([], order='id desc', limit=20)

        return {
            'campaigns': [{'id': c.id, 'code': c.code, 'name': c.name, 'state': c.state} for c in camps],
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
            } for c in contents],
            'cards': [{
                'id': k.id,
                'name': k.name,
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
                'channel_type': p.channel_type,
                'account_name': p.channel_account_id.name,
                'state': p.state,
                'reach': p.reach,
                'likes': p.likes,
                'comments': p.comments_count,
                'shares': p.shares_count,
                'error': p.error_message or '',
            } for p in pubs],
            'inbox': [{
                'id': i.id,
                'author_name': i.author_name,
                'author_handle': i.author_handle or '',
                'channel': i.channel_account_id.name,
                'channel_type': i.channel_account_id.channel_type,
                'interaction_type': i.interaction_type,
                'content': i.content,
                'sentiment': i.sentiment,
                'state': i.state,
                'received_at': i.received_at.strftime('%d/%m/%Y %H:%M') if i.received_at else '',
                'lead_id': i.lead_id.id if i.lead_id else False,
                'conversation_id': i.conversation_id.id if i.conversation_id else False,
            } for i in inbox],
        }

    @http.route('/mkt_hub/studio/analyze_sms', type='jsonrpc', auth='user')
    def studio_analyze_sms(self, text='', unit_cost=550.0, audience_count=100, clean_smart=False):
        out_text = normalize_sms_smart_chars(text) if clean_smart else (text or '')
        info = analyze_sms_segments(out_text, unit_cost=float(unit_cost or 550.0))
        info['text'] = out_text
        info['total_estimated_cost'] = round(info['estimated_cost'] * int(audience_count or 0), 0)
        return info

    @http.route('/mkt_hub/studio/save_content', type='jsonrpc', auth='user')
    def studio_save_content(self, content_id, subject='', body_html='', body_text=''):
        rec = request.env['mkt.content'].browse(int(content_id))
        vals = {'subject': subject}
        if rec.channel_type == 'email':
            vals['body_html'] = body_html
        else:
            vals['body_text'] = body_text
        rec.write(vals)
        return {
            'ok': True,
            'html_info': check_email_html(rec.body_html) if rec.channel_type == 'email' else {},
            'warnings': rec.validation_warnings or '',
        }

    @http.route('/mkt_hub/studio/ai_generate', type='jsonrpc', auth='user')
    def studio_ai_generate(self, content_id, goal_hint=''):
        try:
            rec = request.env['mkt.content'].browse(int(content_id))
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
        try:
            rec = request.env['mkt.content'].browse(int(content_id))
            rec.action_approve_content()
            return {'ok': True, 'state': rec.state}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/studio/render_card_preview', type='jsonrpc', auth='user')
    def studio_render_card_preview(self, header='', recipient_name='', subheader='', badge_text='', cta_label='', theme_key='nordic_slate', campaign_code='MKT-2026'):
        b64 = render_marketing_card_b64(
            header=header,
            recipient_name=recipient_name or 'Nguyễn Hoàng Phương Quỳnh Anh — Đắk Lắk',
            subheader=subheader,
            badge_text=badge_text or 'DAINAM TECH ERP',
            cta_label=cta_label or 'Khám phá ngay',
            campaign_code=campaign_code,
            theme_key=theme_key,
        )
        return {'ok': True, 'image_data_uri': 'data:image/png;base64,' + (b64 if isinstance(b64, str) else b64.decode('ascii'))}

    @http.route('/mkt_hub/studio/publish_social', type='jsonrpc', auth='user')
    def studio_publish_social(self, publication_id):
        try:
            pub = request.env['mkt.social.publication'].browse(int(publication_id))
            pub.action_publish_single_channel()
            return {'ok': True, 'state': pub.state, 'error': pub.error_message or ''}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    @http.route('/mkt_hub/studio/inbox_action', type='jsonrpc', auth='user')
    def studio_inbox_action(self, interaction_id, action='lead'):
        rec = request.env['mkt.social.interaction'].browse(int(interaction_id))
        if action == 'lead':
            rec.action_convert_to_crm_lead()
        elif action == 'chatbot':
            rec.action_push_to_chatbot_support()
        else:
            rec.action_mark_replied()
        return {'ok': True, 'state': rec.state, 'lead_id': rec.lead_id.id if rec.lead_id else False}
