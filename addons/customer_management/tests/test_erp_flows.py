from datetime import date, timedelta
import re
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'erp_nhom8')
class TestErpCoreFlows(TransactionCase):

    def test_order_confirm_stock_invoice_vbd_and_cancel(self):
        """Kiểm tra xác nhận đơn gộp số lượng, trừ kho, sinh hóa đơn + văn bản đi và hoàn kho khi hủy."""
        customer = self.env['khach_hang.customer'].create({
            'name': 'Công ty TNHH Kiểm thử Phần mềm Thăng Long',
            'email': 'test@thanglongtech.vn',
            'phone': '0904111222',
        })
        product = self.env['khach_hang.product'].create({
            'name': 'Gói Kiểm thử ERP',
            'price': 10_000_000,
            'stock_quantity': 3,
            'stock_alert_threshold': 1,
        })
        # 2 dòng trùng sản phẩm, tổng = 4 > tồn kho 3 -> phải chặn không cho âm kho
        order_over = self.env['khach_hang.order'].create({
            'name': 'TEST-OVER-001',
            'customer_id': customer.id,
            'order_line_ids': [
                Command.create({'product_id': product.id, 'quantity': 2}),
                Command.create({'product_id': product.id, 'quantity': 2}),
            ],
        })
        with self.assertRaises(UserError):
            order_over.action_confirm()
        self.assertEqual(product.stock_quantity, 3)

        # Đơn hợp lệ tổng = 2 <= 3
        order = self.env['khach_hang.order'].create({
            'name': 'TEST-OK-001',
            'customer_id': customer.id,
            'delivery_date': date.today() + timedelta(days=5),
            'order_line_ids': [
                Command.create({'product_id': product.id, 'quantity': 2}),
            ],
        })
        order.action_confirm()
        self.assertEqual(order.state, 'confirmed')
        self.assertTrue(order.stock_deducted)
        self.assertEqual(product.stock_quantity, 1)
        self.assertTrue(order.invoice_id)
        self.assertEqual(order.invoice_id.amount_total, 20_000_000)
        self.assertTrue(order.van_ban_di_id)

        # Hủy đơn -> hoàn kho & hủy hóa đơn chưa thu
        order.action_cancel()
        self.assertEqual(order.state, 'cancel')
        self.assertFalse(order.stock_deducted)
        self.assertEqual(product.stock_quantity, 3)
        self.assertEqual(order.invoice_id.state, 'cancelled')

    def test_churn_detection_with_datetime_order(self):
        """Kiểm tra _update_churn_risk không bị lỗi TypeError giữa date và datetime."""
        customer = self.env['khach_hang.customer'].create({'name': 'Công ty TNHH Churn Test'})
        product = self.env['khach_hang.product'].create({'name': 'SP Churn', 'price': 5_000_000, 'stock_quantity': 10})
        self.env['khach_hang.order'].create({
            'name': 'TEST-CHURN-001',
            'customer_id': customer.id,
            'product_ids': [Command.set([product.id])],
            'state': 'done',
        })
        score, label = customer._update_churn_risk()
        self.assertGreaterEqual(score, 0.0)
        self.assertIn(label, ('low', 'medium', 'high'))

    def test_potential_customer_empty_contact_and_feedback(self):
        """Kiểm tra chuyển đổi KH tiềm năng rỗng contact_info & phản hồi không crash."""
        lead = self.env['khach_hang.potential_customer'].create({
            'name': 'Doanh nghiệp Tiềm năng Mới',
            'contact_info': False,
        })
        action = lead.action_convert_to_customer()
        self.assertTrue(action and action.get('res_id'))

        customer = self.env['khach_hang.customer'].browse(action['res_id'])
        customer.write({'email': 'demo@doanhnghiep.vn'})
        fb = self.env['khach_hang.feedback'].create({
            'customer_id': customer.id,
            'question': 'Cần tư vấn triển khai phần mềm.',
        })
        fb.write({'answer': 'Đã ghi nhận yêu cầu hỗ trợ của quý khách.'})
        self.assertEqual(fb.answer, 'Đã ghi nhận yêu cầu hỗ trợ của quý khách.')

    def test_customer_password_pbkdf2(self):
        """Kiểm tra mã hóa mật khẩu PBKDF2-HMAC-SHA256."""
        customer = self.env['khach_hang.customer'].create({
            'name': 'Nguyễn Hữu Đạt',
            'username': 'test_pbkdf2_user',
        })
        customer.set_password('MatKhau@2026')
        self.assertTrue(customer.password_hash.startswith('pbkdf2_sha256$'))
        self.assertTrue(customer._verify_password('MatKhau@2026'))
        self.assertFalse(customer._verify_password('SaiMatKhau'))

    def test_ai_tools_and_governance_dlp(self):
        """Kiểm tra tool churn insights không crash và DLP che đủ phone/so_dien_thoai/email."""
        if 'ai.tool.registry' in self.env:
            side_effects = {}
            res = self.env['ai.tool.registry'].execute_tool('get_churn_and_care_insights', {}, side_effects)
            self.assertIn('total_customers', res)
            self.assertIn('recent_feedbacks', res)

        if 'ai.security.guard' in self.env:
            normal_user = self.env.ref('nhan_su.user_nv0001', raise_if_not_found=False)
            if normal_user:
                guard = self.env['ai.security.guard'].with_user(normal_user)
                redacted = guard.redact_record_dict({
                    'name': 'Trần Đức Thắng',
                    'phone': '0904182510',
                    'so_dien_thoai': '0912648302',
                    'email': 'thang.td@dainamtech.vn',
                    'api_key': 'should_be_stripped',
                })
                self.assertNotIn('api_key', redacted)
                self.assertIn('****', redacted['phone'])
                self.assertIn('****', redacted['so_dien_thoai'])
                self.assertIn('***', redacted['email'])

    def test_hr_1000_employees_cccd_and_vn_date_format(self):
        """Kiểm tra hệ thống có đủ 1.000 nhân viên, CCCD 12 chữ số chuẩn và định dạng ngày dd/MM/yyyy."""
        NV = self.env['nhan_vien']
        all_emps = NV.search([])
        self.assertGreaterEqual(len(all_emps), 1000)

        invalid_cccd = [e.ma_dinh_danh for e in all_emps if not re.fullmatch(r'\d{12}', (e.ma_dinh_danh or ''))]
        self.assertEqual(invalid_cccd, [], f'Có mã định danh không phải CCCD 12 chữ số: {invalid_cccd[:5]}')

        with self.assertRaises(ValidationError):
            NV.create({
                'ma_dinh_danh': 'NV9999',
                'ho_ten_dem': 'Nguyễn Đức',
                'ten': 'Thắng',
                'ngay_sinh': date(1998, 5, 20),
            })

        Lang = self.env['res.lang'].sudo().with_context(active_test=False)
        for code in ('en_US', 'vi_VN'):
            lang = Lang.search([('code', '=', code)], limit=1)
            if lang:
                self.assertEqual(lang.date_format, '%d/%m/%Y')

        if 'ai.tool.registry' in self.env:
            res = self.env['ai.tool.registry'].execute_tool('query_employees', {'limit': 5}, {})
            self.assertGreaterEqual(res.get('total', 0), 1000)
            for row in res.get('sample', []):
                self.assertRegex(row['ma_dinh_danh'], r'^\d{12}$')
                self.assertRegex(row['ngay_sinh'], r'^\d{2}/\d{2}/\d{4}$')
