# -*- coding: utf-8 -*-
import json
from collections import defaultdict
from odoo import models, api
from .ai_entity_resolver import match_phrase_tokens, strip_accents


class AiToolRegistry(models.AbstractModel):
    _name = 'ai.tool.registry'
    _description = 'Bộ công cụ truy vấn dữ liệu toàn diện ERP cho AI (Có Entity Disambiguation & DLP)'

    @api.model
    def get_tool_definitions(self):
        return [
            {
                'type': 'function',
                'function': {
                    'name': 'resolve_entity',
                    'description': (
                        'BẮT BUỘC gọi đầu tiên khi người dùng nhắc tới tên riêng, tên người, tên khách hàng hoặc đối tượng cụ thể '
                        '(VD: "An", "Minh", "Hương", "Tech Startup"). Tự động kiểm tra khớp chính xác ranh giới từ tiếng Việt trên '
                        'toàn bộ các bảng (Nhân viên, Khách hàng, Lead, Sản phẩm, Văn bản, Chiến dịch) và cảnh báo `ambiguous: true` '
                        'nếu tên trùng nhiều người hoặc trùng chéo nhiều loại đối tượng.'
                    ),
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'query': {'type': 'string', 'description': 'Tên, mã CCCD, email, SĐT hoặc từ khóa đối tượng cần nhận diện'},
                            'entity_hint': {'type': 'string', 'enum': ['employee', 'customer', 'product', 'document', 'campaign']},
                        },
                        'required': ['query'],
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_employees',
                    'description': (
                        'Tìm kiếm và lọc danh sách nhân viên trong QLNS (kèm Phòng ban, Chức vụ, CCCD 12 số, Ngày sinh dd/MM/yyyy, '
                        'Trạng thái làm việc). Dùng khớp ranh giới từ tiếng Việt chính xác & tự động tạo Excel/CSV.'
                    ),
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'keyword': {'type': 'string'},
                            'don_vi': {'type': 'string', 'description': 'Tên hoặc mã phòng ban (VD: Phòng Kỹ thuật, PKD, BGD)'},
                            'chuc_vu': {'type': 'string', 'description': 'Chức vụ (VD: Trưởng phòng, Kỹ sư Phần mềm)'},
                            'que_quan': {'type': 'string'},
                            'trang_thai': {'type': 'string', 'enum': ['dang_lam', 'nghi_viec']},
                            'tuoi_min': {'type': 'integer'},
                            'tuoi_max': {'type': 'integer'},
                            'limit': {'type': 'integer'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_employee_stats',
                    'description': 'Thống kê số lượng nhân viên theo quê quán, nhóm tuổi, phòng ban, giới tính hoặc trạng thái làm việc kèm biểu đồ.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'group_by': {'type': 'string', 'enum': ['que_quan', 'nhom_tuoi', 'don_vi', 'gioi_tinh', 'trang_thai_lam_viec']},
                        },
                        'required': ['group_by'],
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_employee_performance_ranking',
                    'description': (
                        'Xếp hạng hiệu suất nhân viên từ dữ liệu thực tế (Task hoàn thành, tiến độ, tỷ lệ đúng hạn và doanh số chốt đơn CRM). '
                        'Nếu truyền `employee_keyword` là tên chung chung trùng nhiều người hoặc trùng chéo khách hàng, tool sẽ trả về `ambiguous: true` '
                        'và KHÔNG chọn bừa người thắng cuộc.'
                    ),
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'metric': {'type': 'string', 'enum': ['combined', 'tasks_done', 'sales_revenue']},
                            'don_vi': {'type': 'string', 'description': 'Lọc theo phòng ban cụ thể (tùy chọn)'},
                            'employee_keyword': {'type': 'string', 'description': 'Tên hoặc CCCD nhân viên cụ thể (tùy chọn)'},
                            'allow_group_compare': {'type': 'boolean', 'description': 'Chỉ đặt True khi người dùng đã xác nhận rõ ràng muốn so sánh tất cả nhân viên trùng tên trong phạm vi cụ thể'},
                            'limit': {'type': 'integer'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_customers',
                    'description': 'Tra cứu khách hàng CRM và khách hàng tiềm năng (Lead) kèm số đơn, tổng chi tiêu, công nợ, NV phụ trách, Churn Risk và Consent Marketing.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'keyword': {'type': 'string'},
                            'include_leads': {'type': 'boolean'},
                            'top_spenders': {'type': 'boolean'},
                            'limit': {'type': 'integer'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_products_and_inventory',
                    'description': 'Tra cứu danh mục sản phẩm/gói giải pháp ERP, giá bán, tồn kho hiện tại và cảnh báo tồn kho thấp.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'keyword': {'type': 'string'},
                            'category': {'type': 'string'},
                            'max_price': {'type': 'number'},
                            'low_stock_only': {'type': 'boolean'},
                            'limit': {'type': 'integer'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_documents',
                    'description': 'Tìm kiếm văn bản đến, văn bản đi hoặc hợp đồng trong QLVB kèm ngày ban hành, loại văn bản, người xử lý và trạng thái.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'doc_type': {'type': 'string', 'enum': ['van_ban_den', 'van_ban_di', 'all']},
                            'keyword': {'type': 'string'},
                            'handler_keyword': {'type': 'string', 'description': 'Tên hoặc CCCD người phụ trách xử lý'},
                            'trang_thai': {'type': 'string'},
                            'limit': {'type': 'integer'},
                        },
                        'required': ['doc_type'],
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_document_stats',
                    'description': 'Thống kê tổng số văn bản đến, văn bản đi, phân bổ theo trạng thái và loại văn bản trong QLVB.',
                    'parameters': {'type': 'object', 'properties': {}},
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_orders_and_revenue',
                    'description': 'Thống kê đơn hàng, doanh thu, công nợ (đã thu / chưa thu / quá hạn), phân bổ theo nhân viên bán hàng & khách hàng, kèm biểu đồ & xuất Excel.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'state': {'type': 'string', 'description': 'draft, confirmed, shipping, done, cancel'},
                            'order_code': {'type': 'string'},
                            'customer_keyword': {'type': 'string'},
                            'salesperson_keyword': {'type': 'string'},
                            'limit': {'type': 'integer'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_low_stock_alerts',
                    'description': 'Liệt kê các sản phẩm có tồn kho thấp cần nhập hàng ngay, kèm xuất Excel.',
                    'parameters': {'type': 'object', 'properties': {}},
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_churn_and_care_insights',
                    'description': 'Phân tích khách hàng có nguy cơ rời bỏ (Churn Risk), phản hồi cảm xúc gần đây và lịch sử chăm sóc.',
                    'parameters': {'type': 'object', 'properties': {}},
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_tasks_and_kpi',
                    'description': 'Thống kê công việc (Task Management), danh sách task quá hạn và tổng hợp KPI theo từng nhân viên/phòng ban, kèm biểu đồ & xuất Excel.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'employee_keyword': {'type': 'string', 'description': 'Lọc theo tên đầy đủ hoặc CCCD nhân viên'},
                            'don_vi': {'type': 'string', 'description': 'Lọc theo phòng ban'},
                            'state': {'type': 'string', 'enum': ['todo', 'in_progress', 'done', 'cancel']},
                            'overdue_only': {'type': 'boolean'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'search_knowledge_base',
                    'description': 'Tra cứu tri thức RAG trong Knowledge Base (chính sách bảo hành, thanh toán, giờ làm việc, triển khai, liên hệ, hướng dẫn đặt hàng).',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'query': {'type': 'string'},
                            'limit': {'type': 'integer'},
                        },
                        'required': ['query'],
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'prepare_ocr_record',
                    'description': 'Chuẩn hóa dữ liệu bóc tách từ ảnh OCR thành thẻ xem trước để tạo mới Nhân viên hoặc Văn bản đến trong Odoo.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'record_type': {'type': 'string', 'enum': ['nhan_vien', 'van_ban_den']},
                            'data': {'type': 'object'},
                        },
                        'required': ['record_type', 'data'],
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_marketing_campaigns',
                    'description': 'Thống kê các chiến dịch Unified Marketing Hub (ngân sách, chi phí thực tế, doanh thu quy kết UTM, ROI %, mở/click/share Card), kèm biểu đồ & xuất Excel.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'state': {'type': 'string', 'description': 'draft, pending_approval, approved, running, paused, done'},
                            'code': {'type': 'string'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_marketing_funnel_and_attribution',
                    'description': 'Phân tích phễu chuyển đổi 5 tầng Marketing (Audience -> Delivered -> Engaged -> Lead -> Paid Revenue) và so sánh hiệu quả theo kênh.',
                    'parameters': {'type': 'object', 'properties': {}},
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_marketing_compliance_and_dlq',
                    'description': 'Giám sát tuân thủ Luật 91/2025/QH15 & NĐ 91/2020/NĐ-CP (Consent, Opt-out/DNC, Bot Click lọc bỏ) và hàng đợi lỗi Dead-Letter Queue (DLQ).',
                    'parameters': {'type': 'object', 'properties': {}},
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_marketing_growth_and_ads_ai',
                    'description': 'Tổng hợp Closed-Loop Marketing AI: Phễu Traffic Web thật, Meta/Facebook Ads (Spend, ROAS, CTR, CAPI EMQ), Blended MER toàn hệ thống, tỷ lệ duyệt AI (Approval Rate), Learning Log và đề xuất tối ưu chờ duyệt.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'window_days': {'type': 'integer', 'description': 'Cửa sổ thời gian (ngày), mặc định 30.'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'draft_marketing_campaign_from_brief',
                    'description': 'Lập bản nháp chiến dịch Marketing (state=draft, KHÔNG tự chạy/tiêu tiền) từ mô tả tiếng Việt, tự lọc sản phẩm còn hàng, gắn phân khúc mục tiêu + [Auto] loại trừ, và tạo 2 biến thể A/B đạt chuẩn NĐ 91.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'brief_text': {'type': 'string', 'description': 'Mô tả mục tiêu & đối tượng chiến dịch.'},
                            'goal': {'type': 'string', 'enum': ['lead_gen', 'revenue_scale', 'cart_recovery', 'retention_winback', 'product_launch']},
                            'budget': {'type': 'number', 'description': 'Ngân sách trần dự kiến (VNĐ).'},
                            'target_roas': {'type': 'number', 'description': 'ROAS mục tiêu (VD: 3.0).'},
                        },
                        'required': ['brief_text'],
                    },
                },
            },
        ]

    @api.model
    def execute_tool(self, name, arguments, side_effects):
        guard = self.env['ai.security.guard']
        guard.log_event('tool', summary=f'Tool {name}: {json.dumps(arguments, ensure_ascii=False)[:200]}')
        handlers = {
            'resolve_entity': lambda: self._tool_resolve_entity(arguments),
            'query_employees': lambda: self._tool_query_employees(arguments, side_effects),
            'get_employee_stats': lambda: self._tool_get_employee_stats(arguments, side_effects),
            'get_employee_performance_ranking': lambda: self._tool_get_employee_performance_ranking(arguments, side_effects),
            'query_customers': lambda: self._tool_query_customers(arguments, side_effects),
            'query_products_and_inventory': lambda: self._tool_query_products_and_inventory(arguments, side_effects),
            'query_documents': lambda: self._tool_query_documents(arguments, side_effects),
            'get_document_stats': lambda: self._tool_get_document_stats(side_effects),
            'query_orders_and_revenue': lambda: self._tool_query_orders_and_revenue(arguments, side_effects),
            'get_low_stock_alerts': lambda: self._tool_get_low_stock_alerts(side_effects),
            'get_churn_and_care_insights': lambda: self._tool_get_churn_insights(side_effects),
            'query_tasks_and_kpi': lambda: self._tool_query_tasks_and_kpi(arguments, side_effects),
            'search_knowledge_base': lambda: self._tool_search_knowledge_base(arguments),
            'prepare_ocr_record': lambda: self._tool_prepare_ocr_record(arguments, side_effects),
            'query_marketing_campaigns': lambda: self._tool_query_marketing_campaigns(arguments, side_effects),
            'get_marketing_funnel_and_attribution': lambda: self._tool_get_marketing_funnel(side_effects),
            'get_marketing_compliance_and_dlq': lambda: self._tool_get_marketing_compliance_dlq(side_effects),
            'get_marketing_growth_and_ads_ai': lambda: self._tool_get_marketing_growth_and_ads_ai(arguments, side_effects),
            'draft_marketing_campaign_from_brief': lambda: self._tool_draft_marketing_campaign_from_brief(arguments, side_effects),
        }
        fn = handlers.get(name)
        return fn() if fn else {'error': f'Unknown tool: {name}'}

    # ── Helpers dùng chung ──────────────────────────────────────────────────

    def _find_department_ids_by_text(self, don_vi_text):
        if not don_vi_text or 'don_vi' not in self.env:
            return []
        resolver = self.env['ai.entity.resolver']
        detected = resolver.detect_department_filter(don_vi_text)
        if detected:
            return [detected.id]
        ids = []
        for dv in self.env['don_vi'].search([]):
            if match_phrase_tokens(dv.ten_don_vi, don_vi_text) or match_phrase_tokens(dv.ma_don_vi, don_vi_text):
                ids.append(dv.id)
        return ids

    def _get_employee_ids_in_departments(self, dept_ids):
        if not dept_ids or 'lich_su_cong_tac' not in self.env:
            return set()
        return set(self.env['lich_su_cong_tac'].search([('don_vi_id', 'in', list(dept_ids))]).mapped('nhan_vien_id').ids)

    def _tool_resolve_entity(self, args):
        resolver = self.env['ai.entity.resolver']
        return resolver.resolve_entity(
            query=args.get('query', ''),
            entity_hint=args.get('entity_hint'),
        )

    # ── 1. Nhân sự (QLNS) ──────────────────────────────────────────────────

    def _tool_query_employees(self, args, side_effects):
        guard = self.env['ai.security.guard']
        resolver = self.env['ai.entity.resolver']
        NV = self.env['nhan_vien']
        domain = []
        if args.get('que_quan'):
            domain.append(('que_quan', 'ilike', args['que_quan']))
        if args.get('tuoi_min') is not None:
            domain.append(('tuoi', '>=', int(args['tuoi_min'])))
        if args.get('tuoi_max') is not None:
            domain.append(('tuoi', '<=', int(args['tuoi_max'])))
        if args.get('trang_thai') in ('dang_lam', 'nghi_viec'):
            domain.append(('trang_thai_lam_viec', '=', args['trang_thai']))

        dept_ids = self._find_department_ids_by_text(args.get('don_vi')) if args.get('don_vi') else []
        if args.get('don_vi') and not dept_ids:
            return {'total': 0, 'sample': [], 'message': f'Không tìm thấy phòng ban "{args["don_vi"]}".'}
        if dept_ids:
            emp_ids_in_dept = self._get_employee_ids_in_departments(dept_ids)
            domain.append(('id', 'in', list(emp_ids_in_dept)))

        all_recs = NV.search(domain)
        org_map = resolver._get_employee_org_map(all_recs.ids)

        chuc_vu_filter = (args.get('chuc_vu') or '').strip()
        if chuc_vu_filter:
            all_recs = all_recs.filtered(
                lambda r: match_phrase_tokens(org_map.get(r.id, {}).get('chuc_vu', ''), chuc_vu_filter) > 0
            )

        kw = (args.get('keyword') or '').strip()
        disambig_info = None
        if kw:
            # Dùng khớp ranh giới từ tiếng Việt (loại bỏ lỗi ILIKE '%an%' khớp Anh/Quang/Toàn!)
            matched = []
            kw_low = kw.lower()
            for r in all_recs:
                if (r.ma_dinh_danh or '') == kw or (r.email or '').lower() == kw_low or (r.so_dien_thoai or '') == kw:
                    matched.append((4, r))
                else:
                    sc = match_phrase_tokens(r.ho_va_ten, kw)
                    if sc > 0:
                        matched.append((sc, r))
            matched.sort(key=lambda item: (-item[0], item[1].id))
            all_recs = NV.browse([r.id for _, r in matched])

            # Kiểm tra cảnh báo trùng chéo/mơ hồ để LLM không tự suy đoán 1 cá nhân
            res_check = resolver.resolve_entity(kw, entity_hint=None)
            if res_check.get('ambiguous'):
                disambig_info = {
                    'ambiguous': True,
                    'reasons': res_check.get('reasons'),
                    'counts': res_check.get('counts'),
                    'clarification_note': res_check.get('summary_text'),
                }

        total = len(all_recs)
        limit = min(int(args.get('limit') or 15), 30)
        sample = []
        for r in all_recs[:limit]:
            org = org_map.get(r.id, {})
            sample.append(guard.redact_record_dict({
                'ma_dinh_danh': r.ma_dinh_danh,
                'ho_va_ten': r.ho_va_ten,
                'gioi_tinh': 'Nữ' if r.gioi_tinh == 'nu' else 'Nam',
                'ngay_sinh': r.ngay_sinh.strftime('%d/%m/%Y') if r.ngay_sinh else '',
                'tuoi': r.tuoi,
                'don_vi': org.get('don_vi', 'Chưa phân phòng'),
                'chuc_vu': org.get('chuc_vu', 'Chưa rõ'),
                'que_quan': r.que_quan or '',
                'email': r.email or '',
                'so_dien_thoai': r.so_dien_thoai or '',
                'trang_thai_lam_viec': 'Đang làm việc' if r.trang_thai_lam_viec == 'dang_lam' else 'Đã nghỉ việc',
                'so_chung_chi': len(r.danh_sach_chung_chi_bang_cap_ids),
                'co_tai_khoan': bool(r.user_id),
            }))

        if total > 0:
            max_exp = guard.get_export_limit()
            export_rows = []
            for r in all_recs[:max_exp]:
                org = org_map.get(r.id, {})
                rd = guard.redact_record_dict({
                    'ma_dinh_danh': r.ma_dinh_danh or '',
                    'ho_va_ten': r.ho_va_ten or '',
                    'ngay_sinh': r.ngay_sinh.strftime('%d/%m/%Y') if r.ngay_sinh else '',
                    'tuoi': r.tuoi or 0,
                    'don_vi': org.get('don_vi', 'Chưa phân phòng'),
                    'chuc_vu': org.get('chuc_vu', 'Chưa rõ'),
                    'que_quan': r.que_quan or '',
                    'email': r.email or '',
                    'so_dien_thoai': r.so_dien_thoai or '',
                })
                export_rows.append([
                    rd['ma_dinh_danh'], rd['ho_va_ten'], rd['ngay_sinh'], rd['tuoi'],
                    rd['don_vi'], rd['chuc_vu'], rd['que_quan'], rd['email'], rd['so_dien_thoai'],
                ])
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Danh_sach_nhan_vien',
                ['CCCD', 'Họ và tên', 'Ngày sinh', 'Tuổi', 'Phòng ban', 'Chức vụ', 'Quê quán', 'Email', 'Số điện thoại'],
                export_rows,
            )

        out = {'total': total, 'sample': sample}
        if disambig_info:
            out['disambiguation'] = disambig_info
        return out

    def _tool_get_employee_stats(self, args, side_effects):
        resolver = self.env['ai.entity.resolver']
        NV = self.env['nhan_vien']
        group_by = args.get('group_by') or 'que_quan'
        all_recs = NV.search([])
        counts = {}
        if group_by == 'nhom_tuoi':
            for b in ['18-25', '26-35', '36-45', '46-55', 'Trên 55']:
                counts[b] = 0
            for r in all_recs:
                t = r.tuoi or 0
                if t <= 25: counts['18-25'] += 1
                elif t <= 35: counts['26-35'] += 1
                elif t <= 45: counts['36-45'] += 1
                elif t <= 55: counts['46-55'] += 1
                else: counts['Trên 55'] += 1
            labels, values = list(counts.keys()), list(counts.values())
            title, chart_type = 'Thống kê nhân viên theo nhóm tuổi', 'pie'
        elif group_by == 'don_vi':
            org_map = resolver._get_employee_org_map(all_recs.ids)
            for r in all_recs:
                dv = org_map.get(r.id, {}).get('don_vi', 'Chưa phân phòng')
                counts[dv] = counts.get(dv, 0) + 1
            sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)
            labels, values = [k for k, _ in sorted_items], [v for _, v in sorted_items]
            title, chart_type = 'Thống kê nhân viên theo Phòng ban', 'bar'
        elif group_by == 'gioi_tinh':
            counts = {'Nam': 0, 'Nữ': 0}
            for r in all_recs:
                counts['Nữ' if r.gioi_tinh == 'nu' else 'Nam'] += 1
            labels, values = list(counts.keys()), list(counts.values())
            title, chart_type = 'Thống kê nhân viên theo Giới tính', 'pie'
        elif group_by == 'trang_thai_lam_viec':
            counts = {'Đang làm việc': 0, 'Đã nghỉ việc': 0}
            for r in all_recs:
                counts['Đang làm việc' if r.trang_thai_lam_viec == 'dang_lam' else 'Đã nghỉ việc'] += 1
            labels, values = list(counts.keys()), list(counts.values())
            title, chart_type = 'Thống kê nhân viên theo Trạng thái làm việc', 'pie'
        else:
            for r in all_recs:
                k = r.que_quan or 'Chưa rõ'
                counts[k] = counts.get(k, 0) + 1
            sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)
            labels = [k for k, _ in sorted_items]
            values = [v for _, v in sorted_items]
            title, chart_type = 'Thống kê nhân viên theo quê quán', 'bar'
        side_effects['chart'] = {'type': chart_type, 'title': title, 'labels': labels, 'values': values}
        return {'total': len(all_recs), 'breakdown': dict(zip(labels, values))}

    # ── 2. Xếp hạng Hiệu suất Nhân viên (Có Anti-Ambiguity Guard) ──────────

    def _tool_get_employee_performance_ranking(self, args, side_effects):
        resolver = self.env['ai.entity.resolver']
        NV = self.env['nhan_vien']
        metric = args.get('metric') or 'combined'
        don_vi_text = (args.get('don_vi') or '').strip()
        emp_kw = (args.get('employee_keyword') or '').strip()
        allow_group_compare = bool(args.get('allow_group_compare'))
        limit = min(int(args.get('limit') or 10), 25)

        dept_ids = self._find_department_ids_by_text(don_vi_text) if don_vi_text else []
        if don_vi_text and not dept_ids:
            return {'error': f'Không tìm thấy phòng ban "{don_vi_text}".'}
        dept_emp_ids = self._get_employee_ids_in_departments(dept_ids) if dept_ids else None

        # Chốt chặn Anti-Ambiguity: nếu truyền tên chung chung (VD: "An") mà trùng nhiều người hoặc trùng chéo KH
        # và chưa xác nhận so sánh nhóm trong phạm vi rõ ràng -> TỪ CHỐI KẾT LUẬN, YÊU CẦU LÀM RÕ!
        target_emp_ids = None
        if emp_kw:
            res = resolver.resolve_entity(
                emp_kw,
                entity_hint='employee' if allow_group_compare else None,
                department_id=dept_ids[0] if dept_ids else None,
            )
            if res['status'] == 'not_found':
                return {'status': 'not_found', 'message': res['summary_text']}
            if res['status'] == 'ambiguous':
                # Kể cả allow_group_compare=True, nếu trùng chéo với khách hàng/lead mà chưa chỉ rõ thì vẫn yêu cầu làm rõ
                if not allow_group_compare or (res['counts'].get('customers', 0) + res['counts'].get('leads', 0) > 0 and not dept_ids):
                    return {
                        'status': 'ambiguous',
                        'ambiguous': True,
                        'must_clarify': True,
                        'counts': res['counts'],
                        'matches': res['matches'],
                        'clarification_markdown': resolver.build_clarification_markdown(
                            emp_kw, res['counts'], res['matches'],
                            reasons=res['reasons'], entity_hint=res.get('entity_hint'),
                            is_ranking=True,
                            emp_exact_given_count=res.get('emp_exact_given_count', 0),
                            emp_middle_only_count=res.get('emp_middle_only_count', 0),
                        ),
                    }
                # allow_group_compare=True trong phạm vi rõ ràng -> lấy đúng các nhân viên khớp toàn từ
                matched_emps = NV.search([]).filtered(
                    lambda r: (dept_emp_ids is None or r.id in dept_emp_ids) and match_phrase_tokens(r.ho_va_ten, emp_kw) > 0
                )
                target_emp_ids = set(matched_emps.ids)
            else:
                if res.get('resolved_type') != 'employees':
                    return {
                        'status': 'wrong_entity_type',
                        'ambiguous': True,
                        'must_clarify': True,
                        'message': f'"{emp_kw}" khớp với loại đối tượng khác ({res.get("resolved_type")}), không phải nhân viên.',
                        'matches': res['matches'],
                    }
                target_emp_ids = {res['resolved_record']['id']}

        # Tổng hợp hiệu suất thực từ Task Management & CRM Orders
        perf = defaultdict(lambda: {
            'tasks_total': 0, 'tasks_done': 0, 'tasks_overdue': 0, 'progress_sum': 0.0,
            'orders_count': 0, 'orders_done': 0, 'sales_revenue': 0.0,
        })

        if 'task.management.task' in self.env:
            task_dom = [('nhan_vien_id', '!=', False)]
            if target_emp_ids is not None:
                task_dom.append(('nhan_vien_id', 'in', list(target_emp_ids)))
            elif dept_emp_ids is not None:
                task_dom.append(('nhan_vien_id', 'in', list(dept_emp_ids)))
            for t in self.env['task.management.task'].search(task_dom):
                eid = t.nhan_vien_id.id
                p = perf[eid]
                p['tasks_total'] += 1
                if t.state == 'done':
                    p['tasks_done'] += 1
                if t.is_overdue:
                    p['tasks_overdue'] += 1
                p['progress_sum'] += float(t.progress or 0)

        if 'khach_hang.order' in self.env:
            ord_dom = [('salesperson_id', '!=', False), ('state', '!=', 'cancel')]
            if target_emp_ids is not None:
                ord_dom.append(('salesperson_id', 'in', list(target_emp_ids)))
            elif dept_emp_ids is not None:
                ord_dom.append(('salesperson_id', 'in', list(dept_emp_ids)))
            for o in self.env['khach_hang.order'].search(ord_dom):
                eid = o.salesperson_id.id
                p = perf[eid]
                p['orders_count'] += 1
                if o.state == 'done':
                    p['orders_done'] += 1
                p['sales_revenue'] += float(o.total_amount or 0.0)

        if target_emp_ids is not None:
            for eid in target_emp_ids:
                _ = perf[eid]

        if not perf:
            return {
                'status': 'ok',
                'metric': metric,
                'total_evaluated': 0,
                'ranking': [],
                'message': 'Chưa có dữ liệu công việc hoặc đơn hàng gắn với nhân viên trong phạm vi đã chọn.',
            }

        emp_recs = NV.browse(list(perf.keys())).exists()
        org_map = resolver._get_employee_org_map(emp_recs.ids)

        ranked = []
        for r in emp_recs:
            p = perf[r.id]
            org = org_map.get(r.id, {})
            avg_prog = round(p['progress_sum'] / p['tasks_total'], 1) if p['tasks_total'] else 0.0
            done_rate = round((p['tasks_done'] / p['tasks_total']) * 100.0, 1) if p['tasks_total'] else 0.0
            # Điểm tổng hợp minh bạch: 40đ/task hoàn thành + tiến độ TB * 0.2 - 15đ/task quá hạn + doanh thu (triệu VNĐ)
            combined_score = round(
                p['tasks_done'] * 40.0 + avg_prog * 0.2 - p['tasks_overdue'] * 15.0 + (p['sales_revenue'] / 1_000_000.0),
                1,
            )
            ranked.append({
                'id': r.id,
                'ma_dinh_danh': r.ma_dinh_danh or '',
                'ho_va_ten': r.ho_va_ten or '',
                'don_vi': org.get('don_vi', 'Chưa phân phòng'),
                'chuc_vu': org.get('chuc_vu', 'Chưa rõ'),
                'tasks_total': p['tasks_total'],
                'tasks_done': p['tasks_done'],
                'tasks_overdue': p['tasks_overdue'],
                'avg_progress': avg_prog,
                'done_rate': done_rate,
                'orders_count': p['orders_count'],
                'sales_revenue': p['sales_revenue'],
                'combined_score': combined_score,
            })

        if metric == 'tasks_done':
            ranked.sort(key=lambda x: (-x['tasks_done'], x['tasks_overdue'], -x['avg_progress'], -x['tasks_total']))
            chart_title = 'Top Nhân viên theo Số công việc hoàn thành'
            chart_vals = [x['tasks_done'] for x in ranked[:limit]]
        elif metric == 'sales_revenue':
            ranked.sort(key=lambda x: (-x['sales_revenue'], -x['orders_count'], -x['tasks_done']))
            chart_title = 'Top Nhân viên theo Doanh số bán hàng (Triệu VNĐ)'
            chart_vals = [round(x['sales_revenue'] / 1e6, 2) for x in ranked[:limit]]
        else:
            ranked.sort(key=lambda x: (-x['combined_score'], -x['tasks_done'], -x['sales_revenue']))
            chart_title = 'Xếp hạng Hiệu suất Tổng hợp Nhân viên (Task KPI + Doanh số)'
            chart_vals = [x['combined_score'] for x in ranked[:limit]]

        top_list = ranked[:limit]
        if top_list:
            side_effects['chart'] = {
                'type': 'bar',
                'title': chart_title,
                'labels': [f"{x['ho_va_ten']} ({x['ma_dinh_danh'][-4:]})" for x in top_list],
                'values': chart_vals,
            }
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Xep_hang_hieu_suat_nhan_vien',
                ['CCCD', 'Họ và tên', 'Phòng ban', 'Chức vụ', 'Tổng Task', 'Task xong', 'Quá hạn', 'Tiến độ TB (%)', 'Số đơn', 'Doanh số (VNĐ)', 'Điểm tổng hợp'],
                [[
                    x['ma_dinh_danh'], x['ho_va_ten'], x['don_vi'], x['chuc_vu'],
                    x['tasks_total'], x['tasks_done'], x['tasks_overdue'], x['avg_progress'],
                    x['orders_count'], x['sales_revenue'], x['combined_score'],
                ] for x in ranked[:self.env['ai.security.guard'].get_export_limit()]],
            )

        return {
            'status': 'ok',
            'metric': metric,
            'department_filter': don_vi_text or 'Toàn công ty',
            'total_evaluated': len(ranked),
            'ranking': top_list,
        }

    # ── 3. Khách hàng & Lead (CRM) ─────────────────────────────────────────

    def _tool_query_customers(self, args, side_effects):
        if 'khach_hang.customer' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        guard = self.env['ai.security.guard']
        resolver = self.env['ai.entity.resolver']
        Cust = self.env['khach_hang.customer']
        Order = self.env['khach_hang.order']
        Invoice = self.env['khach_hang.invoice']

        kw = (args.get('keyword') or '').strip()
        include_leads = bool(args.get('include_leads', True))
        top_spenders = bool(args.get('top_spenders', False))
        limit = min(int(args.get('limit') or 15), 30)

        # Kiểm tra mơ hồ nếu tìm theo từ khóa cụ thể
        disambig = None
        if kw:
            res = resolver.resolve_entity(kw, entity_hint=None)
            if res.get('ambiguous'):
                disambig = {
                    'ambiguous': True,
                    'reasons': res.get('reasons'),
                    'counts': res.get('counts'),
                    'clarification_note': res.get('summary_text'),
                }

        all_custs = Cust.search([])
        if kw:
            all_custs = all_custs.filtered(
                lambda c: match_phrase_tokens(c.name, kw) > 0
                or (c.email and c.email.lower() == kw.lower())
                or (c.phone and c.phone == kw)
                or (c.username and c.username.lower() == kw.lower())
            )

        # Tính tổng chi tiêu & công nợ chưa thu theo từng khách hàng
        spend_map = defaultdict(float)
        unpaid_map = defaultdict(float)
        if all_custs:
            for o in Order.search([('customer_id', 'in', all_custs.ids), ('state', '!=', 'cancel')]):
                spend_map[o.customer_id.id] += float(o.total_amount or 0.0)
            for inv in Invoice.search([('customer_id', 'in', all_custs.ids), ('state', 'in', ('unpaid', 'overdue'))]):
                unpaid_map[inv.customer_id.id] += float(inv.amount_total or 0.0)

        rows = []
        for c in all_custs:
            rows.append(guard.redact_record_dict({
                'id': c.id,
                'name': c.name or '',
                'email': c.email or '',
                'phone': c.phone or '',
                'address': c.address or '',
                'nhan_vien_phu_trach': c.nhan_vien_phu_trach_id.ho_va_ten if c.nhan_vien_phu_trach_id else 'Chưa gán',
                'order_count': c.order_count or 0,
                'total_spent': spend_map[c.id],
                'unpaid_debt': unpaid_map[c.id],
                'churn_risk': c.churn_risk_label or 'low',
                'churn_score': c.churn_risk_score or 0.0,
            }))

        if top_spenders:
            rows.sort(key=lambda r: (-r['total_spent'], -r['order_count']))

        leads = []
        total_leads = 0
        if include_leads and 'khach_hang.potential_customer' in self.env:
            all_leads = self.env['khach_hang.potential_customer'].search([])
            if kw:
                all_leads = all_leads.filtered(lambda l: match_phrase_tokens(l.name, kw) > 0)
            total_leads = len(all_leads)
            for l in all_leads[:limit]:
                leads.append(guard.redact_record_dict({
                    'id': l.id,
                    'name': l.name or '',
                    'contact_info': l.contact_info or '',
                    'source': l.source or '',
                    'interest_level': l.interest_level or '',
                }))

        if rows:
            if top_spenders:
                side_effects['chart'] = {
                    'type': 'bar',
                    'title': 'Top Khách hàng theo Tổng giá trị đơn hàng (Triệu VNĐ)',
                    'labels': [r['name'][:26] for r in rows[:8]],
                    'values': [round(r['total_spent'] / 1e6, 2) for r in rows[:8]],
                }
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Danh_sach_khach_hang',
                ['Tên khách hàng', 'Email', 'SĐT', 'NV phụ trách', 'Số đơn', 'Tổng chi tiêu (VNĐ)', 'Công nợ (VNĐ)', 'Churn Risk'],
                [[
                    r['name'], r['email'], r['phone'], r['nhan_vien_phu_trach'],
                    r['order_count'], r['total_spent'], r['unpaid_debt'], r['churn_risk'],
                ] for r in rows[:guard.get_export_limit()]],
            )

        out = {
            'total_customers': len(rows),
            'customers': rows[:limit],
            'total_leads': total_leads,
            'leads': leads,
        }
        if disambig:
            out['disambiguation'] = disambig
        return out

    # ── 4. Sản phẩm & Tồn kho ──────────────────────────────────────────────

    def _tool_query_products_and_inventory(self, args, side_effects):
        if 'khach_hang.product' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        Prod = self.env['khach_hang.product']
        domain = []
        if args.get('low_stock_only'):
            domain.append(('is_low_stock', '=', True))
        if args.get('max_price') is not None:
            domain.append(('price', '<=', float(args['max_price'])))
        prods = Prod.search(domain, order='price asc')

        cat_kw = (args.get('category') or '').strip()
        if cat_kw:
            prods = prods.filtered(lambda p: p.category_id and match_phrase_tokens(p.category_id.name, cat_kw) > 0)

        kw = (args.get('keyword') or '').strip()
        if kw:
            prods = prods.filtered(
                lambda p: match_phrase_tokens(p.name, kw) > 0
                or match_phrase_tokens(p.category_id.name if p.category_id else '', kw) > 0
                or match_phrase_tokens(p.description or '', kw) > 0
            )

        limit = min(int(args.get('limit') or 20), 50)
        items = [{
            'id': p.id,
            'name': p.name,
            'category': p.category_id.name if p.category_id else 'Khác',
            'price': p.price or 0.0,
            'stock_quantity': p.stock_quantity or 0,
            'stock_alert_threshold': p.stock_alert_threshold or 0,
            'is_low_stock': bool(p.is_low_stock),
            'ai_days_until_stockout': getattr(p, 'ai_days_until_stockout', 999),
            'ai_suggested_restock_qty': getattr(p, 'ai_suggested_restock_qty', 0),
            'description': (p.description or '')[:160],
        } for p in prods[:limit]]

        if prods:
            max_exp = self.env['ai.security.guard'].get_export_limit()
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Danh_muc_san_pham_ton_kho',
                ['Sản phẩm', 'Danh mục', 'Giá bán (VNĐ)', 'Tồn kho', 'Ngưỡng cảnh báo', 'Dự kiến hết (ngày)', 'Đề xuất nhập (AI)', 'Cảnh báo thấp'],
                [[
                    p.name, p.category_id.name if p.category_id else 'Khác',
                    p.price or 0.0, p.stock_quantity or 0, p.stock_alert_threshold or 0,
                    getattr(p, 'ai_days_until_stockout', 999), getattr(p, 'ai_suggested_restock_qty', 0),
                    'Có' if p.is_low_stock else 'Không',
                ] for p in prods[:max_exp]],
            )
        return {
            'total_products': len(prods),
            'low_stock_count': len(prods.filtered(lambda p: p.is_low_stock)),
            'products': items,
        }

    # ── 5. Văn bản (QLVB) ──────────────────────────────────────────────────

    def _tool_query_documents(self, args, side_effects):
        guard = self.env['ai.security.guard']
        resolver = self.env['ai.entity.resolver']
        doc_type = args.get('doc_type') or 'all'
        kw = (args.get('keyword') or '').strip()
        handler_kw = (args.get('handler_keyword') or '').strip()
        status_filter = (args.get('trang_thai') or '').strip()

        handler_ids = None
        if handler_kw:
            res = resolver.resolve_entity(handler_kw, entity_hint='employee')
            if res['status'] == 'ambiguous':
                return {
                    'status': 'ambiguous',
                    'ambiguous': True,
                    'must_clarify': True,
                    'clarification_markdown': res['summary_text'],
                }
            if res['status'] == 'not_found':
                return {'total': 0, 'sample': [], 'message': res['summary_text']}
            handler_ids = [res['resolved_record']['id']]

        models_to_scan = ['van_ban_den', 'van_ban_di'] if doc_type == 'all' else [doc_type]
        all_rows = []
        for mname in models_to_scan:
            if mname not in self.env:
                continue
            Model = self.env[mname]
            dom = []
            if handler_ids is not None:
                dom.append(('nguoi_xu_ly_id', 'in', handler_ids))
            if status_filter:
                dom.append(('trang_thai', '=', status_filter))
            recs = Model.search(dom)
            for r in recs:
                partner_txt = (r.noi_gui_den if mname == 'van_ban_den' else r.noi_nhan) or ''
                if kw:
                    hit = (
                        match_phrase_tokens(r.ten_van_ban, kw) > 0
                        or match_phrase_tokens(r.so_hieu_van_ban, kw) > 0
                        or match_phrase_tokens(partner_txt, kw) > 0
                        or match_phrase_tokens(r.trich_yeu or '', kw) > 0
                        or kw.lower() in (r.so_hieu_van_ban or '').lower()
                    )
                    if not hit:
                        continue
                dt = r.ngay_den if mname == 'van_ban_den' else r.ngay_ban_hanh
                all_rows.append({
                    'loai': 'Văn bản đến' if mname == 'van_ban_den' else 'Văn bản đi',
                    'so_van_ban': r.so_van_ban_den if mname == 'van_ban_den' else r.so_van_ban_di,
                    'ten_van_ban': r.ten_van_ban,
                    'so_hieu_van_ban': r.so_hieu_van_ban,
                    'doi_tac': partner_txt,
                    'ngay': dt.strftime('%d/%m/%Y') if dt else '',
                    'loai_van_ban': r.loai_van_ban_id.ten_loai_van_ban if r.loai_van_ban_id else '',
                    'nguoi_xu_ly': r.nguoi_xu_ly_id.ho_va_ten if r.nguoi_xu_ly_id else '',
                    'trang_thai': r.trang_thai or '',
                })

        total = len(all_rows)
        limit = min(int(args.get('limit') or 15), 30)
        if total > 0:
            max_exp = guard.get_export_limit()
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                f'Danh_sach_{doc_type}',
                ['Phân loại', 'Số VB', 'Số hiệu', 'Tên văn bản', 'Ngày', 'Nơi gửi / nhận', 'Người xử lý', 'Trạng thái'],
                [[r['loai'], r['so_van_ban'], r['so_hieu_van_ban'], r['ten_van_ban'], r['ngay'], r['doi_tac'], r['nguoi_xu_ly'], r['trang_thai']] for r in all_rows[:max_exp]],
            )
        return {'total': total, 'sample': all_rows[:limit]}

    def _tool_get_document_stats(self, side_effects):
        cnt_den = self.env['van_ban_den'].search_count([]) if 'van_ban_den' in self.env else 0
        cnt_di = self.env['van_ban_di'].search_count([]) if 'van_ban_di' in self.env else 0
        cnt_loai = self.env['loai_van_ban'].search_count([]) if 'loai_van_ban' in self.env else 0
        side_effects['chart'] = {
            'type': 'bar', 'title': 'Thống kê Quản lý văn bản',
            'labels': ['Văn bản đến', 'Văn bản đi', 'Loại văn bản'], 'values': [cnt_den, cnt_di, cnt_loai],
        }
        return {'van_ban_den': cnt_den, 'van_ban_di': cnt_di, 'loai_van_ban': cnt_loai}

    # ── 6. Đơn hàng, Doanh thu & Công nợ ──────────────────────────────────

    def _tool_query_orders_and_revenue(self, args, side_effects):
        if 'khach_hang.order' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        resolver = self.env['ai.entity.resolver']
        Order = self.env['khach_hang.order']
        Invoice = self.env['khach_hang.invoice']

        domain = []
        if args.get('state'):
            domain.append(('state', '=', args['state']))
        if args.get('order_code'):
            domain.append(('name', 'ilike', args['order_code']))

        cust_kw = (args.get('customer_keyword') or '').strip()
        if cust_kw:
            res = resolver.resolve_entity(cust_kw, entity_hint='customer')
            if res['status'] == 'ambiguous':
                return {
                    'status': 'ambiguous',
                    'ambiguous': True,
                    'must_clarify': True,
                    'clarification_markdown': res['summary_text'],
                }
            if res['status'] == 'not_found' or res.get('resolved_type') != 'customers':
                return {'total_orders': 0, 'total_revenue': 0.0, 'message': f'Không tìm thấy khách hàng "{cust_kw}".'}
            domain.append(('customer_id', '=', res['resolved_record']['id']))

        sp_kw = (args.get('salesperson_keyword') or '').strip()
        if sp_kw:
            res = resolver.resolve_entity(sp_kw, entity_hint='employee')
            if res['status'] == 'ambiguous':
                return {
                    'status': 'ambiguous',
                    'ambiguous': True,
                    'must_clarify': True,
                    'clarification_markdown': res['summary_text'],
                }
            if res['status'] == 'not_found' or res.get('resolved_type') != 'employees':
                return {'total_orders': 0, 'total_revenue': 0.0, 'message': f'Không tìm thấy nhân viên "{sp_kw}".'}
            domain.append(('salesperson_id', '=', res['resolved_record']['id']))

        orders = Order.search(domain)
        state_labels = {'draft': 'Nháp', 'confirmed': 'Đã xác nhận', 'shipping': 'Đang giao', 'done': 'Hoàn thành', 'cancel': 'Đã hủy'}
        by_state = {v: 0 for v in state_labels.values()}
        by_salesperson = defaultdict(lambda: {'salesperson': '', 'orders': 0, 'revenue': 0.0, 'cccd': ''})
        by_customer = defaultdict(lambda: {'customer': '', 'orders': 0, 'revenue': 0.0})
        total_rev = 0.0
        export_rows = []
        order_samples = []
        limit = min(int(args.get('limit') or 10), 30)

        for o in orders:
            lbl = state_labels.get(o.state, o.state)
            by_state[lbl] = by_state.get(lbl, 0) + 1
            amt = float(o.total_amount or 0.0)
            if o.state != 'cancel':
                total_rev += amt
                if o.salesperson_id:
                    sp = by_salesperson[o.salesperson_id.id]
                    sp['salesperson'] = o.salesperson_id.ho_va_ten or ''
                    sp['orders'] += 1
                    sp['revenue'] += amt
                    sp['cccd'] = o.salesperson_id.ma_dinh_danh or ''
                if o.customer_id:
                    cs = by_customer[o.customer_id.id]
                    cs['customer'] = o.customer_id.name or ''
                    cs['orders'] += 1
                    cs['revenue'] += amt
            dt_str = o.date_order.strftime('%d/%m/%Y') if o.date_order else ''
            if len(order_samples) < limit:
                order_samples.append({
                    'name': o.name,
                    'date': dt_str,
                    'customer': o.customer_id.name or '',
                    'salesperson': o.salesperson_id.ho_va_ten if o.salesperson_id else 'Chưa gán',
                    'amount': amt,
                    'state': lbl,
                })
            export_rows.append([o.name, dt_str, o.customer_id.name or '', o.salesperson_id.ho_va_ten or '', amt, lbl])

        inv_dom = [('order_id', 'in', orders.ids)] if (cust_kw or sp_kw or args.get('order_code') or args.get('state')) else []
        paid_amt = sum(Invoice.search(inv_dom + [('state', '=', 'paid')]).mapped('amount_total'))
        unpaid_amt = sum(Invoice.search(inv_dom + [('state', 'in', ('unpaid', 'overdue'))]).mapped('amount_total'))
        overdue_inv_cnt = Invoice.search_count(inv_dom + [('state', '=', 'overdue')])

        top_sp = sorted(
            [{'salesperson': v['salesperson'], 'cccd': v['cccd'], 'orders': v['orders'], 'revenue': v['revenue']} for v in by_salesperson.values()],
            key=lambda x: -x['revenue'],
        )[:8]
        top_cust = sorted(
            [{'customer': v['customer'], 'orders': v['orders'], 'revenue': v['revenue']} for v in by_customer.values()],
            key=lambda x: -x['revenue'],
        )[:8]

        side_effects['chart'] = {
            'type': 'bar',
            'title': 'Số lượng đơn hàng theo trạng thái',
            'labels': list(by_state.keys()),
            'values': list(by_state.values()),
        }
        if export_rows:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Bao_cao_don_hang', ['Mã đơn', 'Ngày đặt', 'Khách hàng', 'Nhân viên phụ trách', 'Tổng tiền', 'Trạng thái'],
                export_rows[:self.env['ai.security.guard'].get_export_limit()],
            )
        return {
            'total_orders': len(orders),
            'total_revenue': total_rev,
            'invoice_paid': paid_amt,
            'invoice_unpaid': unpaid_amt,
            'overdue_invoices_count': overdue_inv_cnt,
            'by_state': by_state,
            'by_salesperson': top_sp,
            'by_customer': top_cust,
            'orders': order_samples,
        }

    def _tool_get_low_stock_alerts(self, side_effects):
        if 'khach_hang.product' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        prods = self.env['khach_hang.product'].search([('is_low_stock', '=', True)])
        items = [{
            'name': p.name,
            'category': p.category_id.name if p.category_id else '',
            'stock': p.stock_quantity,
            'threshold': p.stock_alert_threshold,
            'price': p.price,
        } for p in prods]
        if items:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Canh_bao_ton_kho_thap', ['Sản phẩm', 'Danh mục', 'Tồn kho', 'Ngưỡng cảnh báo', 'Giá bán'],
                [[i['name'], i['category'], i['stock'], i['threshold'], i['price']] for i in items],
            )
        return {'low_stock_count': len(items), 'products': items[:20]}

    def _tool_get_churn_insights(self, side_effects):
        if 'khach_hang.customer' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        guard = self.env['ai.security.guard']
        Cust = self.env['khach_hang.customer']
        high_risk = Cust.search([('churn_risk_label', 'in', ('high', 'medium'))], order='churn_risk_score desc', limit=15)
        fb = self.env['khach_hang.feedback'].search([], order='id desc', limit=10)
        neg_cnt = self.env['khach_hang.feedback'].search_count([('sentiment', '=', 'negative')])
        return {
            'total_customers': Cust.search_count([]),
            'at_risk_count': len(high_risk),
            'negative_feedback_count': neg_cnt,
            'at_risk_customers': [
                guard.redact_record_dict({
                    'name': c.name,
                    'phone': c.phone or '',
                    'email': c.email or '',
                    'risk': c.churn_risk_label,
                    'score': c.churn_risk_score,
                    'reason': c.churn_reason or '',
                })
                for c in high_risk
            ],
            'recent_feedbacks': [
                {
                    'customer': f.customer_id.name,
                    'sentiment': f.sentiment or 'neutral',
                    'sentiment_score': f.sentiment_score or 0.0,
                    'question': (f.question or '')[:120],
                }
                for f in fb
            ],
        }

    def _tool_prepare_ocr_record(self, args, side_effects):
        rec_type = args.get('record_type')
        data = args.get('data') or {}
        side_effects['ocr_record'] = {'record_type': rec_type, 'data': data}
        return {'status': 'ready_for_preview', 'record_type': rec_type, 'data': data}

    # ── 7. Công việc & KPI ──────────────────────────────────────────────────

    def _tool_query_tasks_and_kpi(self, args, side_effects):
        if 'task.management.task' not in self.env:
            return {'error': 'Module task_management chưa cài.'}
        resolver = self.env['ai.entity.resolver']
        Task = self.env['task.management.task']
        domain = []

        emp_kw = (args.get('employee_keyword') or '').strip()
        if emp_kw:
            res = resolver.resolve_entity(emp_kw, entity_hint='employee')
            if res['status'] == 'ambiguous':
                return {
                    'status': 'ambiguous',
                    'ambiguous': True,
                    'must_clarify': True,
                    'clarification_markdown': res['summary_text'],
                }
            if res['status'] == 'not_found' or res.get('resolved_type') != 'employees':
                return {'total_tasks': 0, 'overdue_tasks': 0, 'by_state': {}, 'message': f'Không tìm thấy nhân viên "{emp_kw}".'}
            domain.append(('nhan_vien_id', '=', res['resolved_record']['id']))

        don_vi_text = (args.get('don_vi') or '').strip()
        if don_vi_text:
            dept_ids = self._find_department_ids_by_text(don_vi_text)
            if not dept_ids:
                return {'total_tasks': 0, 'overdue_tasks': 0, 'by_state': {}, 'message': f'Không tìm thấy phòng ban "{don_vi_text}".'}
            domain.append(('nhan_vien_id', 'in', list(self._get_employee_ids_in_departments(dept_ids))))

        if args.get('state'):
            domain.append(('state', '=', args['state']))
        if args.get('overdue_only'):
            domain.append(('is_overdue', '=', True))

        tasks = Task.search(domain)
        labels = {'todo': 'Cần làm', 'in_progress': 'Đang làm', 'done': 'Hoàn thành', 'cancel': 'Đã hủy'}
        by_state = {v: 0 for v in labels.values()}
        overdue = 0
        overdue_list = []
        emp_agg = defaultdict(lambda: {'total': 0, 'done': 0, 'overdue': 0, 'progress_sum': 0.0, 'rec': None})
        export_rows = []

        for t in tasks:
            lbl = labels.get(t.state, t.state)
            by_state[lbl] = by_state.get(lbl, 0) + 1
            if t.is_overdue:
                overdue += 1
                if len(overdue_list) < 10:
                    overdue_list.append({
                        'name': t.name,
                        'assignee': t.nhan_vien_id.ho_va_ten if t.nhan_vien_id else 'Chưa giao',
                        'deadline': t.deadline.strftime('%d/%m/%Y') if t.deadline else '',
                        'progress': int(t.progress or 0),
                    })
            if t.nhan_vien_id:
                ea = emp_agg[t.nhan_vien_id.id]
                ea['rec'] = t.nhan_vien_id
                ea['total'] += 1
                if t.state == 'done':
                    ea['done'] += 1
                if t.is_overdue:
                    ea['overdue'] += 1
                ea['progress_sum'] += float(t.progress or 0)
            risk_map = {'high': 'Nguy cơ trễ cao', 'medium': 'Cần lưu ý', 'low': 'An toàn'}
            export_rows.append([
                t.name, t.nhan_vien_id.ho_va_ten or 'Chưa giao',
                t.partner_id.name or '', t.deadline.strftime('%d/%m/%Y') if t.deadline else '',
                f'{t.progress}%', 'Quá hạn' if t.is_overdue else lbl,
                risk_map.get(getattr(t, 'delay_risk_label', 'low'), 'An toàn'),
            ])

        org_map = resolver._get_employee_org_map(list(emp_agg.keys()))
        by_employee = []
        for eid, ea in emp_agg.items():
            rec = ea['rec']
            org = org_map.get(eid, {})
            by_employee.append({
                'ho_va_ten': rec.ho_va_ten,
                'ma_dinh_danh': rec.ma_dinh_danh or '',
                'don_vi': org.get('don_vi', 'Chưa phân phòng'),
                'total': ea['total'],
                'done': ea['done'],
                'overdue': ea['overdue'],
                'avg_progress': round(ea['progress_sum'] / ea['total'], 1) if ea['total'] else 0.0,
            })
        by_employee.sort(key=lambda x: (-x['done'], x['overdue'], -x['avg_progress']))

        side_effects['chart'] = {
            'type': 'pie',
            'title': 'Phân bố trạng thái Công việc (Task)',
            'labels': list(by_state.keys()),
            'values': list(by_state.values()),
        }
        if export_rows:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Bao_cao_cong_viec_KPI',
                ['Tên công việc', 'Nhân viên', 'Khách hàng', 'Deadline', 'Tiến độ', 'Trạng thái', 'Dự báo trễ (AI)'],
                export_rows[:self.env['ai.security.guard'].get_export_limit()],
            )
        return {
            'total_tasks': len(tasks),
            'overdue_tasks': overdue,
            'by_state': by_state,
            'by_employee': by_employee[:12],
            'overdue_list': overdue_list,
        }

    # ── 8. Kho tri thức RAG (Knowledge Base) ──────────────────────────────

    def _tool_search_knowledge_base(self, args):
        if 'chatbot.knowledge.base' not in self.env:
            return {'error': 'Module chatbot_support chưa cài.'}
        query = (args.get('query') or '').strip()
        limit = min(int(args.get('limit') or 3), 5)
        KB = self.env['chatbot.knowledge.base'].sudo()
        if hasattr(KB, 'hybrid_search'):
            hits = KB.hybrid_search(query, top_k=limit)
            return {
                'total_matches': len(hits),
                'documents': [{
                    'id': h['doc'].id,
                    'name': h['doc'].name,
                    'category': h['doc'].category,
                    'score': round(h['score'], 3),
                    'method': h['method'],
                    'content': (h['doc'].content_plain or '').strip()[:700],
                } for h in hits],
            }
        # Fallback cơ bản nếu chatbot_support chưa nâng cấp
        docs = KB.search([('active', '=', True)])
        scored = []
        for d in docs:
            sc = max(match_phrase_tokens(d.name, query), match_phrase_tokens(d.keywords, query), match_phrase_tokens(d.content_plain, query))
            if sc > 0:
                scored.append((sc, d))
        scored.sort(key=lambda x: -x[0])
        return {
            'total_matches': len(scored),
            'documents': [{
                'id': d.id, 'name': d.name, 'category': d.category,
                'content': (d.content_plain or '').strip()[:700],
            } for _, d in scored[:limit]],
        }

    # ── 9. Unified Marketing Hub ───────────────────────────────────────────

    def _tool_query_marketing_campaigns(self, args, side_effects):
        if 'mkt.campaign' not in self.env:
            return {'error': 'Module unified_marketing_hub chưa cài.'}
        Camp = self.env['mkt.campaign']
        dom = []
        if args.get('state'):
            dom.append(('state', '=', args['state']))
        if args.get('code'):
            dom.append(('code', 'ilike', args['code']))
        camps = Camp.search(dom)
        rows = []
        labels, revenues = [], []
        total_budget = total_cost = total_rev = 0.0
        for c in camps:
            total_budget += c.budget or 0.0
            total_cost += c.actual_cost or 0.0
            total_rev += c.attributed_revenue or 0.0
            labels.append(c.code or c.name[:16])
            revenues.append(round((c.attributed_revenue or 0.0) / 1e6, 2))
            rows.append([
                c.code, c.name, c.state, c.audience_count, c.sent_count,
                f'{c.open_rate:.1f}%', f'{c.click_rate:.1f}%', c.lead_count,
                c.attributed_revenue, f'{c.roi_pct:.1f}%',
            ])
        if labels:
            side_effects['chart'] = {
                'type': 'bar',
                'title': 'Doanh thu quy kết theo Chiến dịch Marketing (Triệu VNĐ)',
                'labels': labels[:10],
                'values': revenues[:10],
            }
        if rows:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Bao_cao_chien_dich_Marketing',
                ['Mã CD', 'Tên chiến dịch', 'Trạng thái', 'Đối tượng', 'Đã gửi', 'Mở (%)', 'Click (%)', 'Lead', 'Doanh thu quy kết', 'ROI (%)'],
                rows[:self.env['ai.security.guard'].get_export_limit()],
            )
        return {
            'total_campaigns': len(camps),
            'running_campaigns': len(camps.filtered(lambda c: c.state == 'running')),
            'pending_approval': len(camps.filtered(lambda c: c.state == 'pending_approval')),
            'total_budget': total_budget,
            'total_actual_cost': total_cost,
            'total_attributed_revenue': total_rev,
            'campaigns': [
                {'code': c.code, 'name': c.name, 'state': c.state, 'revenue': c.attributed_revenue, 'roi_pct': c.roi_pct, 'leads': c.lead_count}
                for c in camps[:10]
            ],
        }

    def _tool_get_marketing_funnel(self, side_effects):
        if 'mkt.campaign' not in self.env:
            return {'error': 'Module unified_marketing_hub chưa cài.'}
        Camp = self.env['mkt.campaign'].search([])
        Dispatch = self.env['mkt.dispatch.queue']
        Event = self.env['mkt.tracking.event']
        audience = sum(Camp.mapped('audience_count'))
        delivered = Dispatch.search_count([('state', 'in', ('delivered', 'opened', 'clicked', 'replied'))])
        engaged = Event.search_count([('event_type', 'in', ('open', 'click', 'reply', 'share')), ('is_suspected_bot', '=', False)])
        leads = self.env['khach_hang.potential_customer'].search_count([('mkt_campaign_id', '!=', False)])
        converts = Event.search_count([('event_type', '=', 'convert')])
        side_effects['chart'] = {
            'type': 'bar',
            'title': 'Phễu chuyển đổi 5 tầng Unified Marketing Hub',
            'labels': ['Đối tượng', 'Đã nhận', 'Tương tác thật', 'Lead CRM', 'Chuyển đổi Đơn'],
            'values': [audience, delivered, engaged, leads, converts],
        }
        return {
            'audience': audience,
            'delivered': delivered,
            'engaged': engaged,
            'leads': leads,
            'conversions': converts,
            'total_attributed_revenue': sum(Camp.mapped('attributed_revenue')),
        }

    def _tool_get_marketing_compliance_dlq(self, side_effects):
        if 'mkt.dlq' not in self.env:
            return {'error': 'Module unified_marketing_hub chưa cài.'}
        dlq_open = self.env['mkt.dlq'].search_count([('state', '=', 'open')])
        sup_active = self.env['mkt.suppression'].search_count([('active', '=', True)])
        dnc_cnt = self.env['mkt.suppression'].search_count([('active', '=', True), ('is_dnc', '=', True)])
        consent_granted = self.env['mkt.consent.log'].search_count([('action', '=', 'granted')])
        bot_filtered = self.env['mkt.tracking.event'].search_count([('is_suspected_bot', '=', True)])
        skipped = self.env['mkt.dispatch.queue'].search_count([('state', '=', 'skipped_compliance')])
        side_effects['chart'] = {
            'type': 'bar',
            'title': 'Giám sát Pháp lý VN, Chống Bot & DLQ Marketing',
            'labels': ['Consent hợp lệ', 'Opt-out/Chặn', 'DNC', 'Bot lọc bỏ', 'Chặn Compliance', 'DLQ mở'],
            'values': [consent_granted, sup_active, dnc_cnt, bot_filtered, skipped, dlq_open],
        }
        return {
            'dlq_open': dlq_open,
            'suppressions_active': sup_active,
            'dnc_count': dnc_cnt,
            'consent_granted': consent_granted,
            'bot_clicks_filtered': bot_filtered,
            'skipped_compliance': skipped,
        }

    def _tool_get_marketing_growth_and_ads_ai(self, args, side_effects):
        if 'mkt.learning.log' not in self.env:
            return {'error': 'Module unified_marketing_hub chưa được nâng cấp.'}
        from datetime import datetime, timedelta
        window_days = max(1, min(365, int(args.get('window_days') or 30)))
        cids = self.env.companies.ids or [self.env.company.id]
        comp_dom = ['|', ('company_id', '=', False), ('company_id', 'in', cids)]
        cutoff = datetime.utcnow() - timedelta(days=window_days)

        TrafficDaily = self.env['mkt.traffic.daily'].sudo()
        Insight = self.env['mkt.ads.insight.daily'].sudo()
        CapiLog = self.env['mkt.meta.capi.log'].sudo()
        Rec = self.env['mkt.optimization.recommendation'].sudo()
        LearnLog = self.env['mkt.learning.log'].sudo()
        Dispatch = self.env['mkt.dispatch.queue'].sudo()
        Order = self.env['khach_hang.order'].sudo()

        td_rows = TrafficDaily.search(comp_dom + [('date', '>=', cutoff.date())])
        ins_rows = Insight.search(comp_dom + [('date', '>=', cutoff.date())])
        capi_rows = CapiLog.search(comp_dom + [('occurred_at', '>=', cutoff)])
        disp_c_dom = ['|', ('campaign_id', '=', False), '|', ('campaign_id.company_id', '=', False), ('campaign_id.company_id', 'in', cids)]
        disp_rows = Dispatch.search(disp_c_dom + [('create_date', '>=', cutoff)])
        from odoo.addons.unified_marketing_hub.services.tracker import compute_attributed_revenues, order_window_domain
        ord_dom = order_window_domain(cutoff)
        if 'company_id' in Order._fields:
            ord_dom += comp_dom
        ord_rows = Order.search(ord_dom)

        ads_spend = sum(ins_rows.mapped('spend'))
        disp_cost = sum(disp_rows.mapped('actual_cost'))
        total_rev = sum(ord_rows.mapped('total_amount'))
        total_spend = ads_spend + disp_cost
        blended_mer = round(total_rev / total_spend, 2) if total_spend > 0 else 0.0
        avg_emq = round(sum(capi_rows.mapped('emq_score')) / len(capi_rows), 1) if capi_rows else 0.0

        attr_map = compute_attributed_revenues(self.env, attribution_model='last_touch', order_since=cutoff)
        meta_cids = list(set(ins_rows.mapped('campaign_id').ids))
        meta_rev = sum(attr_map.get(cid, {}).get('revenue', 0.0) for cid in meta_cids)
        meta_roas = round(meta_rev / ads_spend, 2) if ads_spend > 0 else 0.0

        applied_cnt = Rec.search_count(comp_dom + [('state', '=', 'applied')])
        dismissed_cnt = Rec.search_count(comp_dom + [('state', '=', 'dismissed')])
        pending_recs = Rec.search(comp_dom + [('state', '=', 'pending')], order='id desc', limit=6)
        decided = applied_cnt + dismissed_cnt
        approval_rate = round((applied_cnt / decided) * 100.0, 1) if decided > 0 else 0.0

        pv = sum(td_rows.mapped('page_views'))
        p_view = sum(td_rows.mapped('product_views'))
        atc = sum(td_rows.mapped('add_to_carts'))
        leads = sum(td_rows.mapped('leads'))
        orders_cnt = sum(td_rows.mapped('orders'))
        side_effects['chart'] = {
            'type': 'bar',
            'title': f'Phễu Web Thực & Meta Ads ({window_days} ngày)',
            'labels': ['Page View', 'Xem SP', 'Thêm giỏ', 'Lead Form', 'Đơn hàng'],
            'values': [pv, p_view, atc, leads, orders_cnt],
        }
        if pending_recs:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'De_xuat_toi_uu_AI_Marketing',
                ['Chiến dịch', 'Loại đề xuất', 'Ưu tiên', 'Tiêu đề', 'Tác động kỳ vọng'],
                [[r.campaign_id.code or r.campaign_id.name, r.rec_type, r.priority, r.title, r.expected_impact or ''] for r in pending_recs],
            )
        return {
            'window_days': window_days,
            'web_funnel': {'page_views': pv, 'product_views': p_view, 'add_to_carts': atc, 'leads': leads, 'orders': orders_cnt},
            'meta_ads': {'spend': ads_spend, 'roas': meta_roas, 'capi_events': len(capi_rows), 'avg_emq': avg_emq},
            'ai_mops': {'blended_mer': blended_mer, 'total_revenue': total_rev, 'total_spend': total_spend, 'approval_rate': approval_rate, 'applied_count': applied_cnt, 'dismissed_count': dismissed_cnt},
            'pending_recommendations': [
                {'id': r.id, 'campaign': r.campaign_id.code or r.campaign_id.name, 'rec_type': r.rec_type, 'priority': r.priority, 'title': r.title}
                for r in pending_recs
            ],
            'latest_learnings': [
                {'campaign': l.campaign_id.code or l.campaign_id.name, 'bottleneck': l.bottleneck_code, 'roas': l.roas, 'blended_mer': l.blended_mer, 'learning_phase_ready': l.learning_phase_ready}
                for l in LearnLog.search(comp_dom, order='analyzed_at desc, id desc', limit=3)
            ],
        }

    def _tool_draft_marketing_campaign_from_brief(self, args, side_effects):
        if 'mkt.campaign' not in self.env:
            return {'error': 'Module unified_marketing_hub chưa cài.'}
        user = self.env.user
        if not (
            user.has_group('base.group_system')
            or user.has_group('unified_marketing_hub.group_marketing_manager')
            or user.has_group('unified_marketing_hub.group_marketing_user')
        ):
            return {'error': 'Bạn không có quyền tạo chiến dịch Marketing. Cần quyền Marketing User/Manager hoặc Admin.'}
        brief = (args.get('brief_text') or '').strip()
        if not brief:
            return {'error': 'Vui lòng cung cấp nội dung brief chiến dịch.'}
        try:
            camp = self.env['mkt.campaign'].create_from_ai_brief(
                brief_text=brief,
                goal=args.get('goal') or 'lead_gen',
                budget=float(args.get('budget') or 10_000_000.0),
                target_roas=float(args.get('target_roas') or 3.0),
            )
            from odoo.addons.unified_marketing_hub.services.ai_marketing import score_content_deliverability
            contents = []
            for ct in camp.content_ids:
                sc = score_content_deliverability(ct.channel_type, subject=ct.subject, body_html=ct.body_html, body_text=ct.body_text)
                contents.append({'name': ct.name, 'variant': ct.ab_variant, 'channel': ct.channel_type, 'score': sc['score'], 'grade': sc['grade']})
            return {
                'ok': True,
                'campaign_id': camp.id,
                'code': camp.code,
                'name': camp.name,
                'state': camp.state,
                'utm_campaign': camp.utm_campaign,
                'budget': camp.budget,
                'target_roas': camp.target_roas,
                'ai_brief_summary': camp.ai_brief_summary,
                'segments': camp.segment_ids.mapped('name'),
                'exclude_segments': camp.exclude_segment_ids.mapped('name'),
                'contents': contents,
            }
        except Exception as e:
            return {'error': str(e)}
