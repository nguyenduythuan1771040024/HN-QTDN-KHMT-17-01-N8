# -*- coding: utf-8 -*-
from datetime import datetime, date
from odoo import Command, http
from odoo.http import request
from .auth import get_current_customer, get_json_body, json_response


def serialize_record(record, fields_list):
    """Serialize a single record to dictionary."""
    result = {'id': record.id}
    for field in fields_list:
        value = record[field]
        if hasattr(value, 'id') and not hasattr(value, '__iter__'):
            result[field] = {'id': value.id, 'name': value.name} if value else None
        elif hasattr(value, 'ids'):
            if len(value) <= 1 and record._fields[field].type == 'many2one':
                result[field] = {'id': value.id, 'name': value.display_name} if value else None
            else:
                result[field] = [{'id': r.id, 'name': r.display_name} for r in value]
        elif isinstance(value, (datetime, date)):
            result[field] = value.isoformat() if value else None
        else:
            result[field] = value
    return result


class CustomerManagementAPI(http.Controller):
    """Role-segregated REST API for Customer Management (Odoo 20 compatible)."""

    def _get_staff_user(self):
        """Return internal Odoo user if authenticated in session, else None."""
        uid = request.session.uid if request.session else None
        if not uid:
            return None
        user = request.env['res.users'].sudo().browse(uid)
        if user.exists() and user.has_group('base.group_user'):
            return user
        return None

    def _require_staff(self):
        """Enforce internal staff/admin Odoo session; reject guests (401) and customer JWTs (403)."""
        staff = self._get_staff_user()
        if staff:
            return staff, None
        if get_current_customer():
            return None, json_response(
                {'success': False, 'error': 'Forbidden: Endpoint này chỉ dành cho nhân viên quản trị ERP'},
                status=403,
            )
        return None, json_response(
            {'success': False, 'error': 'Unauthorized: Yêu cầu đăng nhập tài khoản nhân viên ERP'},
            status=401,
        )

    def _serialize_order(self, order):
        if order.order_line_ids:
            products = [{
                'id': line.product_id.id,
                'name': line.product_id.name,
                'price': line.unit_price,
                'quantity': line.quantity,
                'subtotal': line.subtotal,
            } for line in order.order_line_ids]
        else:
            products = [{'id': p.id, 'name': p.name, 'price': p.price, 'quantity': 1, 'subtotal': p.price}
                        for p in order.product_ids]
        return {
            'id': order.id,
            'name': order.name,
            'customer': {'id': order.customer_id.id, 'name': order.customer_id.name} if order.customer_id else None,
            'products': products,
            'total_amount': order.total_amount,
            'date_order': order.date_order.isoformat() if order.date_order else None,
            'state': order.state,
            'delivery_date': order.delivery_date.isoformat() if order.delivery_date else None,
            'delivery_days': order.delivery_days,
        }

    # ==================== PUBLIC CONTACT API ====================

    @http.route('/api/public/contact', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def submit_public_contact(self, **kwargs):
        """Safe public contact form -> creates a potential customer lead without exposing CRM data."""
        try:
            data = get_json_body()
            name = str(data.get('name') or '').strip()
            email = str(data.get('email') or '').strip()
            phone = str(data.get('phone') or '').strip()
            service = str(data.get('service') or 'Tư vấn giải pháp').strip()
            message = str(data.get('message') or '').strip()

            if not name or not message:
                return json_response({'success': False, 'error': 'Vui lòng nhập họ tên và nội dung liên hệ'}, 400)

            svc_low = service.lower()
            if 'erp' in svc_low or 'kế toán' in svc_low or 'kho' in svc_low:
                mapped_type = 'erp'
            elif 'crm' in svc_low or 'bán hàng' in svc_low:
                mapped_type = 'crm'
            elif 'marketing' in svc_low or 'ads' in svc_low or 'ai' in svc_low or 'ocr' in svc_low:
                mapped_type = 'marketing_ai'
            elif 'hrm' in svc_low or 'nhân sự' in svc_low or 'văn bản' in svc_low or 'qlvb' in svc_low or 'công việc' in svc_low:
                mapped_type = 'hrm_office'
            elif 'commerce' in svc_low or 'pos' in svc_low or 'thương mại' in svc_low:
                mapped_type = 'ecommerce'
            elif 'mobile' in svc_low or 'app' in svc_low or 'cloud' in svc_low or 'website' in svc_low:
                mapped_type = 'mobile_cloud'
            else:
                mapped_type = 'software'

            contact_info = email or phone
            lead_vals = {
                'name': name[:120],
                'product_type': mapped_type,
                'contact_info': contact_info[:120],
                'source': 'advertising' if data.get('utm_campaign') else 'self_search',
                'interest_level': 'medium',
                'notes': f'[{service}] {message[:1000]}' + (f' | SĐT: {phone}' if phone and email else ''),
            }
            LeadModel = request.env['khach_hang.potential_customer'].sudo()
            for utm_field in ('utm_source', 'utm_medium', 'utm_campaign', 'fbclid', 'fbc', 'fbp'):
                if utm_field in LeadModel._fields and data.get(utm_field):
                    lead_vals[utm_field] = str(data.get(utm_field))[:255 if utm_field in ('fbclid', 'fbc', 'fbp') else 120]
            lead = LeadModel.create(lead_vals)
            visitor_id = str(data.get('visitor_id') or '').strip()
            if visitor_id and 'mkt.web.event' in request.env:
                request.env['mkt.web.event'].sudo().bind_visitor_identity(visitor_id, lead_id=lead.id)

            # Ghi nhận bằng chứng Consent rõ ràng nếu khách chủ động tích chọn (Luật 91/2025/QH15)
            if data.get('consent_marketing') is True and 'mkt.consent.log' in request.env:
                Consent = request.env['mkt.consent.log'].sudo()
                xff = (request.httprequest.headers.get('X-Forwarded-For') or '').strip()
                ip_addr = xff.split(',')[0].strip()[:64] if xff else (request.httprequest.remote_addr or '')
                if email:
                    Consent.create({
                        'lead_id': lead.id,
                        'raw_address': email,
                        'channel_type': 'email',
                        'action': 'granted',
                        'consent_source': 'web_contact',
                        'ip_address': ip_addr,
                        'evidence_note': 'Khách chủ động tích ô đồng ý nhận bản tin trên form Liên hệ.',
                    })
                if phone:
                    Consent.create({
                        'lead_id': lead.id,
                        'raw_address': phone,
                        'channel_type': 'sms',
                        'action': 'granted',
                        'consent_source': 'web_contact',
                        'ip_address': ip_addr,
                        'evidence_note': 'Khách chủ động tích ô đồng ý nhận SMS/ZNS trên form Liên hệ.',
                    })

            return json_response({
                'success': True,
                'message': 'Đã tiếp nhận yêu cầu liên hệ!',
                'data': {'id': lead.id},
            }, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    # ==================== CUSTOMER API (STAFF ONLY) ====================

    @http.route('/api/customers', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_customers(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            customers = request.env['khach_hang.customer'].sudo().search([])
            fields_list = ['name', 'email', 'phone', 'address', 'order_count']
            return json_response({'success': True, 'data': [serialize_record(c, fields_list) for c in customers]})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/customers/<int:customer_id>', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_customer(self, customer_id, **kwargs):
        current_customer = get_current_customer()
        staff = None if current_customer else self._get_staff_user()
        if not staff:
            if not current_customer:
                return json_response({'success': False, 'error': 'Unauthorized'}, 401)
            if current_customer.id != customer_id:
                return json_response({'success': False, 'error': 'Forbidden: Không có quyền xem thông tin khách hàng khác'}, 403)
        try:
            customer = request.env['khach_hang.customer'].sudo().browse(customer_id)
            if not customer.exists():
                return json_response({'success': False, 'error': 'Customer not found'}, 404)
            data = serialize_record(customer, ['name', 'email', 'phone', 'address', 'order_count'])
            data['orders'] = [self._serialize_order(o) for o in customer.order_ids]
            return json_response({'success': True, 'data': data})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/customers', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_customer(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            data = get_json_body()
            if not data.get('name'):
                return json_response({'success': False, 'error': 'Missing required field: name'}, 400)
            customer = request.env['khach_hang.customer'].sudo().create({
                'name': data.get('name'),
                'email': data.get('email'),
                'phone': data.get('phone'),
                'address': data.get('address'),
            })
            return json_response({'success': True, 'data': {'id': customer.id, 'name': customer.name}}, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/customers/<int:customer_id>', type='http', auth='public', methods=['PUT'], csrf=False, cors='*')
    def update_customer(self, customer_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            customer = request.env['khach_hang.customer'].sudo().browse(customer_id)
            if not customer.exists():
                return json_response({'success': False, 'error': 'Customer not found'}, 404)
            data = get_json_body()
            update_vals = {f: data[f] for f in ('name', 'email', 'phone', 'address') if f in data}
            if update_vals:
                customer.write(update_vals)
            return json_response({'success': True, 'data': {'id': customer.id, 'name': customer.name}})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/customers/<int:customer_id>', type='http', auth='public', methods=['DELETE'], csrf=False, cors='*')
    def delete_customer(self, customer_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            customer = request.env['khach_hang.customer'].sudo().browse(customer_id)
            if not customer.exists():
                return json_response({'success': False, 'error': 'Customer not found'}, 404)
            customer.unlink()
            return json_response({'success': True, 'message': 'Customer deleted successfully'})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    # ==================== PRODUCT API ====================

    @http.route('/api/products', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_products(self, **kwargs):
        try:
            products = request.env['khach_hang.product'].sudo().search([])
            fields_list = ['name', 'price', 'description', 'category_id', 'stock_quantity', 'stock_alert_threshold']
            return json_response({'success': True, 'data': [serialize_record(p, fields_list) for p in products]})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/products/<int:product_id>', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_product(self, product_id, **kwargs):
        try:
            product = request.env['khach_hang.product'].sudo().browse(product_id)
            if not product.exists():
                return json_response({'success': False, 'error': 'Product not found'}, 404)
            fields_list = ['name', 'price', 'description', 'category_id', 'stock_quantity', 'stock_alert_threshold']
            return json_response({'success': True, 'data': serialize_record(product, fields_list)})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/products', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_product(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            data = get_json_body()
            for field in ('name', 'price'):
                if field not in data:
                    return json_response({'success': False, 'error': f'Missing required field: {field}'}, 400)
            product = request.env['khach_hang.product'].sudo().create({
                'name': data.get('name'),
                'price': data.get('price'),
                'description': data.get('description'),
                'category_id': data.get('category_id'),
                'stock_quantity': data.get('stock_quantity', 0),
                'stock_alert_threshold': data.get('stock_alert_threshold', 10),
            })
            return json_response({'success': True, 'data': {'id': product.id, 'name': product.name}}, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/products/<int:product_id>', type='http', auth='public', methods=['PUT'], csrf=False, cors='*')
    def update_product(self, product_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            product = request.env['khach_hang.product'].sudo().browse(product_id)
            if not product.exists():
                return json_response({'success': False, 'error': 'Product not found'}, 404)
            data = get_json_body()
            update_vals = {
                f: data[f]
                for f in ('name', 'price', 'description', 'category_id', 'stock_quantity', 'stock_alert_threshold')
                if f in data
            }
            if update_vals:
                product.write(update_vals)
            return json_response({'success': True, 'data': {'id': product.id, 'name': product.name}})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/products/<int:product_id>', type='http', auth='public', methods=['DELETE'], csrf=False, cors='*')
    def delete_product(self, product_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            product = request.env['khach_hang.product'].sudo().browse(product_id)
            if not product.exists():
                return json_response({'success': False, 'error': 'Product not found'}, 404)
            product.unlink()
            return json_response({'success': True, 'message': 'Product deleted successfully'})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    # ==================== PRODUCT CATEGORY API ====================

    @http.route('/api/product-categories', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_product_categories(self, **kwargs):
        try:
            categories = request.env['khach_hang.product.category'].sudo().search([])
            return json_response({'success': True, 'data': [serialize_record(c, ['name', 'description']) for c in categories]})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/product-categories', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_product_category(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            data = get_json_body()
            if not data.get('name'):
                return json_response({'success': False, 'error': 'Missing required field: name'}, 400)
            category = request.env['khach_hang.product.category'].sudo().create({
                'name': data.get('name'),
                'description': data.get('description'),
            })
            return json_response({'success': True, 'data': {'id': category.id, 'name': category.name}}, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    # ==================== ORDER API ====================

    @http.route('/api/orders', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_orders(self, **kwargs):
        customer = get_current_customer()
        staff = None if customer else self._get_staff_user()
        if not staff and not customer:
            return json_response({'success': False, 'error': 'Unauthorized: Yêu cầu đăng nhập'}, 401)
        try:
            domain = [('customer_id', '=', customer.id)] if customer else []
            orders = request.env['khach_hang.order'].sudo().search(domain)
            return json_response({'success': True, 'data': [self._serialize_order(o) for o in orders]})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/orders/<int:order_id>', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_order(self, order_id, **kwargs):
        customer = get_current_customer()
        staff = None if customer else self._get_staff_user()
        if not staff and not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        try:
            order = request.env['khach_hang.order'].sudo().browse(order_id)
            if not order.exists():
                return json_response({'success': False, 'error': 'Order not found'}, 404)
            if customer and order.customer_id.id != customer.id:
                return json_response({'success': False, 'error': 'Forbidden: Không thể xem đơn hàng của khách hàng khác'}, 403)
            return json_response({'success': True, 'data': self._serialize_order(order)})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/orders', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_order(self, **kwargs):
        customer = get_current_customer()
        staff = None if customer else self._get_staff_user()
        if not staff and not customer:
            return json_response({'success': False, 'error': 'Unauthorized: Vui lòng đăng nhập trước khi đặt hàng'}, 401)
        try:
            data = get_json_body()
            order_name = str(data.get('name') or f"DH-{int(datetime.now().timestamp())}").strip()
            customer_id = customer.id if customer else data.get('customer_id')
            if not customer_id:
                return json_response({'success': False, 'error': 'Missing required field: customer_id'}, 400)

            order_vals = {
                'name': order_name,
                'customer_id': int(customer_id),
                'state': 'draft' if customer else data.get('state', 'draft'),
            }

            if data.get('order_lines'):
                lines = []
                for item in data['order_lines']:
                    pid = int(item['product_id'])
                    qty = max(int(item.get('quantity') or 1), 1)
                    lines.append(Command.create({'product_id': pid, 'quantity': qty}))
                order_vals['order_line_ids'] = lines
            elif data.get('product_ids'):
                pids = [int(pid) for pid in data['product_ids']]
                order_vals['product_ids'] = [Command.set(pids)]
                order_vals['order_line_ids'] = [Command.create({'product_id': pid, 'quantity': 1}) for pid in pids]
            else:
                return json_response({'success': False, 'error': 'Đơn hàng phải có ít nhất 1 sản phẩm'}, 400)

            if data.get('delivery_date'):
                order_vals['delivery_date'] = data['delivery_date']

            OrderModel = request.env['khach_hang.order'].sudo()
            for utm_field in ('utm_source', 'utm_medium', 'utm_campaign'):
                if utm_field in OrderModel._fields and data.get(utm_field):
                    order_vals[utm_field] = str(data.get(utm_field))[:120]

            order = OrderModel.create(order_vals)
            visitor_id = str(data.get('visitor_id') or '').strip()
            if visitor_id and 'mkt.web.event' in request.env:
                request.env['mkt.web.event'].sudo().bind_visitor_identity(visitor_id, customer_id=order.customer_id.id)
            return json_response({'success': True, 'data': self._serialize_order(order)}, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/orders/<int:order_id>', type='http', auth='public', methods=['PUT'], csrf=False, cors='*')
    def update_order(self, order_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            order = request.env['khach_hang.order'].sudo().browse(order_id)
            if not order.exists():
                return json_response({'success': False, 'error': 'Order not found'}, 404)
            data = get_json_body()
            update_vals = {f: data[f] for f in ('name', 'customer_id', 'state', 'delivery_date') if f in data}
            if 'product_ids' in data:
                update_vals['product_ids'] = [Command.set([int(pid) for pid in data.get('product_ids', [])])]
            if update_vals:
                order.write(update_vals)
            return json_response({'success': True, 'data': {'id': order.id, 'name': order.name}})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/orders/<int:order_id>', type='http', auth='public', methods=['DELETE'], csrf=False, cors='*')
    def delete_order(self, order_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            order = request.env['khach_hang.order'].sudo().browse(order_id)
            if not order.exists():
                return json_response({'success': False, 'error': 'Order not found'}, 404)
            order.unlink()
            return json_response({'success': True, 'message': 'Order deleted successfully'})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    def _order_transition(self, order_id, method_name):
        _, err = self._require_staff()
        if err:
            return err
        try:
            order = request.env['khach_hang.order'].sudo().browse(order_id)
            if not order.exists():
                return json_response({'success': False, 'error': 'Order not found'}, 404)
            getattr(order, method_name)()
            return json_response({'success': True, 'data': {'id': order.id, 'state': order.state}})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 400)

    @http.route('/api/orders/<int:order_id>/confirm', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def confirm_order(self, order_id, **kwargs):
        return self._order_transition(order_id, 'action_confirm')

    @http.route('/api/orders/<int:order_id>/ship', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def ship_order(self, order_id, **kwargs):
        return self._order_transition(order_id, 'action_ship')

    @http.route('/api/orders/<int:order_id>/done', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def complete_order(self, order_id, **kwargs):
        return self._order_transition(order_id, 'action_done')

    @http.route('/api/orders/<int:order_id>/cancel', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def cancel_order(self, order_id, **kwargs):
        return self._order_transition(order_id, 'action_cancel')

    # ==================== FEEDBACK API ====================

    @http.route('/api/feedbacks', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_feedbacks(self, **kwargs):
        customer = get_current_customer()
        staff = None if customer else self._get_staff_user()
        if not staff and not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        try:
            domain = [('customer_id', '=', customer.id)] if customer else []
            feedbacks = request.env['khach_hang.feedback'].sudo().search(domain)
            data = [{
                'id': f.id,
                'customer': {'id': f.customer_id.id, 'name': f.customer_id.name} if f.customer_id else None,
                'question': f.question,
                'supporter': {'id': f.supporter.id, 'name': f.supporter.name} if f.supporter else None,
                'answer': f.answer,
                'sentiment': f.sentiment,
            } for f in feedbacks]
            return json_response({'success': True, 'data': data})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/feedbacks/<int:feedback_id>', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_feedback(self, feedback_id, **kwargs):
        customer = get_current_customer()
        staff = None if customer else self._get_staff_user()
        if not staff and not customer:
            return json_response({'success': False, 'error': 'Unauthorized'}, 401)
        try:
            fb = request.env['khach_hang.feedback'].sudo().browse(feedback_id)
            if not fb.exists():
                return json_response({'success': False, 'error': 'Feedback not found'}, 404)
            if customer and fb.customer_id.id != customer.id:
                return json_response({'success': False, 'error': 'Forbidden'}, 403)
            return json_response({
                'success': True,
                'data': {
                    'id': fb.id,
                    'customer': {'id': fb.customer_id.id, 'name': fb.customer_id.name} if fb.customer_id else None,
                    'question': fb.question,
                    'supporter': {'id': fb.supporter.id, 'name': fb.supporter.name} if fb.supporter else None,
                    'answer': fb.answer,
                    'sentiment': fb.sentiment,
                },
            })
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/feedbacks', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_feedback(self, **kwargs):
        customer = get_current_customer()
        staff = None if customer else self._get_staff_user()
        if not staff and not customer:
            return json_response({'success': False, 'error': 'Unauthorized: Vui lòng đăng nhập để gửi phản hồi'}, 401)
        try:
            data = get_json_body()
            question = str(data.get('question') or '').strip()
            customer_id = customer.id if customer else data.get('customer_id')
            if not customer_id or not question:
                return json_response({'success': False, 'error': 'Missing required fields: customer_id, question'}, 400)

            vals = {'customer_id': int(customer_id), 'question': question}
            if staff:
                if data.get('supporter_id'):
                    vals['supporter'] = int(data['supporter_id'])
                if data.get('answer'):
                    vals['answer'] = data['answer']

            feedback = request.env['khach_hang.feedback'].sudo().create(vals)
            # Ghi nhận Consent & UTM nếu khách đã đăng nhập tích đồng ý trên trang Liên hệ
            if customer and data.get('consent_marketing') is True and 'mkt.consent.log' in request.env:
                Consent = request.env['mkt.consent.log'].sudo()
                xff = (request.httprequest.headers.get('X-Forwarded-For') or '').strip()
                ip_addr = xff.split(',')[0].strip()[:64] if xff else (request.httprequest.remote_addr or '')
                if customer.email:
                    Consent.create({
                        'customer_id': customer.id, 'raw_address': customer.email,
                        'channel_type': 'email', 'action': 'granted', 'consent_source': 'web_contact',
                        'ip_address': ip_addr, 'evidence_note': 'Khách tích đồng ý nhận bản tin trên trang Liên hệ.',
                    })
                if customer.phone:
                    Consent.create({
                        'customer_id': customer.id, 'raw_address': customer.phone,
                        'channel_type': 'sms', 'action': 'granted', 'consent_source': 'web_contact',
                        'ip_address': ip_addr, 'evidence_note': 'Khách tích đồng ý nhận SMS/ZNS trên trang Liên hệ.',
                    })
            return json_response({'success': True, 'data': {'id': feedback.id}}, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/feedbacks/<int:feedback_id>', type='http', auth='public', methods=['PUT'], csrf=False, cors='*')
    def update_feedback(self, feedback_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            feedback = request.env['khach_hang.feedback'].sudo().browse(feedback_id)
            if not feedback.exists():
                return json_response({'success': False, 'error': 'Feedback not found'}, 404)
            data = get_json_body()
            update_vals = {f: data[f] for f in ('question', 'answer') if f in data}
            if 'supporter_id' in data:
                update_vals['supporter'] = data['supporter_id']
            if update_vals:
                feedback.write(update_vals)
            return json_response({'success': True, 'data': {'id': feedback.id}})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/feedbacks/<int:feedback_id>', type='http', auth='public', methods=['DELETE'], csrf=False, cors='*')
    def delete_feedback(self, feedback_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            feedback = request.env['khach_hang.feedback'].sudo().browse(feedback_id)
            if not feedback.exists():
                return json_response({'success': False, 'error': 'Feedback not found'}, 404)
            feedback.unlink()
            return json_response({'success': True, 'message': 'Feedback deleted successfully'})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    # ==================== CARE ACTIVITY API (STAFF ONLY) ====================

    @http.route('/api/care-activities', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_care_activities(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            activities = request.env['khach_hang.care_activity'].sudo().search([])
            data = [{
                'id': a.id,
                'customer': {'id': a.customer_id.id, 'name': a.customer_id.name} if a.customer_id else None,
                'care_date': a.care_date.isoformat() if a.care_date else None,
                'care_staff': {'id': a.care_staff.id, 'name': a.care_staff.name} if a.care_staff else None,
                'contact_method': a.contact_method,
                'notes': a.notes,
            } for a in activities]
            return json_response({'success': True, 'data': data})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/care-activities/<int:activity_id>', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_care_activity(self, activity_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            a = request.env['khach_hang.care_activity'].sudo().browse(activity_id)
            if not a.exists():
                return json_response({'success': False, 'error': 'Care activity not found'}, 404)
            return json_response({
                'success': True,
                'data': {
                    'id': a.id,
                    'customer': {'id': a.customer_id.id, 'name': a.customer_id.name} if a.customer_id else None,
                    'care_date': a.care_date.isoformat() if a.care_date else None,
                    'care_staff': {'id': a.care_staff.id, 'name': a.care_staff.name} if a.care_staff else None,
                    'contact_method': a.contact_method,
                    'notes': a.notes,
                },
            })
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/care-activities', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_care_activity(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            data = get_json_body()
            for field in ('customer_id', 'care_date', 'contact_method'):
                if field not in data:
                    return json_response({'success': False, 'error': f'Missing required field: {field}'}, 400)
            activity = request.env['khach_hang.care_activity'].sudo().create({
                'customer_id': data.get('customer_id'),
                'care_date': data.get('care_date'),
                'care_staff': data.get('care_staff_id'),
                'contact_method': data.get('contact_method'),
                'notes': data.get('notes'),
            })
            return json_response({'success': True, 'data': {'id': activity.id}}, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/care-activities/<int:activity_id>', type='http', auth='public', methods=['PUT'], csrf=False, cors='*')
    def update_care_activity(self, activity_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            activity = request.env['khach_hang.care_activity'].sudo().browse(activity_id)
            if not activity.exists():
                return json_response({'success': False, 'error': 'Care activity not found'}, 404)
            data = get_json_body()
            update_vals = {f: data[f] for f in ('customer_id', 'care_date', 'contact_method', 'notes') if f in data}
            if 'care_staff_id' in data:
                update_vals['care_staff'] = data['care_staff_id']
            if update_vals:
                activity.write(update_vals)
            return json_response({'success': True, 'data': {'id': activity.id}})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/care-activities/<int:activity_id>', type='http', auth='public', methods=['DELETE'], csrf=False, cors='*')
    def delete_care_activity(self, activity_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            activity = request.env['khach_hang.care_activity'].sudo().browse(activity_id)
            if not activity.exists():
                return json_response({'success': False, 'error': 'Care activity not found'}, 404)
            activity.unlink()
            return json_response({'success': True, 'message': 'Care activity deleted successfully'})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    # ==================== POTENTIAL CUSTOMER API (STAFF ONLY) ====================

    @http.route('/api/potential-customers', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_potential_customers(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            customers = request.env['khach_hang.potential_customer'].sudo().search([])
            fields_list = ['name', 'product_type', 'contact_info', 'source', 'interest_level', 'contact_date', 'notes', 'potential_value']
            return json_response({'success': True, 'data': [serialize_record(c, fields_list) for c in customers]})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/potential-customers/<int:customer_id>', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_potential_customer(self, customer_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            customer = request.env['khach_hang.potential_customer'].sudo().browse(customer_id)
            if not customer.exists():
                return json_response({'success': False, 'error': 'Potential customer not found'}, 404)
            fields_list = ['name', 'product_type', 'contact_info', 'source', 'interest_level', 'contact_date', 'notes', 'potential_value']
            return json_response({'success': True, 'data': serialize_record(customer, fields_list)})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/potential-customers', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def create_potential_customer(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            data = get_json_body()
            if not data.get('name'):
                return json_response({'success': False, 'error': 'Missing required field: name'}, 400)
            customer = request.env['khach_hang.potential_customer'].sudo().create({
                'name': data.get('name'),
                'product_type': data.get('product_type'),
                'contact_info': data.get('contact_info'),
                'source': data.get('source', 'self_search'),
                'interest_level': data.get('interest_level', 'medium'),
                'contact_date': data.get('contact_date'),
                'notes': data.get('notes'),
                'potential_value': data.get('potential_value', 0.0),
            })
            return json_response({'success': True, 'data': {'id': customer.id, 'name': customer.name}}, 201)
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/potential-customers/<int:customer_id>', type='http', auth='public', methods=['PUT'], csrf=False, cors='*')
    def update_potential_customer(self, customer_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            customer = request.env['khach_hang.potential_customer'].sudo().browse(customer_id)
            if not customer.exists():
                return json_response({'success': False, 'error': 'Potential customer not found'}, 404)
            data = get_json_body()
            update_vals = {
                f: data[f]
                for f in ('name', 'product_type', 'contact_info', 'source', 'interest_level', 'contact_date', 'notes', 'potential_value')
                if f in data
            }
            if update_vals:
                customer.write(update_vals)
            return json_response({'success': True, 'data': {'id': customer.id, 'name': customer.name}})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/potential-customers/<int:customer_id>', type='http', auth='public', methods=['DELETE'], csrf=False, cors='*')
    def delete_potential_customer(self, customer_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            customer = request.env['khach_hang.potential_customer'].sudo().browse(customer_id)
            if not customer.exists():
                return json_response({'success': False, 'error': 'Potential customer not found'}, 404)
            customer.unlink()
            return json_response({'success': True, 'message': 'Potential customer deleted successfully'})
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    @http.route('/api/potential-customers/<int:customer_id>/convert', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def convert_potential_customer(self, customer_id, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            potential_customer = request.env['khach_hang.potential_customer'].sudo().browse(customer_id)
            if not potential_customer.exists():
                return json_response({'success': False, 'error': 'Potential customer not found'}, 404)
            if hasattr(potential_customer, 'action_convert_to_customer'):
                action = potential_customer.action_convert_to_customer()
                new_id = action.get('res_id') if isinstance(action, dict) else False
                customer = request.env['khach_hang.customer'].sudo().browse(new_id) if new_id else request.env['khach_hang.customer'].sudo().browse()
                if not customer.exists():
                    return json_response({'success': False, 'error': 'Convert lead failed'}, 500)
                return json_response({
                    'success': True,
                    'data': {'new_customer_id': customer.id, 'new_customer_name': customer.name},
                })
            contact = (potential_customer.contact_info or '').strip()
            customer = request.env['khach_hang.customer'].sudo().create({
                'name': potential_customer.name,
                'email': contact if '@' in contact else False,
                'phone': contact if contact and '@' not in contact else False,
                'address': potential_customer.notes or False,
            })
            potential_customer.write({'notes': f'Đã chuyển thành khách hàng #{customer.id}'})
            return json_response({
                'success': True,
                'data': {'new_customer_id': customer.id, 'new_customer_name': customer.name},
            })
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)

    # ==================== STATISTICS API (STAFF ONLY) ====================

    @http.route('/api/statistics/overview', type='http', auth='public', methods=['GET'], csrf=False, cors='*')
    def get_statistics_overview(self, **kwargs):
        _, err = self._require_staff()
        if err:
            return err
        try:
            Customer = request.env['khach_hang.customer'].sudo()
            Order = request.env['khach_hang.order'].sudo()
            Product = request.env['khach_hang.product'].sudo()
            PotentialCustomer = request.env['khach_hang.potential_customer'].sudo()

            grouped = Order._read_group([], ['state'], ['__count', 'total_amount:sum'])
            orders_by_state = {s: 0 for s in ('draft', 'confirmed', 'shipping', 'done', 'cancel')}
            total_revenue = 0.0
            for state, cnt, amt in grouped:
                if state in orders_by_state:
                    orders_by_state[state] = cnt
                if state == 'done':
                    total_revenue = amt or 0.0

            return json_response({
                'success': True,
                'data': {
                    'total_customers': Customer.search_count([]),
                    'total_orders': sum(orders_by_state.values()),
                    'total_products': Product.search_count([]),
                    'total_potential_customers': PotentialCustomer.search_count([]),
                    'orders_by_state': orders_by_state,
                    'total_revenue': total_revenue,
                    'low_stock_products': Product.search_count([('is_low_stock', '=', True)]),
                },
            })
        except Exception as e:
            return json_response({'success': False, 'error': str(e)}, 500)
