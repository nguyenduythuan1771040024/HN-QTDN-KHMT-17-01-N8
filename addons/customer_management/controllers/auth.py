# -*- coding: utf-8 -*-
from datetime import datetime, timedelta, timezone
import json
import secrets
import jwt
from odoo import http
from odoo.http import request, Response

JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = 24


def json_response(data, status=200):
    return Response(
        json.dumps(data, default=str, ensure_ascii=False),
        status=status,
        content_type='application/json; charset=utf-8',
    )


def get_json_body():
    """Parse JSON request body for Odoo 20 type='http' endpoints (supports plain JSON and JSON-RPC)."""
    try:
        raw = request.httprequest.get_data(as_text=True) or ''
        if not raw.strip():
            return {}
        data = json.loads(raw)
        if isinstance(data, dict) and 'jsonrpc' in data and isinstance(data.get('params'), dict):
            return data['params']
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_client_ip():
    """Lấy IP thực của khách hàng kể cả khi đi qua Reverse Proxy (py_proxy.py / Nginx)."""
    xff = (request.httprequest.headers.get('X-Forwarded-For') or '').strip()
    if xff:
        return xff.split(',')[0].strip()[:64]
    return (request.httprequest.remote_addr or '')[:64]


def get_jwt_secret():
    """Read or lazily generate a strong per-database JWT secret in ir.config_parameter."""
    ICP = request.env['ir.config_parameter'].sudo()
    secret = ICP.get_str('customer_management.jwt_secret', '')
    if not secret:
        secret = secrets.token_hex(32)
        ICP.set_str('customer_management.jwt_secret', secret)
    return secret


def generate_token(customer_id, username):
    """Generate signed JWT token for customer."""
    now = datetime.now(timezone.utc)
    payload = {
        'customer_id': customer_id,
        'username': username,
        'role': 'customer',
        'exp': now + timedelta(hours=JWT_EXPIRATION_HOURS),
        'iat': now,
    }
    token = jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)
    return token.decode('utf-8') if isinstance(token, bytes) else token


def verify_token(token):
    """Verify JWT token and return payload or None."""
    try:
        return jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def get_current_customer():
    """Get authenticated khach_hang.customer from Authorization: Bearer <token>."""
    auth_header = request.httprequest.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    payload = verify_token(token)
    if not payload or not payload.get('customer_id'):
        return None
    customer = request.env['khach_hang.customer'].sudo().browse(int(payload['customer_id']))
    return customer if customer.exists() else None


class CustomerAuthAPI(http.Controller):
    """Customer Authentication REST API with JWT (Odoo 20 compatible)."""

    @http.route('/api/auth/register', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def register(self, **kwargs):
        try:
            data = get_json_body()
            for field in ('username', 'password', 'name'):
                if not str(data.get(field) or '').strip():
                    return json_response({'success': False, 'error': f'Thiếu trường bắt buộc: {field}'}, 400)

            username = str(data['username']).strip().lower()
            password = str(data['password'])
            name = str(data['name']).strip()

            if len(username) < 3:
                return json_response({'success': False, 'error': 'Tên đăng nhập phải có ít nhất 3 ký tự'}, 400)
            if len(password) < 6:
                return json_response({'success': False, 'error': 'Mật khẩu phải có ít nhất 6 ký tự'}, 400)

            Customer = request.env['khach_hang.customer'].sudo()
            if Customer.search([('username', '=', username)], limit=1):
                return json_response({'success': False, 'error': 'Tên đăng nhập đã tồn tại'}, 409)

            cust_vals = {
                'name': name,
                'username': username,
                'email': (data.get('email') or '').strip() or False,
                'phone': (data.get('phone') or '').strip() or False,
                'address': (data.get('address') or '').strip() or False,
            }
            utm_source = str(data.get('utm_source') or '').strip()[:120]
            utm_medium = str(data.get('utm_medium') or '').strip()[:120]
            utm_campaign = str(data.get('utm_campaign') or '').strip()[:120]
            for utm_field in ('utm_source', 'utm_medium', 'utm_campaign', 'fbclid', 'fbc', 'fbp'):
                if utm_field in Customer._fields and data.get(utm_field):
                    cust_vals[utm_field] = str(data.get(utm_field))[:255 if utm_field in ('fbclid', 'fbc', 'fbp') else 120]
            if utm_campaign and 'mkt.campaign' in request.env and 'mkt_campaign_id' in Customer._fields:
                camp = request.env['mkt.campaign'].sudo().search([('utm_campaign', '=', utm_campaign)], limit=1)
                if camp:
                    cust_vals['mkt_campaign_id'] = camp.id
            customer = Customer.create(cust_vals)
            customer.set_password(password)

            # Luật 91/2025/QH15: chỉ ghi Consent khi người dùng chủ động tích đồng ý (im lặng != đồng ý)
            if data.get('consent_marketing') is True and 'mkt.consent.log' in request.env:
                Consent = request.env['mkt.consent.log'].sudo()
                ip_addr = get_client_ip()
                if customer.email:
                    Consent.create({
                        'customer_id': customer.id,
                        'raw_address': customer.email,
                        'channel_type': 'email',
                        'action': 'granted',
                        'consent_source': 'web_register',
                        'ip_address': ip_addr,
                        'evidence_note': 'Khách chủ động tích đồng ý nhận Email khi đăng ký tài khoản.',
                    })
                if customer.phone:
                    Consent.create({
                        'customer_id': customer.id,
                        'raw_address': customer.phone,
                        'channel_type': 'sms',
                        'action': 'granted',
                        'consent_source': 'web_register',
                        'ip_address': ip_addr,
                        'evidence_note': 'Khách chủ động tích đồng ý nhận SMS/ZNS khi đăng ký tài khoản.',
                    })

            visitor_id = str(data.get('visitor_id') or '').strip()
            if visitor_id and 'mkt.web.event' in request.env:
                request.env['mkt.web.event'].sudo().bind_visitor_identity(visitor_id, customer_id=customer.id)

            token = generate_token(customer.id, customer.username)

            return json_response({
                'success': True,
                'message': 'Đăng ký thành công!',
                'data': {
                    'customer': {
                        'id': customer.id,
                        'name': customer.name,
                        'username': customer.username,
                        'email': customer.email or '',
                        'phone': customer.phone or '',
                        'address': customer.address or '',
                    },
                    'token': token,
                    'expires_in': JWT_EXPIRATION_HOURS * 3600,
                },
            }, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/auth/login', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def login(self, **kwargs):
        try:
            data = get_json_body()
            username = str(data.get('username') or '').strip().lower()
            password = str(data.get('password') or '')

            if not username or not password:
                return json_response({'success': False, 'error': 'Vui lòng nhập tên đăng nhập và mật khẩu'}, 400)

            customer = request.env['khach_hang.customer'].sudo().search([
                '|', ('username', '=', username), ('email', '=ilike', username),
            ], limit=1)
            if not customer or not customer._verify_password(password):
                return json_response({'success': False, 'error': 'Tên đăng nhập hoặc mật khẩu không đúng'}, 401)

            visitor_id = str(data.get('visitor_id') or '').strip()
            if visitor_id and 'mkt.web.event' in request.env:
                request.env['mkt.web.event'].sudo().bind_visitor_identity(visitor_id, customer_id=customer.id)

            token = generate_token(customer.id, customer.username)
            return json_response({
                'success': True,
                'message': 'Đăng nhập thành công!',
                'data': {
                    'customer': {
                        'id': customer.id,
                        'name': customer.name,
                        'username': customer.username,
                        'email': customer.email or '',
                        'phone': customer.phone or '',
                        'address': customer.address or '',
                    },
                    'token': token,
                    'expires_in': JWT_EXPIRATION_HOURS * 3600,
                },
            })
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/auth/me', type='http', auth='public', methods=['POST', 'GET'], csrf=False, cors='*')
    def get_profile(self, **kwargs):
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'error': 'Unauthorized. Vui lòng đăng nhập.'}, 401)
        return json_response({
            'success': True,
            'data': {
                'id': customer.id,
                'name': customer.name,
                'username': customer.username,
                'email': customer.email or '',
                'phone': customer.phone or '',
                'address': customer.address or '',
                'order_count': customer.order_count,
            },
        })

    @http.route('/api/auth/update-profile', type='http', auth='public', methods=['POST', 'PUT'], csrf=False, cors='*')
    def update_profile(self, **kwargs):
        try:
            customer = get_current_customer()
            if not customer:
                return json_response({'success': False, 'error': 'Unauthorized. Vui lòng đăng nhập.'}, 401)

            data = get_json_body()
            update_vals = {}
            for field in ('name', 'email', 'phone', 'address'):
                if field in data:
                    val = str(data[field]).strip() if data[field] is not None else ''
                    if field == 'name' and not val:
                        return json_response({'success': False, 'error': 'Họ và tên không được để trống'}, 400)
                    update_vals[field] = val or False
            if update_vals:
                customer.write(update_vals)

            return json_response({
                'success': True,
                'message': 'Cập nhật thông tin thành công!',
                'data': {
                    'id': customer.id,
                    'name': customer.name,
                    'username': customer.username,
                    'email': customer.email or '',
                    'phone': customer.phone or '',
                    'address': customer.address or '',
                },
            })
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/auth/change-password', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def change_password(self, **kwargs):
        try:
            customer = get_current_customer()
            if not customer:
                return json_response({'success': False, 'error': 'Unauthorized. Vui lòng đăng nhập.'}, 401)

            data = get_json_body()
            old_password = str(data.get('old_password') or '')
            new_password = str(data.get('new_password') or '')

            if not old_password or not new_password:
                return json_response({'success': False, 'error': 'Vui lòng nhập mật khẩu cũ và mật khẩu mới'}, 400)
            if not customer._verify_password(old_password):
                return json_response({'success': False, 'error': 'Mật khẩu cũ không đúng'}, 400)
            if len(new_password) < 6:
                return json_response({'success': False, 'error': 'Mật khẩu mới phải có ít nhất 6 ký tự'}, 400)

            customer.set_password(new_password)
            return json_response({'success': True, 'message': 'Đổi mật khẩu thành công!'})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/auth/my-orders', type='http', auth='public', methods=['POST', 'GET'], csrf=False, cors='*')
    def get_my_orders(self, **kwargs):
        try:
            customer = get_current_customer()
            if not customer:
                return json_response({'success': False, 'error': 'Unauthorized. Vui lòng đăng nhập.'}, 401)

            orders = []
            for order in customer.order_ids:
                if order.order_line_ids:
                    products = [{
                        'id': line.product_id.id,
                        'name': line.product_id.name,
                        'price': line.unit_price,
                        'quantity': line.quantity,
                        'subtotal': line.subtotal,
                    } for line in order.order_line_ids]
                else:
                    products = [{
                        'id': p.id,
                        'name': p.name,
                        'price': p.price,
                        'quantity': 1,
                        'subtotal': p.price,
                    } for p in order.product_ids]

                orders.append({
                    'id': order.id,
                    'name': order.name,
                    'total_amount': order.total_amount,
                    'state': order.state,
                    'date_order': order.date_order.isoformat() if order.date_order else None,
                    'delivery_date': order.delivery_date.isoformat() if order.delivery_date else None,
                    'products': products,
                })
            return json_response({'success': True, 'data': orders})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/auth/verify', type='http', auth='public', methods=['POST', 'GET'], csrf=False, cors='*')
    def verify_token_endpoint(self, **kwargs):
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'valid': False, 'error': 'Token không hợp lệ hoặc đã hết hạn'}, 401)
        return json_response({
            'success': True,
            'valid': True,
            'data': {'customer_id': customer.id, 'username': customer.username},
        })

    @http.route('/api/auth/marketing-preferences', type='http', auth='public', methods=['GET', 'POST'], csrf=False, cors='*')
    def marketing_preferences(self, **kwargs):
        """Quản lý quyền riêng tư & cấu hình 6 kênh nhận thông báo của khách hàng (Luật 91/2025 + CQRS Preferences)."""
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        if 'mkt.consent.log' not in request.env:
            return json_response({'success': True, 'data': {
                'email_consent': False, 'sms_consent': False, 'telegram_consent': False,
                'web_push_consent': False, 'in_app_consent': True, 'dnc': False,
            }})

        warnings = []
        if request.httprequest.method == 'POST':
            data = get_json_body()
            Consent = request.env['mkt.consent.log'].sudo()
            ip_addr = get_client_ip()

            # Xử lý cờ DNC tuân thủ Luật 91/2025/QH15:
            # KHÔNG cho phép khách tự gỡ DNC nếu do bộ phận Compliance/Admin khóa cứng.
            if 'dnc' in data:
                dnc_val = bool(data['dnc'])
                addrs = [a for a in (getattr(customer, 'email_normalized', ''), getattr(customer, 'phone_e164', '')) if a]
                if dnc_val:
                    customer.sudo().write({'mkt_dnc': True})
                    if 'mkt.suppression' in request.env:
                        for addr in addrs:
                            request.env['mkt.suppression'].sudo().register_suppression(
                                addr, 'all', 'dnc',
                                note='[PORTAL_SELF_DNC] Khách chủ động bật DNC trên Cổng Khách hàng.',
                            )
                else:
                    # Kiểm tra xem có bản ghi DNC nào do Compliance/Admin khóa không
                    locked_dnc = False
                    if addrs and 'mkt.suppression' in request.env:
                        dnc_recs = request.env['mkt.suppression'].sudo().search([
                            ('normalized_address', 'in', addrs),
                            ('reason', '=', 'dnc'),
                            ('active', '=', True),
                        ])
                        compliance_locked = dnc_recs.filtered(
                            lambda s: '[PORTAL_SELF_DNC]' not in (s.note or '')
                        )
                        if compliance_locked:
                            locked_dnc = True
                            warnings.append(
                                'Cờ DNC này đang được khóa bởi bộ phận Pháp chế/Compliance. '
                                'Vui lòng liên hệ CSKH để được mở khóa theo quy trình.'
                            )
                        else:
                            dnc_recs.write({'active': False})
                            customer.sudo().write({'mkt_dnc': False})
                    elif not getattr(customer, 'mkt_dnc', False):
                        pass
                    else:
                        # Không tìm thấy suppression tự bật -> xem như Admin khóa
                        locked_dnc = True
                        warnings.append(
                            'Cờ DNC này đang được khóa bởi bộ phận Pháp chế/Compliance. '
                            'Vui lòng liên hệ CSKH để được mở khóa theo quy trình.'
                        )
                    if not locked_dnc:
                        # Ghi log kiểm toán khi khách chủ động bỏ self-DNC
                        if customer.email:
                            Consent.create({
                                'customer_id': customer.id,
                                'raw_address': customer.email,
                                'channel_type': 'all',
                                'action': 'granted',
                                'consent_source': 'account_portal',
                                'ip_address': ip_addr,
                                'evidence_note': 'Khách chủ động gỡ chế độ tự bật DNC trên Cổng Khách hàng.',
                            })

            # Cập nhật Telegram Chat ID, Quiet Hours & công tắc kênh In-App / Web Push / Telegram
            import re as _re
            pref_vals = {}
            if 'telegram_chat_id' in data:
                tg_id = str(data.get('telegram_chat_id') or '').strip()
                if tg_id and not tg_id.lstrip('-').isdigit():
                    return json_response({'success': False, 'error': 'Telegram Chat ID phải là chuỗi chữ số hợp lệ (VD: 5512345678).'}, 400)
                pref_vals['telegram_chat_id'] = tg_id or False
            if 'telegram_consent' in data or 'telegram_enabled' in data:
                pref_vals['mkt_enable_telegram'] = bool(data.get('telegram_consent', data.get('telegram_enabled')))
            if 'web_push_consent' in data or 'web_push_enabled' in data:
                pref_vals['mkt_enable_web_push'] = bool(data.get('web_push_consent', data.get('web_push_enabled')))
            if 'in_app_consent' in data or 'in_app_enabled' in data:
                pref_vals['mkt_enable_in_app'] = bool(data.get('in_app_consent', data.get('in_app_enabled')))
            if 'quiet_hours_start' in data and data['quiet_hours_start']:
                qs_val = str(data['quiet_hours_start']).strip()[:5]
                if not _re.match(r'^([01]\d|2[0-3]):[0-5]\d$', qs_val):
                    return json_response({'success': False, 'error': 'Giờ yên tĩnh bắt đầu phải đúng định dạng HH:MM (00:00–23:59).'}, 400)
                pref_vals['mkt_quiet_hours_start'] = qs_val
            if 'quiet_hours_end' in data and data['quiet_hours_end']:
                qe_val = str(data['quiet_hours_end']).strip()[:5]
                if not _re.match(r'^([01]\d|2[0-3]):[0-5]\d$', qe_val):
                    return json_response({'success': False, 'error': 'Giờ yên tĩnh kết thúc phải đúng định dạng HH:MM (00:00–23:59).'}, 400)
                pref_vals['mkt_quiet_hours_end'] = qe_val
            if pref_vals:
                customer.sudo().write(pref_vals)

            if 'email_consent' in data:
                if customer.email:
                    Consent.create({
                        'customer_id': customer.id,
                        'raw_address': customer.email,
                        'channel_type': 'email',
                        'action': 'granted' if data['email_consent'] else 'withdrawn',
                        'consent_source': 'account_portal',
                        'ip_address': ip_addr,
                        'evidence_note': 'Khách cập nhật tùy chọn Email trên Cổng Khách hàng.',
                    })
                elif data['email_consent']:
                    warnings.append('Bạn chưa cập nhật địa chỉ Email trong hồ sơ nên chưa thể bật kênh Email.')

            if 'sms_consent' in data:
                if customer.phone:
                    Consent.create({
                        'customer_id': customer.id,
                        'raw_address': customer.phone,
                        'channel_type': 'sms',
                        'action': 'granted' if data['sms_consent'] else 'withdrawn',
                        'consent_source': 'account_portal',
                        'ip_address': ip_addr,
                        'evidence_note': 'Khách cập nhật tùy chọn SMS/Zalo ZNS trên Cổng Khách hàng.',
                    })
                elif data['sms_consent']:
                    warnings.append('Bạn chưa cập nhật Số điện thoại trong hồ sơ nên chưa thể bật kênh SMS/Zalo.')

            if customer.mkt_dnc and (data.get('email_consent') or data.get('sms_consent')):
                warnings.append('Tài khoản đang bật chế độ Không nhận quảng cáo (DNC) nên tin quảng cáo vẫn đang bị chặn.')

        customer.sudo().invalidate_recordset()
        has_wp_sub = bool(
            'mkt.webpush.subscription' in request.env
            and request.env['mkt.webpush.subscription'].sudo().search_count([('customer_id', '=', customer.id), ('active', '=', True)])
        )
        return json_response({
            'success': True,
            'warnings': warnings,
            'data': {
                'email': customer.email or '',
                'phone': customer.phone or '',
                'email_consent': bool(getattr(customer, 'mkt_has_email_consent', False)),
                'sms_consent': bool(getattr(customer, 'mkt_has_sms_consent', False)),
                'telegram_consent': bool(getattr(customer, 'mkt_enable_telegram', False)),
                'telegram_chat_id': getattr(customer, 'telegram_chat_id', '') or '',
                'web_push_consent': bool(getattr(customer, 'mkt_enable_web_push', True)),
                'web_push_subscribed': has_wp_sub,
                'in_app_consent': bool(getattr(customer, 'mkt_enable_in_app', True)),
                'quiet_hours_start': getattr(customer, 'mkt_quiet_hours_start', '22:00') or '22:00',
                'quiet_hours_end': getattr(customer, 'mkt_quiet_hours_end', '07:00') or '07:00',
                'dnc': bool(getattr(customer, 'mkt_dnc', False)),
                'lead_score': int(getattr(customer, 'lead_score', 0) or 0),
            },
        })

    @http.route('/api/auth/notifications', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_my_notifications(self, **kwargs):
        """Hộp thư thông báo In-App thời gian thực của khách hàng (Cổng Web :3000)."""
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        if 'mkt.inapp.notification' not in request.env:
            return json_response({'success': True, 'data': {'unread_count': 0, 'items': []}})
        Notif = request.env['mkt.inapp.notification'].sudo()
        recs = Notif.search([('customer_id', '=', customer.id)], order='create_date desc, id desc', limit=25)
        unread = Notif.search_count([('customer_id', '=', customer.id), ('is_read', '=', False)])
        items = [{
            'id': n.id,
            'event_code': n.event_code,
            'title': n.title,
            'content': n.content or '',
            'cta_url': n.cta_url or '',
            'is_read': bool(n.is_read),
            'created_at': n.create_date.isoformat() if n.create_date else None,
        } for n in recs]
        return json_response({'success': True, 'data': {'unread_count': unread, 'items': items}})

    @http.route('/api/auth/notifications/read', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def mark_notifications_read(self, **kwargs):
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        if 'mkt.inapp.notification' not in request.env:
            return json_response({'success': True})
        data = get_json_body()
        Notif = request.env['mkt.inapp.notification'].sudo()
        dom = [('customer_id', '=', customer.id), ('is_read', '=', False)]
        notif_id = data.get('notification_id') or data.get('id')
        if notif_id:
            dom.append(('id', '=', int(notif_id)))
        Notif.search(dom).action_mark_read()
        return json_response({'success': True})

    @http.route('/api/auth/webpush/public-key', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_webpush_public_key(self, **kwargs):
        pub_key = ''
        if 'mkt.channel.account' in request.env:
            acc = request.env['mkt.channel.account'].sudo().search([('channel_type', '=', 'web_push'), ('active', '=', True)], limit=1)
            if acc:
                pub_key = acc.get_effective_secret('vapid_public_key')
        return json_response({'success': True, 'data': {'public_key': pub_key}})

    @http.route('/api/auth/webpush/subscribe', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def subscribe_webpush(self, **kwargs):
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        if 'mkt.webpush.subscription' not in request.env:
            return json_response({'success': False, 'error': 'Web Push chưa sẵn sàng'}, 503)
        data = get_json_body()
        endpoint = str(data.get('endpoint') or '').strip()
        keys = data.get('keys') or {}
        p256dh = str(data.get('p256dh') or keys.get('p256dh') or '').strip()
        auth_key = str(data.get('auth') or keys.get('auth') or '').strip()
        if not endpoint or not p256dh or not auth_key:
            return json_response({'success': False, 'error': 'Thiếu thông tin Web Push subscription'}, 400)
        Sub = request.env['mkt.webpush.subscription'].sudo()
        existing = Sub.search([('endpoint', '=', endpoint)], limit=1)
        vals = {
            'customer_id': customer.id,
            'p256dh': p256dh,
            'auth_key': auth_key,
            'user_agent': (request.httprequest.headers.get('User-Agent') or '')[:200],
            'active': True,
        }
        if existing:
            existing.write(vals)
        else:
            vals['endpoint'] = endpoint
            Sub.create(vals)
        customer.sudo().write({'mkt_enable_web_push': True})
        return json_response({'success': True, 'message': 'Đã kích hoạt thông báo trình duyệt (Web Push)!'})

    @http.route('/api/auth/webpush/unsubscribe', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def unsubscribe_webpush(self, **kwargs):
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        if 'mkt.webpush.subscription' in request.env:
            request.env['mkt.webpush.subscription'].sudo().search([('customer_id', '=', customer.id)]).write({'active': False})
        customer.sudo().write({'mkt_enable_web_push': False})
        return json_response({'success': True})
