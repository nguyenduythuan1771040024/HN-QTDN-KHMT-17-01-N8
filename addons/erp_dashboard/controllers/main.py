from odoo import http
from odoo.http import request


try:
    from odoo.addons.website.controllers.main import Website as _OdooWebsite

    class ErpRootRedirectController(_OdooWebsite):
        @http.route('/', type='http', auth='public', website=True, sitemap=False)
        def index(self, **kw):
            """Chuyển thẳng trang gốc '/' vào màn hình đăng nhập ERP hoặc Dashboard /odoo thay vì trang Website trống."""
            if request.session.uid:
                return request.redirect('/odoo')
            return request.redirect('/web/login?redirect=/odoo')
except Exception:
    pass


class ErpDashboardController(http.Controller):

    @http.route('/erp_dashboard/kpis', type='jsonrpc', auth='user')
    def get_kpis(self):
        env = request.env
        nv_count = env['nhan_vien'].search_count([])
        nv_with_account = env['nhan_vien'].search_count([('user_id', '!=', False)])
        vbd_count = env['van_ban_den'].search_count([])
        vbdi_count = env['van_ban_di'].search_count([])
        cust_count = env['khach_hang.customer'].search_count([])
        churn_high = env['khach_hang.customer'].search_count([('churn_risk_label', 'in', ('high', 'medium'))])
        low_stock_prods = env['khach_hang.product'].search([('is_low_stock', '=', True)], limit=6)
        low_stock_count = env['khach_hang.product'].search_count([('is_low_stock', '=', True)])

        Order = env['khach_hang.order']
        order_states = {'done': 0, 'shipping': 0, 'confirmed': 0, 'draft': 0, 'cancel': 0}
        total_revenue = 0.0
        for st, cnt, amt in Order._read_group([], ['state'], ['__count', 'total_amount:sum']):
            if st in order_states:
                order_states[st] = cnt
            if st != 'cancel':
                total_revenue += amt or 0.0
        order_count = sum(order_states.values())

        Invoice = env['khach_hang.invoice']
        paid_revenue = 0.0
        unpaid_revenue = 0.0
        for st, amt in Invoice._read_group([], ['state'], ['amount_total:sum']):
            if st == 'paid':
                paid_revenue += amt or 0.0
            elif st in ('unpaid', 'overdue'):
                unpaid_revenue += amt or 0.0

        ai_logs_total = env['ai.audit.log'].sudo().search_count([])
        ai_blocked = env['ai.audit.log'].sudo().search_count([('status', '=', 'blocked')])
        ai_cached = env['ai.audit.log'].sudo().search_count([('action_type', '=', 'cache')])
        ai_backups = env['ai.audit.backup'].sudo().search_count([])

        task_total = 0
        task_overdue = 0
        task_done = 0
        task_in_progress = 0
        task_todo = 0
        recent_tasks = []
        if 'task.management.task' in env:
            Task = env['task.management.task']
            for st, cnt in Task._read_group([], ['state'], ['__count']):
                task_total += cnt
                if st == 'done':
                    task_done = cnt
                elif st == 'in_progress':
                    task_in_progress = cnt
                elif st == 'todo':
                    task_todo = cnt
            task_overdue = Task.search_count([('is_overdue', '=', True)])
            for t in Task.search([], order='is_overdue desc, id desc', limit=6):
                recent_tasks.append({
                    'id': t.id,
                    'name': t.name,
                    'assignee': t.nhan_vien_id.ho_va_ten if t.nhan_vien_id else 'Chưa giao',
                    'customer': t.partner_id.name if t.partner_id else '',
                    'state': t.state,
                    'progress': int(t.progress or 0),
                    'deadline': t.deadline.strftime('%d/%m/%Y') if t.deadline else '',
                    'is_overdue': bool(t.is_overdue),
                })

        recent_orders = [{
            'id': o.id,
            'name': o.name,
            'customer': o.customer_id.name or 'Khách lẻ',
            'salesperson': o.salesperson_id.ho_va_ten or 'Chưa phân công',
            'amount': o.total_amount or 0.0,
            'state': o.state,
            'date': o.date_order.strftime('%d/%m/%Y') if o.date_order else (o.create_date.strftime('%d/%m/%Y') if o.create_date else ''),
        } for o in Order.search([], order='id desc', limit=7)]

        has_marketing_hub = 'mkt.campaign' in env
        mkt_campaigns = 0
        mkt_running = 0
        mkt_revenue = 0.0
        mkt_leads = 0
        mkt_dlq_open = 0
        mkt_pending_approval = 0
        mkt_unhealthy_channels = 0
        if has_marketing_hub:
            camps = env['mkt.campaign'].sudo().search([])
            mkt_campaigns = len(camps)
            mkt_running = len(camps.filtered(lambda c: c.state == 'running'))
            mkt_pending_approval = len(camps.filtered(lambda c: c.state == 'pending_approval'))
            # Dùng 1 mô hình chuẩn last_touch xuyên suốt để tuyệt đối không đếm trùng doanh thu
            try:
                from odoo.addons.unified_marketing_hub.services.tracker import compute_attributed_revenues
                attr_map = compute_attributed_revenues(env, attribution_model='last_touch')
                mkt_revenue = sum(attr_map.get(cid, {}).get('revenue', 0.0) for cid in camps.ids)
            except Exception:
                mkt_revenue = sum(camps.mapped('attributed_revenue_stored'))
            mkt_leads = sum(camps.mapped('lead_count'))
            mkt_dlq_open = env['mkt.dlq'].sudo().search_count([('state', '=', 'open')])
            if 'mkt.channel.account' in env:
                mkt_unhealthy_channels = env['mkt.channel.account'].sudo().search_count([
                    ('active', '=', True),
                    ('health_status', '!=', 'ok'),
                ])

        ai_summary = None
        if 'chatbot.ai.summary' in env:
            latest_sum = env['chatbot.ai.summary'].sudo().search([], order='summary_date desc, id desc', limit=1)
            if latest_sum and latest_sum.summary_text:
                ai_summary = {
                    'id': latest_sum.id,
                    'date': latest_sum.summary_date.strftime('%d/%m/%Y') if latest_sum.summary_date else '',
                    'text': latest_sum.summary_text[:680],
                    'model': latest_sum.model_used or 'local-erp-engine',
                }

        # [AI-12] Phát hiện Bất thường toàn hệ thống (Anomalies) cho Ban Giám đốc
        anomalies = []
        overdue_inv = Invoice.search_count([('state', '=', 'overdue')])
        if overdue_inv > 0:
            anomalies.append({
                'severity': 'danger',
                'title': f'{overdue_inv} hóa đơn quá hạn thanh toán',
                'detail': f'Tổng công nợ chưa thu: {unpaid_revenue:,.0f} ₫',
                'model': 'khach_hang.invoice',
                'label': 'Hóa Đơn & Công Nợ',
            })
        if churn_high > 0:
            anomalies.append({
                'severity': 'warn',
                'title': f'{churn_high} khách hàng nguy cơ rời bỏ cao/trung bình',
                'detail': 'Nên kích hoạt chiến dịch Win-back trên Marketing Hub.',
                'model': 'khach_hang.customer',
                'label': 'Khách Hàng CRM',
            })
        task_delay_high = 0
        if 'task.management.task' in env:
            task_delay_high = env['task.management.task'].search_count([
                ('state', 'in', ('todo', 'in_progress')),
                ('delay_risk_label', '=', 'high'),
            ])
            if task_delay_high > 0:
                anomalies.append({
                    'severity': 'danger',
                    'title': f'{task_delay_high} công việc nguy cơ trễ hạn cao (AI)',
                    'detail': f'Trong đó {task_overdue} công việc đã quá hạn.',
                    'model': 'task.management.task',
                    'label': 'Quản Lý Công Việc',
                })
        if low_stock_count > 0:
            anomalies.append({
                'severity': 'warn',
                'title': f'{low_stock_count} sản phẩm tồn kho thấp / sắp hết hàng',
                'detail': 'Xem cột Đề xuất nhập bổ sung (AI) trong danh sách Sản phẩm.',
                'model': 'khach_hang.product',
                'label': 'Sản Phẩm & Kho',
            })
        if has_marketing_hub and (mkt_dlq_open > 0 or mkt_unhealthy_channels > 0):
            anomalies.append({
                'severity': 'danger' if mkt_dlq_open > 0 else 'warn',
                'title': f'Marketing: {mkt_dlq_open} tin lỗi DLQ · {mkt_unhealthy_channels} kênh cần kiểm tra',
                'detail': 'Mở Trung tâm Marketing để khôi phục cầu dao hoặc thử lại hàng loạt.',
                'model': 'mkt.dlq',
                'label': 'Tin gửi lỗi Marketing',
            })
        if ai_backups == 0:
            anomalies.append({
                'severity': 'info',
                'title': 'Chưa có bản ghi Sao lưu AI Governance nào',
                'detail': 'Hệ thống sẽ tự động tạo Snapshot mỗi khi Admin sửa/xóa dữ liệu qua AI.',
                'model': 'ai.audit.backup',
                'label': 'Bản sao lưu AI',
            })

        return {
            'user_name': env.user.name,
            'has_marketing_hub': has_marketing_hub,
            'hr_total': nv_count,
            'hr_accounts': nv_with_account,
            'vbd_count': vbd_count,
            'vbdi_count': vbdi_count,
            'cust_count': cust_count,
            'churn_high': churn_high,
            'order_count': order_count,
            'order_states': order_states,
            'total_revenue': total_revenue,
            'paid_revenue': paid_revenue,
            'unpaid_revenue': unpaid_revenue,
            'low_stock_count': low_stock_count,
            'low_stock_list': [{
                'id': p.id,
                'name': p.name,
                'stock': p.stock_quantity,
                'threshold': p.stock_alert_threshold or 10,
                'pct': min(100, int((p.stock_quantity / max(1, (p.stock_alert_threshold or 10) * 2)) * 100)),
            } for p in low_stock_prods],
            'recent_orders': recent_orders,
            'recent_tasks': recent_tasks,
            'ai_logs_total': ai_logs_total,
            'ai_blocked': ai_blocked,
            'ai_cached': ai_cached,
            'ai_backups': ai_backups,
            'task_total': task_total,
            'task_overdue': task_overdue,
            'task_done': task_done,
            'task_in_progress': task_in_progress,
            'task_todo': task_todo,
            'mkt_campaigns': mkt_campaigns,
            'mkt_running': mkt_running,
            'mkt_revenue': mkt_revenue,
            'mkt_leads': mkt_leads,
            'mkt_dlq_open': mkt_dlq_open,
            'mkt_pending_approval': mkt_pending_approval,
            'mkt_unhealthy_channels': mkt_unhealthy_channels,
            'ai_summary': ai_summary,
            'anomalies': anomalies,
            'task_delay_high': task_delay_high,
        }

    @http.route('/erp_dashboard/refresh_ai_briefing', type='jsonrpc', auth='user')
    def refresh_ai_briefing(self):
        """[AI-12] Sinh mới / cập nhật ngay Bản tin Điều hành AI hằng ngày ngay trên Dashboard."""
        env = request.env
        if 'chatbot.ai.summary' not in env:
            return {'ok': False, 'error': 'Phân hệ tổng hợp AI chưa được cài đặt.'}
        Summary = env['chatbot.ai.summary'].sudo()
        from datetime import date as _date
        today = _date.today()
        # Xóa bản tóm tắt cũ trong ngày hôm nay để sinh bản mới nhất có số liệu tức thời
        Summary.search([('summary_date', '=', today)]).unlink()
        Summary._cron_generate_daily_summary()
        latest = Summary.search([], order='summary_date desc, id desc', limit=1)
        if not latest:
            return {'ok': False, 'error': 'Không thể tạo bản tin điều hành.'}
        return {
            'ok': True,
            'ai_summary': {
                'id': latest.id,
                'date': latest.summary_date.strftime('%d/%m/%Y') if latest.summary_date else '',
                'text': (latest.summary_text or '')[:680],
                'model': latest.model_used or 'local-erp-engine',
            },
        }
