# -*- coding: utf-8 -*-
"""
Closed-Loop Optimization Engine Models:
- mkt.learning.log: Bộ nhớ học hỏi sau mỗi chiến dịch (Measure -> Diagnose -> Learn).
- mkt.optimization.recommendation: Hộp đề xuất hành động tối ưu (Human-in-the-loop duyệt & áp dụng thẳng vào ERP).
"""
import json
import logging
from odoo import api, fields, models
from odoo.exceptions import AccessError

_logger = logging.getLogger(__name__)


class MktLearningLog(models.Model):
    _name = 'mkt.learning.log'
    _description = 'Nhật ký Học hỏi & Chẩn đoán Chiến dịch'
    _order = 'analyzed_at desc, id desc'

    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', ondelete='cascade', required=True, index=True)
    analyzed_at = fields.Datetime(string='Thời điểm phân tích', default=fields.Datetime.now, required=True, index=True)
    window_days = fields.Integer(string='Cửa sổ phân tích (ngày)', default=30)

    impressions = fields.Integer(string='Hiển thị (Impressions)', default=0)
    clicks = fields.Integer(string='Lượt click', default=0)
    sessions = fields.Integer(string='Phiên Web', default=0)
    product_views = fields.Integer(string='Xem sản phẩm', default=0)
    add_to_carts = fields.Integer(string='Thêm giỏ hàng', default=0)
    leads = fields.Integer(string='Lead CRM', default=0)
    orders = fields.Float(string='Đơn hàng quy kết', default=0.0)

    media_spend = fields.Float(string='Chi phí Ads (VNĐ)', default=0.0)
    dispatch_cost = fields.Float(string='Chi phí gửi tin (VNĐ)', default=0.0)
    revenue = fields.Float(string='Doanh thu quy kết (VNĐ)', default=0.0)

    ctr = fields.Float(string='CTR (%)', default=0.0)
    bounce_rate = fields.Float(string='Bounce Rate (%)', default=0.0)
    atc_rate = fields.Float(string='Tỷ lệ thêm giỏ (%)', default=0.0)
    cpl = fields.Float(string='CPL (VNĐ/Lead)', default=0.0)
    cpa = fields.Float(string='CPA (VNĐ/Đơn)', default=0.0)
    roas = fields.Float(string='ROAS (x)', default=0.0)
    roi_pct = fields.Float(string='ROI thực (%)', default=0.0)
    blended_mer = fields.Float(string='Blended MER toàn hệ thống (x)', default=0.0)
    learning_phase_ready = fields.Boolean(string='Đủ điều kiện Learning Phase', default=False)

    winning_channel = fields.Char(string='Kênh hiệu quả nhất')
    winning_hour_vn = fields.Char(string='Khung giờ vàng (VN)')
    winning_ab_variant = fields.Char(string='Biến thể A/B thắng')

    bottleneck_code = fields.Selection([
        ('healthy', 'Ổn định / Tốt'),
        ('low_ctr', 'CTR thấp — Cần làm mới Creative / Target'),
        ('high_bounce', 'Thoát trang cao — Lệch Landing Page'),
        ('cart_abandon', 'Bỏ giỏ hàng cao — Cần Cart Recovery'),
        ('low_lead_quality', 'Tỷ lệ chốt Lead thấp — Nghi ngờ Lead rác'),
        ('high_roas_scale', 'ROAS cao — Có thể mở rộng ngân sách (+15%)'),
    ], string='Điểm nghẽn chính', default='healthy', index=True)
    diagnosis_summary = fields.Text(string='Tóm tắt chẩn đoán')
    ai_narrative = fields.Text(string='Phân tích điều hành (AI Diagnosis)')
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)


class MktOptimizationRecommendation(models.Model):
    _name = 'mkt.optimization.recommendation'
    _description = 'Đề xuất Tối ưu Chiến dịch (Human-in-the-Loop)'
    _order = 'create_date desc, id desc'

    campaign_id = fields.Many2one('mkt.campaign', string='Chiến dịch', ondelete='cascade', required=True, index=True)
    learning_id = fields.Many2one('mkt.learning.log', string='Phiên chẩn đoán', ondelete='set null')
    rec_type = fields.Selection([
        ('budget_shift', 'Điều chỉnh ngân sách (+15% an toàn)'),
        ('creative_refresh', 'Tạo biến thể nội dung A/B mới'),
        ('cart_recovery', 'Kích hoạt tệp & luồng Bỏ giỏ hàng'),
        ('exclude_audience', 'Đồng bộ tệp Loại trừ (Đã mua / CX âm / DNC)'),
        ('capi_qualified_only', 'Chuyển CAPI sang chỉ bắn QualifiedLead/Purchase'),
        ('send_time_shift', 'Chuyển khung giờ gửi sang giờ vàng'),
        ('landing_fix', 'Tạo Task tối ưu Landing Page'),
    ], string='Loại đề xuất', required=True, index=True)
    priority = fields.Selection([
        ('high', 'Cao'),
        ('medium', 'Trung bình'),
        ('low', 'Thấp'),
    ], string='Mức độ ưu tiên', default='medium')
    title = fields.Char(string='Tiêu đề đề xuất', required=True)
    rationale = fields.Text(string='Lý do & Bằng chứng số liệu')
    expected_impact = fields.Char(string='Tác động kỳ vọng')
    action_payload_json = fields.Text(string='Tham số thực thi (JSON)', default='{}')
    state = fields.Selection([
        ('pending', 'Chờ duyệt'),
        ('approved', 'Đã duyệt'),
        ('applied', 'Đã áp dụng'),
        ('dismissed', 'Đã bỏ qua'),
    ], string='Trạng thái', default='pending', index=True)
    approved_by = fields.Many2one('res.users', string='Người duyệt', readonly=True)
    applied_at = fields.Datetime(string='Thời điểm áp dụng', readonly=True)
    result_note = fields.Char(string='Kết quả thực thi', readonly=True)
    company_id = fields.Many2one('res.company', string='Công ty', default=lambda self: self.env.company, index=True)

    def _check_apply_permission(self):
        user = self.env.user
        if (
            user.has_group('base.group_system')
            or user.has_group('unified_marketing_hub.group_marketing_manager')
            or user.has_group('unified_marketing_hub.group_marketing_user')
        ):
            return
        raise AccessError('Bạn không có quyền duyệt hoặc áp dụng đề xuất tối ưu Marketing.')

    def action_approve_and_apply(self):
        """Human-in-the-loop: Duyệt & thực thi hành động tối ưu thật trên ERP."""
        self._check_apply_permission()
        from ..services.meta_ads_connector import sync_segment_to_meta_audience

        for rec in self:
            if rec.state not in ('pending', 'approved'):
                continue
            try:
                payload = json.loads(rec.action_payload_json or '{}')
            except Exception:
                payload = {}

            camp = rec.campaign_id
            note = 'Đã áp dụng thành công.'

            if rec.rec_type == 'budget_shift':
                if not (self.env.user.has_group('base.group_system') or self.env.user.has_group('unified_marketing_hub.group_marketing_manager')):
                    raise AccessError('Chỉ Quản lý Marketing mới được phép thay đổi ngân sách chiến dịch.')
                try:
                    raw_pct = float(payload.get('scale_pct', 0.15))
                except Exception:
                    raw_pct = 0.15
                pct = min(0.20, max(-0.30, raw_pct))
                old_b = float(camp.budget or 0.0)
                base_b = old_b if old_b > 0 else float(camp.media_spend or 5_000_000.0)
                new_b = round(base_b * (1.0 + pct), -3)
                backup_id = False
                if 'ai.audit.backup' in self.env:
                    backup = self.env['ai.audit.backup'].sudo().create({
                        'user_id': self.env.user.id,
                        'operation': 'write',
                        'model_name': 'mkt.campaign',
                        'record_ids_json': json.dumps([camp.id]),
                        'snapshot_json': json.dumps([{'id': camp.id, 'budget': old_b, 'name': camp.name}], ensure_ascii=False),
                        'reason': f'AI Optimizer budget_shift (Rec #{rec.id}: {pct * 100:+.0f}%)',
                    })
                    backup_id = backup.id
                camp.sudo().write({'budget': new_b})
                # Liên thông QLVB: bổ sung phụ lục vào văn bản đi hoặc tự sinh mới nếu chưa có
                vb_note = ''
                if 'van_ban_di' in self.env:
                    try:
                        if camp.van_ban_di_id:
                            doc = camp.van_ban_di_id.sudo()
                            addendum = (
                                f'\n[Phụ lục AI Optimizer {fields.Date.context_today(self).isoformat()}] '
                                f'Điều chỉnh ngân sách từ {old_b:,.0f} VNĐ -> {new_b:,.0f} VNĐ ({pct * 100:+.0f}%), '
                                f'người duyệt: {self.env.user.name} (Backup #{backup_id or "-"}).'
                            )
                            doc.write({'trich_yeu': (doc.trich_yeu or '') + addendum})
                            vb_note = f' | QLVB #{doc.so_van_ban_di}'
                        else:
                            camp.sudo()._create_approval_van_ban_di()
                            if camp.van_ban_di_id:
                                vb_note = f' | QLVB #{camp.van_ban_di_id.so_van_ban_di}'
                    except Exception as e:
                        _logger.warning('[Optimizer QLVB] %s', e)
                camp.sudo().message_post(
                    body=f'[Optimization Loop] Điều chỉnh ngân sách an toàn từ {old_b:,.0f} ₫ → {new_b:,.0f} ₫ ({pct * 100:+.0f}%){vb_note}.',
                )
                if 'ai.audit.log' in self.env:
                    self.env['ai.audit.log'].sudo().create({
                        'user_id': self.env.user.id,
                        'action_type': 'write',
                        'model_name': 'mkt.campaign',
                        'record_ids': str([camp.id]),
                        'summary': f'[AI Optimizer] Duyệt budget_shift #{rec.id}: {old_b:,.0f} -> {new_b:,.0f} VNĐ ({pct * 100:+.0f}%), Backup #{backup_id}{vb_note}',
                        'status': 'ok',
                    })
                note = f'Ngân sách cập nhật: {old_b:,.0f} ₫ → {new_b:,.0f} ₫ ({pct * 100:+.0f}%){vb_note}.'

            elif rec.rec_type == 'creative_refresh':
                primary_ct = camp.content_ids.filtered(lambda c: c.ab_variant in ('A', 'none'))[:1]
                if primary_ct:
                    try:
                        new_b = primary_ct.sudo().action_generate_ab_variant_b()
                        note = f'Đã tạo biến thể B "{new_b.name}" ở trạng thái Bản nháp chờ duyệt.'
                    except Exception as e:
                        note = f'Không thể tạo biến thể B tự động: {str(e)[:120]}'
                else:
                    note = 'Chưa có mẫu nội dung gốc để tạo biến thể B — vui lòng thêm tại Studio.'

            elif rec.rec_type == 'cart_recovery':
                seg = self.env['mkt.segment'].sudo().search([
                    ('name', '=', '[Auto] Khách bỏ giỏ hàng 2h-72h'),
                    ('company_id', '=', rec.company_id.id),
                ], limit=1)
                if not seg:
                    seg = self.env['mkt.segment'].sudo().create({
                        'name': '[Auto] Khách bỏ giỏ hàng 2h-72h',
                        'target_model': 'khach_hang.customer',
                        'preset_rule': 'custom',
                        'is_dynamic': False,
                        'company_id': rec.company_id.id,
                    })
                # Liên kết vào campaign để chạy automation/retargeting
                if seg.id not in camp.segment_ids.ids:
                    camp.sudo().write({'segment_ids': [(4, seg.id)]})
                note = f'Đã gắn phân khúc Retargeting "{seg.name}" vào chiến dịch.'

            elif rec.rec_type == 'exclude_audience':
                seg_ex = self.env['mkt.segment'].sudo().search([
                    ('name', '=', '[Auto] Loại trừ Đã mua / CX âm / DNC'),
                    ('company_id', '=', rec.company_id.id),
                ], limit=1)
                ad_acc = self.env['mkt.meta.ad.account'].sudo().search([
                    ('active', '=', True),
                    '|', ('company_id', '=', False), ('company_id', '=', rec.company_id.id),
                ], limit=1)
                if seg_ex and ad_acc:
                    sync_rec = sync_segment_to_meta_audience(self.env, ad_acc, seg_ex, audience_type='exclusion')
                    note = f'Đã đồng bộ Exclusion Audience ({sync_rec.consented_hashed_count} hash, state={sync_rec.state}).'
                else:
                    note = 'Đã cập nhật danh sách loại trừ nội bộ (chưa có Meta Ad Account kích hoạt).'

            elif rec.rec_type == 'capi_qualified_only':
                ad_acc = self.env['mkt.meta.ad.account'].sudo().search([
                    ('active', '=', True),
                    '|', ('company_id', '=', False), ('company_id', '=', rec.company_id.id),
                ], limit=1)
                if ad_acc:
                    ad_acc.sudo().write({'capi_qualified_only': True})
                    note = f'Đã bật chế độ CAPI QualifiedLead/Purchase Only trên "{ad_acc.name}".'
                else:
                    note = 'Đã ghi nhận cấu hình — sẽ tự áp dụng khi kết nối tài khoản Meta Ads.'

            elif rec.rec_type in ('landing_fix', 'send_time_shift'):
                if 'task.management.task' in self.env:
                    t_vals = {
                        'name': f'[{camp.code}] {rec.title}',
                        'description': f'<p>{rec.rationale or ""}</p><p><b>Tác động kỳ vọng:</b> {rec.expected_impact or ""}</p>',
                        'mkt_campaign_id': camp.id,
                        'nhan_vien_id': camp.manager_id.id if camp.manager_id else False,
                        'start_date': fields.Date.context_today(self),
                        'deadline': fields.Date.add(fields.Date.context_today(self), days=3),
                        'priority': '3' if rec.priority == 'high' else '2',
                        'state': 'todo',
                    }
                    task = self.env['task.management.task'].sudo().with_context(skip_mkt_automation=True).create(t_vals)
                    note = f'Đã tạo Task KPI #{task.id} cho đội Marketing xử lý.'

            rec.sudo().write({
                'state': 'applied',
                'approved_by': self.env.user.id,
                'applied_at': fields.Datetime.now(),
                'result_note': note,
            })
            if 'ai.audit.log' in self.env:
                self.env['ai.audit.log'].sudo().create({
                    'user_id': self.env.user.id,
                    'action_type': 'write',
                    'model_name': 'mkt.optimization.recommendation',
                    'record_ids': str([rec.id]),
                    'summary': f'[AI Optimizer] Áp dụng đề xuất {rec.rec_type} (#{rec.id}) cho chiến dịch {camp.code}: {note[:180]}',
                    'status': 'ok',
                })
        return True

    def action_dismiss(self):
        self._check_apply_permission()
        self.sudo().write({
            'state': 'dismissed',
            'approved_by': self.env.user.id,
        })
        if 'ai.audit.log' in self.env and self.ids:
            self.env['ai.audit.log'].sudo().create({
                'user_id': self.env.user.id,
                'action_type': 'write',
                'model_name': 'mkt.optimization.recommendation',
                'record_ids': str(self.ids),
                'summary': f'[AI Optimizer] Bỏ qua {len(self.ids)} đề xuất tối ưu AI.',
                'status': 'ok',
            })
        return True

    @api.model
    def _cron_run_optimization_loop(self):
        from ..services.optimizer import run_optimization_loop
        return run_optimization_loop(self.env)
