from odoo import http
from odoo.http import request


class ErpDashboardController(http.Controller):

    @http.route('/erp_dashboard/kpis', type='jsonrpc', auth='user')
    def get_kpis(self):
        env = request.env
        nv_count = env['nhan_vien'].search_count([])
        vbd_count = env['van_ban_den'].search_count([])
        vbdi_count = env['van_ban_di'].search_count([])
        cust_count = env['khach_hang.customer'].search_count([])
        churn_high = env['khach_hang.customer'].search_count([('churn_risk_label', 'in', ('high', 'medium'))])
        low_stock_prods = env['khach_hang.product'].search([('is_low_stock', '=', True)], limit=6)
        low_stock_count = env['khach_hang.product'].search_count([('is_low_stock', '=', True)])

        orders = env['khach_hang.order'].search([])
        total_revenue = sum(o.total_amount for o in orders if o.state != 'cancel')
        paid_revenue = sum(env['khach_hang.invoice'].search([('state', '=', 'paid')]).mapped('amount_total'))
        unpaid_revenue = sum(env['khach_hang.invoice'].search([('state', 'in', ('unpaid', 'overdue'))]).mapped('amount_total'))

        ai_logs_total = env['ai.audit.log'].sudo().search_count([])
        ai_blocked = env['ai.audit.log'].sudo().search_count([('status', '=', 'blocked')])
        ai_cached = env['ai.audit.log'].sudo().search_count([('action_type', '=', 'cache')])
        ai_backups = env['ai.audit.backup'].sudo().search_count([])
        task_total = env['task.management.task'].search_count([]) if 'task.management.task' in env else 0
        task_overdue = env['task.management.task'].search_count([('is_overdue', '=', True)]) if 'task.management.task' in env else 0
        task_done = env['task.management.task'].search_count([('state', '=', 'done')]) if 'task.management.task' in env else 0

        recent_orders = [{
            'id': o.id,
            'name': o.name,
            'customer': o.customer_id.name or '',
            'salesperson': o.salesperson_id.ho_va_ten or 'Chưa phân công',
            'amount': o.total_amount or 0.0,
            'state': o.state,
        } for o in orders[:8]]

        return {
            'hr_total': nv_count,
            'vbd_count': vbd_count,
            'vbdi_count': vbdi_count,
            'cust_count': cust_count,
            'churn_high': churn_high,
            'order_count': len(orders),
            'total_revenue': total_revenue,
            'paid_revenue': paid_revenue,
            'unpaid_revenue': unpaid_revenue,
            'low_stock_count': low_stock_count,
            'low_stock_list': [{'name': p.name, 'stock': p.stock_quantity, 'threshold': p.stock_alert_threshold} for p in low_stock_prods],
            'recent_orders': recent_orders,
            'ai_logs_total': ai_logs_total,
            'ai_blocked': ai_blocked,
            'ai_cached': ai_cached,
            'ai_backups': ai_backups,
            'task_total': task_total,
            'task_overdue': task_overdue,
            'task_done': task_done,
        }
