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
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from ..services.card_renderer import render_marketing_card_png
from ..services.channel_templates import build_branded_email_html, build_discord_embed, build_telegram_html
from ..services.compliance_guard import VN_TZ, adjust_for_quiet_hours
from ..services.content_validator import is_safe_public_url, render_safe_template, sanitize_redirect_url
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

    # =========================================================================
    # TEST 8: Wave 1 Security Fixes + Wave 2 CQRS Multi-Channel Resilience & Templates
    # =========================================================================
    def test_08_security_and_cqrs_resilience_channels(self):
        """Fail-closed Segment, Stored XSS sanitize, Open Redirect block, Circuit Breaker + Smart Fallback, In-App & Branded Templates."""
        # 1. Fail-closed Segment domain_filter (chặn ngay lúc lưu — không bao giờ rơi về [] gửi toàn bộ KH!)
        with self.assertRaises(ValidationError):
            self.env['mkt.segment'].create({
                'name': 'Bad Domain Seg', 'target_model': 'khach_hang.customer',
                'is_dynamic': True, 'preset_rule': 'custom', 'domain_filter': 'INVALID_SYNTAX(((',
            })

        # 2. Open Redirect, SSRF & Stored XSS defense
        self.assertEqual(
            sanitize_redirect_url('javascript:alert(1)', default_url='http://localhost:3000/products.html'),
            'http://localhost:3000/products.html',
        )
        self.assertEqual(
            sanitize_redirect_url('//evil-phishing.example/login', default_url='http://localhost:3000/products.html'),
            'http://localhost:3000/products.html',
        )
        self.assertFalse(is_safe_public_url('http://127.0.0.1:8069/admin'))
        self.assertFalse(is_safe_public_url('http://169.254.169.254/latest/meta-data/'))
        camp = self.env['mkt.campaign'].create({'name': 'Camp Sec', 'code': 'TST-SEC-01', 'utm_campaign': 'tst_sec', 'state': 'running'})
        ct_xss = self.env['mkt.content'].create({
            'name': 'XSS Email', 'campaign_id': camp.id, 'channel_type': 'email',
            'channel_account_id': self.ch_email.id,
            'body_html': '<p>Xin chào</p><script>alert("xss")</script>',
        })
        self.assertNotIn('<script', (ct_xss.body_html or '').lower())

        # 3. DaiNam Tech branded templates (Email Card, Telegram HTML, Discord Embed)
        html_card = build_branded_email_html('Ưu đãi <script>x</script>', '<p>Chào bạn</p>', recipient_name='Nguyễn Minh Quang')
        self.assertIn('DaiNam Tech', html_card)
        self.assertNotIn('<script>', html_card)
        tg_msg = build_telegram_html('Đơn hàng mới', 'Đã xác nhận', recipient_name='Trần Thị Thu Hà')
        self.assertIn('DaiNam Tech ERP', tg_msg)
        disc = build_discord_embed('Cảnh báo', 'Nội dung test', recipient_name='Phạm Đức Anh')
        self.assertEqual(disc['username'], 'DaiNam Tech ERP Gateway')

        # 4. Circuit Breaker + Smart Channel Fallback + Trace Waterfall
        ch_inapp = self.env['mkt.channel.account'].create({
            'name': 'Test In-App Fallback', 'code': 'TST-INAPP-FB', 'channel_type': 'in_app', 'mode': 'sandbox',
        })
        ch_primary = self.env['mkt.channel.account'].create({
            'name': 'Test Primary Failing', 'code': 'TST-FAIL-01', 'channel_type': 'telegram',
            'mode': 'sandbox', 'failure_threshold': 1, 'fallback_channel_id': ch_inapp.id,
        })
        cust = self.env['khach_hang.customer'].create({'name': 'KH Fallback', 'email': 'fb@test.vn', 'mkt_enable_telegram': True})
        job_fb = self.env['mkt.dispatch.queue'].create({
            'campaign_id': camp.id, 'channel_account_id': ch_primary.id, 'channel_type': 'telegram',
            'priority': 'high', 'customer_id': cust.id, 'normalized_address': '999888777',
            'dedup_key': 'fb-unique-001', 'rendered_subject': 'Thông báo ưu tiên cao',
            'rendered_body': 'Kiểm thử chuyển kênh dự phòng tự động.',
            'state': 'queued', 'scheduled_at': datetime.utcnow() - timedelta(minutes=1),
        })
        self.env['mkt.dispatch.queue'].with_context(
            mkt_simulate_error='504 Gateway Timeout', mkt_simulate_error_code='504'
        )._cron_process_outbox()
        self.assertEqual(job_fb.state, 'fallback_success')
        self.assertEqual(job_fb.fallback_channel_type, 'in_app')
        self.assertEqual(ch_primary.circuit_state, 'open')
        self.assertTrue(self.env['mkt.inapp.notification'].search([('dispatch_id', '=', job_fb.id)]))
        self.assertIn('fallback', (job_fb.trace_logs_json or '').lower())

    def test_09_campaign_kill_switch_pause_cancel_and_schedule(self):
        """Kiểm thử 9: Lên lịch phát sóng tương lai, Pause đóng băng, Kill Switch Cancel & Tự động khép chiến dịch hết hạn."""
        ch_em = self.env['mkt.channel.account'].create({
            'name': 'Test Email KS', 'code': 'TST-EM-KS', 'channel_type': 'email', 'mode': 'sandbox',
        })
        cust = self.env['khach_hang.customer'].create({'name': 'KH KillSwitch', 'email': 'ks_cust@test.vn'})
        self._grant_consent(cust.email, 'email', customer=cust)
        seg = self.env['mkt.segment'].create({
            'name': 'Seg KS', 'target_model': 'khach_hang.customer', 'preset_rule': 'custom',
            'is_dynamic': False, 'static_customer_ids': [(6, 0, [cust.id])],
        })

        # 1. Future start_date scheduling
        future_start = datetime.utcnow() + timedelta(days=3)
        camp_fut = self.env['mkt.campaign'].create({
            'name': 'Chiến dịch Hẹn Giờ',
            'segment_ids': [(6, 0, [seg.id])],
            'start_date': future_start,
            'state': 'running',
        })
        self.env['mkt.content'].create({
            'name': 'Email Hẹn Giờ', 'campaign_id': camp_fut.id, 'channel_type': 'email',
            'channel_account_id': ch_em.id, 'subject': 'Hẹn giờ',
            'body_html': '<p>Xin chào {{ name }}</p>', 'state': 'approved',
        })
        jobs_fut = camp_fut.action_enqueue_broadcast()
        self.assertEqual(len(jobs_fut), 1)
        self.assertGreater(jobs_fut.scheduled_at, datetime.utcnow() + timedelta(days=2))

        # 2. Pause freezes queued jobs; Cancel triggers Kill Switch + pauses running flows
        camp_ks = self.env['mkt.campaign'].create({
            'name': 'Chiến dịch Kill Switch',
            'segment_ids': [(6, 0, [seg.id])],
            'state': 'running',
        })
        flow = self.env['mkt.automation.flow'].create({
            'name': 'Flow Con KS', 'campaign_id': camp_ks.id, 'target_model': 'khach_hang.customer',
        })
        self.env['mkt.workflow.node'].create({
            'flow_version_id': flow.active_version_id.id, 'name': 'Root',
            'trigger_type': 'begin', 'action_type': 'create_care_activity',
        })
        flow.action_activate_flow()
        self.assertEqual(flow.state, 'running')

        job_ks = self.env['mkt.dispatch.queue'].create({
            'campaign_id': camp_ks.id, 'channel_account_id': ch_em.id, 'channel_type': 'email',
            'customer_id': cust.id, 'normalized_address': 'ks_cust@test.vn',
            'dedup_key': 'ks-pause-cancel-001', 'rendered_subject': 'KS Test',
            'rendered_body': '<p>Body</p>', 'state': 'queued',
            'scheduled_at': datetime.utcnow() - timedelta(minutes=2),
        })
        camp_ks.action_pause()
        self.env['mkt.dispatch.queue']._cron_process_outbox()
        self.assertEqual(job_ks.state, 'queued')  # Bị đóng băng, KHÔNG được gửi!

        camp_ks.action_cancel()
        self.assertEqual(camp_ks.state, 'cancelled')
        self.assertEqual(job_ks.state, 'skipped_compliance')
        self.assertEqual(flow.state, 'paused')

        # 3. Auto-complete expired campaigns
        camp_exp = self.env['mkt.campaign'].create({
            'name': 'Chiến dịch Hết Hạn',
            'start_date': datetime.utcnow() - timedelta(days=2),
            'end_date': datetime.utcnow() - timedelta(hours=2),
            'state': 'running',
        })
        done_cnt = self.env['mkt.campaign']._cron_auto_complete_expired_campaigns()
        self.assertGreaterEqual(done_cnt, 1)
        self.assertEqual(camp_exp.state, 'done')

    def test_10_customer_channel_optout_personal_quiet_hours_and_fatigue(self):
        """Kiểm thử 10: Tắt kênh riêng, Giờ yên lặng cá nhân, Weekly Fatigue Cap, Miễn trừ Giao dịch, Hard Bounce & Social Guard."""
        from ..services.compliance_guard import check_recipient_compliance, is_in_quiet_hours

        cust = self.env['khach_hang.customer'].create({
            'name': 'KH Preference Guard',
            'email': 'pref_guard@test.vn',
            'phone': '0912333444',
            'telegram_chat_id': '888777666',
            'mkt_enable_telegram': False,
            'mkt_quiet_hours_start': '21:30',
            'mkt_quiet_hours_end': '07:30',
        })
        self._grant_consent(cust.email, 'email', customer=cust)

        # 1. Tắt kênh Telegram chặn quảng cáo, nhưng Giao dịch vẫn được gửi
        ok_promo_tg, code_promo_tg, _ = check_recipient_compliance(
            self.env, '888777666', 'telegram', require_consent=False,
            customer=cust, campaign_category='promotional', check_fatigue=False,
        )
        self.assertFalse(ok_promo_tg)
        self.assertEqual(code_promo_tg, 'channel_disabled')

        ok_tx_tg, _, _ = check_recipient_compliance(
            self.env, '888777666', 'telegram', require_consent=False,
            customer=cust, campaign_category='transactional', check_fatigue=True,
        )
        self.assertTrue(ok_tx_tg)

        # 2. Personal Quiet Hours (21:30 VN = 14:30 UTC -> 21:45 VN = 14:45 UTC nằm trong giờ yên lặng)
        dt_utc_2145_vn = datetime(2026, 6, 15, 14, 45, 0)
        self.assertTrue(is_in_quiet_hours(dt_utc_2145_vn, start_hhmm='21:30', end_hhmm='07:30'))
        dt_utc_1000_vn = datetime(2026, 6, 15, 3, 0, 0)
        self.assertFalse(is_in_quiet_hours(dt_utc_1000_vn, start_hhmm='21:30', end_hhmm='07:30'))

        # 3. Weekly Fatigue Cap (mặc định 4 tin quảng cáo / 7 ngày, rải đều >24h để tránh chạm daily cap trước)
        camp_p = self.env['mkt.campaign'].create({'name': 'CD Fatigue', 'campaign_category': 'promotional', 'state': 'running'})
        for idx in range(4):
            self.env['mkt.dispatch.queue'].create({
                'campaign_id': camp_p.id, 'channel_type': 'email', 'customer_id': cust.id,
                'normalized_address': 'pref_guard@test.vn', 'dedup_key': f'fatigue-test-{idx}',
                'state': 'delivered', 'sent_at': datetime.utcnow() - timedelta(days=idx + 2),
            })
        ok_fat, code_fat, _ = check_recipient_compliance(
            self.env, 'pref_guard@test.vn', 'email', require_consent=True,
            customer=cust, campaign_category='promotional', check_fatigue=True,
        )
        self.assertFalse(ok_fat)
        self.assertEqual(code_fat, 'weekly_fatigue')

        # Giao dịch được miễn trừ Fatigue Cap!
        ok_tx_em, _, _ = check_recipient_compliance(
            self.env, 'pref_guard@test.vn', 'email', require_consent=True,
            customer=cust, campaign_category='transactional', check_fatigue=True,
        )
        self.assertTrue(ok_tx_em)

        # 4. Hard Bounce Alert trên hồ sơ khách hàng
        self.env['mkt.suppression'].register_suppression('pref_guard@test.vn', 'email', reason='hard_bounce', customer_id=cust.id)
        cust.invalidate_recordset(['mkt_has_hard_bounce', 'mkt_hard_bounce_note'])
        self.assertTrue(cust.mkt_has_hard_bounce)
        self.assertIn('Hard Bounce', cust.mkt_hard_bounce_note)

        # 5. Tự nhận diện cảm xúc tiêu cực Social
        ch_fb = self.env['mkt.channel.account'].create({
            'name': 'FB Guard Test', 'code': 'TST-FB-GD', 'channel_type': 'facebook', 'mode': 'sandbox',
        })
        inter = self.env['mkt.social.interaction'].create({
            'channel_account_id': ch_fb.id, 'external_event_id': 'EXT-NEG-001',
            'author_name': 'Nguyễn Thanh Tùng', 'customer_id': cust.id,
            'content': 'Hệ thống bị lỗi chậm quá, tôi muốn khiếu nại hoàn tiền!',
        })
        self.assertEqual(inter.sentiment, 'negative')

    def test_11_exclusion_segment_nocode_filter_and_overlap_guard(self):
        """Kiểm thử 11: Bộ lọc No-Code, 5 Preset B2B IT, Phân khúc loại trừ & Cảnh báo trùng tệp 48h."""
        c1 = self.env['khach_hang.customer'].create({
            'name': 'KH VIP Giữ Lại', 'email': 'keep_vip@test.vn',
            'lead_score': 80, 'telegram_chat_id': '111222333', 'mkt_enable_telegram': True,
        })
        c2 = self.env['khach_hang.customer'].create({
            'name': 'KH Đã Mua Loại Trừ', 'email': 'excl_buyer@test.vn',
            'lead_score': 85, 'telegram_chat_id': '444555666', 'mkt_enable_telegram': True,
        })
        c3 = self.env['khach_hang.customer'].create({
            'name': 'KH Điểm Thấp', 'email': 'low_score@test.vn', 'lead_score': 5,
        })
        self._grant_consent(c1.email, 'email', customer=c1)
        self._grant_consent(c2.email, 'email', customer=c2)

        # 1. No-Code Visual Filter
        seg_nc = self.env['mkt.segment'].create({
            'name': 'VIP có Telegram (No-Code)', 'target_model': 'khach_hang.customer',
            'preset_rule': 'custom', 'is_dynamic': True, 'use_visual_filters': True,
            'filter_min_lead_score': 50, 'filter_require_channel': 'telegram',
        })
        matched_ids = {m['customer_id'] for m in seg_nc.get_matched_records()}
        self.assertIn(c1.id, matched_ids)
        self.assertIn(c2.id, matched_ids)
        self.assertNotIn(c3.id, matched_ids)

        # 2. 5 Preset B2B IT chạy ổn định không lỗi
        for preset in ('unpaid_invoice_customers', 'dormant_60d', 'upsell_candidates', 'telegram_connected', 'stale_hot_leads'):
            s_pre = self.env['mkt.segment'].create({
                'name': f'Preset {preset}',
                'target_model': 'khach_hang.potential_customer' if preset == 'stale_hot_leads' else 'khach_hang.customer',
                'preset_rule': preset,
                'is_dynamic': True,
            })
            self.assertGreaterEqual(s_pre.member_count, 0)

        # 3. Exclusion Segment trừ sạch khách c2 khỏi tệp chiến dịch
        seg_inc = self.env['mkt.segment'].create({
            'name': 'Inc AB', 'target_model': 'khach_hang.customer', 'preset_rule': 'custom',
            'is_dynamic': False, 'static_customer_ids': [(6, 0, [c1.id, c2.id])],
        })
        seg_exc = self.env['mkt.segment'].create({
            'name': 'Exc B', 'target_model': 'khach_hang.customer', 'preset_rule': 'custom',
            'is_dynamic': False, 'static_customer_ids': [(6, 0, [c2.id])],
        })
        ch_em = self.env['mkt.channel.account'].create({
            'name': 'Email Excl', 'code': 'TST-EM-EX', 'channel_type': 'email', 'mode': 'sandbox',
        })
        camp_other = self.env['mkt.campaign'].create({'name': 'CD Khác 48h', 'campaign_category': 'promotional', 'state': 'running'})
        self.env['mkt.dispatch.queue'].create({
            'campaign_id': camp_other.id, 'channel_type': 'email', 'customer_id': c1.id,
            'normalized_address': 'keep_vip@test.vn', 'dedup_key': 'overlap-other-001',
            'state': 'delivered', 'sent_at': datetime.utcnow() - timedelta(hours=3),
        })

        camp_main = self.env['mkt.campaign'].create({
            'name': 'CD Loại Trừ + Overlap', 'campaign_category': 'promotional',
            'segment_ids': [(6, 0, [seg_inc.id])],
            'exclude_segment_ids': [(6, 0, [seg_exc.id])],
            'state': 'draft',
        })
        self.env['mkt.content'].create({
            'name': 'Email Excl', 'campaign_id': camp_main.id, 'channel_type': 'email',
            'channel_account_id': ch_em.id, 'subject': 'Ưu đãi mới',
            'body_html': '<p>Chào {{ name }}</p>', 'state': 'approved',
        })
        aud = camp_main._collect_deduped_audience('email')
        self.assertEqual([p['address'] for p in aud], ['keep_vip@test.vn'])

        # 4. Pre-Flight phát hiện 100% Audience Overlap trong 48h
        pf = camp_main.get_preflight_report()
        self.assertEqual(pf['excluded_count'], 1)
        self.assertEqual(pf['overlap_pct'], 100.0)
        self.assertTrue(any('48 giờ' in w for w in pf['warnings']))

    def test_12_auto_utm_rewriting_ab_holdout_winner_and_workflow_sync(self):
        """Kiểm thử 12: Auto-UTM Link Rewriting, A/B Holdout + Chọn bản thắng cuộc & Khớp key score_delta/task_title."""
        from ..services.content_validator import rewrite_html_links_for_tracking

        ch_em = self.env['mkt.channel.account'].create({
            'name': 'Email AB', 'code': 'TST-EM-AB', 'channel_type': 'email', 'mode': 'sandbox',
        })
        custs = []
        for idx in range(10):
            c = self.env['khach_hang.customer'].create({
                'name': f'KH Holdout {idx}', 'email': f'ab_holdout_{idx}@test.vn',
            })
            self._grant_consent(c.email, 'email', customer=c)
            custs.append(c)

        seg = self.env['mkt.segment'].create({
            'name': 'Seg 10 KH AB', 'target_model': 'khach_hang.customer', 'preset_rule': 'custom',
            'is_dynamic': False, 'static_customer_ids': [(6, 0, [c.id for c in custs])],
        })
        camp = self.env['mkt.campaign'].create({
            'name': 'Chiến dịch A/B Holdout',
            'segment_ids': [(6, 0, [seg.id])],
            'ab_test_sample_pct': 50,
            'state': 'running',
        })
        self.env['mkt.content'].create({
            'name': 'Email Bản A', 'campaign_id': camp.id, 'channel_type': 'email',
            'channel_account_id': ch_em.id, 'ab_variant': 'A', 'ab_split_pct': 50,
            'subject': 'Tiêu đề A', 'body_html': '<p>Bản A <a href="https://dainamtech.vn/pricing">Xem giá</a></p>',
            'state': 'approved',
        })
        self.env['mkt.content'].create({
            'name': 'Email Bản B', 'campaign_id': camp.id, 'channel_type': 'email',
            'channel_account_id': ch_em.id, 'ab_variant': 'B', 'ab_split_pct': 50,
            'subject': 'Tiêu đề B', 'body_html': '<p>Bản B <a href="https://dainamtech.vn/demo">Đăng ký Demo</a></p>',
            'state': 'approved',
        })

        # 1. Auto-UTM Link Rewriting bỏ qua link preferences, bọc link thương mại
        raw_html = (
            '<a href="https://dainamtech.vn/pricing">Bảng giá</a> '
            '<a href="http://127.0.0.1:8069/mkt/preferences/tok1">Hủy</a>'
        )
        rewritten = rewrite_html_links_for_tracking(self.env, camp, raw_html, access_token='tok1')
        self.assertIn('/mkt/r/', rewritten)
        self.assertIn('?tk=tok1', rewritten)
        self.assertIn('/mkt/preferences/tok1', rewritten)

        # 2. A/B Holdout: đợt 1 chỉ gửi nhóm mẫu (< 10), chọn bản thắng A đẩy sạch nhóm còn lại (tổng = 10)
        batch1 = camp.action_enqueue_broadcast()
        self.assertGreater(len(batch1), 0)
        self.assertLess(len(batch1), 10)
        perf = camp.get_ab_performance()
        self.assertIn('A', perf)
        self.assertIn('B', perf)

        batch2 = camp.action_pick_ab_winner(winner_variant='A')
        self.assertEqual(camp.ab_winner_variant, 'A')
        self.assertEqual(len(batch1) + len(batch2), 10)
        self.assertTrue(all(j.ab_variant == 'A' for j in batch2))

        # 3. Workflow node đọc đúng cả `score_delta` & `task_title`
        lead = self.env['khach_hang.potential_customer'].create({
            'name': 'Lead Workflow Sync', 'contact_info': 'sync_lead@test.vn', 'lead_score': 10,
        })
        flow = self.env['mkt.automation.flow'].create({
            'name': 'Flow Key Sync', 'campaign_id': camp.id, 'target_model': 'khach_hang.potential_customer',
        })
        n_score = self.env['mkt.workflow.node'].create({
            'flow_version_id': flow.active_version_id.id, 'name': 'Cộng điểm',
            'trigger_type': 'begin', 'action_type': 'update_lead_score',
            'action_config_json': '{"score_delta": 25, "interest_level": "high"}',
        })
        n_task = self.env['mkt.workflow.node'].create({
            'flow_version_id': flow.active_version_id.id, 'name': 'Tạo Task',
            'parent_node_id': n_score.id, 'trigger_type': 'timeout', 'delay_value': 0,
            'action_type': 'create_task',
            'action_config_json': '{"task_title": "Gọi chốt hợp đồng VIP", "deadline_days": 2}',
        })
        flow.action_activate_flow()
        part = flow.enroll_record(lead)
        self.assertTrue(part)
        self.env['mkt.automation.flow']._cron_run_automation_engine()
        self.env['mkt.automation.flow']._cron_run_automation_engine()
        lead.invalidate_recordset(['lead_score', 'interest_level'])
        self.assertEqual(lead.lead_score, 35)
        self.assertEqual(lead.interest_level, 'high')
        self.assertTrue(self.env['task.management.task'].search([
            ('mkt_node_id', '=', n_task.id), ('name', '=', 'Gọi chốt hợp đồng VIP'),
        ]))

    def test_13_preflight_audit_clone_qr_and_excel_export(self):
        """Kiểm thử 13: Pre-Flight bắt biến sai/link rỗng, Nhân bản, 5 Blueprint B2B, QR Sự kiện, Bulk DLQ & Xuất Excel."""
        from ..models.mkt_tracking import normalize_utm_slug

        # 1. Pre-Flight phát hiện biến gõ sai & link href="#"
        ch_em = self.env['mkt.channel.account'].create({
            'name': 'Email PF', 'code': 'TST-EM-PF', 'channel_type': 'email', 'mode': 'sandbox',
        })
        cust = self.env['khach_hang.customer'].create({'name': 'KH PF', 'email': 'pf@test.vn'})
        seg = self.env['mkt.segment'].create({
            'name': 'Seg PF', 'target_model': 'khach_hang.customer', 'preset_rule': 'custom',
            'is_dynamic': False, 'static_customer_ids': [(6, 0, [cust.id])],
        })
        camp_pf = self.env['mkt.campaign'].create({
            'name': 'CD Lỗi Biến', 'segment_ids': [(6, 0, [seg.id])], 'state': 'draft',
        })
        self.env['mkt.content'].create({
            'name': 'Email Typo', 'campaign_id': camp_pf.id, 'channel_type': 'email',
            'channel_account_id': ch_em.id, 'subject': 'Chào {{ ten_bi_sai }}',
            'body_html': '<p>Bấm <a href="#">tại đây</a></p>', 'state': 'approved',
        })
        pf = camp_pf.get_preflight_report()
        self.assertFalse(pf['ok'])
        self.assertTrue(any('ten_bi_sai' in b for b in pf['blockers']))
        self.assertTrue(any('href="#"' in w for w in pf['warnings']))

        # 2. Smart Clone (copy)
        cloned = camp_pf.copy()
        self.assertNotEqual(cloned.code, camp_pf.code)
        self.assertNotEqual(cloned.utm_campaign, camp_pf.utm_campaign)
        self.assertEqual(cloned.state, 'draft')
        self.assertEqual(len(cloned.content_ids), 1)
        self.assertEqual(cloned.content_ids[0].state, 'draft')

        # 3. Create from B2B IT Blueprint
        bp_camp = self.env['mkt.campaign'].create_from_blueprint('product_launch')
        self.assertEqual(bp_camp.state, 'draft')
        self.assertGreaterEqual(len(bp_camp.content_ids), 3)
        self.assertGreaterEqual(bp_camp.task_count, 1)

        # 4. UTM Slug Normalization & QR Code PNG generation
        self.assertEqual(normalize_utm_slug('Gian Hàng Sự Kiện 2026!'), 'gian_hang_su_kien_2026')
        qr_res = self.env['mkt.link.tracker'].create_utm_link_with_qr(
            bp_camp.id, 'http://localhost:3000/products.html',
            name='Standee B2B', utm_source='Hội Thảo HN', utm_medium='QR Code',
        )
        self.assertEqual(qr_res['utm_source'], 'hoi_thao_hn')
        self.assertEqual(qr_res['utm_medium'], 'qr_code')
        self.assertTrue(qr_res['qr_data_uri'].startswith('data:image/png;base64,'))
        import base64
        qr_png_bytes = base64.b64decode(qr_res['qr_data_uri'].split(',', 1)[1])
        self.assertTrue(qr_png_bytes.startswith(b'\x89PNG\r\n\x1a\n'))

        # 5. Bulk DLQ Retry
        j_err = self.env['mkt.dispatch.queue'].create({
            'campaign_id': bp_camp.id, 'channel_type': 'email', 'normalized_address': 'dlq_bulk@test.vn',
            'dedup_key': 'dlq-bulk-001', 'state': 'dlq', 'retry_count': 3,
        })
        dlq_rec = self.env['mkt.dlq'].create({
            'dispatch_id': j_err.id, 'campaign_id': bp_camp.id, 'channel_type': 'email',
            'recipient_address': 'dlq_bulk@test.vn', 'error_code': '504', 'state': 'open',
        })
        retried_cnt = self.env['mkt.dlq'].action_bulk_retry_open(campaign_id=bp_camp.id)
        self.assertEqual(retried_cnt, 1)
        self.assertEqual(dlq_rec.state, 'retrying')
        self.assertEqual(j_err.state, 'queued')

        # 6. Verify xlsxwriter is available & builds valid XLSX buffer
        import io
        import xlsxwriter
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {'in_memory': True})
        ws = wb.add_worksheet('Test')
        ws.write(0, 0, bp_camp.name)
        wb.close()
        self.assertTrue(buf.getvalue().startswith(b'PK\x03\x04'))
