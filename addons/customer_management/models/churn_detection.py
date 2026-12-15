# -*- coding: utf-8 -*-
"""
F5: Churn Detection — Phát hiện khách hàng có nguy cơ rời bỏ.

Score tính từ 3 tín hiệu:
  - Số ngày kể từ đơn hàng cuối (recency)
  - Tỷ lệ phản hồi tiêu cực gần đây (sentiment từ F4)
  - Tỷ lệ đơn hàng bị hủy (cancel rate)

Cron hàng tuần tính lại score và tự tạo care_activity cho KH rủi ro cao.
"""
from datetime import date, timedelta
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)

THRESHOLD_HIGH = 65
THRESHOLD_MED = 35


def _to_date(value):
    if not value:
        return None
    return value.date() if hasattr(value, 'date') else value


class ChurnDetection(models.Model):
    """Extend khach_hang.customer với các field và logic phát hiện churn."""
    _inherit = 'khach_hang.customer'

    churn_risk_score = fields.Float(
        string='Rủi ro rời bỏ (%)',
        digits=(5, 1),
        readonly=True,
        help='0–100%. Tính từ recency, sentiment tiêu cực và tỷ lệ đơn hủy.',
    )
    churn_risk_label = fields.Selection([
        ('low', 'Thấp'),
        ('medium', 'Trung bình'),
        ('high', 'Cao'),
    ], string='Mức rủi ro', readonly=True)

    churn_last_computed = fields.Date(
        string='Tính lần cuối',
        readonly=True,
    )
    churn_reason = fields.Char(
        string='Lý do rủi ro',
        readonly=True,
        help='Mô tả tóm tắt các yếu tố đóng góp vào điểm rủi ro.',
    )

    def _compute_churn_score(self):
        """Tính churn score (0–100) cho 1 khách hàng."""
        self.ensure_one()
        score = 0.0
        reasons = []

        # 1. Recency — ngày từ đơn cuối (tối đa 40 điểm)
        done_orders = self.order_ids.filtered(lambda o: o.state == 'done')
        if done_orders:
            order_dates = [
                _to_date(o.date_order) or _to_date(o.create_date)
                for o in done_orders
            ]
            order_dates = [d for d in order_dates if d]
            last_date = max(order_dates, default=None)
            if last_date:
                days_since = max((date.today() - last_date).days, 0)
                recency_score = min(days_since / 90 * 40, 40)
                score += recency_score
                if days_since > 30:
                    reasons.append(f"Chưa mua hàng {days_since} ngày")
        else:
            score += 20
            reasons.append("Chưa có đơn hoàn thành")

        # 2. Negative sentiment — phản hồi tiêu cực gần đây (tối đa 35 điểm)
        recent_feedbacks = self.env['khach_hang.feedback'].search([
            ('customer_id', '=', self.id),
            ('sentiment', '!=', False),
        ], order='create_date desc, id desc', limit=5)

        if recent_feedbacks:
            neg_count = len(recent_feedbacks.filtered(lambda f: f.sentiment == 'negative'))
            neg_ratio = neg_count / len(recent_feedbacks)
            score += neg_ratio * 35
            if neg_count > 0:
                reasons.append(f"{neg_count}/{len(recent_feedbacks)} phản hồi tiêu cực")

        # 3. Cancel rate — tỷ lệ đơn hủy (tối đa 25 điểm)
        all_orders = self.order_ids
        if all_orders:
            cancelled = all_orders.filtered(lambda o: o.state == 'cancel')
            cancel_rate = len(cancelled) / len(all_orders)
            score += cancel_rate * 25
            if cancel_rate > 0.2:
                reasons.append(f"Tỷ lệ hủy đơn {cancel_rate:.0%}")

        score = min(round(score, 1), 100.0)
        return score, reasons

    def _update_churn_risk(self):
        self.ensure_one()
        score, reasons = self._compute_churn_score()

        if score >= THRESHOLD_HIGH:
            label = 'high'
        elif score >= THRESHOLD_MED:
            label = 'medium'
        else:
            label = 'low'

        self.write({
            'churn_risk_score': score,
            'churn_risk_label': label,
            'churn_last_computed': date.today(),
            'churn_reason': '; '.join(reasons) if reasons else 'Ổn định',
        })

        if label == 'high':
            self._create_churn_care_activity(score, reasons)

        return score, label

    def _create_churn_care_activity(self, score, reasons):
        existing = self.env['khach_hang.care_activity'].search([
            ('customer_id', '=', self.id),
            ('notes', 'ilike', '[F5 Churn]'),
            ('care_date', '>=', str(date.today() - timedelta(days=7))),
        ], limit=1)
        if existing:
            return

        self.env['khach_hang.care_activity'].create({
            'customer_id': self.id,
            'care_date': date.today(),
            'nhan_vien_id': self.nhan_vien_phu_trach_id.id if self.nhan_vien_phu_trach_id else False,
            'contact_method': 'phone',
            'notes': (
                f"[F5 Churn] Khách hàng có rủi ro rời bỏ cao ({score:.1f}%). "
                f"Lý do: {'; '.join(reasons)}. "
                f"Đề xuất: liên hệ chăm sóc ngay và đề xuất phương án hỗ trợ."
            ),
        })
        _logger.info("[F5] Tạo care activity cảnh báo churn cho KH %s (score=%.1f%%)", self.name, score)

    @api.model
    def _cron_compute_churn_risk(self):
        customers = self.search([])
        _logger.info("[F5-CRON] Bắt đầu tính churn risk cho %d khách hàng.", len(customers))
        high_count = 0
        for customer in customers:
            try:
                _, label = customer._update_churn_risk()
                if label == 'high':
                    high_count += 1
            except Exception as e:
                _logger.error("[F5] Lỗi khi tính churn cho KH %s: %s", customer.id, e)
        _logger.info("[F5-CRON] Hoàn thành. Tổng rủi ro cao: %d/%d KH.", high_count, len(customers))

    def action_compute_churn_risk(self):
        for rec in self:
            rec._update_churn_risk()
        if len(self) == 1:
            msg = f'Điểm rủi ro: {self.churn_risk_score:.1f}% ({self.churn_risk_label})'
            notif_type = 'success' if self.churn_risk_label == 'low' else 'warning'
        else:
            high_cnt = len(self.filtered(lambda r: r.churn_risk_label == 'high'))
            msg = f'Đã cập nhật Churn Risk cho {len(self)} khách hàng ({high_cnt} rủi ro cao).'
            notif_type = 'warning' if high_cnt else 'success'
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Churn Risk đã được cập nhật',
                'message': msg,
                'type': notif_type,
                'sticky': False,
            },
        }
