# -*- coding: utf-8 -*-
"""
Bộ kiểm thử tự động toàn diện cho Unified Marketing Hub:
- Đủ 6 Negative Test Case bắt buộc ở Mục 5 của đặc tả kỹ thuật.
- Kiểm thử nâng cao: Bot Click Filter (<2s & UA), State Priority Hierarchy, Flow Versioning Lock,
  Attribution không đếm trùng (Last-touch/First-touch/Linear), Convert Lead remap & Liên thông toàn bộ 10 module ERP.
"""
import base64
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from ..services.card_renderer import render_marketing_card_png
from ..services.compliance_guard import VN_TZ, adjust_for_quiet_hours
from ..services.content_validator import render_safe_template
from ..services.normalizer import analyze_sms_segments, normalize_phone_e164, normalize_sms_smart_chars
from ..services.tracker import compute_attributed_revenues


@tagged('post_install', '-at_install', 'unified_marketing_hub', 'erp_nhom8')
class TestUnifiedMarketingHub(TransactionCase):

    def setUp(self):
        super().setUp()
        self.ch_email = self.env['mkt.channel.account'].create({
            'name': 'Test Email Sandbox', 'code': 'TST-EM-01', 'channel_type': 'email',
            'mode': 'sandbox', 'sender_identity': 'test@dainamtech.vn', 'unit_cost': 15.0,
        })
        self.ch_sms = self.env['mkt.channel.account'].create({
            'name': 'Test SMS Sandbox', 'code': 'TST-SMS-01', 'channel_type': 'sms',
            'mode': 'sandbox', 'sender_identity': 'DAINAM', 'wallet_balance': 5_000_000.0, 'unit_cost': 550.0,
        })

    def _grant_consent(self, address, channel_type, customer=False, lead=False):
        return self.env['mkt.consent.log'].create({
            'customer_id': customer.id if customer else False,
            'lead_id': lead.id if lead else False,
            'raw_address': address,
            'channel_type': channel_type,
            'action': 'granted',
            'consent_source': 'web_register',
            'evidence_note': 'Unit test explicit opt-in',
        })

    # =========================================================================
    # NEGATIVE TEST CASE 1: Khử trùng liên nguồn (09..., +849..., 84 9...)
    # =========================================================================
    def test_01_cross_source_phone_deduplication(self):
        """Cùng 1 SĐT ở 3 định dạng nằm ở Customer & 2 Lead thuộc 2 list khác nhau -> chỉ tạo ĐÚNG 1 dòng trong Outbox."""
        c1 = self.env['khach_hang.customer'].create({'name': 'KH Trùng 1', 'phone': '0909123456', 'email': 'trung@demo.vn'})
        l1 = self.env['khach_hang.potential_customer'].create({'name': 'Lead Trùng 2', 'contact_info': '+84909123456'})
        l2 = self.env['khach_hang.potential_customer'].create({'name': 'Lead Trùng 3', 'contact_info': '84 909-123-456'})

        self.assertEqual(normalize_phone_e164('0909123456'), '+84909123456')
        self.assertEqual(normalize_phone_e164('+84909123456'), '+84909123456')
        self.assertEqual(normalize_phone_e164('84 909-123-456'), '+84909123456')

        self._grant_consent('+84909123456', 'sms', customer=c1)

        seg1 = self.env['mkt.segment'].create({
            'name': 'List 1 (Customer)', 'target_model': 'khach_hang.customer',
            'is_dynamic': False, 'static_customer_ids': [Command.set([c1.id])],
        })
        seg2 = self.env['mkt.segment'].create({
            'name': 'List 2 (Leads)', 'target_model': 'khach_hang.potential_customer',
            'is_dynamic': False, 'static_lead_ids': [Command.set([l1.id, l2.id])],
        })
        camp = self.env['mkt.campaign'].create({
            'name': 'Test Dedup SMS', 'code': 'TST-DEDUP-01', 'utm_campaign': 'tst_dedup',
            'budget': 5_000_000, 'state': 'running', 'segment_ids': [Command.set([seg1.id, seg2.id])],
        })
        self.env['mkt.content'].create({
            'name': 'SMS Test Dedup', 'campaign_id': camp.id, 'channel_type': 'sms',
            'channel_account_id': self.ch_sms.id, 'body_text': 'Chao {{ name }}. Soan TC de tu choi.',
            'state': 'approved',
        })

        jobs = camp.action_enqueue_broadcast()
        self.assertEqual(len(jobs), 1, 'Phải khử trùng 3 định dạng SĐT thành ĐÚNG 1 dòng trong mkt.dispatch.queue!')
        self.assertEqual(jobs.normalized_address, '+84909123456')

    # =========================================================================
    # NEGATIVE TEST CASE 2: Dừng khẩn cấp (Opt-out / Đã mua đơn / Khiếu nại CSKH)
    # =========================================================================
    def test_02_emergency_exit_opt_out_order_and_complaint(self):
        """Khách đang chờ bước Delay trong Automation -> Opt-out / Xác nhận đơn / Khiếu nại mở -> phải HỦY gửi."""
        camp = self.env['mkt.campaign'].create({
            'name': 'Test Exit Criteria', 'code': 'TST-EXIT-01', 'utm_campaign': 'tst_exit',
            'budget': 5_000_000, 'state': 'running',
        })
        ct = self.env['mkt.content'].create({
            'name': 'Email Reminder', 'campaign_id': camp.id, 'channel_type': 'email',
            'channel_account_id': self.ch_email.id, 'subject': 'Nhắc mua hàng',
            'body_html': '<p>Hoàn tất đơn hàng nhé {{ name }}!</p>', 'state': 'approved',
        })
        flow = self.env['mkt.automation.flow'].create({
            'name': 'Flow Exit Test', 'campaign_id': camp.id, 'target_model': 'khach_hang.customer',
            'exit_on_order': True, 'exit_on_complaint': True, 'exit_on_opt_out': True,
        })
        self.env['mkt.workflow.node'].create({
            'name': 'Nhắc mua sau 24h', 'flow_version_id': flow.active_version_id.id,
            'trigger_type': 'begin', 'delay_value': 24, 'delay_unit': 'hours',
            'action_type': 'send_email', 'content_id': ct.id,
        })
        flow.action_activate_flow()

        # (a) Kịch bản Opt-out
        c_opt = self.env['khach_hang.customer'].create({'name': 'KH Opt-out', 'email': 'optout@test.vn'})
        self._grant_consent('optout@test.vn', 'email', customer=c_opt)
        p_opt = flow.enroll_record(c_opt)
        self.assertEqual(p_opt.state, 'running')
        self.env['mkt.consent.log'].create({
            'customer_id': c_opt.id, 'raw_address': 'optout@test.vn', 'channel_type': 'email',
            'action': 'withdrawn', 'consent_source': 'unsubscribe_link',
        })
        self.assertEqual(p_opt.state, 'exited_opt_out')
        self.assertTrue(all(t.state == 'cancelled' for t in p_opt.trace_ids))

        # (b) Kịch bản Đã xác nhận đơn hàng (Goal Met)
        c_buy = self.env['khach_hang.customer'].create({'name': 'KH Đã Mua', 'email': 'buyer@test.vn'})
        self._grant_consent('buyer@test.vn', 'email', customer=c_buy)
        p_buy = flow.enroll_record(c_buy)
        prod = self.env['khach_hang.product'].create({'name': 'SP Exit Test', 'price': 2_000_000, 'stock_quantity': 10})
        order = self.env['khach_hang.order'].create({
            'name': 'DH-EXIT-001', 'customer_id': c_buy.id,
            'order_line_ids': [Command.create({'product_id': prod.id, 'quantity': 1})],
        })
        order.action_confirm()
        self.assertEqual(p_buy.state, 'exited_goal')
        self.assertTrue(all(t.state == 'cancelled' for t in p_buy.trace_ids))

        # (c) Kịch bản Khiếu nại mở bên Chatbot CSKH
        c_cmp = self.env['khach_hang.customer'].create({'name': 'KH Khiếu Nại', 'email': 'complaint@test.vn'})
        self._grant_consent('complaint@test.vn', 'email', customer=c_cmp)
        p_cmp = flow.enroll_record(c_cmp)
        conv = self.env['chatbot.conversation'].create({
            'partner_id': c_cmp.id, 'session_id': 'SESS-CMP-01', 'state': 'active',
        })
        conv.write({'rating': '1'})  # Đánh giá 1 sao tự bật has_open_complaint & dừng Automation!
        self.assertTrue(conv.has_open_complaint)
        self.assertEqual(p_cmp.state, 'exited_complaint')

    # =========================================================================
    # NEGATIVE TEST CASE 3: Chống vòng lặp vô hạn (Infinite Loop) & Flow Versioning
    # =========================================================================
    def test_03_anti_infinite_loop_and_flow_versioning(self):
        """Node server_action sửa đúng trường trong domain_filter -> không lặp vô hạn; Version active khóa sửa graph."""
        camp = self.env['mkt.campaign'].create({
            'name': 'Test Loop', 'code': 'TST-LOOP-01', 'utm_campaign': 'tst_loop', 'state': 'running',
        })
        flow = self.env['mkt.automation.flow'].create({
            'name': 'Flow Anti-Loop', 'campaign_id': camp.id,
            'target_model': 'khach_hang.potential_customer',
            'entry_domain': "[('interest_level', '=', 'high')]",
            'max_entry_per_record': 1,
            'reentry_cooldown_hours': 72,
        })
        node = self.env['mkt.workflow.node'].create({
            'name': 'Cập nhật lại chính interest_level=high',
            'flow_version_id': flow.active_version_id.id,
            'trigger_type': 'begin', 'delay_value': 0, 'delay_unit': 'minutes',
            'action_type': 'update_lead_score',
            'action_config_json': '{"score_delta": 10, "interest_level": "high"}',
        })
        flow.action_activate_flow()

        # Flow Versioning: cấm sửa cấu trúc khi version đang active
        with self.assertRaises(UserError):
            node.write({'delay_value': 99})

        lead = self.env['khach_hang.potential_customer'].create({
            'name': 'Lead Loop Test', 'contact_info': 'loop@test.vn', 'interest_level': 'high',
        })
        # Lead đã tự động enroll lúc create -> thực thi bước
        self.env['mkt.automation.flow']._cron_run_automation_engine()
        # Gọi enroll lại lần nữa (dù lead vẫn thỏa interest_level=high) -> phải bị chặn!
        second = flow.enroll_record(lead)
        self.assertFalse(second)
        parts = self.env['mkt.participant'].search([('flow_id', '=', flow.id), ('lead_id', '=', lead.id)])
        self.assertEqual(len(parts), 1, 'Không được phát sinh vòng lặp enroll vô hạn!')

    # =========================================================================
    # NEGATIVE TEST CASE 4: Chịu lỗi Worker (Outbox Lease / Cron chồng chéo / DLQ)
    # =========================================================================
    def test_04_worker_chaos_idempotency_and_dlq(self):
        """Job đang dispatching không bị bốc trùng; lỗi vượt max_retries đẩy sang mkt.dlq sạch sẽ."""
        c = self.env['khach_hang.customer'].create({'name': 'KH Chaos', 'email': 'chaos@test.vn'})
        self._grant_consent('chaos@test.vn', 'email', customer=c)
        camp = self.env['mkt.campaign'].create({
            'name': 'Test Chaos', 'code': 'TST-CHAOS-01', 'utm_campaign': 'tst_chaos', 'state': 'running',
        })
        job = self.env['mkt.dispatch.queue'].create({
            'campaign_id': camp.id, 'channel_account_id': self.ch_email.id, 'channel_type': 'email',
            'customer_id': c.id, 'normalized_address': 'chaos@test.vn',
            'dedup_key': 'chaos-unique-key-001', 'rendered_subject': 'Chaos Test',
            'rendered_body': '<p>Body</p>', 'state': 'queued', 'max_retries': 2,
            'scheduled_at': datetime.utcnow() - timedelta(minutes=1),
        })
        # Giả lập lỗi 429 quá ngưỡng retry (2 lần)
        now1 = datetime.utcnow()
        self.env['mkt.dispatch.queue'].with_context(mkt_simulate_error='429 Rate limit', mkt_simulate_error_code='429')._cron_process_outbox(now_utc=now1)
        self.assertEqual(job.retry_count, 1)
        self.assertEqual(job.state, 'queued')

        # Chạy lần 2 sau backoff -> chạm ngưỡng max_retries=2 -> đẩy sang DLQ
        now2 = job.scheduled_at + timedelta(seconds=5)
        self.env['mkt.dispatch.queue'].with_context(mkt_simulate_error='429 Rate limit', mkt_simulate_error_code='429')._cron_process_outbox(now_utc=now2)
        self.assertEqual(job.state, 'dlq')
        dlq = self.env['mkt.dlq'].search([('dispatch_id', '=', job.id)])
        self.assertEqual(len(dlq), 1)
        self.assertEqual(dlq.state, 'open')

        # Chạy Cron khi job đang ở trạng thái `dispatching` (lease) -> không gửi trùng!
        job2 = self.env['mkt.dispatch.queue'].create({
            'campaign_id': camp.id, 'channel_account_id': self.ch_email.id, 'channel_type': 'email',
            'customer_id': c.id, 'normalized_address': 'chaos@test.vn',
            'dedup_key': 'chaos-unique-key-002', 'rendered_subject': 'Lease Lock',
            'rendered_body': '<p>Body</p>', 'state': 'dispatching',
            'lease_until': datetime.utcnow() + timedelta(minutes=5),
        })
        processed = self.env['mkt.dispatch.queue']._cron_process_outbox()
        self.assertEqual(job2.state, 'dispatching')
        self.assertFalse(job2.sent_at)

    # =========================================================================
    # NEGATIVE TEST CASE 5: Biên nội dung (Card VN 42 ký tự + XSS + NULL fallback + UCS-2)
    # =========================================================================
    def test_05_content_edge_cases_card_xss_null_and_ucs2(self):
        """Card 42 ký tự tiếng Việt + <script> không lỗi font/XSS; NULL fallback không ra 'None'; SMS detect UCS-2."""
        long_vn_xss = 'Nguyễn Hoàng Phương Quỳnh Anh — Đắk Lắk <script>alert(1)</script>'
        png_bytes = render_marketing_card_png(
            header='Thư Mời <b>Đặc Quyền</b> 2026',
            recipient_name=long_vn_xss,
            subheader='Chuyển đổi số toàn diện',
            theme_key='nordic_slate',
        )
        self.assertTrue(png_bytes.startswith(b'\x89PNG\r\n\x1a\n'), 'Marketing Card phải sinh ảnh PNG hợp lệ!')
        self.assertGreater(len(png_bytes), 5000)

        # Kiểm tra NULL fallback & HTML escape XSS
        rendered = render_safe_template(
            'Xin chào {{ first_name | default:"Anh/Chị" }} — {{ note }}',
            {'first_name': None, 'note': '<script>evil()</script>'},
            is_html=True,
        )
        self.assertIn('Anh/Chị', rendered)
        self.assertNotIn('None', rendered)
        self.assertNotIn('<script>', rendered)

        # Kiểm tra nhảy bảng mã GSM-7 -> UCS-2 khi có ngoặc cong Word / dấu tiếng Việt
        sms_word = 'DaiNam Tech “Uu dai” thang 12'
        info_word = analyze_sms_segments(sms_word, unit_cost=550)
        self.assertEqual(info_word['encoding'], 'UCS-2')
        self.assertTrue(info_word['has_smart_chars'])
        cleaned = normalize_sms_smart_chars(sms_word)
        info_clean = analyze_sms_segments(cleaned, unit_cost=550)
        self.assertEqual(info_clean['encoding'], 'GSM-7')
        self.assertEqual(info_clean['chars_per_segment'], 160)

    # =========================================================================
    # NEGATIVE TEST CASE 6: Khung giờ 23:30 (Quiet Hours), Frequency Cap 3/24h & Budget Guardrail
    # =========================================================================
    def test_06_quiet_hours_frequency_cap_and_budget_guardrail(self):
        """23:30 VN -> dời 07:00 sáng hôm sau; tin thứ 4/24h bị chặn; chi phí > ngân sách khóa pending_approval."""
        # (a) Quiet Hours: 23:30 ngày 22/12/2026 giờ Việt Nam -> phải dời sang 07:00 ngày 23/12/2026 VN
        vn_2330 = datetime(2026, 12, 22, 23, 30, 0, tzinfo=VN_TZ)
        utc_2330 = vn_2330.astimezone(timezone.utc).replace(tzinfo=None)
        adjusted_utc, was_adj = adjust_for_quiet_hours(utc_2330)
        self.assertTrue(was_adj)
        adjusted_vn = adjusted_utc.replace(tzinfo=timezone.utc).astimezone(VN_TZ)
        self.assertEqual((adjusted_vn.year, adjusted_vn.month, adjusted_vn.day, adjusted_vn.hour), (2026, 12, 23, 7))

        # (b) Budget Guardrail: budget 200đ < estimated_cost 550đ -> khóa pending_approval
        c = self.env['khach_hang.customer'].create({'name': 'KH Guardrail', 'phone': '0988777666', 'email': 'guard@test.vn'})
        self._grant_consent('+84988777666', 'sms', customer=c)
        seg = self.env['mkt.segment'].create({
            'name': 'Seg Guard', 'target_model': 'khach_hang.customer',
            'is_dynamic': False, 'static_customer_ids': [Command.set([c.id])],
        })
        camp_over = self.env['mkt.campaign'].create({
            'name': 'Camp Over Budget', 'code': 'TST-BUDGET-01', 'utm_campaign': 'tst_budget',
            'budget': 200.0, 'state': 'draft', 'segment_ids': [Command.set([seg.id])],
        })
        self.env['mkt.content'].create({
            'name': 'SMS Guard', 'campaign_id': camp_over.id, 'channel_type': 'sms',
            'channel_account_id': self.ch_sms.id, 'body_text': 'Noi dung quang cao test. Soan TC de tu choi.',
            'state': 'approved',
        })
        camp_over.action_submit_or_launch()
        self.assertEqual(camp_over.state, 'pending_approval', 'Vượt ngân sách phải tự động khóa pending_approval!')
        with self.assertRaises(UserError):
            camp_over.action_enqueue_broadcast()

        # (c) Frequency Cap NĐ 91/2020: gửi 3 SMS trong 24h OK -> tin thứ 4 bị chặn skipped_compliance
        now_day_vn = datetime(2026, 12, 22, 10, 0, 0, tzinfo=VN_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        for i in range(3):
            self.env['mkt.dispatch.queue'].create({
                'campaign_id': camp_over.id, 'channel_account_id': self.ch_sms.id, 'channel_type': 'sms',
                'customer_id': c.id, 'normalized_address': '+84988777666',
                'dedup_key': f'freq-cap-sent-{i}', 'rendered_body': f'Tin {i}',
                'state': 'delivered', 'sent_at': now_day_vn - timedelta(hours=i + 1),
            })
        job4 = self.env['mkt.dispatch.queue'].create({
            'campaign_id': camp_over.id, 'channel_account_id': self.ch_sms.id, 'channel_type': 'sms',
            'customer_id': c.id, 'normalized_address': '+84988777666',
            'dedup_key': 'freq-cap-4th', 'rendered_body': 'Tin thu 4',
            'state': 'queued', 'scheduled_at': now_day_vn - timedelta(minutes=5),
        })
        self.env['mkt.dispatch.queue']._cron_process_outbox(now_utc=now_day_vn)
        self.assertEqual(job4.state, 'skipped_compliance', 'Tin SMS thứ 4 trong 24h phải bị chặn bởi NĐ 91/2020!')

    # =========================================================================
    # TEST 7: Bot Filter (<2s), State Priority, Attribution không đếm trùng, Convert Remap & AI Draft
    # =========================================================================
    def test_07_bot_filter_state_priority_attribution_and_erp_links(self):
        """Kiểm tra lọc Bot <2s, thứ tự ưu tiên trạng thái, Attribution không đếm trùng, Convert Remap & AI Draft."""
        # 1. Convert Lead -> Customer tự remap lịch sử Marketing & mang theo UTM
        camp1 = self.env['mkt.campaign'].create({'name': 'Camp A', 'code': 'TST-ATTR-A', 'utm_campaign': 'attr_a', 'state': 'running'})
        camp2 = self.env['mkt.campaign'].create({'name': 'Camp B', 'code': 'TST-ATTR-B', 'utm_campaign': 'attr_b', 'state': 'running'})
        lead = self.env['khach_hang.potential_customer'].create({
            'name': 'Công ty Remap Test', 'contact_info': 'remap@test.vn',
            'mkt_campaign_id': camp1.id, 'utm_campaign': 'attr_a', 'lead_score': 35,
        })
        self._grant_consent('remap@test.vn', 'email', lead=lead)
        act = lead.action_convert_to_customer()
        cust = self.env['khach_hang.customer'].browse(act['res_id'])
        self.assertEqual(cust.mkt_campaign_id, camp1)
        self.assertEqual(cust.lead_score, 35)
        self.assertTrue(self.env['mkt.consent.log'].search([('customer_id', '=', cust.id)]))

        # 2. Bot Filter (<2s sau delivered) & State Priority Hierarchy
        t0 = datetime.utcnow() - timedelta(minutes=10)
        job = self.env['mkt.dispatch.queue'].create({
            'campaign_id': camp1.id, 'channel_account_id': self.ch_email.id, 'channel_type': 'email',
            'customer_id': cust.id, 'normalized_address': 'remap@test.vn',
            'dedup_key': 'bot-prio-key-01', 'state': 'delivered', 'delivered_at': t0,
        })
        # Click sau 0.5s -> nghi ngờ bot -> KHÔNG đổi state thành clicked
        ev_bot = self.env['mkt.tracking.event'].record_interaction('click', dispatch=job, occurred_at=t0 + timedelta(milliseconds=500))
        self.assertTrue(ev_bot.is_suspected_bot)
        self.assertEqual(job.state, 'delivered')

        # Click thật sau 30s -> state lên clicked; sau đó webhook `delivered` về muộn -> KHÔNG ghi đè ngược!
        ev_real = self.env['mkt.tracking.event'].record_interaction('click', dispatch=job, occurred_at=t0 + timedelta(seconds=30), user_agent='Mozilla/5.0 Chrome/125')
        self.assertFalse(ev_real.is_suspected_bot)
        self.assertEqual(job.state, 'clicked')
        self.env['mkt.tracking.event'].record_interaction('delivered', dispatch=job, occurred_at=t0 + timedelta(seconds=45))
        self.assertEqual(job.state, 'clicked', 'Webhook delivered đến trễ không được ghi đè ngược trạng thái clicked!')

        # 3. Attribution không đếm trùng doanh thu (khách chạm cả Camp A & Camp B rồi mua 1 đơn 100M)
        self.env['mkt.tracking.event'].create({
            'campaign_id': camp2.id, 'customer_id': cust.id, 'event_type': 'click',
            'occurred_at': t0 + timedelta(minutes=2), 'is_suspected_bot': False,
        })
        prod = self.env['khach_hang.product'].create({'name': 'SP Attribution', 'price': 100_000_000, 'stock_quantity': 5})
        order = self.env['khach_hang.order'].create({
            'name': 'DH-ATTR-100M', 'customer_id': cust.id, 'mkt_campaign_id': camp2.id,
            'date_order': t0 + timedelta(minutes=5),
            'order_line_ids': [Command.create({'product_id': prod.id, 'quantity': 1})],
        })
        order.action_confirm()

        rev_last = compute_attributed_revenues(self.env, 'last_touch')
        self.assertEqual(rev_last.get(camp2.id, {}).get('revenue', 0.0), 100_000_000.0)
        self.assertEqual(rev_last.get(camp1.id, {}).get('revenue', 0.0), 0.0)

        rev_lin = compute_attributed_revenues(self.env, 'linear')
        self.assertEqual(rev_lin.get(camp1.id, {}).get('revenue', 0.0) + rev_lin.get(camp2.id, {}).get('revenue', 0.0), 100_000_000.0)

        # 4. AI Copy Generator luôn khóa trạng thái `draft` (Human-in-the-loop) & duyệt chiến dịch sinh van_ban_di
        ct_ai = self.env['mkt.content'].create({
            'name': 'AI Email Copy', 'campaign_id': camp1.id, 'channel_type': 'email',
            'channel_account_id': self.ch_email.id, 'state': 'approved',
        })
        ct_ai.action_generate_ai_copy()
        self.assertTrue(ct_ai.ai_generated)
        self.assertEqual(ct_ai.state, 'draft', 'Nội dung do AI tạo bắt buộc về trạng thái Draft chờ con người duyệt!')

        # Duyệt chiến dịch sinh văn bản đi QLVB
        camp1._create_approval_van_ban_di()
        self.assertTrue(camp1.van_ban_di_id)
        self.assertEqual(camp1.van_ban_di_id.mkt_campaign_id, camp1)
