# -*- coding: utf-8 -*-
"""F10: AI Dashboard — Model tổng hợp dữ liệu & tóm tắt AI (Odoo 20)."""
from datetime import date, timedelta
import logging
import time
import requests
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class AISummary(models.Model):
    _name = 'chatbot.ai.summary'
    _description = 'AI Daily Summary'
    _order = 'summary_date desc, id desc'

    summary_date = fields.Date(string='Ngày', default=fields.Date.context_today, index=True)
    summary_text = fields.Text(string='Nội dung tóm tắt')

    total_orders_today = fields.Integer(string='Đơn hàng hôm nay')
    total_revenue_today = fields.Float(string='Doanh thu hôm nay')
    overdue_tasks = fields.Integer(string='Task quá hạn')
    high_churn_customers = fields.Integer(string='KH rủi ro cao')
    negative_feedbacks = fields.Integer(string='Phản hồi tiêu cực')
    open_tasks = fields.Integer(string='Task đang mở')

    model_used = fields.Char(string='Model AI', default='local-erp-engine')
    generation_time = fields.Float(string='Thời gian sinh (s)')

    @api.model
    def _cron_generate_daily_summary(self):
        today = date.today()
        if self.search([('summary_date', '=', today)], limit=1):
            return

        start = time.time()
        Order = self.env['khach_hang.order'].sudo()
        Customer = self.env['khach_hang.customer'].sudo()
        Feedback = self.env['khach_hang.feedback'].sudo()

        today_orders = Order.search([
            ('create_date', '>=', str(today)),
            ('state', '!=', 'cancel'),
        ])
        total_orders_today = len(today_orders)
        total_revenue_today = sum(o.total_amount or 0 for o in today_orders)

        overdue_tasks = 0
        open_tasks = 0
        nv_stats = []
        if 'task.management.task' in self.env:
            Task = self.env['task.management.task'].sudo()
            overdue_tasks = Task.search_count([('deadline', '<', today), ('state', 'in', ['todo', 'in_progress'])])
            open_tasks = Task.search_count([('state', 'in', ['todo', 'in_progress'])])
            if 'nhan_vien' in self.env:
                all_nv = self.env['nhan_vien'].sudo().search([('trang_thai_lam_viec', '=', 'dang_lam')], limit=5)
                grouped = Task._read_group(
                    [('nhan_vien_id', 'in', all_nv.ids), ('state', '=', 'done')],
                    ['nhan_vien_id'],
                    ['__count'],
                )
                done_map = {nv.id: cnt for nv, cnt in grouped if nv}
                nv_stats = [f"  - {nv.ho_va_ten}: {done_map.get(nv.id, 0)} task hoàn thành" for nv in all_nv]

        high_churn = Customer.search_count([('churn_risk_label', '=', 'high')])
        week_ago = str(today - timedelta(days=7))
        neg_feedbacks = Feedback.search_count([('sentiment', '=', 'negative'), ('create_date', '>=', week_ago)])

        products = self.env['khach_hang.product'].sudo().search([], limit=3)
        prod_stats = [f"  - {p.name}" for p in products]

        summary_text, model_used = self._generate_ai_summary(
            today=today,
            total_orders_today=total_orders_today,
            total_revenue_today=total_revenue_today,
            overdue_tasks=overdue_tasks,
            open_tasks=open_tasks,
            high_churn=high_churn,
            neg_feedbacks=neg_feedbacks,
            nv_stats=nv_stats,
            prod_stats=prod_stats,
        )

        self.create({
            'summary_date': today,
            'summary_text': summary_text,
            'total_orders_today': total_orders_today,
            'total_revenue_today': total_revenue_today,
            'overdue_tasks': overdue_tasks,
            'open_tasks': open_tasks,
            'high_churn_customers': high_churn,
            'negative_feedbacks': neg_feedbacks,
            'model_used': model_used,
            'generation_time': round(time.time() - start, 2),
        })

    def _generate_ai_summary(self, today, total_orders_today, total_revenue_today,
                             overdue_tasks, open_tasks, high_churn, neg_feedbacks,
                             nv_stats, prod_stats):
        config = self.env['chatbot.config'].sudo().search([('active', '=', True)], limit=1)
        nv_block = '\n'.join(nv_stats) if nv_stats else '  (chưa có dữ liệu)'
        prod_block = '\n'.join(prod_stats) if prod_stats else '  (chưa có dữ liệu)'

        today_str = today.strftime('%d/%m/%Y')
        prompt = f"""Bạn là trợ lý AI phân tích kinh doanh. Hãy viết bản tóm tắt ngắn gọn tình hình ngày {today_str} bằng tiếng Việt:
- Đơn hàng mới hôm nay: {total_orders_today}
- Doanh thu hôm nay: {total_revenue_today:,.0f} VNĐ
- Task quá hạn: {overdue_tasks} | Task đang mở: {open_tasks}
- Khách hàng rủi ro cao: {high_churn} | Phản hồi tiêu cực (7 ngày): {neg_feedbacks}
Nhân viên nổi bật:\n{nv_block}
Sản phẩm:\n{prod_block}"""

        if config:
            if config.gemini_api_key:
                try:
                    model = config.gemini_model or 'gemini-2.5-flash'
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={config.gemini_api_key}"
                    resp = requests.post(
                        url,
                        json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"maxOutputTokens": 500, "temperature": 0.4}},
                        timeout=20,
                    )
                    resp.raise_for_status()
                    ai_text = (
                        resp.json().get('candidates', [{}])[0]
                        .get('content', {}).get('parts', [{}])[0].get('text', '').strip()
                    )
                    if ai_text:
                        return ai_text, model
                except Exception as e:
                    _logger.warning("[F10] Gemini summary lỗi: %s", e)
            else:
                try:
                    text = config.call_unified_llm(prompt)
                    if text:
                        return text, 'unified-llm'
                except Exception as e:
                    _logger.info("[F10] Unified LLM không khả dụng, dùng bản tóm tắt nội bộ: %s", e)

        return self._fallback_summary(
            today, total_orders_today, total_revenue_today,
            overdue_tasks, open_tasks, high_churn, neg_feedbacks
        ), 'local-erp-engine'

    def _fallback_summary(self, today, orders, revenue, overdue, open_t, churn, neg):
        today_str = today.strftime('%d/%m/%Y') if hasattr(today, 'strftime') else str(today)
        return (
            f"Tóm tắt tình hình kinh doanh ngày {today_str}:\n"
            f"• Đơn hàng hôm nay: {orders} | Doanh thu: {revenue:,.0f} VNĐ\n"
            f"• Công việc quá hạn: {overdue} | Công việc đang mở: {open_t}\n"
            f"• Khách hàng rủi ro rời bỏ cao: {churn} | Phản hồi tiêu cực (7 ngày): {neg}"
        )

    @api.model
    def get_latest_summary(self):
        summary = self.search([], limit=1)
        if not summary:
            return None
        return {
            'date': summary.summary_date.strftime('%d/%m/%Y') if summary.summary_date else '',
            'text': summary.summary_text,
            'kpi': {
                'orders_today': summary.total_orders_today,
                'revenue_today': summary.total_revenue_today,
                'overdue_tasks': summary.overdue_tasks,
                'open_tasks': summary.open_tasks,
                'high_churn': summary.high_churn_customers,
                'neg_feedbacks': summary.negative_feedbacks,
            },
        }
