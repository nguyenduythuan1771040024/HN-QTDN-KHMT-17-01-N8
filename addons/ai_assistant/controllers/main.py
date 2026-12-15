import io
import csv
from datetime import datetime
import json
import random
import re
from odoo import http
from odoo.http import request
from odoo.exceptions import AccessError
import xlsxwriter


class AiAssistantController(http.Controller):

    @http.route('/ai_assistant/sessions', type='jsonrpc', auth='user')
    def get_sessions(self, session_id=None):
        Session = request.env['ai.chat.session']
        sessions = Session.search([('user_id', '=', request.env.user.id)], limit=30)
        if not sessions:
            sessions = Session.create({'name': 'Cuộc trò chuyện mới'})
        active = sessions.filtered(lambda s: s.id == session_id)[:1] if session_id else sessions[:1]
        if not active:
            active = sessions[:1]
        return {
            'sessions': [{'id': s.id, 'name': s.name} for s in sessions],
            'active_session_id': active.id,
            'messages': [m.to_frontend_dict() for m in active.message_ids],
        }

    @http.route('/ai_assistant/session/create', type='jsonrpc', auth='user')
    def create_session(self, name=None):
        s = request.env['ai.chat.session'].create({'name': name or 'Cuộc trò chuyện mới'})
        return {'id': s.id, 'name': s.name}

    @http.route('/ai_assistant/session/delete', type='jsonrpc', auth='user')
    def delete_session(self, session_id):
        s = request.env['ai.chat.session'].search([
            ('id', '=', int(session_id)),
            ('user_id', '=', request.env.user.id),
        ], limit=1)
        if s:
            s.unlink()
        return {'ok': True}

    @http.route('/ai_assistant/send', type='jsonrpc', auth='user')
    def send_message(self, session_id, prompt='', image_b64=None, image_filename=None, screen_context=None):
        Session = request.env['ai.chat.session']
        Msg = request.env['ai.chat.message']
        session = Session.search([
            ('id', '=', int(session_id)),
            ('user_id', '=', request.env.user.id),
        ], limit=1) if session_id else Session.browse()
        if not session:
            session = Session.create({'name': 'Cuộc trò chuyện mới'})

        if session.name == 'Cuộc trò chuyện mới' and prompt:
            session.name = (prompt.strip()[:45] + '...') if len(prompt.strip()) > 45 else prompt.strip()

        user_msg = Msg.create({
            'session_id': session.id,
            'role': 'user',
            'content': prompt or (f'[Ảnh OCR: {image_filename}]' if image_filename else ''),
            'image_data': image_b64 or False,
            'image_filename': image_filename or False,
        })

        try:
            res = request.env['ai.llm.service'].chat(
                session,
                prompt,
                image_b64=image_b64,
                image_filename=image_filename,
                screen_context=screen_context,
            )
            ai_msg = Msg.create({
                'session_id': session.id,
                'role': 'assistant',
                'content': res['reply'],
                'structured_json': json.dumps(res.get('payload') or {}, ensure_ascii=False),
            })
        except Exception as e:
            ai_msg = Msg.create({
                'session_id': session.id,
                'role': 'assistant',
                'content': f'⚠️ Có lỗi xảy ra: {e}',
            })

        return {
            'session_id': session.id,
            'session_name': session.name,
            'user_message': user_msg.to_frontend_dict(),
            'assistant_message': ai_msg.to_frontend_dict(),
        }

    @http.route('/ai_assistant/create_record', type='jsonrpc', auth='user')
    def create_record_from_ocr(self, record_type, data):
        guard = request.env['ai.security.guard']
        try:
            if record_type == 'nhan_vien':
                NV = request.env['nhan_vien']
                raw_ngay_sinh = (data.get('ngay_sinh') or '').strip()
                ngay_sinh = '1995-05-15'
                if raw_ngay_sinh:
                    for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%Y/%m/%d'):
                        try:
                            ngay_sinh = datetime.strptime(raw_ngay_sinh, fmt).strftime('%Y-%m-%d')
                            break
                        except ValueError:
                            continue
                birth_year = int(ngay_sinh[:4])
                ma = re.sub(r'\D', '', (data.get('ma_dinh_danh') or '').strip())
                if len(ma) != 12 or NV.search_count([('ma_dinh_danh', '=', ma)]) > 0:
                    century = '2' if birth_year >= 2000 else '0'
                    yy = f'{birth_year % 100:02d}'
                    while True:
                        ma = f'001{century}{yy}{random.randint(100000, 999999)}'
                        if NV.search_count([('ma_dinh_danh', '=', ma)]) == 0:
                            break
                rec = NV.create({
                    'ma_dinh_danh': ma,
                    'ho_ten_dem': data.get('ho_ten_dem') or 'Nguyễn Minh',
                    'ten': data.get('ten') or 'Khang',
                    'ngay_sinh': ngay_sinh,
                    'que_quan': data.get('que_quan') or '',
                    'email': data.get('email') or '',
                    'so_dien_thoai': data.get('so_dien_thoai') or '',
                })
                guard.log_event('create', model_name='nhan_vien', record_ids=[rec.id], summary=f'Tạo từ OCR: {rec.ma_dinh_danh}')
                return {
                    'ok': True,
                    'message': f'Đã tạo nhân viên: {rec.ho_va_ten} (CCCD: {rec.ma_dinh_danh})',
                    'res_id': rec.id,
                    'model': 'nhan_vien',
                }
            elif record_type == 'van_ban_den':
                VBD = request.env['van_ban_den']
                rec = VBD.create({
                    'so_van_ban_den': data.get('so_van_ban_den') or f'VBD-{random.randint(100, 999)}',
                    'ten_van_ban': data.get('ten_van_ban') or 'Văn bản OCR',
                    'so_hieu_van_ban': data.get('so_hieu_van_ban') or f'SH-{random.randint(100, 999)}',
                    'noi_gui_den': data.get('noi_gui_den') or '',
                })
                guard.log_event('create', model_name='van_ban_den', record_ids=[rec.id], summary=f'Tạo từ OCR: {rec.so_hieu_van_ban}')
                return {
                    'ok': True,
                    'message': f'Đã tạo văn bản đến: {rec.ten_van_ban} (Số hiệu: {rec.so_hieu_van_ban})',
                    'res_id': rec.id,
                    'model': 'van_ban_den',
                }
            return {'ok': False, 'message': 'Loại bản ghi không hợp lệ.'}
        except Exception as e:
            return {'ok': False, 'message': str(e)}

    @http.route('/ai_assistant/admin_execute', type='jsonrpc', auth='user')
    def admin_execute(self, operation, model_name, record_ids, vals=None, password='', reason=''):
        guard = request.env['ai.security.guard']
        if model_name not in ('nhan_vien', 'van_ban_den', 'van_ban_di'):
            return {'ok': False, 'message': 'Model không được phép thao tác qua AI.'}
        records = request.env[model_name].browse([int(i) for i in (record_ids or [])]).exists()
        if not records:
            return {'ok': False, 'message': 'Không tìm thấy bản ghi mục tiêu.'}
        try:
            with request.env.cr.savepoint():
                backup = guard.verify_admin_and_backup(operation, model_name, records, password, reason=reason)
                if operation == 'write':
                    records.write(vals or {})
                    return {'ok': True, 'backup_id': backup.id, 'message': f'Đã cập nhật {len(records)} bản ghi (Backup #{backup.id}).'}
                if operation == 'unlink':
                    count = len(records)
                    records.unlink()
                    return {'ok': True, 'backup_id': backup.id, 'message': f'Đã xóa {count} bản ghi (Backup #{backup.id}).'}
                return {'ok': False, 'message': 'Thao tác không hợp lệ.'}
        except Exception as e:
            return {'ok': False, 'message': str(e)}

    @http.route('/ai_assistant/config', type='jsonrpc', auth='user')
    def manage_config(self, action='get', base_url=None, api_key=None, model_name=None):
        if not request.env.user.has_group('base.group_system'):
            raise AccessError('Chỉ Admin mới có quyền truy cập cấu hình API.')
        svc = request.env['ai.llm.service']
        if action == 'save':
            svc.save_config(base_url, api_key, model_name)
        return svc.get_public_config()

    @http.route('/ai_assistant/export/<string:token>', type='http', auth='user')
    def export_data(self, token, fmt='xlsx', **kwargs):
        cache = request.env['ai.export.cache'].search([
            ('token', '=', token),
            ('create_uid', '=', request.env.user.id),
        ], limit=1)
        if not cache:
            return request.not_found()

        request.env['ai.security.guard'].log_event(
            'export', summary=f'Xuất {fmt.upper()} ({cache.row_count} dòng): {cache.title}'
        )
        columns = json.loads(cache.columns_json)
        rows = json.loads(cache.rows_json)
        raw_name = cache.title or 'bao_cao_ai'
        filename = re.sub(r'[^a-zA-Z0-9_\-]', '_', raw_name)[:80] or 'bao_cao_ai'

        if fmt == 'csv':
            buf = io.StringIO()
            buf.write('\ufeff')
            writer = csv.writer(buf)
            writer.writerow(columns)
            writer.writerows(rows)
            return request.make_response(
                buf.getvalue().encode('utf-8'),
                headers=[
                    ('Content-Type', 'text/csv; charset=utf-8'),
                    ('Content-Disposition', f'attachment; filename="{filename}.csv"'),
                ],
            )

        output = io.BytesIO()
        wb = xlsxwriter.Workbook(output, {'in_memory': True})
        ws = wb.add_worksheet('Data')
        header_fmt = wb.add_format({'bold': True, 'bg_color': '#1f4e78', 'font_color': '#ffffff'})
        for col_idx, col_name in enumerate(columns):
            ws.write(0, col_idx, col_name, header_fmt)
            ws.set_column(col_idx, col_idx, 20)
        for row_idx, row in enumerate(rows, start=1):
            for col_idx, val in enumerate(row):
                ws.write(row_idx, col_idx, val)
        wb.close()
        output.seek(0)
        return request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'attachment; filename="{filename}.xlsx"'),
            ],
        )
