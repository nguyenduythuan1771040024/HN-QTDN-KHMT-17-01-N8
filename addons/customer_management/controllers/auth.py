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

            customer = Customer.create({
                'name': name,
                'username': username,
                'email': (data.get('email') or '').strip() or False,
                'phone': (data.get('phone') or '').strip() or False,
                'address': (data.get('address') or '').strip() or False,
            })
            customer.set_password(password)

            # Luật 91/2025/QH15: chỉ ghi Consent khi người dùng chủ động tích đồng ý (im lặng != đồng ý)
            if data.get('consent_marketing') is True and 'mkt.consent.log' in request.env:
                Consent = request.env['mkt.consent.log'].sudo()
                ip_addr = request.httprequest.remote_addr or ''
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

            customer = request.env['khach_hang.customer'].sudo().search([('username', '=', username)], limit=1)
            if not customer or not customer._verify_password(password):
                return json_response({'success': False, 'error': 'Tên đăng nhập hoặc mật khẩu không đúng'}, 401)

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
        """Quản lý quyền riêng tư & đồng ý nhận tin theo từng kênh (Luật 91/2025/QH15)."""
        customer = get_current_customer()
        if not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        if 'mkt.consent.log' not in request.env:
            return json_response({'success': True, 'data': {'email_consent': False, 'sms_consent': False, 'dnc': False}})

        if request.httprequest.method == 'POST':
            data = get_json_body()
            Consent = request.env['mkt.consent.log'].sudo()
            ip_addr = request.httprequest.remote_addr or ''
            if 'email_consent' in data and customer.email:
                Consent.create({
                    'customer_id': customer.id,
                    'raw_address': customer.email,
                    'channel_type': 'email',
                    'action': 'granted' if data['email_consent'] else 'withdrawn',
                    'consent_source': 'account_portal',
                    'ip_address': ip_addr,
                    'evidence_note': 'Khách cập nhật tùy chọn Email trên trang Quyền riêng tư.',
                })
            if 'sms_consent' in data and customer.phone:
                Consent.create({
                    'customer_id': customer.id,
                    'raw_address': customer.phone,
                    'channel_type': 'sms',
                    'action': 'granted' if data['sms_consent'] else 'withdrawn',
                    'consent_source': 'account_portal',
                    'ip_address': ip_addr,
                    'evidence_note': 'Khách cập nhật tùy chọn SMS/ZNS trên trang Quyền riêng tư.',
                })
            if data.get('dnc') is True:
                customer.sudo().write({'mkt_dnc': True})

        customer.sudo().invalidate_recordset()
        return json_response({
            'success': True,
            'data': {
                'email_consent': bool(getattr(customer, 'mkt_has_email_consent', False)),
                'sms_consent': bool(getattr(customer, 'mkt_has_sms_consent', False)),
                'dnc': bool(getattr(customer, 'mkt_dnc', False)),
                'lead_score': int(getattr(customer, 'lead_score', 0) or 0),
            },
        })
