# -*- coding: utf-8 -*-
"""Kiểm thử toàn diện Truy xuất AI, Chống mơ hồ thực thể (Entity Disambiguation) và Hybrid RAG."""
from datetime import date
from odoo.tests import TransactionCase, tagged
from ..services.ai_entity_resolver import match_phrase_tokens


@tagged('post_install', '-at_install', 'ai_assistant', 'erp_nhom8')
class TestAiRetrievalAndDisambiguation(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        NV = cls.env['nhan_vien'].sudo()
        Cust = cls.env['khach_hang.customer'].sudo()
        Task = cls.env['task.management.task'].sudo()
        DV = cls.env['don_vi'].sudo()
        CV = cls.env['chuc_vu'].sudo()
        LS = cls.env['lich_su_cong_tac'].sudo()

        cls.dv_pkt = DV.search([('ma_don_vi', '=', 'PKT')], limit=1) or DV.create({'ma_don_vi': 'PKT', 'ten_don_vi': 'Phòng Kỹ thuật Phần mềm'})
        cls.dv_pkd = DV.search([('ma_don_vi', '=', 'PKD')], limit=1) or DV.create({'ma_don_vi': 'PKD', 'ten_don_vi': 'Phòng Kinh doanh'})
        cls.cv_ks = CV.search([], limit=1) or CV.create({'ma_chuc_vu': 'KSPM', 'ten_chuc_vu': 'Kỹ sư Phần mềm'})

        # Tạo 2 nhân viên tên chính là "An" ở 2 phòng ban khác nhau + 1 khách hàng có chữ "An"
        cls.emp_an_1 = NV.create({
            'ma_dinh_danh': '001095881101',
            'ho_ten_dem': 'Nguyễn Văn',
            'ten': 'An',
            'gioi_tinh': 'nam',
            'ngay_sinh': date(1995, 5, 10),
            'que_quan': 'Hà Nội',
            'email': 'an.nv.test1@dainamtech.vn',
            'so_dien_thoai': '0901881101',
        })
        cls.emp_an_2 = NV.create({
            'ma_dinh_danh': '079200881102',
            'ho_ten_dem': 'Trần Minh',
            'ten': 'An',
            'gioi_tinh': 'nam',
            'ngay_sinh': date(2000, 8, 20),
            'que_quan': 'TP. Hồ Chí Minh',
            'email': 'an.tm.test2@dainamtech.vn',
            'so_dien_thoai': '0901881102',
        })
        LS.create({'nhan_vien_id': cls.emp_an_1.id, 'don_vi_id': cls.dv_pkt.id, 'chuc_vu_id': cls.cv_ks.id, 'loai_chuc_vu': 'Chính'})
        LS.create({'nhan_vien_id': cls.emp_an_2.id, 'don_vi_id': cls.dv_pkd.id, 'chuc_vu_id': cls.cv_ks.id, 'loai_chuc_vu': 'Chính'})

        cls.cust_an = Cust.create({
            'name': 'Công ty TNHH Thương mại An Phát',
            'email': 'contact@anphat-test.vn',
            'phone': '0909881199',
        })

        # Giao task cho emp_an_1 và emp_an_2 để chứng minh hệ thống vẫn KHÔNG đoán bừa 1 "An" khi hỏi mơ hồ
        Task.create({
            'name': '[TEST] Hoàn thiện API cho An 1',
            'nhan_vien_id': cls.emp_an_1.id,
            'state': 'done',
            'progress': 100,
        })
        Task.create({
            'name': '[TEST] Triển khai CRM cho An 2',
            'nhan_vien_id': cls.emp_an_2.id,
            'state': 'in_progress',
            'progress': 50,
        })

        cls.session = cls.env['ai.chat.session'].create({'name': 'Test Disambiguation Session'})

    def test_01_vietnamese_word_boundary_no_substring_false_positive(self):
        """Khớp ranh giới từ tiếng Việt: 'An' khớp 'Nguyễn Văn An', KHÔNG khớp 'Anh'/'Quang'/'Toàn'/'App Giao Đồ Ăn'/'Thanh toán'."""
        self.assertGreater(match_phrase_tokens('Nguyễn Văn An', 'An'), 0)
        self.assertGreater(match_phrase_tokens('Lê An Trinh', 'An'), 0)
        self.assertGreater(match_phrase_tokens('Công ty TNHH Thương mại An Phát', 'An'), 0)

        # Các trường hợp lỗi ILIKE '%an%' trước đây PHẢI trả về 0
        self.assertEqual(match_phrase_tokens('Phạm Đức Anh', 'An'), 0)
        self.assertEqual(match_phrase_tokens('Nguyễn Minh Quang', 'An'), 0)
        self.assertEqual(match_phrase_tokens('Trần Thanh Toàn', 'An'), 0)
        self.assertEqual(match_phrase_tokens('App Giao Đồ Ăn (iOS + Android)', 'An'), 0)
        self.assertEqual(match_phrase_tokens('Phương thức thanh toán', 'An'), 0)
        self.assertEqual(match_phrase_tokens('Công ty Cổ phần Bất động sản Vina Land', 'An'), 0)

        # Cụm đầy đủ không dấu vẫn khớp chính xác
        self.assertGreater(match_phrase_tokens('Nguyễn Minh Quang', 'nguyen minh quang'), 0)

    def test_02_ambiguous_generic_name_an_refuses_to_guess(self):
        """Câu hỏi 'An nào làm tốt nhất' PHẢI phát hiện trùng nhiều NV + cả Khách hàng và yêu cầu làm rõ, KHÔNG chọn bừa 1 người!"""
        llm = self.env['ai.llm.service']
        for prompt in (
            'An nào làm tốt nhất',
            'An nào làm tốt nhất?',
            'nhân viên An nào làm tốt nhất',
            'thông tin về An',
            'công việc của An',
            'Ai là An?',
            'Đánh giá An',
            'Cho tôi biết về An',
        ):
            res = llm.chat(self.session, prompt)
            reply = res.get('reply', '')
            payload = res.get('payload') or {}
            self.assertIn('disambiguation', payload, f'Prompt "{prompt}" phải kích hoạt disambiguation! Reply: {reply}')
            self.assertEqual(payload['disambiguation']['status'], 'ambiguous')
            self.assertIn('Cần làm rõ', reply)
            # Đảm bảo câu hỏi không chỉ rõ loại đối tượng phải báo rõ có cả Nhân viên lẫn Khách hàng
            if prompt == 'An nào làm tốt nhất':
                self.assertGreaterEqual(payload['disambiguation']['counts'].get('employees', 0), 2)
                self.assertGreaterEqual(payload['disambiguation']['counts'].get('customers', 0), 1)
                self.assertIn('Khách hàng', reply)
                self.assertIn('Nhân viên', reply)

    def test_03_cross_entity_and_multi_customer_ambiguity(self):
        """Các tên trùng chéo NV/KH ('Hương', 'Việt Nam') đều phải yêu cầu làm rõ thay vì đoán bừa."""
        llm = self.env['ai.llm.service']
        res_vn = llm.chat(self.session, 'đơn hàng của Việt Nam')
        self.assertIn('disambiguation', res_vn.get('payload') or {}, 'Nhiều công ty chứa "Việt Nam" phải yêu cầu làm rõ!')
        self.assertGreaterEqual(res_vn['payload']['disambiguation']['counts'].get('customers', 0), 2)

        res_huong = llm.chat(self.session, 'thông tin về Hương')
        self.assertIn('disambiguation', res_huong.get('payload') or {}, '"Hương" trùng cả NV và KH Hương Việt phải yêu cầu làm rõ!')
        self.assertGreaterEqual(res_huong['payload']['disambiguation']['counts'].get('employees', 0), 1)
        self.assertGreaterEqual(res_huong['payload']['disambiguation']['counts'].get('customers', 0), 1)

    def test_04_exact_cccd_and_unique_full_name_succeeds(self):
        """Khi cung cấp CCCD 12 số hoặc tên đầy đủ duy nhất -> trả chính xác dữ liệu, KHÔNG bị báo mơ hồ."""
        llm = self.env['ai.llm.service']
        res_cccd = llm.chat(self.session, f'xem hồ sơ nhân viên {self.emp_an_1.ma_dinh_danh}')
        self.assertNotIn('disambiguation', res_cccd.get('payload') or {})
        self.assertIn('Nguyễn Văn An', res_cccd['reply'])
        self.assertIn(self.emp_an_1.ma_dinh_danh, res_cccd['reply'])
        self.assertIn('Phòng Kỹ thuật', res_cccd['reply'])

        res_cust = llm.chat(self.session, 'đơn hàng của Tech Startup')
        self.assertNotIn('disambiguation', res_cust.get('payload') or {})
        self.assertIn('Tech Startup', res_cust['reply'])

    def test_05_company_wide_ranking_and_full_erp_tools_accuracy(self):
        """Xếp hạng toàn công ty (không nêu tên mơ hồ) và toàn bộ 17 tools trả đủ dữ liệu chính xác."""
        reg = self.env['ai.tool.registry']
        llm = self.env['ai.llm.service']

        # Tool xếp hạng khi truyền tên mơ hồ 'An' mà chưa xác nhận phạm vi -> phải trả ambiguous
        amb_rank = reg.execute_tool('get_employee_performance_ranking', {'employee_keyword': 'An'}, {})
        self.assertTrue(amb_rank.get('ambiguous'))
        self.assertTrue(amb_rank.get('must_clarify'))

        # Xếp hạng toàn công ty -> trả đủ danh sách kèm CCCD, Phòng ban, Task xong, Doanh số
        rank_all = reg.execute_tool('get_employee_performance_ranking', {'metric': 'combined', 'limit': 5}, {})
        self.assertEqual(rank_all.get('status'), 'ok')
        self.assertGreater(len(rank_all.get('ranking', [])), 0)
        first = rank_all['ranking'][0]
        for key in ('ma_dinh_danh', 'ho_va_ten', 'don_vi', 'chuc_vu', 'tasks_done', 'sales_revenue', 'combined_score'):
            self.assertIn(key, first)

        # Kiểm tra câu hỏi xếp hạng toàn công ty qua cả Local ERP Engine lẫn chat() (LLM hoặc Local)
        res_local_rank = llm._local_erp_fallback('nhân viên nào làm tốt nhất công ty?', 'test-local')
        self.assertIn('Xếp hạng Hiệu suất Nhân viên', res_local_rank['reply'])
        self.assertIn(first['ho_va_ten'], res_local_rank['reply'])

        res_rank = llm.chat(self.session, 'nhân viên nào làm tốt nhất công ty?')
        self.assertNotIn('disambiguation', res_rank.get('payload') or {})
        self.assertIn(first['ho_va_ten'], res_rank['reply'])

        # Kiểm tra query_employees trả đủ Phòng ban & Chức vụ và lọc chuẩn không dính substring
        emp_an = reg.execute_tool('query_employees', {'keyword': 'An', 'limit': 30}, {})
        self.assertGreaterEqual(emp_an['total'], 2)
        for row in emp_an['sample']:
            self.assertIn('don_vi', row)
            self.assertIn('chuc_vu', row)
            self.assertGreater(match_phrase_tokens(row['ho_va_ten'], 'An'), 0, f'Khớp sai substring: {row["ho_va_ten"]}')

        # Kiểm tra query_tasks_and_kpi có by_employee
        kpi_res = reg.execute_tool('query_tasks_and_kpi', {}, {})
        self.assertIn('by_employee', kpi_res)
        self.assertGreater(len(kpi_res['by_employee']), 0)

        # Kiểm tra query_orders_and_revenue có by_salesperson & by_customer
        ord_res = reg.execute_tool('query_orders_and_revenue', {}, {})
        self.assertIn('by_salesperson', ord_res)
        self.assertIn('by_customer', ord_res)

        # Kiểm tra query_customers & query_products_and_inventory
        cust_res = reg.execute_tool('query_customers', {'top_spenders': True}, {})
        self.assertGreater(cust_res['total_customers'], 0)
        prod_res = reg.execute_tool('query_products_and_inventory', {}, {})
        self.assertGreater(prod_res['total_products'], 0)

    def test_06_hybrid_rag_accuracy_and_no_false_match(self):
        """Hybrid RAG trả đúng bài bảo hành/thanh toán, đồng thời KHÔNG khớp bậy 'An nào làm tốt nhất' vào bài thanh toán."""
        KB = self.env['chatbot.knowledge.base'].sudo()

        hits_warranty = KB.hybrid_search('Chính sách bảo hành phần mềm bao lâu?', top_k=3)
        self.assertGreater(len(hits_warranty), 0)
        self.assertIn('bảo hành', hits_warranty[0]['doc'].name.lower())

        hits_payment = KB.hybrid_search('Phương thức thanh toán chuyển khoản VNPay', top_k=3)
        self.assertGreater(len(hits_payment), 0)
        self.assertIn('thanh toán', hits_payment[0]['doc'].name.lower())

        # Câu hỏi mơ hồ tên người 'An nào làm tốt nhất' KHÔNG được khớp nhầm vào bài FAQ 'Phương thức thanh toán' / 'Bảo hành'
        hits_an = KB.hybrid_search('An nào làm tốt nhất?', top_k=3)
        self.assertEqual(hits_an, [], f'RAG không được khớp bậy "An nào làm tốt nhất" sang FAQ: {[h["doc"].name for h in hits_an]}')

        # Kiểm tra đồng bộ sản phẩm vào Knowledge Base
        KB.action_sync_products_to_kb()
        hits_crm = KB.hybrid_search('Hệ thống CRM Quản lý khách hàng giá bao nhiêu?', top_k=3)
        self.assertGreater(len(hits_crm), 0)
        self.assertIn('crm', hits_crm[0]['doc'].name.lower())

        # Kiểm tra tool search_knowledge_base từ ai_assistant
        kb_tool = self.env['ai.tool.registry'].execute_tool('search_knowledge_base', {'query': 'giờ làm việc hotline'}, {})
        self.assertGreater(kb_tool.get('total_matches', 0), 0)

    def test_07_multiturn_disambiguation_and_dlp_masking(self):
        """Hội thoại nhiều lượt chọn rõ thực thể (không bị Domain Gate chặn) & mặt nạ PII trước khi gửi AI ngoài."""
        import json
        sess = self.env['ai.chat.session'].create({'name': 'Test Multi-turn Disambig'})
        Msg = self.env['ai.chat.message']
        llm = self.env['ai.llm.service']

        # Lượt 1: hỏi mơ hồ "công việc của An" -> trả về disambiguation kèm options bấm chọn
        Msg.create({'session_id': sess.id, 'role': 'user', 'content': 'công việc của An'})
        r1 = llm.chat(sess, 'công việc của An')
        p1 = r1.get('payload') or {}
        self.assertIn('disambiguation', p1)
        self.assertGreater(len(p1['disambiguation'].get('options') or []), 0)
        Msg.create({
            'session_id': sess.id, 'role': 'assistant',
            'content': r1['reply'],
            'structured_json': json.dumps(p1, ensure_ascii=False),
        })

        # Lượt 2: người dùng chỉ trả lời ngắn đúng CCCD 12 số của emp_an_1 (không nhắc từ khóa ERP!) -> phải ghép ngữ cảnh lượt 1 thành công
        r2 = llm.chat(sess, self.emp_an_1.ma_dinh_danh)
        self.assertNotIn('disambiguation', r2.get('payload') or {})
        self.assertIn('Nguyễn Văn An', r2['reply'])

        # Kiểm tra mask_free_text_pii che sạch Email, SĐT VN & CCCD 12 số
        guard = self.env['ai.security.guard']
        masked = guard.mask_free_text_pii('Liên hệ an.nv@dainamtech.vn hoặc 0912345678, CCCD 031205018890')
        self.assertNotIn('an.nv@dainamtech.vn', masked)
        self.assertNotIn('0912345678', masked)
        self.assertNotIn('031205018890', masked)
