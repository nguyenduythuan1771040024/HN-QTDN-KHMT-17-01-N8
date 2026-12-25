# -*- coding: utf-8 -*-
from datetime import date
from markupsafe import Markup
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class TaskManagement(models.Model):
    _name = 'task.management.task'
    _description = 'Quản lý Công Việc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, deadline asc, id desc'

    name = fields.Char(string='Tên công việc', required=True, tracking=True)
    description = fields.Html(string='Mô tả chi tiết')

    partner_id = fields.Many2one('khach_hang.customer', string='Khách hàng', tracking=True)
    order_id = fields.Many2one('khach_hang.order', string='Đơn hàng liên quan', tracking=True, ondelete='cascade')
    nhan_vien_id = fields.Many2one('nhan_vien', string='Người thực hiện', tracking=True)

    start_date = fields.Date(string='Ngày bắt đầu', default=fields.Date.context_today)
    deadline = fields.Date(string='Hạn chót', tracking=True)

    progress = fields.Integer(string='Tiến độ (%)', default=0)
    estimated_hours = fields.Float(string='Giờ dự kiến', default=4.0)
    actual_hours = fields.Float(string='Giờ thực tế', default=0.0)
    is_overdue = fields.Boolean(string='Quá hạn', compute='_compute_is_overdue', store=True)

    # [AI-08] Dự báo sớm nguy cơ trễ hạn (Delay Risk Predictor)
    delay_risk_score = fields.Integer(string='Điểm nguy cơ trễ (%)', compute='_compute_delay_risk', store=True)
    delay_risk_label = fields.Selection([
        ('low', 'An toàn'),
        ('medium', 'Cần lưu ý'),
        ('high', 'Nguy cơ trễ cao'),
    ], string='Dự báo trễ hạn (AI)', compute='_compute_delay_risk', store=True)
    delay_risk_reason = fields.Char(string='Chẩn đoán tiến độ (AI)', compute='_compute_delay_risk', store=True)

    priority = fields.Selection([
        ('0', 'Thấp'),
        ('1', 'Trung bình'),
        ('2', 'Cao'),
        ('3', 'Rất quan trọng'),
    ], string='Độ ưu tiên', default='1')

    state = fields.Selection([
        ('todo', 'Cần làm'),
        ('in_progress', 'Đang thực hiện'),
        ('done', 'Hoàn thành'),
        ('cancel', 'Hủy bỏ'),
    ], string='Trạng thái', default='todo', tracking=True, group_expand='_expand_states')

    @api.depends('deadline', 'state')
    def _compute_is_overdue(self):
        today = date.today()
        for rec in self:
            rec.is_overdue = bool(rec.deadline and rec.deadline < today and rec.state in ('todo', 'in_progress'))

    @api.depends('start_date', 'deadline', 'progress', 'state', 'is_overdue')
    def _compute_delay_risk(self):
        """[AI-08] Dự báo nguy cơ trễ hạn TRƯỚC deadline dựa trên vận tốc tiến độ (Progress Velocity)."""
        today = date.today()
        for rec in self:
            if rec.state in ('done', 'cancel'):
                rec.delay_risk_score = 0
                rec.delay_risk_label = 'low'
                rec.delay_risk_reason = 'Công việc đã kết thúc.'
                continue
            prog = max(0, min(100, int(rec.progress or 0)))
            if not rec.deadline:
                rec.delay_risk_score = 10
                rec.delay_risk_label = 'low'
                rec.delay_risk_reason = 'Chưa thiết lập hạn chót.'
                continue
            if rec.deadline < today:
                overdue_days = (today - rec.deadline).days
                rec.delay_risk_score = min(100, 85 + overdue_days * 3)
                rec.delay_risk_label = 'high'
                rec.delay_risk_reason = f'Đã quá hạn {overdue_days} ngày (tiến độ hiện tại {prog}%).'
                continue

            start = rec.start_date or today
            total_days = max(1, (rec.deadline - start).days)
            elapsed_days = max(0, (today - start).days)
            days_left = (rec.deadline - today).days
            expected_pct = min(100, int(round((elapsed_days / total_days) * 100)))
            lag = max(0, expected_pct - prog)

            if (days_left <= 2 and prog < 80) or lag >= 35:
                rec.delay_risk_score = min(92, max(70, 55 + lag))
                rec.delay_risk_label = 'high'
                rec.delay_risk_reason = (
                    f'Còn {days_left} ngày tới hạn nhưng tiến độ mới đạt {prog}% '
                    f'(kỳ vọng ≥ {expected_pct}% — chậm {lag}%).'
                )
            elif lag >= 18 or (days_left <= 4 and prog < 50):
                rec.delay_risk_score = min(69, max(40, 30 + lag))
                rec.delay_risk_label = 'medium'
                rec.delay_risk_reason = (
                    f'Tiến độ {prog}% đang chậm hơn mốc kỳ vọng {expected_pct}% (còn {days_left} ngày).'
                )
            else:
                rec.delay_risk_score = max(5, min(35, lag))
                rec.delay_risk_label = 'low'
                rec.delay_risk_reason = f'Tiến độ {prog}% bám sát kế hoạch (còn {days_left} ngày).'

    @api.model
    def suggest_best_assignee(self, task_title='', description='', limit_candidates=60):
        """
        [AI-08] Phân công thông minh đa tiêu chí (Weighted Scoring, không N+1):
        - 45% Tải việc đang mở (ít task mở hơn -> điểm cao hơn)
        - 35% Độ tin cậy hoàn thành lịch sử (nhiều task xong, ít quá hạn)
        - 20% Khớp phòng ban / chức vụ / chứng chỉ với từ khóa công việc
        """
        if 'nhan_vien' not in self.env:
            return False, 0.0, 'Chưa cài phân hệ Nhân sự.'
        NV = self.env['nhan_vien'].sudo()
        candidates = NV.search([('trang_thai_lam_viec', '=', 'dang_lam')], limit=limit_candidates)
        if not candidates:
            candidates = NV.search([], limit=limit_candidates)
        if not candidates:
            return False, 0.0, 'Chưa có hồ sơ nhân viên nào.'

        Task = self.sudo()
        open_map = {
            nv.id: cnt for nv, cnt in Task._read_group(
                [('state', 'in', ('todo', 'in_progress')), ('nhan_vien_id', 'in', candidates.ids)],
                ['nhan_vien_id'], ['__count'],
            ) if nv
        }
        done_map = {
            nv.id: cnt for nv, cnt in Task._read_group(
                [('state', '=', 'done'), ('nhan_vien_id', 'in', candidates.ids)],
                ['nhan_vien_id'], ['__count'],
            ) if nv
        }
        overdue_map = {
            nv.id: cnt for nv, cnt in Task._read_group(
                [('is_overdue', '=', True), ('nhan_vien_id', 'in', candidates.ids)],
                ['nhan_vien_id'], ['__count'],
            ) if nv
        }

        hint_low = f'{task_title or ""} {description or ""}'.lower()
        dept_hints = {
            'kỹ thuật': ('kỹ thuật', 'lỗi', 'cài đặt', 'erp', 'tích hợp', 'server', 'triển khai', 'bảo trì', 'api'),
            'kinh doanh': ('đơn hàng', 'báo giá', 'khách hàng', 'bán hàng', 'hợp đồng', 'chốt đơn', 'upsell', 'sales'),
            'marketing': ('marketing', 'chiến dịch', 'email', 'social', 'utm', 'webinar', 'truyền thông'),
            'nhân sự': ('nhân sự', 'tuyển dụng', 'hồ sơ', 'đào tạo', 'chứng chỉ'),
            'hành chính': ('văn bản', 'công văn', 'tờ trình', 'quyết định', 'lưu trữ'),
        }
        wanted_depts = [dk for dk, kws in dept_hints.items() if any(kw in hint_low for kw in kws)]

        best_nv = candidates[0]
        best_score = -999.0
        best_reason = ''

        for nv in candidates:
            o_cnt = open_map.get(nv.id, 0)
            d_cnt = done_map.get(nv.id, 0)
            ov_cnt = overdue_map.get(nv.id, 0)

            load_score = max(0.0, 45.0 - o_cnt * 9.0)
            rel_score = max(0.0, min(35.0, 15.0 + d_cnt * 4.0 - ov_cnt * 10.0))

            profile_txt = ' '.join(filter(None, [
                nv.don_vi_id.ten_don_vi if hasattr(nv, 'don_vi_id') and nv.don_vi_id else '',
                nv.chuc_vu_id.ten_chuc_vu if hasattr(nv, 'chuc_vu_id') and nv.chuc_vu_id else '',
            ])).lower()
            skill_match = any(wd in profile_txt for wd in wanted_depts) if wanted_depts else False
            skill_score = 20.0 if skill_match else 6.0

            total_score = round(load_score + rel_score + skill_score, 1)
            if total_score > best_score:
                best_score = total_score
                best_nv = nv
                dept_lbl = nv.don_vi_id.ten_don_vi if (hasattr(nv, 'don_vi_id') and nv.don_vi_id) else 'Nội bộ'
                best_reason = (
                    f'Đề xuất {nv.ho_va_ten} ({dept_lbl}) — Điểm phù hợp {total_score}/100 '
                    f'(Đang mở: {o_cnt} task, Hoàn thành: {d_cnt}, Quá hạn: {ov_cnt}'
                    + (', khớp chuyên môn phòng ban' if skill_match else '')
                    + ').'
                )

        return best_nv, best_score, best_reason

    def action_ai_suggest_assignee(self):
        """[AI-08] Gợi ý & gán nhân sự tối ưu nhất theo tải việc, tỷ lệ đúng hạn & chuyên môn."""
        self.ensure_one()
        nv, score, reason = self.suggest_best_assignee(self.name, self.description)
        if not nv:
            return False
        self.write({'nhan_vien_id': nv.id})
        self.message_post(body=Markup('<b>AI Phân công thông minh:</b> %s') % reason)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'AI đã gợi ý người thực hiện tối ưu',
                'message': reason,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    @api.constrains('start_date', 'deadline')
    def _check_dates(self):
        for record in self:
            if record.deadline and record.start_date and record.deadline < record.start_date:
                raise ValidationError("Lỗi Logic: Hạn chót phải sau ngày bắt đầu!")

    @api.onchange('state')
    def _onchange_state(self):
        state_progress = {
            'todo': 0,
            'in_progress': 50,
            'done': 100,
            'cancel': 0,
        }
        if self.state in state_progress:
            self.progress = state_progress[self.state]

    def _expand_states(self, states, domain):
        return [key for key, _ in type(self).state.selection]

    def action_todo(self):
        self.write({'state': 'todo', 'progress': 0})

    def action_in_progress(self):
        self.write({'state': 'in_progress', 'progress': 50})

    def action_done(self):
        CareActivity = self.env['khach_hang.care_activity']
        today = fields.Date.context_today(self)
        for rec in self:
            rec.write({'state': 'done', 'progress': 100})
            if rec.partner_id:
                CareActivity.create({
                    'customer_id': rec.partner_id.id,
                    'nhan_vien_id': rec.nhan_vien_id.id if rec.nhan_vien_id else False,
                    'care_date': today,
                    'contact_method': 'phone',
                    'notes': (
                        f'Công việc "{rec.name}" đã hoàn thành. '
                        f'Nhân viên thực hiện: {rec.nhan_vien_id.ho_va_ten if rec.nhan_vien_id else "Chưa phân công"}'
                    ),
                })

    def action_cancel(self):
        self.write({'state': 'cancel', 'progress': 0})
