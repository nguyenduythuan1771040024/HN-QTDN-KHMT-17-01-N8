import json
from odoo import models, api


class AiToolRegistry(models.AbstractModel):
    _name = 'ai.tool.registry'
    _description = 'Bộ công cụ truy vấn dữ liệu Odoo cho AI'

    @api.model
    def get_tool_definitions(self):
        return [
            {
                'type': 'function',
                'function': {
                    'name': 'query_employees',
                    'description': (
                        'Tìm kiếm và lọc danh sách nhân viên trong QLNS (model nhan_vien). '
                        'Tự động tạo file Excel/CSV để người dùng tải về.'
                    ),
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'keyword': {'type': 'string', 'description': 'Từ khóa tìm theo tên, mã định danh, email, SĐT'},
                            'que_quan': {'type': 'string', 'description': 'Lọc theo quê quán (ví dụ: Hà Nội, Đà Nẵng)'},
                            'tuoi_min': {'type': 'integer', 'description': 'Tuổi tối thiểu'},
                            'tuoi_max': {'type': 'integer', 'description': 'Tuổi tối đa'},
                            'limit': {'type': 'integer', 'description': 'Số dòng mẫu trả về cho AI (mặc định 15)'},
                        },
                    },
                },
            },
            {
                'type': 'function',
                'function': {
                    'name': 'get_employee_stats',
                    'description': (
                        'Thống kê số lượng nhân viên theo quê quán hoặc nhóm tuổi, '
                        'đồng thời tạo dữ liệu biểu đồ trực quan.'
                    ),
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'group_by': {
                                'type': 'string',
                                'enum': ['que_quan', 'nhom_tuoi'],
                                'description': 'Tiêu chí thống kê: que_quan hoặc nhom_tuoi',
                            },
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
                            'doc_type': {
                                'type': 'string',
                                'enum': ['van_ban_den', 'van_ban_di'],
                                'description': 'Loại văn bản',
                            },
                            'keyword': {'type': 'string', 'description': 'Từ khóa số hiệu, tên văn bản, nơi gửi/nhận'},
                            'limit': {'type': 'integer', 'description': 'Số dòng mẫu (mặc định 15)'},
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
                    'name': 'prepare_ocr_record',
                    'description': (
                        'Chuẩn hóa dữ liệu bóc tách từ ảnh OCR (CCCD, CV, Công văn) thành thẻ xem trước '
                        'để người dùng bấm tạo mới Nhân viên hoặc Văn bản đến trong Odoo.'
                    ),
                    'parameters': {
                        'type': 'object',
                        'properties': {
                            'record_type': {
                                'type': 'string',
                                'enum': ['nhan_vien', 'van_ban_den'],
                                'description': 'Loại bản ghi muốn tạo',
                            },
                            'data': {
                                'type': 'object',
                                'description': (
                                    'Nếu nhan_vien: ma_dinh_danh, ho_ten_dem, ten, ngay_sinh (YYYY-MM-DD), que_quan, email, so_dien_thoai. '
                                    'Nếu van_ban_den: so_van_ban_den, ten_van_ban, so_hieu_van_ban, noi_gui_den.'
                                ),
                            },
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
        if name == 'query_employees':
            return self._tool_query_employees(arguments, side_effects)
        if name == 'get_employee_stats':
            return self._tool_get_employee_stats(arguments, side_effects)
        if name == 'query_documents':
            return self._tool_query_documents(arguments, side_effects)
        if name == 'get_document_stats':
            return self._tool_get_document_stats(side_effects)
        if name == 'prepare_ocr_record':
            return self._tool_prepare_ocr_record(arguments, side_effects)
        return {'error': f'Unknown tool: {name}'}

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
            'ngay_sinh': str(r.ngay_sinh) if r.ngay_sinh else '',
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
                    'ngay_sinh': str(r.ngay_sinh) if r.ngay_sinh else '',
                    'tuoi': r.tuoi or 0,
                    'que_quan': r.que_quan or '',
                    'email': r.email or '',
                    'so_dien_thoai': r.so_dien_thoai or '',
                })
                export_rows.append([
                    rd['ma_dinh_danh'], rd['ho_va_ten'], rd['ngay_sinh'],
                    rd['tuoi'], rd['que_quan'], rd['email'], rd['so_dien_thoai'],
                ])
            export_info = self.env['ai.export.cache'].create_export(
                'Danh_sach_nhan_vien',
                ['Mã định danh', 'Họ và tên', 'Ngày sinh', 'Tuổi', 'Quê quán', 'Email', 'Số điện thoại'],
                export_rows,
            )
            side_effects['export'] = export_info

        return {'total': total, 'sample': sample}

    def _tool_get_employee_stats(self, args, side_effects):
        NV = self.env['nhan_vien']
        group_by = args.get('group_by') or 'que_quan'
        all_recs = NV.search([])
        counts = {}
        if group_by == 'nhom_tuoi':
            buckets = ['18-25', '26-35', '36-45', '46-55', 'Trên 55']
            for b in buckets:
                counts[b] = 0
            for r in all_recs:
                t = r.tuoi or 0
                if t <= 25:
                    counts['18-25'] += 1
                elif t <= 35:
                    counts['26-35'] += 1
                elif t <= 45:
                    counts['36-45'] += 1
                elif t <= 55:
                    counts['46-55'] += 1
                else:
                    counts['Trên 55'] += 1
            labels = list(counts.keys())
            values = list(counts.values())
            title = 'Thống kê nhân viên theo nhóm tuổi'
            chart_type = 'pie'
        else:
            for r in all_recs:
                k = r.que_quan or 'Chưa rõ'
                counts[k] = counts.get(k, 0) + 1
            sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)
            labels = [k for k, _ in sorted_items]
            values = [v for _, v in sorted_items]
            title = 'Thống kê nhân viên theo quê quán'
            chart_type = 'bar'

        side_effects['chart'] = {
            'type': chart_type,
            'title': title,
            'labels': labels,
            'values': values,
        }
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
            domain = ['|', '|',
                      ('ten_van_ban', 'ilike', kw),
                      ('so_hieu_van_ban', 'ilike', kw),
                      (extra_field, 'ilike', kw)]
        recs = Model.search(domain)
        total = len(recs)
        limit = min(int(args.get('limit') or 15), 30)
        max_exp = guard.get_export_limit()
        sample = []
        export_rows = []
        for idx, r in enumerate(recs):
            row = {
                'so_van_ban': r.so_van_ban_den if doc_type == 'van_ban_den' else r.so_van_ban_di,
                'ten_van_ban': r.ten_van_ban,
                'so_hieu_van_ban': r.so_hieu_van_ban,
                'doi_tac': (r.noi_gui_den if doc_type == 'van_ban_den' else r.noi_nhan) or '',
            }
            if len(sample) < limit:
                sample.append(row)
            if idx < max_exp:
                export_rows.append([row['so_van_ban'], row['ten_van_ban'], row['so_hieu_van_ban'], row['doi_tac']])

        if total > 0:
            side_effects['export'] = self.env['ai.export.cache'].create_export(
                f'Danh_sach_{doc_type}',
                ['Số văn bản', 'Tên văn bản', 'Số hiệu', 'Nơi gửi / nhận'],
                export_rows,
            )
        return {'total': total, 'sample': sample}

    def _tool_get_document_stats(self, side_effects):
        cnt_den = self.env['van_ban_den'].search_count([]) if 'van_ban_den' in self.env else 0
        cnt_di = self.env['van_ban_di'].search_count([]) if 'van_ban_di' in self.env else 0
        cnt_loai = self.env['loai_van_ban'].search_count([]) if 'loai_van_ban' in self.env else 0
        side_effects['chart'] = {
            'type': 'bar',
            'title': 'Thống kê Quản lý văn bản',
            'labels': ['Văn bản đến', 'Văn bản đi', 'Loại văn bản'],
            'values': [cnt_den, cnt_di, cnt_loai],
        }
        return {'van_ban_den': cnt_den, 'van_ban_di': cnt_di, 'loai_van_ban': cnt_loai}

    def _tool_prepare_ocr_record(self, args, side_effects):
        rec_type = args.get('record_type')
        data = args.get('data') or {}
        side_effects['ocr_record'] = {
            'record_type': rec_type,
            'data': data,
        }
        return {'status': 'ready_for_preview', 'record_type': rec_type, 'data': data}
