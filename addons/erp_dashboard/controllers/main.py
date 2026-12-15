from odoo import http
from odoo.http import request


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

        orders = env['khach_hang.order'].search([], order='id desc')
        total_revenue = sum(o.total_amount for o in orders if o.state != 'cancel')
        paid_revenue = sum(env['khach_hang.invoice'].search([('state', '=', 'paid')]).mapped('amount_total'))
        unpaid_revenue = sum(env['khach_hang.invoice'].search([('state', 'in', ('unpaid', 'overdue'))]).mapped('amount_total'))

        order_states = {
            'done': sum(1 for o in orders if o.state == 'done'),
            'shipping': sum(1 for o in orders if o.state == 'shipping'),
            'confirmed': sum(1 for o in orders if o.state == 'confirmed'),
            'draft': sum(1 for o in orders if o.state == 'draft'),
            'cancel': sum(1 for o in orders if o.state == 'cancel'),
        }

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
            task_total = Task.search_count([])
            task_overdue = Task.search_count([('is_overdue', '=', True)])
            task_done = Task.search_count([('state', '=', 'done')])
            task_in_progress = Task.search_count([('state', '=', 'in_progress')])
            task_todo = Task.search_count([('state', '=', 'todo')])
            for t in Task.search([], order='is_overdue desc, id desc', limit=6):
                recent_tasks.append({
                    'id': t.id,
                    'name': t.name,
                    'assignee': t.nhan_vien_id.ho_va_ten if t.nhan_vien_id else 'Chưa giao',
                    'customer': t.partner_id.name if t.partner_id else '',
                    'state': t.state,
                    'progress': int(t.progress or 0),
                    'deadline': str(t.deadline) if t.deadline else '',
                    'is_overdue': bool(t.is_overdue),
                })

        recent_orders = [{
            'id': o.id,
            'name': o.name,
            'customer': o.customer_id.name or 'Khách lẻ',
            'salesperson': o.salesperson_id.ho_va_ten or 'Chưa phân công',
            'amount': o.total_amount or 0.0,
            'state': o.state,
            'date': o.create_date.strftime('%d/%m/%Y') if o.create_date else '',
        } for o in orders[:7]]

        return {
            'user_name': env.user.name,
            'hr_total': nv_count,
            'hr_accounts': nv_with_account,
            'vbd_count': vbd_count,
            'vbdi_count': vbdi_count,
            'cust_count': cust_count,
            'churn_high': churn_high,
            'order_count': len(orders),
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
        }
