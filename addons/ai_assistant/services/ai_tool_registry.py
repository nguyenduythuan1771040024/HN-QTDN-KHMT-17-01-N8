import json
from odoo import models, api


class AiToolRegistry(models.AbstractModel):
    _name = 'ai.tool.registry'
    _description = 'Bộ công cụ truy vấn dữ liệu toàn diện ERP cho AI'

    @api.model
    def get_tool_definitions(self):
        return [
            {
                'type': 'function',
                'function': {
                    'name': 'query_employees',
                    'description': 'Tìm kiếm và lọc danh sách nhân viên trong QLNS (model nhan_vien). Tự động tạo file Excel/CSV.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'keyword': {'type': 'string'},
                            'que_quan': {'type': 'string'},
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
                    'description': 'Thống kê số lượng nhân viên theo quê quán hoặc nhóm tuổi kèm biểu đồ.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'group_by': {'type': 'string', 'enum': ['que_quan', 'nhom_tuoi']},
                        },
                        'required': ['group_by'],
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_documents',
                    'description': 'Tìm kiếm văn bản đến hoặc văn bản đi trong QLVB.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'doc_type': {'type': 'string', 'enum': ['van_ban_den', 'van_ban_di']},
                            'keyword': {'type': 'string'},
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
                    'description': 'Thống kê tổng số văn bản đến, văn bản đi và loại văn bản trong QLVB.',
                    'parameters': {'type': 'object', 'properties': {}},
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_orders_and_revenue',
                    'description': 'Thống kê đơn hàng, doanh thu, công nợ (hóa đơn đã thu / chưa thu) trong CRM, kèm biểu đồ và xuất Excel.',
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'state': {'type': 'string', 'description': 'Lọc theo trạng thái đơn: draft, confirmed, shipping, done, cancel'},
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
                    'description': 'Phân tích khách hàng có nguy cơ rời bỏ (Churn Risk) và phản hồi gần đây để gợi ý chăm sóc.',
                    'parameters': {'type': 'object', 'properties': {}},
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'query_tasks_and_kpi',
                    'description': 'Thống kê công việc (Task Management), công việc quá hạn và KPI nhân viên, kèm biểu đồ & xuất Excel.',
                    'parameters': {'type': 'object', 'properties': {}},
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
        ]

    @api.model
    def execute_tool(self, name, arguments, side_effects):
        guard = self.env['ai.security.guard']
        guard.log_event('tool', summary=f'Tool {name}: {json.dumps(arguments, ensure_ascii=False)[:200]}')
        handlers = {
            'query_employees': lambda: self._tool_query_employees(arguments, side_effects),
            'get_employee_stats': lambda: self._tool_get_employee_stats(arguments, side_effects),
            'query_documents': lambda: self._tool_query_documents(arguments, side_effects),
            'get_document_stats': lambda: self._tool_get_document_stats(side_effects),
            'query_orders_and_revenue': lambda: self._tool_query_orders_and_revenue(arguments, side_effects),
            'get_low_stock_alerts': lambda: self._tool_get_low_stock_alerts(side_effects),
            'get_churn_and_care_insights': lambda: self._tool_get_churn_insights(side_effects),
            'query_tasks_and_kpi': lambda: self._tool_query_tasks_and_kpi(side_effects),
            'prepare_ocr_record': lambda: self._tool_prepare_ocr_record(arguments, side_effects),
        }
        fn = handlers.get(name)
        return fn() if fn else {'error': f'Unknown tool: {name}'}

    def _tool_query_employees(self, args, side_effects):
        guard = self.env['ai.security.guard']
        NV = self.env['nhan_vien']
        domain = []
        if args.get('que_quan'):
            domain.append(('que_quan', 'ilike', args['que_quan']))
        if args.get('tuoi_min') is not None:
            domain.append(('tuoi', '>=', int(args['tuoi_min'])))
        if args.get('tuoi_max') is not None:
            domain.append(('tuoi', '<=', int(args['tuoi_max'])))
        kw = (args.get('keyword') or '').strip()
        if kw:
            domain = ['&'] * len(domain) + domain if domain else []
            domain += ['|', '|', '|',
                       ('ho_va_ten', 'ilike', kw),
                       ('ma_dinh_danh', 'ilike', kw),
                       ('email', 'ilike', kw),
                       ('so_dien_thoai', 'ilike', kw)]

        all_recs = NV.search(domain)
        total = len(all_recs)
        limit = min(int(args.get('limit') or 15), 30)
        sample = [guard.redact_record_dict({
            'ma_dinh_danh': r.ma_dinh_danh,
            'ho_va_ten': r.ho_va_ten,
            'ngay_sinh': r.ngay_sinh.strftime('%d/%m/%Y') if r.ngay_sinh else '',
            'tuoi': r.tuoi,
            'que_quan': r.que_quan or '',
            'email': r.email or '',
            'so_dien_thoai': r.so_dien_thoai or '',
        }) for r in all_recs[:limit]]

        if total > 0:
            max_exp = guard.get_export_limit()
            export_rows = []
            for r in all_recs[:max_exp]:
                rd = guard.redact_record_dict({
                    'ma_dinh_danh': r.ma_dinh_danh or '',
                    'ho_va_ten': r.ho_va_ten or '',
                    'ngay_sinh': r.ngay_sinh.strftime('%d/%m/%Y') if r.ngay_sinh else '',
                    'tuoi': r.tuoi or 0,
                    'que_quan': r.que_quan or '',
                    'email': r.email or '',
                    'so_dien_thoai': r.so_dien_thoai or '',
                })
                export_rows.append([
                    rd['ma_dinh_danh'], rd['ho_va_ten'], rd['ngay_sinh'],
                    rd['tuoi'], rd['que_quan'], rd['email'], rd['so_dien_thoai'],
                ])
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Danh_sach_nhan_vien',
                ['Mã định danh (CCCD)', 'Họ và tên', 'Ngày sinh', 'Tuổi', 'Quê quán', 'Email', 'Số điện thoại'],
                export_rows,
            )
        return {'total': total, 'sample': sample}

    def _tool_get_employee_stats(self, args, side_effects):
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

    def _tool_query_documents(self, args, side_effects):
        guard = self.env['ai.security.guard']
        doc_type = args.get('doc_type') or 'van_ban_den'
        if doc_type not in self.env:
            return {'error': f'Model {doc_type} không tồn tại.'}
        Model = self.env[doc_type]
        kw = (args.get('keyword') or '').strip()
        domain = []
        if kw:
            extra_field = 'noi_gui_den' if doc_type == 'van_ban_den' else 'noi_nhan'
            domain = ['|', '|', ('ten_van_ban', 'ilike', kw), ('so_hieu_van_ban', 'ilike', kw), (extra_field, 'ilike', kw)]
        recs = Model.search(domain)
        total = len(recs)
        limit = min(int(args.get('limit') or 15), 30)
        max_exp = guard.get_export_limit()
        sample, export_rows = [], []
        for idx, r in enumerate(recs):
            row = {
                'so_van_ban': r.so_van_ban_den if doc_type == 'van_ban_den' else r.so_van_ban_di,
                'ten_van_ban': r.ten_van_ban,
                'so_hieu_van_ban': r.so_hieu_van_ban,
                'doi_tac': (r.noi_gui_den if doc_type == 'van_ban_den' else r.noi_nhan) or '',
            }
            if len(sample) < limit: sample.append(row)
            if idx < max_exp: export_rows.append([row['so_van_ban'], row['ten_van_ban'], row['so_hieu_van_ban'], row['doi_tac']])
        if total > 0:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                f'Danh_sach_{doc_type}', ['Số văn bản', 'Tên văn bản', 'Số hiệu', 'Nơi gửi / nhận'], export_rows,
            )
        return {'total': total, 'sample': sample}

    def _tool_get_document_stats(self, side_effects):
        cnt_den = self.env['van_ban_den'].search_count([]) if 'van_ban_den' in self.env else 0
        cnt_di = self.env['van_ban_di'].search_count([]) if 'van_ban_di' in self.env else 0
        cnt_loai = self.env['loai_van_ban'].search_count([]) if 'loai_van_ban' in self.env else 0
        side_effects['chart'] = {
            'type': 'bar', 'title': 'Thống kê Quản lý văn bản',
            'labels': ['Văn bản đến', 'Văn bản đi', 'Loại văn bản'], 'values': [cnt_den, cnt_di, cnt_loai],
        }
        return {'van_ban_den': cnt_den, 'van_ban_di': cnt_di, 'loai_van_ban': cnt_loai}

    def _tool_query_orders_and_revenue(self, args, side_effects):
        if 'khach_hang.order' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        Order = self.env['khach_hang.order']
        Invoice = self.env['khach_hang.invoice']
        domain = [('state', '=', args['state'])] if args.get('state') else []
        orders = Order.search(domain)
        state_labels = {'draft': 'Nháp', 'confirmed': 'Đã xác nhận', 'shipping': 'Đang giao', 'done': 'Hoàn thành', 'cancel': 'Đã hủy'}
        by_state = {v: 0 for v in state_labels.values()}
        total_rev = 0.0
        export_rows = []
        for o in orders:
            lbl = state_labels.get(o.state, o.state)
            by_state[lbl] = by_state.get(lbl, 0) + 1
            if o.state != 'cancel':
                total_rev += o.total_amount or 0.0
            export_rows.append([o.name, o.customer_id.name or '', o.salesperson_id.ho_va_ten or '', o.total_amount or 0.0, lbl])

        paid_amt = sum(Invoice.search([('state', '=', 'paid')]).mapped('amount_total'))
        unpaid_amt = sum(Invoice.search([('state', 'in', ('unpaid', 'overdue'))]).mapped('amount_total'))

        side_effects['chart'] = {
            'type': 'bar',
            'title': 'Số lượng đơn hàng theo trạng thái',
            'labels': list(by_state.keys()),
            'values': list(by_state.values()),
        }
        if export_rows:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Bao_cao_don_hang', ['Mã đơn', 'Khách hàng', 'Nhân viên phụ trách', 'Tổng tiền', 'Trạng thái'], export_rows[:self.env['ai.security.guard'].get_export_limit()],
            )
        return {
            'total_orders': len(orders),
            'total_revenue': total_rev,
            'invoice_paid': paid_amt,
            'invoice_unpaid': unpaid_amt,
            'by_state': by_state,
        }

    def _tool_get_low_stock_alerts(self, side_effects):
        if 'khach_hang.product' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        prods = self.env['khach_hang.product'].search([('is_low_stock', '=', True)])
        items = [{'name': p.name, 'stock': p.stock_quantity, 'threshold': p.stock_alert_threshold, 'price': p.price} for p in prods]
        if items:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Canh_bao_ton_kho_thap', ['Sản phẩm', 'Tồn kho', 'Ngưỡng cảnh báo', 'Giá bán'],
                [[i['name'], i['stock'], i['threshold'], i['price']] for i in items],
            )
        return {'low_stock_count': len(items), 'products': items[:20]}

    def _tool_get_churn_insights(self, side_effects):
        if 'khach_hang.customer' not in self.env:
            return {'error': 'Module customer_management chưa cài.'}
        guard = self.env['ai.security.guard']
        Cust = self.env['khach_hang.customer']
        high_risk = Cust.search([('churn_risk_label', 'in', ('high', 'medium'))], limit=15)
        fb = self.env['khach_hang.feedback'].search([], order='id desc', limit=10)
        return {
            'total_customers': Cust.search_count([]),
            'at_risk_count': len(high_risk),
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

    def _tool_query_tasks_and_kpi(self, side_effects):
        if 'task.management.task' not in self.env:
            return {'error': 'Module task_management chưa cài.'}
        Task = self.env['task.management.task']
        tasks = Task.search([])
        labels = {'todo': 'Cần làm', 'in_progress': 'Đang làm', 'done': 'Hoàn thành', 'cancel': 'Đã hủy'}
        by_state = {v: 0 for v in labels.values()}
        overdue = 0
        export_rows = []
        for t in tasks:
            lbl = labels.get(t.state, t.state)
            by_state[lbl] = by_state.get(lbl, 0) + 1
            if t.is_overdue:
                overdue += 1
            export_rows.append([
                t.name, t.nhan_vien_id.ho_va_ten or 'Chưa giao',
                t.partner_id.name or '', t.deadline.strftime('%d/%m/%Y') if t.deadline else '',
                f'{t.progress}%', 'Quá hạn' if t.is_overdue else lbl,
            ])
        side_effects['chart'] = {
            'type': 'pie',
            'title': 'Phân bố trạng thái Công việc (Task)',
            'labels': list(by_state.keys()),
            'values': list(by_state.values()),
        }
        if export_rows:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                'Bao_cao_cong_viec_KPI',
                ['Tên công việc', 'Nhân viên', 'Khách hàng', 'Deadline', 'Tiến độ', 'Trạng thái'],
                export_rows[:self.env['ai.security.guard'].get_export_limit()],
            )
        return {'total_tasks': len(tasks), 'overdue_tasks': overdue, 'by_state': by_state}
